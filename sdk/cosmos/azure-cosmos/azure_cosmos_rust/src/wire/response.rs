// Copyright (c) Microsoft Corporation. All rights reserved.
// Licensed under the MIT License.

//! Turns driver results into what the Python part of the SDK reads.
//!
//! A result becomes either a response tuple or a Python exception. The
//! response tuple has five items: status code, sub-status code, headers,
//! body bytes, and optional diagnostics (count, test-only text and log data).
//! Errors with a service response use the same tuple.

use super::_UnsupportedQueryFeatureError;
use pyo3::exceptions::{
    PyBaseException, PyRuntimeError, PyRuntimeWarning, PyTimeoutError, PyValueError,
};
use pyo3::prelude::*;
use pyo3::types::{PyBytes, PyDict, PyTuple};
use serde::{Deserialize, Serialize};
use std::sync::Arc;

use azure_data_cosmos_driver::{
    diagnostics::DiagnosticsContext,
    error::{status_codes, CosmosError, CosmosStatus},
    models::{partition_key_range::PartitionKeyRange, CosmosResponse, ResponseBody},
};

#[cfg(any(test, feature = "test-probes"))]
use super::diagnostics::record_diagnostics;
use super::diagnostics::{capture_enabled, LogDiagnostics};
use super::errors::_DriverTransportError;
use super::feed_range::{FeedRangeFromPartitionKeyError, FeedRangeFromPartitionKeyPayload};

/// The diagnostics of a single-response result, if it has any.
#[cfg(any(test, feature = "test-probes"))]
fn result_diagnostics(
    result: &Result<CosmosResponse, CosmosError>,
) -> Option<Arc<DiagnosticsContext>> {
    match result {
        Ok(response) => Some(response.diagnostics()),
        Err(error) => error.diagnostics(),
    }
}

/// Test builds only. Returns `(response tuple, fault payload)`. The fault
/// payload lists each attempt plus the final status, or is `None` when there
/// are no diagnostics. When the result becomes an exception, the payload is
/// put on the exception's `_cosmos_fault_diagnostics` attribute instead.
#[cfg(any(test, feature = "test-probes"))]
pub(super) fn tuple_from_result_with_fault_diagnostics<'py>(
    py: Python<'py>,
    response_result: Result<CosmosResponse, CosmosError>,
) -> PyResult<Bound<'py, PyTuple>> {
    let diagnostics = result_diagnostics(&response_result);
    let status = match &response_result {
        Ok(response) => response.status(),
        Err(error) => error.status(),
    };
    let payload = match diagnostics {
        Some(diagnostics) => {
            let payload = super::diagnostics::fault_payload(py, &diagnostics)?;
            let (status, sub_status) = status_code_and_sub_status(status);
            payload.set_item("result_status", status)?;
            payload.set_item("result_sub_status", sub_status)?;
            payload.into_any().unbind()
        }
        None => py.None(),
    };
    match tuple_from_result(py, response_result) {
        Ok(response) => PyTuple::new(py, [response.into_any().unbind(), payload]),
        Err(error) => {
            if !payload.is_none(py) {
                error
                    .value(py)
                    .setattr("_cosmos_fault_diagnostics", payload)?;
            }
            Err(error)
        }
    }
}

enum SuccessKind {
    Point,
    ItemFeed,
    ReadMany,
}

/// Turn the result of an operation that returns one response into a response
/// tuple or a Python exception. The checks run in this order:
///
/// 1. A success becomes a response tuple.
/// 2. An error that comes with a service response (for example 404, 409 or
///    412) becomes a response tuple, the same as a success.
/// 3. A credential error raised by the customer's credential is raised again
///    as the original Python exception.
/// 4. A 503 error that the driver created from a service response becomes a
///    response tuple with that response's headers.
/// 5. An operation time-out becomes `TimeoutError`.
/// 6. A 400 or 412 error created in the SDK becomes a response tuple with the
///    error message as its body.
/// 7. Anything else becomes `_DriverTransportError`. This does not mean the
///    failure was a network failure, or that no request was sent.
pub(super) fn tuple_from_result<'py>(
    py: Python<'py>,
    response_result: Result<CosmosResponse, CosmosError>,
) -> PyResult<Bound<'py, PyTuple>> {
    match response_result {
        Ok(response) => backend_response_tuple_from_success(py, response, SuccessKind::Point),
        Err(cosmos_error) => {
            if let Some(raw_http_error) =
                backend_response_tuple_from_cosmos_error(py, &cosmos_error)?
            {
                Ok(raw_http_error)
            } else if let Some(timeout) = client_operation_timeout_error(py, &cosmos_error)? {
                Err(timeout)
            } else if matches!(u16::from(cosmos_error.status().status_code()), 400 | 412) {
                local_error_tuple(py, &cosmos_error)
            } else {
                count_responseless_attempts(&cosmos_error);
                Err(transport_error(py, "Request", &cosmos_error)?)
            }
        }
    }
}

/// Builds the error raised when a request gets no response from the service
/// backend. The error is marked as not sent only when every attempt, and every
/// failed connection within it, is known never to have reached the
/// service backend and no hedged request was started. The SDK then reports it
/// as `ServiceRequestError`; otherwise it reports `ServiceResponseError`.
/// One failed connection on the last attempt does not prove that earlier
/// attempts were not sent.
fn transport_error(py: Python<'_>, operation: &str, error: &CosmosError) -> PyResult<PyErr> {
    let exception = _DriverTransportError::new_err(format!("{operation} failed: {error}"));
    if let Some(diagnostics) = error.diagnostics() {
        exception
            .value(py)
            .setattr("_cosmos_request_count", diagnostics.request_count())?;
        if capture_enabled() {
            exception.value(py).setattr(
                "_cosmos_log_diagnostics",
                Py::new(py, LogDiagnostics::new(diagnostics))?,
            )?;
        }
    }
    if error.diagnostics().is_some_and(|d| {
        let attempts = d.requests();
        !attempts.is_empty()
            && attempts.len() == d.request_count()
            && !d.hedging_started()
            && attempts.iter().all(|attempt| {
                matches!(
                    *attempt.status(),
                    status_codes::TRANSPORT_CONNECTION_FAILED
                        | status_codes::TRANSPORT_DNS_FAILED
                        | status_codes::TRANSPORT_GENERATED_503
                ) && attempt.request_sent().definitely_not_sent()
                    && attempt
                        .failed_transport_shards()
                        .iter()
                        .all(|shard| shard.request_sent().definitely_not_sent())
            })
    }) {
        exception
            .value(py)
            .setattr("_cosmos_request_not_sent", true)?;
    }
    Ok(exception)
}

/// Build the response tuple for a 400 or 412 error created in the SDK. The
/// body is `{"message": <error text>}`. A local error has no response header
/// to confirm a zero charge.
fn local_error_tuple<'py>(py: Python<'py>, error: &CosmosError) -> PyResult<Bound<'py, PyTuple>> {
    let (status, sub_status) = status_code_and_sub_status(error.status());
    let headers = PyDict::new(py);
    if sub_status != 0 {
        headers.set_item("x-ms-substatus", sub_status.to_string())?;
    }
    let diagnostics = if let Some(diagnostics) = error.diagnostics() {
        let total = diagnostics.total_request_charge();
        if f64::from(total) > 0.0 {
            headers.set_item("x-ms-request-charge", total.to_string())?;
        }
        Some(record_response_diagnostics(py, diagnostics))
    } else {
        None
    };
    let body = error_message_body(error)?;
    // The status was generated locally. Keep that fact out of customer response headers.
    let (count, text, snapshot) = diagnostics
        .map(|(count, text, snapshot)| (Some(count), text, snapshot))
        .unwrap_or_default();
    (
        status,
        sub_status,
        headers,
        PyBytes::new(py, &body),
        (count, text, snapshot, false),
    )
        .into_pyobject(py)
}

/// The JSON body `{"message": <error text>}` used for errors created in the
/// SDK.
fn error_message_body(error: &CosmosError) -> PyResult<Vec<u8>> {
    serde_json::to_vec(&serde_json::json!({"message": error.to_string()}))
        .map_err(|error| PyValueError::new_err(error.to_string()))
}

