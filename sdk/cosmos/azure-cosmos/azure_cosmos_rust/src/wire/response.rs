// Copyright (c) Microsoft Corporation. All rights reserved.
// Licensed under the MIT License.

//! Turns driver results into what the Python part of the SDK reads.
//!
//! A result becomes either a response tuple or a Python exception. The
//! response tuple has five items: status code, sub-status code, headers,
//! body bytes, and the diagnostics text (or `None`). Errors that come with a
//! service response use the same tuple, so Python handles them like any other
//! response. When the caller asks for attempt diagnostics, the tuple is paired
//! with an attempt payload, and an exception carries that payload in an
//! attribute.

use pyo3::exceptions::{
    PyBaseException, PyRuntimeError, PyRuntimeWarning, PyTimeoutError, PyValueError,
};
use pyo3::prelude::*;
use pyo3::types::{PyBytes, PyDict, PyTuple};
use std::sync::Arc;

use azure_data_cosmos_driver::{
    diagnostics::DiagnosticsContext,
    error::{status_codes, CosmosError, CosmosStatus},
    models::{CosmosResponse, ResponseBody},
};

use super::diagnostics::record_diagnostics;
use super::driver_runner::ResponseTupleConverter;
use super::errors::{_DriverResponseError, _DriverTransportError, ClientAuthenticationError};

/// Pick the response builder for a call that looks up the container before
/// sending its request, with or without attempt details.
pub(super) fn resolved_response_converter(
    include_attempts: bool,
) -> ResponseTupleConverter<PyResult<Result<CosmosResponse, CosmosError>>> {
    if include_attempts {
        |py, result| tuple_from_resolved_result_with_attempts(py, result?)
    } else {
        |py, result| tuple_from_result(py, result?)
    }
}

/// The diagnostics of a single-response result, if it has any.
fn result_diagnostics(
    result: &Result<CosmosResponse, CosmosError>,
) -> Option<Arc<DiagnosticsContext>> {
    match result {
        Ok(response) => Some(response.diagnostics()),
        Err(error) => error.diagnostics(),
    }
}

/// Which parts of the operation the diagnostics cover, not how many attempt
/// records the driver kept.
#[derive(Clone, Copy)]
pub(super) enum AttemptCoverage {
    Complete,
    /// A part of the operation is missing, such as a container lookup.
    /// The reason is included in `incomplete_reasons`.
    Incomplete(&'static str),
}

/// Returns `(response tuple, attempt payload)` for an operation that looked
/// up the container first. A successful lookup has no diagnostics, so the
/// payload is marked incomplete.
pub(super) fn tuple_from_resolved_result_with_attempts<'py>(
    py: Python<'py>,
    result: Result<CosmosResponse, CosmosError>,
) -> PyResult<Bound<'py, PyTuple>> {
    let diagnostics = result_diagnostics(&result);
    with_attempt_diagnostics(
        py,
        tuple_from_result(py, result),
        diagnostics,
        AttemptCoverage::Incomplete("metadata_diagnostics_unavailable"),
    )
}

/// Add the attempt payload to an already built response tuple or exception.
/// A problem building the payload never changes the response or the error.
pub(super) fn with_attempt_diagnostics<'py>(
    py: Python<'py>,
    response: PyResult<Bound<'py, PyTuple>>,
    diagnostics: Option<Arc<DiagnosticsContext>>,
    coverage: AttemptCoverage,
) -> PyResult<Bound<'py, PyTuple>> {
    match response {
        Ok(response) => Ok(PyTuple::new_bound(
            py,
            [
                response.into_any().unbind(),
                covered_attempt_payload(py, diagnostics, coverage),
            ],
        )),
        Err(error) => Err(with_error_attempt_diagnostics(
            py,
            error,
            diagnostics,
            coverage,
        )),
    }
}