/// Build the five-item response tuple
/// `(status_code, sub_status, headers, body, diagnostics_or_none)`. Python
/// turns it into a `BackendResponse`.
fn backend_response_tuple<'py>(
    py: Python<'py>,
    status_code: i64,
    sub_status: i64,
    response_headers: Bound<'py, PyDict>,
    body: &[u8],
    mut diagnostics: Option<ResponseDiagnostics>,
) -> PyResult<Bound<'py, PyTuple>> {
    if let Some((_, _, Some(log))) = &mut diagnostics {
        if log.charge.is_none() {
            if let Some(header) = response_headers.get_item("x-ms-request-charge")? {
                log.charge = header.extract::<&str>()?.parse().ok();
            }
        }
    }
    let body_py = PyBytes::new(py, body);
    (
        status_code,
        sub_status,
        response_headers,
        body_py,
        diagnostics,
    )
        .into_pyobject(py)
}

/// Convert a point or item feed response, including a response attached to an error.
fn backend_response_tuple_from_success<'py>(
    py: Python<'py>,
    response: azure_data_cosmos_driver::models::CosmosResponse,
    kind: SuccessKind,
) -> PyResult<Bound<'py, PyTuple>> {
    let status = response.status();
    let (status_code, sub_status) = status_code_and_sub_status(status);
    let diagnostics = record_response_diagnostics(py, response.diagnostics());
    let item_feed = !matches!(kind, SuccessKind::Point);
    // These headers come from the driver's typed response headers, not from
    // the raw HTTP headers.
    let driver_headers = response.headers();
    let response_headers = response_headers_dict(py, driver_headers)?;
    if item_feed {
        let charge = response.diagnostics_ref().total_request_charge();
        // A charged retry cannot establish the cost of a read_items page with no charge.
        if driver_headers.request_charge.is_some()
            || (matches!(kind, SuccessKind::ItemFeed) && f64::from(charge) > 0.0)
        {
            response_headers.set_item("x-ms-request-charge", charge.to_string())?;
        }
    }

    match response.into_body() {
        ResponseBody::NoPayload => backend_response_tuple(
            py,
            status_code,
            sub_status,
            response_headers,
            if item_feed && status.status_code().is_success() {
                b"{\"Documents\":[]}"
            } else {
                b""
            },
            Some(diagnostics),
        ),
        ResponseBody::Bytes(body) => backend_response_tuple(
            py,
            status_code,
            sub_status,
            response_headers,
            body.as_ref(),
            Some(diagnostics),
        ),
        ResponseBody::Items(items) if item_feed => {
            let mut body = Vec::from(b"{\"Documents\":[".as_slice());
            for (index, item) in items.iter().enumerate() {
                if index > 0 {
                    body.push(b',');
                }
                body.extend_from_slice(item.as_ref());
            }
            body.extend_from_slice(b"]}");
            backend_response_tuple(
                py,
                status_code,
                sub_status,
                response_headers,
                &body,
                Some(diagnostics),
            )
        }
        ResponseBody::Items(items) => Err(PyRuntimeError::new_err(format!(
            "unexpected feed response body for point operation: got {} item(s)",
            items.len()
        ))),
    }
}

pub(super) fn tuple_from_item_feed_result<'py>(
    py: Python<'py>,
    result: Result<Option<CosmosResponse>, CosmosError>,
) -> PyResult<Bound<'py, PyTuple>> {
    match result {
        Ok(Some(response)) => {
            backend_response_tuple_from_success(py, response, SuccessKind::ItemFeed)
        }
        Ok(None) => {
            backend_response_tuple(py, 200, 0, PyDict::new(py), br#"{"Documents":[]}"#, None)
        }
        Err(error) if error.status() == status_codes::CLIENT_UNSUPPORTED_QUERY_FEATURE => Err(
            super::_UnsupportedQueryFeatureError::new_err(error.to_string()),
        ),
        Err(error) => {
            restore_credential_exception(py, &error)?;
            if let Some(response) = error.response() {
                return backend_response_tuple_from_success(
                    py,
                    response.clone(),
                    SuccessKind::ItemFeed,
                );
            }
            if error.status().status_code() == azure_core::http::StatusCode::BadRequest
                && error.status() != status_codes::CLIENT_BAD_REQUEST
                && error.status() != status_codes::CLIENT_PARTITION_KEY_TOO_MANY_COMPONENTS
                && error.status() != status_codes::CLIENT_CROSS_PARTITION_FAN_OUT_EXCEEDED
            {
                return Err(PyValueError::new_err(error.to_string()));
            }
            tuple_from_result(py, Err(error))
        }
    }
}

pub(super) fn read_many_page<'py>(
    py: Python<'py>,
    result: Result<CosmosResponse, CosmosError>,
) -> PyResult<Bound<'py, PyTuple>> {
    match result {
        Ok(response) => backend_response_tuple_from_success(py, response, SuccessKind::ReadMany),
        Err(error) => tuple_from_result(py, Err(error)),
    }
}

/// Copy a single-response body into bytes. No body becomes empty bytes. A
/// list of feed items raises `RuntimeError`.
fn response_body_to_vec(body: ResponseBody) -> PyResult<Vec<u8>> {
    match body {
        ResponseBody::NoPayload => Ok(Vec::new()),
        ResponseBody::Bytes(b) => Ok(b.to_vec()),
        ResponseBody::Items(items) => Err(PyRuntimeError::new_err(format!(
            "unexpected feed response body for point operation: got {} item(s)",
            items.len()
        ))),
    }
}

/// Convert a client operation timeout without a service response. If
/// the last finished request before the time-out was throttled (429), its
/// status is put on the `_cosmos_timeout_throttle_status` attribute. Return
/// `None` for any other error.
fn client_operation_timeout_error(py: Python<'_>, error: &CosmosError) -> PyResult<Option<PyErr>> {
    if error.response().is_none()
        && error.status().status_code() == azure_core::http::StatusCode::RequestTimeout
        && error.status().sub_status() == Some(status_codes::substatus::CLIENT_OPERATION_TIMEOUT)
    {
        count_responseless_attempts(error);
        let timeout = PyTimeoutError::new_err(format!("Request timed out: {error}"));
        timeout
            .value(py)
            .setattr("_cosmos_client_operation_timeout", true)?;
        if let Some(diagnostics) = error.diagnostics() {
            timeout
                .value(py)
                .setattr("_cosmos_request_count", diagnostics.request_count())?;
            if capture_enabled() {
                timeout.value(py).setattr(
                    "_cosmos_log_diagnostics",
                    Py::new(py, LogDiagnostics::new(diagnostics.clone()))?,
                )?;
            }
            // When some request records were dropped, the last finished
            // request is not known.
            if diagnostics.request_count() == diagnostics.retained_request_count() {
                let requests = diagnostics.requests();
                let last = requests
                    .iter()
                    .filter(|request| *request.status() != error.status())
                    .filter_map(|request| request.completed_at().map(|end| (end, request)))
                    .max_by_key(|(end, _)| *end);
                if let Some((_, request)) = last {
                    if request.status().is_throttled() {
                        timeout.value(py).setattr(
                            "_cosmos_timeout_throttle_status",
                            status_code_and_sub_status(*request.status()),
                        )?;
                    }
                }
            }
        }
        Ok(Some(timeout))
    } else {
        Ok(None)
    }
}

/// Test builds only: add the attempts of an error that has no service response
/// to the counters. Errors with a service response are counted when their
/// response tuple is built, so call this only for errors without one, and
/// only once. Other builds do nothing.
fn count_responseless_attempts(_error: &CosmosError) {
    #[cfg(any(test, feature = "test-probes"))]
    if let Some(diagnostics) = _error.diagnostics() {
        super::diagnostics::count_attempts(&diagnostics);
    }
}

type ResponseDiagnostics = (usize, Option<String>, Option<LogDiagnostics>);

fn record_response_diagnostics(
    _py: Python<'_>,
    diagnostics: Arc<DiagnosticsContext>,
) -> ResponseDiagnostics {
    let count = diagnostics.request_count();
    #[cfg(any(test, feature = "test-probes"))]
    let summary = Some(_py.detach(|| record_diagnostics(diagnostics.clone())));
    #[cfg(not(any(test, feature = "test-probes")))]
    let summary = None;
    (
        count,
        summary,
        capture_enabled().then(|| LogDiagnostics::new(diagnostics)),
    )
}

/// Read the exception's own attribute dictionary directly, so a subclass that
/// changes attribute access cannot change the result.
pub(super) fn exception_dict<'py>(py: Python<'py>, error: &PyErr) -> PyResult<Bound<'py, PyDict>> {
    Ok(py
        .get_type::<PyBaseException>()
        .getattr("__dict__")?
        .get_item("__dict__")?
        .call_method1("__get__", (error.value(py),))?
        .cast_into::<PyDict>()?)
}

/// Mark the credential's own exception and add the facts Python records for the
/// failed operation.
fn mark_credential_exception(
    py: Python<'_>,
    original: &PyErr,
    error: &CosmosError,
) -> PyResult<()> {
    let attributes = exception_dict(py, original)?;
    attributes.set_item("_cosmos_credential_error", true)?;
    if let Some(diagnostics) = error.diagnostics() {
        attributes.set_item("_cosmos_request_count", diagnostics.request_count())?;
        if capture_enabled() {
            attributes.set_item(
                "_cosmos_log_diagnostics",
                Py::new(py, LogDiagnostics::new(diagnostics))?,
            )?;
        }
    }
    Ok(())
}

/// Put the total charge and request count of a failed throughput query on its
/// exception. The charge is `None` when a page did not report one.
fn attach_offer_metrics(
    py: Python<'_>,
    exception: &PyErr,
    error: &CosmosError,
    charge_complete: bool,
) -> PyResult<()> {
    if let Some(total) = error.diagnostics() {
        exception_dict(py, exception)?.set_item(
            "_cosmos_offer_metrics",
            (
                charge_complete.then(|| total.total_request_charge().to_string()),
                total.request_count(),
            ),
        )?;
    }
    Ok(())
}

/// If the error came from the customer's credential, raise the original
/// Python exception again, marked with `_cosmos_credential_error = True`.
/// Python uses the mark to tell a credential time-out apart from an
/// operation time-out. The request count and log data are added too, so the
/// operation's diagnostics still include them. Returns `Ok(())` for any other
/// error.
///
/// The driver reports a failed token request with sub-status 20402 while the
/// client starts, and with 20401 for every later request.
fn restore_credential_exception(py: Python<'_>, error: &CosmosError) -> PyResult<()> {
    if error.response().is_some()
        || (error.status() != status_codes::AUTHENTICATION_TOKEN_ACQUISITION_FAILED
            && error.status() != status_codes::CLIENT_GENERATED_401)
    {
        return Ok(());
    }
    let mut source: &(dyn std::error::Error + 'static) = error;
    // Stop after 64 causes, in case the chain of causes loops back on itself.
    for _ in 0..64 {
        if let Some(original) = source.downcast_ref::<PyErr>() {
            // Write the mark directly into the attribute dictionary, so a
            // subclass that changes attribute access still keeps it.
            if mark_credential_exception(py, original, error).is_err() {
                const MESSAGE: &std::ffi::CStr =
                    c"The SDK could not mark this error as a credential error";
                if PyErr::warn(py, &py.get_type::<PyRuntimeWarning>(), MESSAGE, 1).is_err() {
                    PyRuntimeWarning::new_err(MESSAGE.to_string_lossy().into_owned())
                        .write_unraisable(py, None);
                }
            }

            count_responseless_attempts(error);
            return Err(original.clone_ref(py));
        }
        // Account-key signing and Entra token acquisition share the same statuses.
        if source.is::<base64::DecodeError>() {
            count_responseless_attempts(error);
            return Err(PyValueError::new_err(
                "The account key is not valid Base64. Use the key itself, not the whole connection string, \
                 and check for extra spaces or line breaks.",
            ));
        }
        let Some(next) = source.source() else {
            break;
        };
        source = next;
    }
    Ok(())
}

/// Build the response tuple for an error that comes with a service response.
/// A credential error is raised again as the original Python exception, and
/// a 503 error that the driver created from a service response becomes a
/// response tuple with that response's headers. Returns `None` for any other
/// error. `None` alone does not say whether a request was sent.
fn backend_response_tuple_from_cosmos_error<'py>(
    py: Python<'py>,
    error: &CosmosError,
) -> PyResult<Option<Bound<'py, PyTuple>>> {
    restore_credential_exception(py, error)?;
    let response = match error.response() {
        Some(r) => r,
        None => return synthetic_terminal_error_tuple(py, error),
    };

    let status = response.status();
    let (status_code, sub_status) = status_code_and_sub_status(status);
    let diagnostics = record_response_diagnostics(py, response.diagnostics());

    let response_headers = response_headers_dict(py, response.headers())?;

    let body_vec = response_body_to_vec(response.body().clone())?;
    Ok(Some(backend_response_tuple(
        py,
        status_code,
        sub_status,
        response_headers,
        &body_vec,
        Some(diagnostics),
    )?))
}

/// The driver turns some service errors into its own 503 errors (sub-status
/// 20310, 20311, or 20312) and keeps the service response as the error's
/// cause. Return that service response, or `None` for any other error.
fn synthetic_terminal_error_response(error: &CosmosError) -> Option<&CosmosResponse> {
    let original_status = match error.status() {
        status_codes::CLIENT_READ_SESSION_NOT_AVAILABLE => status_codes::READ_SESSION_NOT_AVAILABLE,
        status_codes::CLIENT_WRITE_FORBIDDEN => status_codes::WRITE_FORBIDDEN,
        status_codes::CLIENT_DATABASE_ACCOUNT_NOT_FOUND => status_codes::DATABASE_ACCOUNT_NOT_FOUND,
        _ => return None,
    };
    let source = std::error::Error::source(error)?.downcast_ref::<CosmosError>()?;
    (source.status() == original_status)
        .then(|| source.response())
        .flatten()
}

/// Build a response tuple for a 503 error that the driver created from a
/// service response (sub-status 20310, 20311, or 20312). The tuple keeps the 503 status, the
/// error message, and the operation's diagnostics, with the headers of the
/// service response.
fn synthetic_terminal_error_tuple<'py>(
    py: Python<'py>,
    error: &CosmosError,
) -> PyResult<Option<Bound<'py, PyTuple>>> {
    let Some(original) = synthetic_terminal_error_response(error) else {
        return Ok(None);
    };
    let (status_code, sub_status) = status_code_and_sub_status(error.status());
    let response_headers = response_headers_dict(py, original.headers())?;
    // Python reads the exception's sub-status from this header.
    response_headers.set_item("x-ms-substatus", sub_status.to_string())?;
    let diagnostics =
        record_response_diagnostics(py, error.diagnostics().unwrap_or(original.diagnostics()));
    let body = error_message_body(error)?;
    Ok(Some(backend_response_tuple(
        py,
        status_code,
        sub_status,
        response_headers,
        &body,
        Some(diagnostics),
    )?))
}

/// Return the HTTP status code and the Cosmos sub-status code. A missing
/// sub-status becomes 0.
fn status_code_and_sub_status(status: CosmosStatus) -> (i64, i64) {
    (
        u16::from(status.status_code()) as i64,
        status.sub_status().map(|s| s.value() as i64).unwrap_or(0),
    )
}

/// Copy the driver's typed response headers into a Python dict of strings.
/// These are not the raw HTTP headers. If a name appears twice, the later
/// value wins.
fn response_headers_dict<'py>(
    py: Python<'py>,
    h: &azure_data_cosmos_driver::models::CosmosResponseHeaders,
) -> PyResult<Bound<'py, PyDict>> {
    let headers = h.to_raw_headers();
    let out = PyDict::new(py);
    for (name, value) in headers.iter() {
        out.set_item(name.as_str(), value.as_str())?;
    }
    Ok(out)
}

/// Return `_UnsupportedQueryFeatureError` when the query uses a feature the
/// SDK does not support.
fn unsupported_query_error<T>(result: &Result<T, CosmosError>) -> Option<PyErr> {
    match result {
        Err(error) if error.status() == status_codes::CLIENT_UNSUPPORTED_QUERY_FEATURE => {
            Some(_UnsupportedQueryFeatureError::new_err(error.to_string()))
        }
        _ => None,
    }
}

/// Turn one page of a database list into a response tuple with a
/// `{"Databases":[...]}` body. Errors are handled the same way as for every
/// other feed page.
pub(super) fn tuple_from_database_feed_result<'py>(
    py: Python<'py>,
    response_result: Result<Option<CosmosResponse>, CosmosError>,
) -> PyResult<Bound<'py, PyTuple>> {
    tuple_from_named_feed_result(py, response_result, "Listing databases", b"Databases")
}