/// Build the attempt payload with its `complete` and `incomplete_reasons`
/// fields. Returns `None` when there are no diagnostics.
fn covered_attempt_payload(
    py: Python<'_>,
    diagnostics: Option<Arc<DiagnosticsContext>>,
    coverage: AttemptCoverage,
) -> PyObject {
    match diagnostics {
        Some(diagnostics) => {
            let payload =
                super::diagnostics::attempt_payload(py, &diagnostics).and_then(|payload| {
                    let reasons = match coverage {
                        AttemptCoverage::Complete => Vec::new(),
                        AttemptCoverage::Incomplete(reason) => vec![reason],
                    };
                    payload.set_item("complete", reasons.is_empty())?;
                    payload.set_item("incomplete_reasons", reasons)?;
                    Ok(payload)
                });
            attempt_payload_or_error(py, payload)
        }
        None => py.None(),
    }
}

/// Put the attempt payload on the `_cosmos_attempt_payload` attribute of an
/// error raised by an operation: an SDK error type, `TimeoutError`,
/// `ValueError`, or a credential error. Other errors are returned unchanged.
pub(super) fn with_error_attempt_diagnostics(
    py: Python<'_>,
    error: PyErr,
    diagnostics: Option<Arc<DiagnosticsContext>>,
    coverage: AttemptCoverage,
) -> PyErr {
    let payload = covered_attempt_payload(py, diagnostics, coverage);
    if (error.is_instance_of::<_DriverTransportError>(py)
        || error.is_instance_of::<super::_UnsupportedQueryFeatureError>(py)
        || error.is_instance_of::<_DriverResponseError>(py)
        || error.is_instance_of::<PyTimeoutError>(py)
        || error.is_instance_of::<PyValueError>(py)
        || error.is_instance_of::<ClientAuthenticationError>(py)
        || exception_dict(py, &error)
            .and_then(|attributes| attributes.get_item("_cosmos_credential_error"))
            .is_ok_and(|marker| {
                marker.is_some_and(|value| value.extract::<bool>().is_ok_and(|v| v))
            }))
        && !payload.is_none(py)
    {
        attach_attempt_payload(py, &error, payload);
    }
    error
}

/// Set the payload attribute. If that fails, report a warning and leave the
/// error as it is.
fn attach_attempt_payload(py: Python<'_>, error: &PyErr, payload: PyObject) {
    if error
        .value_bound(py)
        .setattr("_cosmos_attempt_payload", payload)
        .is_err()
    {
        const MESSAGE: &str =
            "The SDK could not attach diagnostics to the error; the error is unchanged";
        if PyErr::warn_bound(py, &py.get_type_bound::<PyRuntimeWarning>(), MESSAGE, 1).is_err() {
            // Warning filters or hooks must not replace the original operation error.
            PyRuntimeWarning::new_err(MESSAGE).write_unraisable_bound(py, None);
        }
    }
}

/// Return the payload, or a short text in its place when it could not be
/// built.
fn attempt_payload_or_error(py: Python<'_>, payload: PyResult<Bound<'_, PyDict>>) -> PyObject {
    match payload {
        Ok(payload) => payload.into_any().unbind(),
        // Python reports rejected detail without exposing the conversion error.
        Err(_) => "attempt payload conversion failed".into_py(py),
    }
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
        Ok(response) => backend_response_tuple_from_success(py, response, false),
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
                Err(transport_error(py, &cosmos_error)?)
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
fn transport_error(py: Python<'_>, error: &CosmosError) -> PyResult<PyErr> {
    let exception = _DriverTransportError::new_err(format!("Request failed: {error}"));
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
            .value_bound(py)
            .setattr("_cosmos_request_not_sent", true)?;
    }
    Ok(exception)
}