/// Turn one page of a database query into a response tuple with a
/// `{"Databases":[...]}` body. A query that uses an unsupported feature raises
/// `_UnsupportedQueryFeatureError`.
pub(super) fn tuple_from_query_databases_result<'py>(
    py: Python<'py>,
    response_result: Result<Option<CosmosResponse>, CosmosError>,
) -> PyResult<Bound<'py, PyTuple>> {
    if let Some(error) = unsupported_query_error(&response_result) {
        return Err(error);
    }
    tuple_from_named_feed_result(py, response_result, "Querying databases", b"Databases")
}

/// Turn one page of a container list into a response tuple with a
/// `{"DocumentCollections":[...]}` body.
pub(super) fn tuple_from_container_feed_result<'py>(
    py: Python<'py>,
    response_result: Result<Option<CosmosResponse>, CosmosError>,
) -> PyResult<Bound<'py, PyTuple>> {
    tuple_from_named_feed_result(
        py,
        response_result,
        "Listing containers",
        b"DocumentCollections",
    )
}

/// Turn one page of a container query into a response tuple with a
/// `{"DocumentCollections":[...]}` body. A query that uses an unsupported
/// feature raises `_UnsupportedQueryFeatureError`.
pub(super) fn tuple_from_query_containers_result<'py>(
    py: Python<'py>,
    response_result: Result<Option<CosmosResponse>, CosmosError>,
) -> PyResult<Bound<'py, PyTuple>> {
    if let Some(error) = unsupported_query_error(&response_result) {
        return Err(error);
    }
    tuple_from_named_feed_result(
        py,
        response_result,
        "Querying containers",
        b"DocumentCollections",
    )
}

/// Turn one feed page into a response tuple. The items are put in a JSON
/// object under `envelope_name`, and an empty result becomes an empty list.
/// The checks for errors run in this order:
///
/// 1. An error that comes with a service response, a credential error, or a
///    503 error created from a service response: handled the same way as for
///    an operation that returns one response.
/// 2. An operation time-out becomes `TimeoutError`.
/// 3. A 400 error created in the SDK with no sub-status, or for a partition
///    key with too many values (sub-status 20101), becomes a response tuple
///    with the error message as its body. Point operations report the same
///    partition key error this way.
/// 4. Any other 400 error created in the SDK becomes `ValueError`.
/// 5. Anything else becomes `_DriverTransportError` with the text
///    "`<operation_description>` failed: ...".
fn tuple_from_named_feed_result<'py>(
    py: Python<'py>,
    response_result: Result<Option<CosmosResponse>, CosmosError>,
    operation_description: &str,
    envelope_name: &[u8],
) -> PyResult<Bound<'py, PyTuple>> {
    match response_result {
        Ok(Some(response)) => {
            backend_response_tuple_from_named_feed_success(py, response, envelope_name)
        }
        Ok(None) => {
            let empty_body =
                named_feed_response_body_to_vec(ResponseBody::NoPayload, envelope_name)?;
            backend_response_tuple(py, 200, 0, PyDict::new(py), &empty_body, None)
        }
        Err(cosmos_error) => {
            if let Some(raw_http_error) = backend_response_tuple_from_feed_error(py, &cosmos_error)?
            {
                Ok(raw_http_error)
            } else if let Some(timeout) = client_operation_timeout_error(py, &cosmos_error)? {
                Err(timeout)
            } else if cosmos_error.status() == status_codes::CLIENT_BAD_REQUEST
                || cosmos_error.status() == status_codes::CLIENT_PARTITION_KEY_TOO_MANY_COMPONENTS
            {
                tuple_from_result(py, Err(cosmos_error))
            } else if let Some(validation) = feed_validation_error(&cosmos_error) {
                Err(validation)
            } else {
                count_responseless_attempts(&cosmos_error);
                Err(transport_error(py, operation_description, &cosmos_error)?)
            }
        }
    }
}

/// Turn all pages of a throughput (offer) query into one response tuple with
/// an `{"Offers":[...]}` body. Several pages are joined into one list, and no
/// pages becomes `{"Offers":[]}`.
pub(super) fn tuple_from_offer_feed_result<'py>(
    py: Python<'py>,
    response_result: Result<Vec<CosmosResponse>, super::offers::OfferQueryError>,
) -> PyResult<Bound<'py, PyTuple>> {
    match response_result {
        Ok(responses) => backend_response_tuple_from_offer_feed_success(py, responses),
        Err(super::offers::OfferQueryError {
            error: cosmos_error,
            charge_complete,
        }) => {
            let converted = match backend_response_tuple_from_feed_error(py, &cosmos_error) {
                Ok(converted) => converted,
                Err(error) => {
                    // A credential can fail after earlier pages were charged.
                    attach_offer_metrics(py, &error, &cosmos_error, charge_complete)?;
                    return Err(error);
                }
            };
            if let Some(raw_http_error) = converted {
                let charge = cosmos_error
                    .diagnostics()
                    .and_then(|d| charge_complete.then(|| d.total_request_charge().to_string()));
                with_offer_charge(py, raw_http_error, charge)
            } else {
                let error =
                    if let Some(timeout) = client_operation_timeout_error(py, &cosmos_error)? {
                        timeout
                    } else {
                        count_responseless_attempts(&cosmos_error);
                        transport_error(py, "Throughput lookup", &cosmos_error)?
                    };
                attach_offer_metrics(py, &error, &cosmos_error, charge_complete)?;
                Err(error)
            }
        }
    }
}

/// Turn the partition key ranges of a container into a response tuple. The
/// body is `{"PartitionKeyRanges":[{"id", "minInclusive", "maxExclusive"}, ...]}`.
pub(super) fn tuple_from_partition_key_ranges_result<'py>(
    py: Python<'py>,
    response_result: Result<Option<Vec<PartitionKeyRange>>, CosmosError>,
) -> PyResult<Bound<'py, PyTuple>> {
    match response_result {
        Ok(Some(ranges)) => {
            let body = partition_key_ranges_to_response_body(&ranges)?;
            backend_response_tuple(py, 200, 0, PyDict::new(py), &body, None)
        }
        Ok(None) => Err(_DriverTransportError::new_err(
            "Reading feed ranges failed: the container's partition ranges are not available",
        )),
        Err(cosmos_error) => {
            if let Some(raw_http_error) = backend_response_tuple_from_feed_error(py, &cosmos_error)?
            {
                Ok(raw_http_error)
            } else if let Some(timeout) = client_operation_timeout_error(py, &cosmos_error)? {
                Err(timeout)
            } else {
                count_responseless_attempts(&cosmos_error);
                Err(transport_error(py, "Reading feed ranges", &cosmos_error)?)
            }
        }
    }
}

/// Turn the feed range worked out for a partition key into a response tuple.
/// The body is `{"Range":{"min", "max", "isMinInclusive", "isMaxInclusive"}}`.
/// Invalid partition key values raise `ValueError`.
pub(super) fn tuple_from_feed_range_from_partition_key_result<'py>(
    py: Python<'py>,
    response_result: Result<FeedRangeFromPartitionKeyPayload, FeedRangeFromPartitionKeyError>,
) -> PyResult<Bound<'py, PyTuple>> {
    match response_result {
        Ok(payload) => {
            let body = feed_range_to_response_body(&payload)?;
            backend_response_tuple(py, 200, 0, PyDict::new(py), &body, None)
        }
        Err(FeedRangeFromPartitionKeyError::Metadata(error)) => Err(error),
        Err(FeedRangeFromPartitionKeyError::Validation(message)) => {
            Err(PyValueError::new_err(message))
        }
        Err(FeedRangeFromPartitionKeyError::Cosmos(cosmos_error)) => {
            if let Some(raw_http_error) = backend_response_tuple_from_feed_error(py, &cosmos_error)?
            {
                Ok(raw_http_error)
            } else if let Some(timeout) = client_operation_timeout_error(py, &cosmos_error)? {
                Err(timeout)
            } else {
                count_responseless_attempts(&cosmos_error);
                Err(transport_error(
                    py,
                    "Finding the feed range for the partition key",
                    &cosmos_error,
                )?)
            }
        }
    }
}

#[derive(Serialize)]
struct PartitionKeyRangesEnvelope {
    #[serde(rename = "PartitionKeyRanges")]
    partition_key_ranges: Vec<PartitionKeyRangeWire>,
}

#[derive(Serialize)]
struct PartitionKeyRangeWire {
    id: String,
    #[serde(rename = "minInclusive")]
    min_inclusive: String,
    #[serde(rename = "maxExclusive")]
    max_exclusive: String,
}