/// Build the response tuple for a 400 or 412 error created in the SDK. The
/// body is `{"message": <error text>}`, and the request charge is included
/// when the error has diagnostics.
fn local_error_tuple<'py>(py: Python<'py>, error: &CosmosError) -> PyResult<Bound<'py, PyTuple>> {
    let (status, sub_status) = status_code_and_sub_status(error.status());
    let headers = PyDict::new_bound(py);
    if sub_status != 0 {
        headers.set_item("x-ms-substatus", sub_status.to_string())?;
    }
    let diagnostics = if let Some(diagnostics) = error.diagnostics() {
        headers.set_item(
            "x-ms-request-charge",
            diagnostics.total_request_charge().to_string(),
        )?;
        Some(record_response_diagnostics(py, diagnostics))
    } else {
        None
    };
    let body = error_message_body(error)?;
    backend_response_tuple(
        py,
        status,
        sub_status,
        headers,
        &body,
        diagnostics.as_deref(),
    )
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
    diagnostics: Option<&str>,
) -> PyResult<Bound<'py, PyTuple>> {
    let body_py = PyBytes::new_bound(py, body);
    let diagnostics_py = match diagnostics {
        Some(value) => value.into_py(py),
        None => py.None().into_py(py),
    };
    let items: [PyObject; 5] = [
        status_code.into_py(py),
        sub_status.into_py(py),
        response_headers.into_any().unbind(),
        body_py.into_any().unbind(),
        diagnostics_py,
    ];
    Ok(PyTuple::new_bound(py, &items))
}

/// Build the response tuple for a successful single-response operation. A
/// body that holds a list of feed items is an error here.
fn backend_response_tuple_from_success<'py>(
    py: Python<'py>,
    response: azure_data_cosmos_driver::models::CosmosResponse,
    item_feed: bool,
) -> PyResult<Bound<'py, PyTuple>> {
    let status = response.status();
    let (status_code, sub_status) = status_code_and_sub_status(status);
    let diagnostics = record_response_diagnostics(py, response.diagnostics());
    // These headers come from the driver's typed response headers, not from
    // the raw HTTP headers. Python also uses them for last_response_headers.
    let driver_headers = response.headers();
    let response_headers = response_headers_dict(py, driver_headers)?;

    match response.into_body() {
        ResponseBody::NoPayload => backend_response_tuple(
            py,
            status_code,
            sub_status,
            response_headers,
            if item_feed {
                b"{\"Documents\":[]}"
            } else {
                b""
            },
            Some(diagnostics.as_str()),
        ),
        ResponseBody::Bytes(body) => backend_response_tuple(
            py,
            status_code,
            sub_status,
            response_headers,
            body.as_ref(),
            Some(diagnostics.as_str()),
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
                Some(&diagnostics),
            )
        }
        ResponseBody::Items(items) => Err(PyRuntimeError::new_err(format!(
            "unexpected feed response body for point operation: got {} item(s)",
            items.len()
        ))),
    }
}

pub(super) fn feed_result_diagnostics(
    result: &Result<Option<CosmosResponse>, CosmosError>,
) -> Option<Arc<DiagnosticsContext>> {
    match result {
        Ok(Some(response)) => Some(response.diagnostics()),
        Ok(None) => None,
        Err(error) => error.diagnostics(),
    }
}