#[derive(Serialize)]
struct FeedRangeEnvelope<'a> {
    #[serde(rename = "Range")]
    range: FeedRangeWire<'a>,
}

#[derive(Serialize)]
struct FeedRangeWire<'a> {
    min: &'a str,
    max: &'a str,
    #[serde(rename = "isMinInclusive")]
    is_min_inclusive: bool,
    #[serde(rename = "isMaxInclusive")]
    is_max_inclusive: bool,
}

/// Write the partition key ranges as
/// `{"PartitionKeyRanges":[{"id", "minInclusive", "maxExclusive"}, ...]}`,
/// the body Python reads for `read_feed_ranges`.
fn partition_key_ranges_to_response_body(ranges: &[PartitionKeyRange]) -> PyResult<Vec<u8>> {
    let partition_key_ranges = ranges
        .iter()
        .map(|range| PartitionKeyRangeWire {
            id: range.id.clone(),
            min_inclusive: range.min_inclusive.to_hex(),
            max_exclusive: range.max_exclusive.to_hex(),
        })
        .collect();
    serde_json::to_vec(&PartitionKeyRangesEnvelope {
        partition_key_ranges,
    })
    .map_err(|e| PyRuntimeError::new_err(format!("Could not write the feed ranges: {e}")))
}

/// Write a feed range as `{"Range":{"min", "max", "isMinInclusive",
/// "isMaxInclusive"}}`. The start of the range is always included.
fn feed_range_to_response_body(payload: &FeedRangeFromPartitionKeyPayload) -> PyResult<Vec<u8>> {
    serde_json::to_vec(&FeedRangeEnvelope {
        range: FeedRangeWire {
            min: payload.min.as_str(),
            max: payload.max.as_str(),
            is_min_inclusive: true,
            is_max_inclusive: payload.is_max_inclusive,
        },
    })
    .map_err(|e| PyRuntimeError::new_err(format!("Could not write the feed range: {e}")))
}

#[derive(Deserialize, Serialize)]
struct OfferFeedBody {
    #[serde(rename = "Offers")]
    offers: Vec<Box<serde_json::value::RawValue>>,
}

/// Keep the last page's identifiers but account for every page, including empty ones.
fn backend_response_tuple_from_offer_feed_success<'py>(
    py: Python<'py>,
    mut responses: Vec<CosmosResponse>,
) -> PyResult<Bound<'py, PyTuple>> {
    let Some(last) = responses.pop() else {
        return backend_response_tuple(py, 200, 0, PyDict::new(py), br#"{"Offers":[]}"#, None);
    };
    if responses.is_empty() {
        return backend_response_tuple_from_named_feed_success(py, last, b"Offers");
    }
    let (status_code, sub_status) = status_code_and_sub_status(last.status());
    let response_headers = response_headers_dict(py, last.headers())?;
    let mut body = OfferFeedBody { offers: Vec::new() };
    let sources: Vec<_> = responses
        .iter()
        .chain(std::iter::once(&last))
        .map(CosmosResponse::diagnostics)
        .collect();
    let total = DiagnosticsContext::aggregate_sub_operations(&sources)
        .ok_or_else(|| PyRuntimeError::new_err("Missing offer query diagnostics"))?;
    let charge = responses
        .iter()
        .chain(std::iter::once(&last))
        .all(|r| r.headers().request_charge.is_some())
        .then(|| total.total_request_charge().to_string());
    let diagnostics = record_response_diagnostics(py, Arc::new(total));
    for response in responses.into_iter().chain(std::iter::once(last)) {
        let bytes = named_feed_response_body_to_vec(response.into_body(), b"Offers")?;
        let page: OfferFeedBody = serde_json::from_slice(&bytes).map_err(|error| {
            PyValueError::new_err(format!("Invalid get_throughput page: {error}"))
        })?;
        body.offers.extend(page.offers);
    }
    let bytes = serde_json::to_vec(&body).map_err(|error| {
        PyValueError::new_err(format!("Invalid get_throughput result: {error}"))
    })?;
    let response = backend_response_tuple(
        py,
        status_code,
        sub_status,
        response_headers,
        &bytes,
        Some(diagnostics),
    )?;
    with_offer_charge(py, response, charge)
}

// Keep the final page's headers separate from the total, which is unknown if any page omitted it.
fn with_offer_charge<'py>(
    py: Python<'py>,
    response: Bound<'py, PyTuple>,
    charge: Option<String>,
) -> PyResult<Bound<'py, PyTuple>> {
    let details = response.get_item(4)?;
    let diagnostics = (
        details.get_item(0)?,
        details.get_item(1)?,
        details.get_item(2)?,
        py.None(),
        charge,
    );
    (
        response.get_item(0)?,
        response.get_item(1)?,
        response.get_item(2)?,
        response.get_item(3)?,
        diagnostics,
    )
        .into_pyobject(py)
}

/// Build the response tuple for a successful feed page. A list of items is
/// put in a JSON object under `envelope_name` (`Documents`, `Databases`,
/// `Offers`, or `DocumentCollections`), the field Python reads the rows from.
fn backend_response_tuple_from_named_feed_success<'py>(
    py: Python<'py>,
    response: azure_data_cosmos_driver::models::CosmosResponse,
    envelope_name: &[u8],
) -> PyResult<Bound<'py, PyTuple>> {
    let status = response.status();
    let (status_code, sub_status) = status_code_and_sub_status(status);
    let diagnostics = record_response_diagnostics(py, response.diagnostics());
    let response_headers = response_headers_dict(py, response.headers())?;
    match response.into_body() {
        // A body that is already bytes is passed to Python without a copy.
        ResponseBody::Bytes(body) => backend_response_tuple(
            py,
            status_code,
            sub_status,
            response_headers,
            body.as_ref(),
            Some(diagnostics),
        ),
        body => {
            let body_vec = named_feed_response_body_to_vec(body, envelope_name)?;
            backend_response_tuple(
                py,
                status_code,
                sub_status,
                response_headers,
                &body_vec,
                Some(diagnostics),
            )
        }
    }
}

/// Put feed items in a JSON object under `envelope_name`, for example
/// `{"Documents":[...]}`. No body becomes an empty list. A body that is
/// already bytes is copied as it is.
fn named_feed_response_body_to_vec(body: ResponseBody, envelope_name: &[u8]) -> PyResult<Vec<u8>> {
    match body {
        ResponseBody::NoPayload => {
            let mut out = Vec::with_capacity(envelope_name.len() + 7);
            out.extend_from_slice(b"{\"");
            out.extend_from_slice(envelope_name);
            out.extend_from_slice(b"\":[]}");
            Ok(out)
        }
        ResponseBody::Bytes(b) => Ok(b.to_vec()),
        ResponseBody::Items(items) => {
            let item_bytes = items.iter().map(|item| item.len()).sum::<usize>();
            let separators = items.len().saturating_sub(1);
            let mut out = Vec::with_capacity(envelope_name.len() + 7 + item_bytes + separators);
            out.extend_from_slice(b"{\"");
            out.extend_from_slice(envelope_name);
            out.extend_from_slice(b"\":[");
            for (index, item) in items.iter().enumerate() {
                if index > 0 {
                    out.push(b',');
                }
                out.extend_from_slice(item.as_ref());
            }
            out.extend_from_slice(b"]}");
            Ok(out)
        }
    }
}

/// Return `ValueError` for a 400 error created in the SDK (one that has no
/// service response). Return `None` for any other error.
fn feed_validation_error(error: &CosmosError) -> Option<PyErr> {
    if error.response().is_none()
        && error.status().status_code() == azure_core::http::StatusCode::BadRequest
    {
        count_responseless_attempts(error);
        Some(PyValueError::new_err(error.to_string()))
    } else {
        None
    }
}

/// Build the response tuple for a feed error that comes with a service
/// response, with the same rules as for single-response operations.
/// A list of items in the error's body is put under `Documents`.
fn backend_response_tuple_from_feed_error<'py>(
    py: Python<'py>,
    error: &CosmosError,
) -> PyResult<Option<Bound<'py, PyTuple>>> {
    restore_credential_exception(py, error)?;
    let response = match error.response() {
        Some(r) => r,
        None => return synthetic_terminal_error_tuple(py, error),
    };

    let diagnostics = record_response_diagnostics(
        py,
        error
            .diagnostics()
            .unwrap_or_else(|| response.diagnostics()),
    );
    Ok(Some(backend_response_tuple_from_feed_error_parts(
        py,
        response.status(),
        response.headers(),
        response.body().clone(),
        Some(diagnostics),
    )?))
}

/// Build the response tuple for a feed error from its status, headers, body,
/// and diagnostics summary. A list of items in the body is put under
/// `Documents`.
fn backend_response_tuple_from_feed_error_parts<'py>(
    py: Python<'py>,
    status: CosmosStatus,
    driver_headers: &azure_data_cosmos_driver::models::CosmosResponseHeaders,
    body: ResponseBody,
    diagnostics: Option<ResponseDiagnostics>,
) -> PyResult<Bound<'py, PyTuple>> {
    let (status_code, sub_status) = status_code_and_sub_status(status);
    let response_headers = response_headers_dict(py, driver_headers)?;
    let body_vec = match body {
        ResponseBody::NoPayload => Vec::new(),
        body => named_feed_response_body_to_vec(body, b"Documents")?,
    };
    backend_response_tuple(
        py,
        status_code,
        sub_status,
        response_headers,
        &body_vec,
        diagnostics,
    )
}

#[cfg(test)]
pub(super) fn assert_same_response(expected: &Bound<'_, PyTuple>, actual: &Bound<'_, PyTuple>) {
    assert!(expected.get_slice(0, 4).eq(actual.get_slice(0, 4)).unwrap());
    let fields = |response: &Bound<'_, PyTuple>| {
        let diagnostics = response.get_item(4).unwrap();
        let (count, text, log) = diagnostics
            .extract::<(usize, String, Option<PyRef<LogDiagnostics>>)>()
            .unwrap();
        (
            count,
            text,
            log.map(|log| {
                let facts = log.facts();
                let attempts = (0..facts.2)
                    .map(|index| log.attempt(index, &log).unwrap())
                    .collect::<Vec<_>>();
                (facts, attempts)
            }),
        )
    };
    assert_eq!(fields(expected), fields(actual));
}

#[cfg(test)]
mod tests {
    use super::super::diagnostics::{ATTEMPT_COUNT, CAPTURE_LOG_DIAGNOSTICS, RETRY_COUNT};
    use super::*;
    use crate::test_support::{account, connect, single_region_emulator};
    use azure_core::Bytes;
    use azure_data_cosmos_driver::models::CosmosResponseHeaders;
    use std::sync::atomic::Ordering;

    #[test]
    fn feed_range_lookups_distinguish_driver_timeouts_from_connection_failures() {
        pyo3::Python::initialize();
        Python::attach(|py| {
            let timeout = CosmosStatus::new(azure_core::http::StatusCode::RequestTimeout)
                .with_sub_status(status_codes::substatus::CLIENT_OPERATION_TIMEOUT.value());
            for status in [timeout, status_codes::TRANSPORT_CONNECTION_FAILED] {
                let error = || {
                    CosmosError::builder()
                        .with_status(status)
                        .with_message("lookup failed")
                        .build()
                };
                for exc in [
                    tuple_from_partition_key_ranges_result(py, Err(error())).unwrap_err(),
                    tuple_from_feed_range_from_partition_key_result(
                        py,
                        Err(FeedRangeFromPartitionKeyError::Cosmos(error())),
                    )
                    .unwrap_err(),
                ] {
                    if status == timeout {
                        assert!(exc.is_instance_of::<PyTimeoutError>(py));
                        assert!(exc
                            .value(py)
                            .getattr("_cosmos_client_operation_timeout")
                            .unwrap()
                            .is_truthy()
                            .unwrap());
                    } else {
                        assert!(exc.is_instance_of::<_DriverTransportError>(py));
                    }
                }
            }
        });
    }

    #[test]
    fn feed_errors_without_a_response_keep_their_typed_classification() {
        pyo3::Python::initialize();
        Python::attach(|py| {
            let error = |status| {
                CosmosError::builder()
                    .with_status(status)
                    .with_message("detail independent of classification")
                    .build()
            };
            for status in [
                status_codes::CLIENT_BAD_REQUEST,
                status_codes::CLIENT_PARTITION_KEY_TOO_MANY_COMPONENTS,
                status_codes::CLIENT_CROSS_PARTITION_FAN_OUT_EXCEEDED,
            ] {
                let expected = tuple_from_result(py, Err(error(status))).unwrap();
                let actual = tuple_from_item_feed_result(py, Err(error(status))).unwrap();
                assert!(actual.eq(expected).unwrap());
            }
            for status in [
                status_codes::CLIENT_OPAQUE_TOKEN_INVALID_FOR_CROSS_PARTITION_QUERY,
                status_codes::CLIENT_BUFFERED_QUERY_REQUIRES_FINITE_WINDOW,
            ] {
                let actual = tuple_from_item_feed_result(py, Err(error(status))).unwrap_err();
                assert!(actual.is_instance_of::<PyValueError>(py));
                assert!(actual.to_string().contains("detail independent"));
            }
            let unsupported = tuple_from_item_feed_result(
                py,
                Err(error(status_codes::CLIENT_UNSUPPORTED_QUERY_FEATURE)),
            )
            .unwrap_err();
            assert!(unsupported.is_instance_of::<super::super::_UnsupportedQueryFeatureError>(py));
            let transport = tuple_from_item_feed_result(
                py,
                Err(error(status_codes::TRANSPORT_CONNECTION_FAILED)),
            )
            .unwrap_err();
            assert!(transport.is_instance_of::<_DriverTransportError>(py));
        });
    }