pub(super) fn tuple_from_item_feed_result<'py>(
    py: Python<'py>,
    result: Result<Option<CosmosResponse>, CosmosError>,
) -> PyResult<Bound<'py, PyTuple>> {
    match result {
        Ok(Some(response)) => backend_response_tuple_from_success(py, response, true),
        Ok(None) => backend_response_tuple(
            py,
            200,
            0,
            PyDict::new_bound(py),
            br#"{"Documents":[]}"#,
            None,
        ),
        Err(error) if error.status() == status_codes::CLIENT_UNSUPPORTED_QUERY_FEATURE => Err(
            super::_UnsupportedQueryFeatureError::new_err(error.to_string()),
        ),
        Err(error) => {
            restore_credential_exception(py, &error)?;
            if let Some(response) = error.response() {
                return backend_response_tuple_from_success(py, response.clone(), true);
            }
            if error.status().status_code() == azure_core::http::StatusCode::BadRequest
                && error.status() != status_codes::CLIENT_BAD_REQUEST
                && error.status() != status_codes::CLIENT_PARTITION_KEY_TOO_MANY_COMPONENTS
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
    include_attempts: bool,
) -> PyResult<Bound<'py, PyTuple>> {
    let diagnostics = result_diagnostics(&result);
    let tuple = match result {
        Ok(response) => backend_response_tuple_from_success(py, response, true),
        Err(error) => tuple_from_result(py, Err(error)),
    };
    if include_attempts {
        with_attempt_diagnostics(
            py,
            tuple,
            diagnostics,
            AttemptCoverage::Incomplete("metadata_diagnostics_unavailable"),
        )
    } else {
        tuple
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
        let timeout = PyTimeoutError::new_err(format!("Request timed out: {error}"));
        if let Some(diagnostics) = error.diagnostics() {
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
                        timeout.value_bound(py).setattr(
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

/// Build the diagnostics text with Python's global interpreter lock (GIL)
/// released, so other Python threads keep running.
fn record_response_diagnostics(py: Python<'_>, diagnostics: Arc<DiagnosticsContext>) -> String {
    py.allow_threads(move || record_diagnostics(diagnostics))
}

/// Read the exception's own attribute dictionary directly, so a subclass that
/// changes attribute access cannot change the result.
fn exception_dict<'py>(py: Python<'py>, error: &PyErr) -> PyResult<Bound<'py, PyDict>> {
    Ok(py
        .get_type_bound::<PyBaseException>()
        .getattr("__dict__")?
        .get_item("__dict__")?
        .call_method1("__get__", (error.value_bound(py),))?
        .downcast_into::<PyDict>()?)
}

/// If the error came from the customer's credential, raise the original
/// Python exception again, marked with `_cosmos_credential_error = True`.
/// Python uses the mark to tell a credential time-out apart from an
/// operation time-out. Returns `Ok(())` for any other error.
fn restore_credential_exception(py: Python<'_>, error: &CosmosError) -> PyResult<()> {
    if error.response().is_some()
        || error.status() != status_codes::AUTHENTICATION_TOKEN_ACQUISITION_FAILED
    {
        return Ok(());
    }
    let mut source: &(dyn std::error::Error + 'static) = error;
    // Stop after 64 causes, in case the chain of causes loops back on itself.
    for _ in 0..64 {
        if let Some(original) = source.downcast_ref::<PyErr>() {
            // Write the mark directly into the attribute dictionary, so a
            // subclass that changes attribute access still keeps it.
            if exception_dict(py, original)
                .and_then(|attributes| attributes.set_item("_cosmos_credential_error", true))
                .is_err()
            {
                const MESSAGE: &str = "The SDK could not mark this error as a credential error";
                if PyErr::warn_bound(py, &py.get_type_bound::<PyRuntimeWarning>(), MESSAGE, 1)
                    .is_err()
                {
                    PyRuntimeWarning::new_err(MESSAGE).write_unraisable_bound(py, None);
                }
            }

            return Err(original.clone_ref(py));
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
/// response tuple with that response's headers. Returns `None` for any other error;
/// that alone does not say whether a request was sent.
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
        Some(diagnostics.as_str()),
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
        Some(diagnostics.as_str()),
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
    let headers = py.allow_threads(|| h.to_raw_headers());
    let out = PyDict::new_bound(py);
    for (name, value) in headers.iter() {
        out.set_item(name.as_str(), value.as_str())?;
    }
    Ok(out)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn errors_created_in_the_sdk_keep_status_and_message() {
        pyo3::prepare_freethreaded_python();
        Python::with_gil(|py| {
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
                let headers = headers.downcast::<PyDict>().unwrap();
                assert!(!headers.contains("etag").unwrap());
                assert!(!headers.contains("x-ms-request-charge").unwrap());
                assert!(!headers.contains("x-ms-activity-id").unwrap());
            }
        });
    }
}