    #[test]
    fn errors_created_in_the_sdk_keep_status_and_message() {
        pyo3::Python::initialize();
        Python::attach(|py| {
            for status in [
                status_codes::CLIENT_BAD_REQUEST,
                status_codes::SERIALIZATION_REQUEST_BODY_INVALID,
                CosmosStatus::new(azure_core::http::StatusCode::PreconditionFailed),
            ] {
                let error = CosmosError::builder()
                    .with_status(status)
                    .with_message("patch rejected")
                    .build();
                let tuple = tuple_from_result(py, Err(error)).unwrap();
                assert_eq!(
                    tuple.get_item(0).unwrap().extract::<u16>().unwrap(),
                    u16::from(status.status_code())
                );
                assert_eq!(
                    tuple.get_item(1).unwrap().extract::<u16>().unwrap(),
                    status.sub_status().map(|s| s.value()).unwrap_or(0)
                );
                let bytes = tuple.get_item(3).unwrap().extract::<Vec<u8>>().unwrap();
                let body: serde_json::Value = serde_json::from_slice(&bytes).unwrap();
                assert!(body["message"].as_str().unwrap().contains("patch rejected"));
                let headers = tuple.get_item(2).unwrap();
                let headers = headers.cast::<PyDict>().unwrap();
                assert!(!headers.contains("etag").unwrap());
                assert!(!headers.contains("x-ms-request-charge").unwrap());
                assert!(!headers.contains("x-ms-activity-id").unwrap());
                assert!(!tuple
                    .get_item(4)
                    .unwrap()
                    .get_item(3)
                    .unwrap()
                    .extract::<bool>()
                    .unwrap());
            }
        });
    }
    /// Create one item, read it, then create it again. Returns the create
    /// response, the read response, and the 409 conflict error.
    async fn create_read_and_conflict() -> (CosmosResponse, CosmosResponse, CosmosError) {
        use azure_data_cosmos_driver::{
            models::{CosmosOperation, ItemReference, PartitionKey, PartitionKeyDefinition},
            options::{BinaryEncodingOptions, ContentResponseOnWrite, OperationOptionsBuilder},
        };

        let (emulator, url) = single_region_emulator("telemetry.emulator.local", "sales", None);
        emulator.store().create_container(
            "sales",
            "orders",
            PartitionKeyDefinition::from("/customerId"),
        );

        let driver = connect(
            emulator.runtime_builder(),
            account(url).with_operation_options(
                OperationOptionsBuilder::new()
                    .with_binary_encoding(BinaryEncodingOptions::new().with_enabled(false))
                    .with_content_response_on_write(ContentResponseOnWrite::Enabled)
                    .build(),
            ),
        )
        .await;
        let container = driver
            .resolve_container("sales", "orders", Default::default())
            .await
            .unwrap();
        let create = || {
            CosmosOperation::create_item(ItemReference::from_name(
                &container,
                PartitionKey::from("customer-17"),
                "order-17",
            ))
            .with_body(br#"{"id":"order-17","customerId":"customer-17"}"#.to_vec())
        };
        let response = driver
            .execute_singleton_operation(create(), Default::default())
            .await
            .unwrap();
        let read = driver
            .execute_singleton_operation(
                CosmosOperation::read_item(ItemReference::from_name(
                    &container,
                    PartitionKey::from("customer-17"),
                    "order-17",
                )),
                Default::default(),
            )
            .await
            .unwrap();
        let error = driver
            .execute_singleton_operation(create(), Default::default())
            .await
            .unwrap_err();
        assert_eq!(u16::from(error.status().status_code()), 409);
        assert!(error.response().is_some());
        (response, read, error)
    }

    /// A simple version of the success conversion that holds Python's global
    /// interpreter lock (GIL) the whole time. Tests check that the real
    /// conversion gives the same tuple.
    fn reference_tuple_holding_gil<'py>(
        py: Python<'py>,
        response: CosmosResponse,
    ) -> PyResult<Bound<'py, pyo3::types::PyTuple>> {
        let (status, sub_status) = super::status_code_and_sub_status(response.status());
        let diagnostics = (
            response.diagnostics_ref().request_count(),
            Some(super::record_diagnostics(response.diagnostics())),
            capture_enabled().then(|| LogDiagnostics::new(response.diagnostics())),
        );
        let headers = response.headers().to_raw_headers();
        let body = response.into_body();
        let python_headers = PyDict::new(py);
        for (name, value) in headers.iter() {
            python_headers.set_item(name.as_str(), value.as_str())?;
        }
        match body {
            ResponseBody::Bytes(bytes) => super::backend_response_tuple(
                py,
                status,
                sub_status,
                python_headers,
                bytes.as_ref(),
                Some(diagnostics),
            ),
            ResponseBody::NoPayload => super::backend_response_tuple(
                py,
                status,
                sub_status,
                python_headers,
                b"",
                Some(diagnostics),
            ),
            ResponseBody::Items(items) => Err(pyo3::exceptions::PyRuntimeError::new_err(format!(
                "unexpected feed response body for point operation: got {} item(s)",
                items.len()
            ))),
        }
    }

    #[tokio::test]
    async fn compact_snapshot_bounds_rows_without_retaining_driver_contexts() {
        let (_, read, _) = create_read_and_conflict().await;
        let context = read.diagnostics();
        let references = Arc::strong_count(&context);
        let mut snapshot = super::super::diagnostics::DiagnosticSnapshot::default();
        for _ in 0..40 {
            snapshot
                .extend(&LogDiagnostics::new(context.clone()))
                .unwrap();
        }
        assert_eq!(Arc::strong_count(&context), references);
        assert_eq!(snapshot.attempts().len(), 16);
        let facts = snapshot.facts();
        assert_eq!(facts.2, 40);
        assert_eq!(
            facts.0,
            Some(40.0 * f64::from(context.total_request_charge()))
        );
    }

    #[tokio::test]
    async fn snapshot_keeps_unknown_charge_across_later_responses() {
        let (_, read, _) = create_read_and_conflict().await;
        let mut known = LogDiagnostics::new(read.diagnostics());
        known.charge = Some(0.0);
        let mut unknown = LogDiagnostics::new(read.diagnostics());
        unknown.charge = None;
        let mut snapshot = super::super::diagnostics::DiagnosticSnapshot::default();
        snapshot.extend(&known).unwrap();
        assert_eq!(snapshot.facts().0, Some(0.0));
        snapshot.extend(&unknown).unwrap();
        snapshot
            .extend(&LogDiagnostics::new(read.diagnostics()))
            .unwrap();
        assert_eq!(snapshot.facts().0, None);
    }

    #[tokio::test]
    async fn host_metrics_match_the_drivers_emulator_summary() {
        use azure_data_cosmos_driver::options::DiagnosticsVerbosity;

        let (_, read, _) = create_read_and_conflict().await;
        let context = read.diagnostics();
        let summary: serde_json::Value =
            serde_json::from_str(context.to_json_string(Some(DiagnosticsVerbosity::Summary)))
                .unwrap();
        let usage = &summary["system_usage"];
        // The first snapshot may precede the first background sample.
        let samples = usage["cpu"]["samples"].as_array().unwrap();
        let (cpu, memory, processors, overloaded) =
            LogDiagnostics::new(context).host_metrics().unwrap();
        assert_eq!(cpu.len(), samples.len().min(6));
        assert_eq!(memory, usage["memory_available_mb"].as_u64());
        assert_eq!(
            processors.unwrap() as u64,
            usage["processor_count"].as_u64().unwrap()
        );
        assert_eq!(overloaded, usage["cpu_overloaded"].as_bool());
    }

    #[tokio::test]
    async fn conversion_matches_reference_tuple_and_counts_attempts() {
        pyo3::Python::initialize();
        let (created, read, conflict) = create_read_and_conflict().await;
        Python::attach(|py| {
            assert_eq!(u16::from(read.status().status_code()), 200);
            for response in [created, read, conflict.response().unwrap().clone()] {
                let expected = reference_tuple_holding_gil(py, response.clone()).unwrap();
                for feed in [false, true] {
                    let before = ATTEMPT_COUNT.load(Ordering::Relaxed);
                    let actual = if feed {
                        tuple_from_item_feed_result(py, Ok(Some(response.clone())))
                    } else {
                        tuple_from_result(py, Ok(response.clone()))
                    }
                    .unwrap();
                    assert_same_response(&expected, &actual);
                    // Other tests running at the same time can also add to this counter.
                    assert!(
                        ATTEMPT_COUNT.load(Ordering::Relaxed)
                            >= before + response.diagnostics().request_count() as u64
                    );
                }
            }
            let expected =
                reference_tuple_holding_gil(py, conflict.response().unwrap().clone()).unwrap();
            assert_same_response(
                &expected,
                &tuple_from_result(py, Err(conflict.clone())).unwrap(),
            );
            assert_same_response(
                &expected,
                &tuple_from_item_feed_result(py, Err(conflict)).unwrap(),
            );
        });
    }

    #[test]
    fn responseless_error_without_diagnostics_does_not_increment_counters() {
        pyo3::Python::initialize();
        // A pure synthetic error with no diagnostics attached.
        let error = CosmosError::builder()
            .with_status(CosmosStatus::new(
                azure_core::http::StatusCode::RequestTimeout,
            ))
            .with_message("synthetic timeout")
            .build();
        assert!(error.diagnostics().is_none());

        let counts = || {
            (
                ATTEMPT_COUNT.load(Ordering::Relaxed),
                RETRY_COUNT.load(Ordering::Relaxed),
            )
        };
        // The counters are shared by the whole process, so other tests running
        // in parallel can change them during one call. Try a few times: a call
        // that counts this error changes them on every try and still fails.
        let unchanged = (0..100).any(|_| {
            let before = counts();
            count_responseless_attempts(&error);
            let after = counts();
            std::thread::yield_now();
            before == after
        });
        assert!(
            unchanged,
            "no-diagnostics error must not increment attempt or retry counters"
        );
    }

    #[tokio::test]
    async fn client_operation_timeout_preserves_attached_response_and_diagnostics() {
        pyo3::Python::initialize();
        let (_, _, conflict) = create_read_and_conflict().await;
        let diagnostics = conflict.diagnostics().unwrap();
        let timeout = CosmosStatus::new(azure_core::http::StatusCode::RequestTimeout)
            .with_sub_status(status_codes::substatus::CLIENT_OPERATION_TIMEOUT.value());
        Python::attach(|py| {
            let attached = CosmosError::builder()
                .with_status(timeout)
                .with_response(conflict.response().unwrap().clone())
                .build();
            let expected = tuple_from_result(py, Err(conflict.clone())).unwrap();
            assert_same_response(
                &expected,
                &tuple_from_result(py, Err(attached.clone())).unwrap(),
            );
            let expected_feed = tuple_from_item_feed_result(py, Err(conflict.clone())).unwrap();
            assert_same_response(
                &expected_feed,
                &tuple_from_item_feed_result(py, Err(attached.clone())).unwrap(),
            );
            for convert in [
                tuple_from_database_feed_result,
                tuple_from_query_databases_result,
                tuple_from_container_feed_result,
                tuple_from_query_containers_result,
            ] {
                let expected = convert(py, Err(conflict.clone())).unwrap();
                assert_same_response(&expected, &convert(py, Err(attached.clone())).unwrap());
            }

            let error = CosmosError::builder()
                .with_status(timeout)
                .with_diagnostics(diagnostics.clone())
                .build();
            let before = ATTEMPT_COUNT.load(Ordering::Relaxed);
            let ordinary = tuple_from_result(py, Err(error.clone())).unwrap_err();
            for exception in [&ordinary, &transport_error(py, "Read", &error).unwrap()] {
                assert!(!exception
                    .value(py)
                    .hasattr("_cosmos_log_diagnostics")
                    .unwrap());
                assert_eq!(
                    exception
                        .value(py)
                        .getattr("_cosmos_request_count")
                        .unwrap()
                        .extract::<usize>()
                        .unwrap(),
                    diagnostics.request_count()
                );
            }
            let logged = CAPTURE_LOG_DIAGNOSTICS.sync_scope(true, || {
                [
                    tuple_from_result(py, Err(error.clone())).unwrap_err(),
                    transport_error(py, "Read", &error).unwrap(),
                ]
            });
            for exception in logged {
                let snapshot = exception
                    .value(py)
                    .getattr("_cosmos_log_diagnostics")
                    .unwrap();
                let log = snapshot.extract::<PyRef<LogDiagnostics>>().unwrap();
                assert_eq!(log.attempt(0, &log).unwrap().2, 409);
                let total = f64::from(diagnostics.total_request_charge());
                assert_eq!(log.facts().0, (total > 0.0).then_some(total));
            }
            assert!(!ordinary
                .value(py)
                .hasattr("_cosmos_timeout_throttle_status")
                .unwrap());
            let fault = super::tuple_from_result_with_fault_diagnostics(py, Err(error.clone()))
                .unwrap_err();
            let feed = tuple_from_item_feed_result(py, Err(error)).unwrap_err();
            assert!(feed.is_instance_of::<PyTimeoutError>(py));
            assert_eq!(feed.to_string(), ordinary.to_string());
            assert!(fault.is_instance_of::<PyTimeoutError>(py));
            assert_eq!(fault.to_string(), ordinary.to_string());
            let payload = fault
                .value(py)
                .getattr("_cosmos_fault_diagnostics")
                .unwrap();
            assert_eq!(
                payload
                    .get_item("request_count")
                    .unwrap()
                    .extract::<usize>()
                    .unwrap(),
                diagnostics.request_count()
            );
            assert!(
                ATTEMPT_COUNT.load(Ordering::Relaxed)
                    >= before + 3 * diagnostics.request_count() as u64
            );
        });
    }

    #[test]
    fn database_feed_items_use_databases_envelope() {
        let body = named_feed_response_body_to_vec(
            ResponseBody::Items(vec![
                Bytes::from_static(br#"{"id":"db-1"}"#),
                Bytes::from_static(br#"{"id":"db-2"}"#),
            ]),
            b"Databases",
        )
        .expect("database feed items should serialize");

        assert_eq!(body, br#"{"Databases":[{"id":"db-1"},{"id":"db-2"}]}"#);
    }

    #[tokio::test]
    async fn database_feed_service_errors_preserve_wire_tuple_fields() {
        pyo3::Python::initialize();
        let (_, read, _) = create_read_and_conflict().await;
        Python::attach(|py| {
            for status_code in [
                azure_core::http::StatusCode::Forbidden,
                azure_core::http::StatusCode::NotFound,
                azure_core::http::StatusCode::TooManyRequests,
            ] {
                let status = CosmosStatus::new(status_code).with_sub_status(1002);
                let mut headers = CosmosResponseHeaders::default();
                headers.continuation = Some("error-continuation".to_string());
                headers.retry_after_ms = Some(17);
                let tuple = backend_response_tuple_from_feed_error_parts(
                    py,
                    status,
                    &headers,
                    ResponseBody::Bytes(Bytes::from_static(
                        br#"{"code":"SyntheticError","message":"database feed failed"}"#,
                    )),
                    Some((
                        2,
                        Some("synthetic diagnostics".to_owned()),
                        Some(LogDiagnostics::new(read.diagnostics())),
                    )),
                )
                .expect("service error should map to a Python backend tuple");

                assert_eq!(
                    tuple.get_item(0).unwrap().extract::<u16>().unwrap(),
                    u16::from(status_code)
                );
                assert_eq!(tuple.get_item(1).unwrap().extract::<u16>().unwrap(), 1002);
                let tuple_headers = tuple.get_item(2).unwrap();
                let tuple_headers = tuple_headers.cast::<PyDict>().unwrap();
                assert_eq!(
                    tuple_headers
                        .get_item("x-ms-continuation")
                        .unwrap()
                        .unwrap()
                        .extract::<String>()
                        .unwrap(),
                    "error-continuation"
                );
                assert_eq!(
                    tuple_headers
                        .get_item("x-ms-retry-after-ms")
                        .unwrap()
                        .unwrap()
                        .extract::<String>()
                        .unwrap(),
                    "17"
                );
                assert_eq!(
                    tuple.get_item(3).unwrap().extract::<Vec<u8>>().unwrap(),
                    br#"{"code":"SyntheticError","message":"database feed failed"}"#
                );
                let diagnostics = tuple.get_item(4).unwrap();
                assert_eq!(
                    diagnostics.get_item(0).unwrap().extract::<usize>().unwrap(),
                    2
                );
                assert_eq!(
                    diagnostics
                        .get_item(1)
                        .unwrap()
                        .extract::<String>()
                        .unwrap(),
                    "synthetic diagnostics"
                );
                assert!(diagnostics
                    .get_item(2)
                    .unwrap()
                    .is_instance_of::<LogDiagnostics>());
            }
        });
    }

    #[test]
    fn unsupported_query_feature_raises_unsupported_query_error() {
        pyo3::Python::initialize();
        Python::attach(|py| {
            for convert in [
                tuple_from_item_feed_result,
                tuple_from_query_databases_result,
                tuple_from_query_containers_result,
            ] {
                let error = CosmosError::builder()
                    .with_status(status_codes::CLIENT_UNSUPPORTED_QUERY_FEATURE)
                    .with_message("unsupported query feature: ORDER BY")
                    .build();
                let py_error = convert(py, Err(error)).unwrap_err();
                assert!(py_error.is_instance_of::<_UnsupportedQueryFeatureError>(py));
            }
        });
    }

    #[test]
    fn responseless_database_feed_error_surfaces_transport_error() {
        pyo3::Python::initialize();
        Python::attach(|py| {
            let error = CosmosError::builder()
                .with_status(CosmosStatus::new(
                    azure_core::http::StatusCode::RequestTimeout,
                ))
                .with_message("database feed transport failed")
                .build();

            let py_error = tuple_from_database_feed_result(py, Err(error)).unwrap_err();

            assert!(py_error.is_instance_of::<_DriverTransportError>(py));
            assert!(py_error.to_string().contains("Listing databases failed"));
        });
    }

    #[test]
    fn read_feed_ranges_result_has_no_made_up_response_headers() {
        pyo3::Python::initialize();
        Python::attach(|py| {
            let ranges = vec![PartitionKeyRange::new(
                "0".to_string(),
                azure_data_cosmos_driver::models::EffectivePartitionKey::MIN,
                azure_data_cosmos_driver::models::EffectivePartitionKey::MAX,
            )];
            let tuple = tuple_from_partition_key_ranges_result(py, Ok(Some(ranges))).unwrap();
            let headers = tuple.get_item(2).unwrap();
            assert!(headers.cast::<PyDict>().unwrap().is_empty());
        });
    }

    #[test]
    fn read_feed_ranges_fails_when_the_partition_ranges_are_missing() {
        pyo3::Python::initialize();
        Python::attach(|py| {
            let error = tuple_from_partition_key_ranges_result(py, Ok(None)).unwrap_err();
            assert!(error.is_instance_of::<_DriverTransportError>(py));
            assert!(error
                .to_string()
                .contains("the container's partition ranges are not available"));
        });
    }

    #[test]
    fn feed_range_body_has_the_expected_shape() {
        let payload = FeedRangeFromPartitionKeyPayload {
            min: "3C".to_string(),
            max: "3CFF".to_string(),
            is_max_inclusive: false,
        };
        let body = feed_range_to_response_body(&payload).unwrap();
        let json: serde_json::Value = serde_json::from_slice(&body).unwrap();
        assert_eq!(json["Range"]["min"], "3C");
        assert_eq!(json["Range"]["max"], "3CFF");
        assert_eq!(json["Range"]["isMinInclusive"], true);
        assert_eq!(json["Range"]["isMaxInclusive"], false);
    }
}
