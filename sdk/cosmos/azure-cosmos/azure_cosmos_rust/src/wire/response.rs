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
    PyAttributeError, PyBaseException, PyRuntimeError, PyRuntimeWarning, PyTimeoutError,
    PyValueError,
};
use pyo3::prelude::*;
use pyo3::types::{PyBytes, PyDict, PyTuple};
use serde::{Deserialize, Serialize};
use std::sync::Arc;

use azure_data_cosmos_driver::{
    diagnostics::DiagnosticsContext,
    error::{status_codes, CosmosError, CosmosStatus},
    models::{CosmosResponse, ResponseBody},
};

use super::diagnostics::record_diagnostics;
use super::driver_runner::ResponseTupleConverter;
use super::errors::{
    _DriverResponseError, _DriverTransportError, _UnsupportedQueryFeatureError,
    ClientAuthenticationError,
};
use super::feed_range::{FeedRangeFromPartitionKeyError, FeedRangeFromPartitionKeyPayload};

/// Pick the response builder for a call that returns one response, with or
/// without attempt details.
pub(super) fn response_converter(
    include_attempts: bool,
) -> ResponseTupleConverter<PyResult<Result<CosmosResponse, CosmosError>>> {
    if include_attempts {
        |py, result| tuple_from_result_with_attempts(py, result?)
    } else {
        |py, result| tuple_from_result(py, result?)
    }
}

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

/// The diagnostics of a feed page result, if it has any. An empty result
/// (`Ok(None)`) has none.
pub(super) fn feed_result_diagnostics(
    result: &Result<Option<CosmosResponse>, CosmosError>,
) -> Option<Arc<DiagnosticsContext>> {
    match result {
        Ok(Some(response)) => Some(response.diagnostics()),
        Ok(None) => None,
        Err(error) => error.diagnostics(),
    }
}

/// Test builds only. Returns `(response tuple, fault payload)`. The fault
/// payload holds the attempt records plus the final status, or `None` when
/// there are no diagnostics. When the result becomes an exception, the
/// payload is put on the exception's `_cosmos_fault_diagnostics` attribute.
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
        Ok(response) => Ok(PyTuple::new_bound(
            py,
            [response.into_any().unbind(), payload],
        )),
        Err(error) => {
            if !payload.is_none(py) {
                error
                    .value_bound(py)
                    .setattr("_cosmos_fault_diagnostics", payload)?;
            }
            Err(error)
        }
    }
}

/// Which parts of the operation the diagnostics cover, not how many attempt
/// records the driver kept.
#[derive(Clone, Copy)]
pub(super) enum AttemptCoverage {
    /// No part of the operation is known to be missing.
    Complete,
    /// A part of the operation is missing, such as a container lookup.
    /// The reason is included in `incomplete_reasons`.
    Incomplete(&'static str),
}

/// Returns `(response tuple, attempt payload)`. When the result becomes an
/// exception, the payload is put on the exception instead.
pub(super) fn tuple_from_result_with_attempts<'py>(
    py: Python<'py>,
    response_result: Result<CosmosResponse, CosmosError>,
) -> PyResult<Bound<'py, PyTuple>> {
    let diagnostics = result_diagnostics(&response_result);
    with_attempt_diagnostics(
        py,
        tuple_from_result(py, response_result),
        diagnostics,
        AttemptCoverage::Complete,
    )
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
        || error.is_instance_of::<_DriverResponseError>(py)
        || error.is_instance_of::<PyTimeoutError>(py)
        || error.is_instance_of::<PyValueError>(py)
        || error.is_instance_of::<ClientAuthenticationError>(py)
        || error.is_instance_of::<_UnsupportedQueryFeatureError>(py)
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
        Ok(response) => backend_response_tuple_from_success(py, response),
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

/// Turn one page of an item query or item feed into a response tuple. The
/// items are put in a `{"Documents":[...]}` body, and an empty result becomes
/// `{"Documents":[]}`. A query that uses an unsupported feature raises
/// `_UnsupportedQueryFeatureError`. Other errors are handled the same way as
/// for every other feed page.
pub(super) fn tuple_from_item_feed_result<'py>(
    py: Python<'py>,
    response_result: Result<Option<CosmosResponse>, CosmosError>,
) -> PyResult<Bound<'py, PyTuple>> {
    if let Some(error) = unsupported_query_error(&response_result) {
        return Err(error);
    }
    tuple_from_named_feed_result(py, response_result, "Item feed request", b"Documents")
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

/// Turn one page of a database list into `(response tuple, attempt payload)`.
pub(super) fn tuple_from_database_feed_result_with_attempts<'py>(
    py: Python<'py>,
    response_result: Result<Option<CosmosResponse>, CosmosError>,
) -> PyResult<Bound<'py, PyTuple>> {
    let diagnostics = feed_result_diagnostics(&response_result);
    with_attempt_diagnostics(
        py,
        tuple_from_database_feed_result(py, response_result),
        diagnostics,
        AttemptCoverage::Complete,
    )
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

/// Turn one page of a database query into `(response tuple, attempt
/// payload)`.
pub(super) fn tuple_from_query_databases_result_with_attempts<'py>(
    py: Python<'py>,
    response_result: Result<Option<CosmosResponse>, CosmosError>,
) -> PyResult<Bound<'py, PyTuple>> {
    let diagnostics = feed_result_diagnostics(&response_result);
    with_attempt_diagnostics(
        py,
        tuple_from_query_databases_result(py, response_result),
        diagnostics,
        AttemptCoverage::Complete,
    )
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

/// Turn one page of a container list into `(response tuple, attempt
/// payload)`.
pub(super) fn tuple_from_container_feed_result_with_attempts<'py>(
    py: Python<'py>,
    response_result: Result<Option<CosmosResponse>, CosmosError>,
) -> PyResult<Bound<'py, PyTuple>> {
    let diagnostics = feed_result_diagnostics(&response_result);
    with_attempt_diagnostics(
        py,
        tuple_from_container_feed_result(py, response_result),
        diagnostics,
        AttemptCoverage::Complete,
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

/// Turn one page of a container query into `(response tuple, attempt
/// payload)`.
pub(super) fn tuple_from_query_containers_result_with_attempts<'py>(
    py: Python<'py>,
    response_result: Result<Option<CosmosResponse>, CosmosError>,
) -> PyResult<Bound<'py, PyTuple>> {
    let diagnostics = feed_result_diagnostics(&response_result);
    with_attempt_diagnostics(
        py,
        tuple_from_query_containers_result(py, response_result),
        diagnostics,
        AttemptCoverage::Complete,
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
            backend_response_tuple(py, 200, 0, PyDict::new_bound(py), &empty_body, None)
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

/// Turn the partition key ranges of a container into a response tuple. The
/// body is `{"PartitionKeyRanges":[{"id", "minInclusive", "maxExclusive"}, ...]}`.
pub(super) fn tuple_from_partition_key_ranges_result<'py>(
    py: Python<'py>,
    response_result: Result<
        Option<Vec<azure_data_cosmos_driver::models::partition_key_range::PartitionKeyRange>>,
        CosmosError,
    >,
) -> PyResult<Bound<'py, PyTuple>> {
    match response_result {
        Ok(Some(ranges)) => {
            let body = partition_key_ranges_to_response_body(&ranges)?;
            backend_response_tuple(py, 200, 0, PyDict::new_bound(py), &body, None)
        }
        Ok(None) => Err(_DriverTransportError::new_err(
            "Reading feed ranges failed: no routing information is available for the container",
        )),
        Err(cosmos_error) => {
            if let Some(raw_http_error) = backend_response_tuple_from_feed_error(py, &cosmos_error)?
            {
                Ok(raw_http_error)
            } else {
                count_responseless_attempts(&cosmos_error);
                Err(transport_error(py, "Reading feed ranges", &cosmos_error)?)
            }
        }
    }
}

/// Turn the partition key ranges of a container into `(response tuple,
/// attempt payload)`. Only errors have diagnostics here, and they may not cover every
/// earlier lookup, so the payload is marked incomplete.
pub(super) fn tuple_from_partition_key_ranges_result_with_attempts<'py>(
    py: Python<'py>,
    result: Result<
        Option<Vec<azure_data_cosmos_driver::models::partition_key_range::PartitionKeyRange>>,
        CosmosError,
    >,
) -> PyResult<Bound<'py, PyTuple>> {
    let diagnostics = result.as_ref().err().and_then(CosmosError::diagnostics);
    with_attempt_diagnostics(
        py,
        tuple_from_partition_key_ranges_result(py, result),
        diagnostics,
        AttemptCoverage::Incomplete("metadata_diagnostics_unavailable"),
    )
}

/// Turn the feed range computed for a partition key into `(response tuple,
/// attempt payload)`. Only service errors have diagnostics here, so the payload
/// is marked incomplete.
pub(super) fn tuple_from_feed_range_from_partition_key_result_with_attempts<'py>(
    py: Python<'py>,
    result: Result<FeedRangeFromPartitionKeyPayload, FeedRangeFromPartitionKeyError>,
) -> PyResult<Bound<'py, PyTuple>> {
    let diagnostics = match &result {
        Err(FeedRangeFromPartitionKeyError::Cosmos(error)) => error.diagnostics(),
        _ => None,
    };
    with_attempt_diagnostics(
        py,
        tuple_from_feed_range_from_partition_key_result(py, result),
        diagnostics,
        AttemptCoverage::Incomplete("metadata_diagnostics_unavailable"),
    )
}

/// Turn the feed range computed for a partition key into a response tuple.
/// The body is `{"Range":{"min", "max", "isMinInclusive", "isMaxInclusive"}}`.
/// Input errors raise `ValueError` or `AttributeError`.
pub(super) fn tuple_from_feed_range_from_partition_key_result<'py>(
    py: Python<'py>,
    response_result: Result<FeedRangeFromPartitionKeyPayload, FeedRangeFromPartitionKeyError>,
) -> PyResult<Bound<'py, PyTuple>> {
    match response_result {
        Ok(payload) => {
            let response_headers = PyDict::new_bound(py);
            let body = feed_range_to_response_body(&payload)?;
            backend_response_tuple(py, 200, 0, response_headers, &body, None)
        }
        Err(FeedRangeFromPartitionKeyError::Validation(message)) => {
            Err(PyValueError::new_err(message))
        }
        Err(FeedRangeFromPartitionKeyError::Attribute(message)) => {
            Err(PyAttributeError::new_err(message))
        }
        Err(FeedRangeFromPartitionKeyError::Cosmos(cosmos_error)) => {
            if let Some(raw_http_error) = backend_response_tuple_from_feed_error(py, &cosmos_error)?
            {
                Ok(raw_http_error)
            } else {
                count_responseless_attempts(&cosmos_error);
                Err(transport_error(
                    py,
                    "Resolving the feed range for the partition key",
                    &cosmos_error,
                )?)
            }
        }
    }
}

/// Turn all pages of a throughput (offer) query into one response tuple with
/// an `{"Offers":[...]}` body. Several pages are joined into one list, and no
/// pages becomes `{"Offers":[]}`. An error without a service response becomes
/// `_DriverTransportError`.
pub(super) fn tuple_from_offer_feed_result<'py>(
    py: Python<'py>,
    response_result: Result<Vec<CosmosResponse>, CosmosError>,
) -> PyResult<Bound<'py, PyTuple>> {
    match response_result {
        Ok(responses) => backend_response_tuple_from_offer_feed_success(py, responses),
        Err(cosmos_error) => {
            if let Some(raw_http_error) = backend_response_tuple_from_feed_error(py, &cosmos_error)?
            {
                Ok(raw_http_error)
            } else {
                count_responseless_attempts(&cosmos_error);
                Err(transport_error(py, "Throughput lookup", &cosmos_error)?)
            }
        }
    }
}

/// Turn a feed-range subset check into a response tuple with an
/// `{"IsSubset":true}` or `{"IsSubset":false}` body. An input error raises
/// `ValueError`.
pub(super) fn tuple_from_is_feed_range_subset_result<'py>(
    py: Python<'py>,
    result: Result<bool, String>,
) -> PyResult<Bound<'py, PyTuple>> {
    match result {
        Ok(is_subset) => {
            let response_headers = PyDict::new_bound(py);
            let body: &[u8] = if is_subset {
                br#"{"IsSubset":true}"#
            } else {
                br#"{"IsSubset":false}"#
            };
            backend_response_tuple(py, 200, 0, response_headers, body, None)
        }
        Err(message) => Err(PyValueError::new_err(message)),
    }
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
            b"",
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
        ResponseBody::Items(items) => Err(PyRuntimeError::new_err(format!(
            "unexpected feed response body for point operation: got {} item(s)",
            items.len()
        ))),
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

#[derive(Deserialize, Serialize)]
struct OfferFeedBody {
    #[serde(rename = "Offers")]
    offers: Vec<Box<serde_json::value::RawValue>>,
}

/// Join the throughput (offer) pages into one `{"Offers":[...]}` body. The
/// headers and diagnostics text come from the last page; the request charges
/// are not added up. Each offer's JSON is copied as it is.
fn backend_response_tuple_from_offer_feed_success<'py>(
    py: Python<'py>,
    mut responses: Vec<CosmosResponse>,
) -> PyResult<Bound<'py, PyTuple>> {
    let Some(last) = responses.pop() else {
        return backend_response_tuple(
            py,
            200,
            0,
            PyDict::new_bound(py),
            br#"{"Offers":[]}"#,
            None,
        );
    };
    if responses.is_empty() {
        return backend_response_tuple_from_named_feed_success(py, last, b"Offers");
    }
    let (status_code, sub_status) = status_code_and_sub_status(last.status());
    let response_headers = response_headers_dict(py, last.headers())?;
    let mut body = OfferFeedBody { offers: Vec::new() };
    let mut diagnostics = String::new();
    for response in responses.into_iter().chain(std::iter::once(last)) {
        diagnostics = record_response_diagnostics(py, response.diagnostics());
        let bytes = named_feed_response_body_to_vec(response.into_body(), b"Offers")?;
        let page: OfferFeedBody = serde_json::from_slice(&bytes).map_err(|error| {
            PyValueError::new_err(format!("Invalid get_throughput page: {error}"))
        })?;
        body.offers.extend(page.offers);
    }
    let bytes = serde_json::to_vec(&body).map_err(|error| {
        PyValueError::new_err(format!("Invalid get_throughput result: {error}"))
    })?;
    backend_response_tuple(
        py,
        status_code,
        sub_status,
        response_headers,
        &bytes,
        Some(&diagnostics),
    )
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
            Some(diagnostics.as_str()),
        ),
        body => {
            let body_vec = named_feed_response_body_to_vec(body, envelope_name)?;
            backend_response_tuple(
                py,
                status_code,
                sub_status,
                response_headers,
                &body_vec,
                Some(diagnostics.as_str()),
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
fn partition_key_ranges_to_response_body(
    ranges: &[azure_data_cosmos_driver::models::partition_key_range::PartitionKeyRange],
) -> PyResult<Vec<u8>> {
    let partition_key_ranges = ranges
        .iter()
        .map(|range| PartitionKeyRangeWire {
            id: range.id.clone(),
            min_inclusive: range.min_inclusive.to_hex(),
            max_exclusive: range.max_exclusive.to_hex(),
        })
        .collect();
    let envelope = PartitionKeyRangesEnvelope {
        partition_key_ranges,
    };
    serde_json::to_vec(&envelope).map_err(|e| {
        PyRuntimeError::new_err(format!(
            "failed to serialize read_feed_ranges response body: {e}"
        ))
    })
}

/// Write a computed feed range as
/// `{"Range":{"min", "max", "isMinInclusive", "isMaxInclusive"}}`. The start
/// of the range is always included.
fn feed_range_to_response_body(payload: &FeedRangeFromPartitionKeyPayload) -> PyResult<Vec<u8>> {
    let envelope = FeedRangeEnvelope {
        range: FeedRangeWire {
            min: payload.min.as_str(),
            max: payload.max.as_str(),
            is_min_inclusive: true,
            is_max_inclusive: payload.is_max_inclusive,
        },
    };
    serde_json::to_vec(&envelope).map_err(|e| {
        PyRuntimeError::new_err(format!(
            "failed to serialize feed_range_from_partition_key response body: {e}"
        ))
    })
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

/// Return `TimeoutError` when the operation ran out of time (status 408 with
/// the client operation time-out sub-status, and no service response). If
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
            count_responseless_attempts(error);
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

    let diagnostics = record_response_diagnostics(py, response.diagnostics());
    Ok(Some(backend_response_tuple_from_feed_error_parts(
        py,
        response.status(),
        response.headers(),
        response.body().clone(),
        diagnostics.as_str(),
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

/// Build the response tuple for a feed error from its status, headers, body,
/// and diagnostics text. A list of items in the body is put under
/// `Documents`.
fn backend_response_tuple_from_feed_error_parts<'py>(
    py: Python<'py>,
    status: CosmosStatus,
    driver_headers: &azure_data_cosmos_driver::models::CosmosResponseHeaders,
    body: ResponseBody,
    diagnostics: &str,
) -> PyResult<Bound<'py, PyTuple>> {
    let (status_code, sub_status) = status_code_and_sub_status(status);
    let response_headers = response_headers_dict(py, driver_headers)?;
    let body_vec = named_feed_response_body_to_vec(body, b"Documents")?;
    backend_response_tuple(
        py,
        status_code,
        sub_status,
        response_headers,
        &body_vec,
        Some(diagnostics),
    )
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
    use super::{
        _DriverTransportError, _UnsupportedQueryFeatureError, attach_attempt_payload,
        attempt_payload_or_error, backend_response_tuple_from_feed_error_parts,
        count_responseless_attempts, feed_range_to_response_body, named_feed_response_body_to_vec,
        response_body_to_vec, response_headers_dict, tuple_from_container_feed_result,
        tuple_from_container_feed_result_with_attempts, tuple_from_database_feed_result,
        tuple_from_database_feed_result_with_attempts, tuple_from_item_feed_result,
        tuple_from_partition_key_ranges_result, tuple_from_query_containers_result,
        tuple_from_query_containers_result_with_attempts, tuple_from_query_databases_result,
        tuple_from_query_databases_result_with_attempts, tuple_from_result,
        tuple_from_result_with_attempts, FeedRangeFromPartitionKeyPayload,
    };
    use azure_core::Bytes;
    use azure_data_cosmos_driver::error::{status_codes, CosmosError, CosmosStatus};
    use azure_data_cosmos_driver::models::{
        partition_key_range::PartitionKeyRange, CosmosResponse, CosmosResponseHeaders,
        EffectivePartitionKey, ResponseBody,
    };
    use pyo3::exceptions::{PyTimeoutError, PyValueError};
    use pyo3::prelude::*;
    use pyo3::types::PyDict;

    use super::super::diagnostics::{ATTEMPT_COUNT, RETRY_COUNT};
    use std::sync::atomic::Ordering;

    #[tokio::test]
    async fn credential_errors_preserve_python_identity_across_response_paths() {
        crate::test_support::prepare_python();
        let (_, _, conflict) = create_read_and_conflict().await;
        let diagnostics = conflict.diagnostics().unwrap();
        Python::with_gil(|py| {
            let exceptions = py.import_bound("azure.core.exceptions").unwrap();
            let error_types = [
                exceptions.getattr("ClientAuthenticationError").unwrap(),
                py.get_type_bound::<PyValueError>().into_any(),
                py.get_type_bound::<PyTimeoutError>().into_any(),
                py.get_type_bound::<pyo3::exceptions::PyRuntimeError>()
                    .into_any(),
            ];
            for (path, error_type) in
                (0..8).flat_map(|path| error_types.iter().map(move |error_type| (path, error_type)))
            {
                let original = error_type
                    .call1(("AADSTS7000215: offline authentication failure",))
                    .unwrap();
                let credential_error = azure_core::error::Error::new(
                    azure_core::error::ErrorKind::Credential,
                    PyErr::from_value_bound(original.clone()),
                );
                let error = CosmosError::builder()
                    .with_status(status_codes::AUTHENTICATION_TOKEN_ACQUISITION_FAILED)
                    .with_message("failed to acquire AAD token for Cosmos DB")
                    .with_source(credential_error)
                    .with_diagnostics(diagnostics.clone())
                    .build();
                let result = match path {
                    0 => tuple_from_result_with_attempts(py, Err(error)),
                    1 => tuple_from_item_feed_result(py, Err(error)),
                    2 => tuple_from_database_feed_result(py, Err(error)),
                    3 => tuple_from_container_feed_result(py, Err(error)),
                    4 => tuple_from_partition_key_ranges_result(py, Err(error)),
                    5 => super::tuple_from_offer_feed_result(py, Err(error)),
                    6 => super::tuple_from_feed_range_from_partition_key_result(
                        py,
                        Err(super::FeedRangeFromPartitionKeyError::Cosmos(error)),
                    ),
                    _ => Err(super::super::container_metadata::metadata_error(py, error)),
                };
                let actual = result.expect_err("authentication must fail");
                assert!(
                    actual.value_bound(py).is(&original),
                    "path {path} replaced the credential exception: {actual}"
                );
                assert!(super::exception_dict(py, &actual)
                    .unwrap()
                    .get_item("_cosmos_credential_error")
                    .unwrap()
                    .unwrap()
                    .extract::<bool>()
                    .unwrap());
                if path == 0 {
                    let payload = original.getattr("_cosmos_attempt_payload").unwrap();
                    assert_eq!(
                        payload
                            .get_item("request_count")
                            .unwrap()
                            .extract::<usize>()
                            .unwrap(),
                        diagnostics.request_count()
                    );
                }
            }
            for original in [
                pyo3::exceptions::PyValueError::new_err("credential configuration rejected"),
                PyTimeoutError::new_err("credential timed out"),
            ] {
                let error = CosmosError::builder()
                    .with_status(conflict.status())
                    .with_source(azure_core::error::Error::new(
                        azure_core::error::ErrorKind::Credential,
                        original,
                    ))
                    .build();
                let actual = tuple_from_result(py, Err(error)).unwrap_err();
                assert!(actual.is_instance_of::<_DriverTransportError>(py));
            }
            let error = CosmosError::builder()
                .with_status(status_codes::AUTHENTICATION_TOKEN_ACQUISITION_FAILED)
                .with_source(std::io::Error::other("non-Python credential failure"))
                .build();
            assert!(tuple_from_result(py, Err(error))
                .unwrap_err()
                .is_instance_of::<_DriverTransportError>(py));
            let original = exceptions
                .getattr("ClientAuthenticationError")
                .unwrap()
                .call1(("credential failure",))
                .unwrap();
            let error = CosmosError::builder()
                .with_status(status_codes::AUTHENTICATION_TOKEN_ACQUISITION_FAILED)
                .with_source(PyErr::from_value_bound(original))
                .with_response(conflict.response().unwrap().clone())
                .build();
            assert!(tuple_from_result(py, Err(error)).is_ok());
        });
    }

    /// Create one item, read it, then create it again. Returns the create
    /// response, the read response, and the 409 conflict error.
    async fn create_read_and_conflict() -> (CosmosResponse, CosmosResponse, CosmosError) {
        use azure_data_cosmos_driver::{
            in_memory_emulator::{InMemoryEmulatorHttpClient, VirtualAccountConfig, VirtualRegion},
            models::{
                AccountReference, CosmosOperation, ItemReference, PartitionKey,
                PartitionKeyDefinition,
            },
            options::{
                BinaryEncodingOptions, ContentResponseOnWrite, DriverOptions,
                OperationOptionsBuilder,
            },
        };
        use std::sync::Arc;

        let url = azure_core::http::Url::parse("https://telemetry.emulator.local").unwrap();
        let emulator = Arc::new(InMemoryEmulatorHttpClient::new(
            VirtualAccountConfig::new(vec![VirtualRegion::new("East US", url.clone())]).unwrap(),
        ));
        emulator.store().create_database("sales");
        emulator.store().create_container(
            "sales",
            "orders",
            PartitionKeyDefinition::from("/customerId"),
        );
        let runtime = emulator.runtime_builder().build().await.unwrap();
        let driver = runtime
            .create_driver(
                DriverOptions::builder(AccountReference::with_account_key(url, "ZW11bGF0b3Ita2V5"))
                    .with_operation_options(
                        OperationOptionsBuilder::new()
                            .with_binary_encoding(BinaryEncodingOptions::new().with_enabled(false))
                            .with_content_response_on_write(ContentResponseOnWrite::Enabled)
                            .build(),
                    )
                    .build(),
            )
            .await
            .unwrap();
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
        let diagnostics = super::record_diagnostics(response.diagnostics());
        let headers = response.headers().to_raw_headers();
        let body = response.into_body();
        let python_headers = PyDict::new_bound(py);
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
                Some(&diagnostics),
            ),
            ResponseBody::NoPayload => super::backend_response_tuple(
                py,
                status,
                sub_status,
                python_headers,
                b"",
                Some(&diagnostics),
            ),
            ResponseBody::Items(items) => Err(pyo3::exceptions::PyRuntimeError::new_err(format!(
                "unexpected feed response body for point operation: got {} item(s)",
                items.len()
            ))),
        }
    }

    #[tokio::test]
    async fn conversion_matches_reference_tuple_and_counts_attempts() {
        crate::test_support::prepare_python();
        let (created, read, conflict) = create_read_and_conflict().await;
        Python::with_gil(|py| {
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
                    assert!(expected.eq(&actual).unwrap());
                    // Other tests running at the same time can also add to this counter.
                    assert!(
                        ATTEMPT_COUNT.load(Ordering::Relaxed)
                            >= before + response.diagnostics().request_count() as u64
                    );
                }
            }
            let expected =
                reference_tuple_holding_gil(py, conflict.response().unwrap().clone()).unwrap();
            assert!(expected
                .eq(tuple_from_result(py, Err(conflict.clone())).unwrap())
                .unwrap());
            assert!(expected
                .eq(tuple_from_item_feed_result(py, Err(conflict)).unwrap())
                .unwrap());
        });
    }

    fn assert_other_python_thread_progress() {
        let (sender, receiver) = std::sync::mpsc::channel();
        let worker = std::thread::spawn(move || {
            Python::with_gil(|_| sender.send(()).unwrap());
        });
        let progress = receiver.recv_timeout(std::time::Duration::from_secs(5));
        // Release the GIL while waiting for the thread, so the wait ends even if
        // the code under test held the lock.
        Python::with_gil(|py| py.allow_threads(|| worker.join().unwrap()));
        assert!(progress.is_ok(), "diagnostics formatting retained the GIL");
    }

    fn observe_diagnostics<T>(convert: impl FnOnce() -> T) -> T {
        use super::super::diagnostics::RECORD_DIAGNOSTICS_OBSERVER;
        RECORD_DIAGNOSTICS_OBSERVER.with(|observer| {
            observer.set(Some(assert_other_python_thread_progress));
        });
        let result = convert();
        assert!(
            RECORD_DIAGNOSTICS_OBSERVER.with(|observer| observer.take().is_none()),
            "conversion did not reach diagnostics formatting"
        );
        result
    }

    #[tokio::test]
    async fn response_diagnostics_allow_python_thread_progress() {
        crate::test_support::prepare_python();
        let (_, read, conflict) = create_read_and_conflict().await;
        let synthetic = write_forbidden_create().await;
        Python::with_gil(|py| {
            observe_diagnostics(|| tuple_from_result(py, Ok(read.clone()))).unwrap();
            observe_diagnostics(|| tuple_from_item_feed_result(py, Ok(Some(read.clone()))))
                .unwrap();
            for error in [conflict, synthetic] {
                observe_diagnostics(|| tuple_from_result(py, Err(error.clone()))).unwrap();
                observe_diagnostics(|| tuple_from_item_feed_result(py, Err(error))).unwrap();
            }
            let bad_request = CosmosError::builder()
                .with_status(status_codes::CLIENT_BAD_REQUEST)
                .with_diagnostics(read.diagnostics())
                .with_message("offline response conversion")
                .build();
            for result in [
                observe_diagnostics(|| tuple_from_result(py, Err(bad_request.clone()))),
                observe_diagnostics(|| tuple_from_item_feed_result(py, Err(bad_request))),
            ] {
                assert_eq!(
                    result
                        .unwrap()
                        .get_item(0)
                        .unwrap()
                        .extract::<u16>()
                        .unwrap(),
                    400
                );
            }
            // A time-out or credential error becomes an exception. No
            // diagnostics text is built for it, so there is nothing to observe.
            for status in [
                CosmosStatus::new(azure_core::http::StatusCode::RequestTimeout)
                    .with_sub_status(status_codes::substatus::CLIENT_OPERATION_TIMEOUT.value()),
                status_codes::AUTHENTICATION_TOKEN_ACQUISITION_FAILED,
            ] {
                let error = CosmosError::builder()
                    .with_status(status)
                    .with_diagnostics(read.diagnostics())
                    .with_message("offline response conversion")
                    .build();
                assert!(tuple_from_result(py, Err(error.clone())).is_err());
                assert!(tuple_from_item_feed_result(py, Err(error)).is_err());
            }
        });
    }

    #[tokio::test]
    async fn resolved_operation_coverage_preserves_available_results_without_claiming_metadata() {
        crate::test_support::prepare_python();
        let (success, read, conflict) = create_read_and_conflict().await;
        for result in [Ok(success), Ok(read), Err(conflict)] {
            Python::with_gil(|py| {
                let ordinary = tuple_from_result(py, result.clone()).unwrap();
                let envelope = super::tuple_from_resolved_result_with_attempts(py, result).unwrap();
                assert!(envelope.get_item(0).unwrap().eq(ordinary).unwrap());
                let payload = envelope.get_item(1).unwrap();
                assert!(!payload
                    .get_item("complete")
                    .unwrap()
                    .extract::<bool>()
                    .unwrap());
                assert_eq!(
                    payload
                        .get_item("incomplete_reasons")
                        .unwrap()
                        .extract::<Vec<String>>()
                        .unwrap(),
                    vec!["metadata_diagnostics_unavailable"],
                );
                assert!(
                    payload
                        .get_item("request_count")
                        .unwrap()
                        .extract::<usize>()
                        .unwrap()
                        > 0
                );
            });
        }
    }

    #[tokio::test]
    async fn metadata_error_attachment_preserves_service_transport_and_timeout_errors() {
        use azure_core::http::StatusCode;
        crate::test_support::prepare_python();
        let (success, _, conflict) = create_read_and_conflict().await;
        let diagnostics = success.diagnostics();
        let timeout = CosmosStatus::new(StatusCode::RequestTimeout)
            .with_sub_status(status_codes::substatus::CLIENT_OPERATION_TIMEOUT.value());
        let transport = CosmosError::builder()
            .with_status(CosmosStatus::new(StatusCode::ServiceUnavailable))
            .with_message("metadata transport failure")
            .with_diagnostics(diagnostics.clone())
            .build();
        let timeout = CosmosError::builder()
            .with_status(timeout)
            .with_diagnostics(diagnostics)
            .build();
        for error in [conflict, transport, timeout] {
            Python::with_gil(|py| {
                let ordinary = super::super::container_metadata::metadata_error(py, error.clone());
                let recorded =
                    super::super::container_metadata::metadata_error_with_attempts(py, error);
                assert!(recorded.get_type_bound(py).is(&ordinary.get_type_bound(py)));
                assert!(recorded
                    .value_bound(py)
                    .getattr("args")
                    .unwrap()
                    .eq(ordinary.value_bound(py).getattr("args").unwrap())
                    .unwrap());
                assert!(!ordinary
                    .value_bound(py)
                    .hasattr("_cosmos_attempt_payload")
                    .unwrap());
                let payload = recorded
                    .value_bound(py)
                    .getattr("_cosmos_attempt_payload")
                    .unwrap();
                assert!(!payload
                    .get_item("complete")
                    .unwrap()
                    .extract::<bool>()
                    .unwrap());
                assert!(
                    payload
                        .get_item("request_count")
                        .unwrap()
                        .extract::<usize>()
                        .unwrap()
                        > 0
                );
            });
        }
    }

    #[tokio::test]
    async fn attempt_envelope_preserves_create_read_and_conflict_driver_records() {
        crate::test_support::prepare_python();
        let (success, read, conflict) = create_read_and_conflict().await;
        for result in [Ok(success), Ok(read), Err(conflict)] {
            let driver_response = match &result {
                Ok(response) => response,
                Err(error) => error.response().unwrap(),
            };
            let expected_status = u16::from(driver_response.status().status_code());
            let diagnostics = driver_response.diagnostics();
            assert!(diagnostics.request_count() > 0);
            assert_eq!(
                u16::from(
                    diagnostics
                        .requests()
                        .last()
                        .unwrap()
                        .status()
                        .status_code()
                ),
                expected_status
            );
            Python::with_gil(|py| {
                let ordinary = tuple_from_result(py, result.clone()).unwrap();
                let envelope = tuple_from_result_with_attempts(py, result).unwrap();
                assert_eq!(envelope.len(), 2);
                let response = envelope.get_item(0).unwrap();
                let response = response.downcast::<pyo3::types::PyTuple>().unwrap();
                assert!(response.eq(&ordinary).unwrap());
                assert_eq!(response.len(), 5);
                assert_eq!(
                    response.get_item(0).unwrap().extract::<u16>().unwrap(),
                    expected_status
                );
                assert!(!response
                    .get_item(4)
                    .unwrap()
                    .extract::<String>()
                    .unwrap()
                    .is_empty());
                let body = response.get_item(3).unwrap().extract::<Vec<u8>>().unwrap();
                let body: serde_json::Value = serde_json::from_slice(&body).unwrap();
                if matches!(expected_status, 200 | 201) {
                    assert_eq!(body["id"], "order-17");
                }
                let payload = envelope.get_item(1).unwrap();
                assert_eq!(
                    payload
                        .get_item("schema_version")
                        .unwrap()
                        .extract::<u32>()
                        .unwrap(),
                    2
                );
                assert_eq!(
                    payload
                        .get_item("request_charge")
                        .unwrap()
                        .extract::<f64>()
                        .unwrap(),
                    diagnostics.total_request_charge().value()
                );
                assert_eq!(
                    payload
                        .get_item("contacted_regions")
                        .unwrap()
                        .extract::<Vec<String>>()
                        .unwrap(),
                    diagnostics
                        .regions_contacted()
                        .iter()
                        .map(|region| region.as_str().to_string())
                        .collect::<Vec<_>>()
                );
                assert_eq!(
                    payload
                        .get_item("status_code")
                        .unwrap()
                        .extract::<Option<u16>>()
                        .unwrap(),
                    diagnostics
                        .effective_status()
                        .map(|status| u16::from(status.status_code()))
                );
                assert_eq!(
                    payload
                        .get_item("failed")
                        .unwrap()
                        .extract::<bool>()
                        .unwrap(),
                    diagnostics.is_failure()
                );
                assert_eq!(
                    payload
                        .get_item("request_count")
                        .unwrap()
                        .extract::<usize>()
                        .unwrap(),
                    diagnostics.request_count()
                );
                assert_eq!(
                    payload
                        .get_item("retained_request_count")
                        .unwrap()
                        .extract::<usize>()
                        .unwrap(),
                    diagnostics.retained_request_count()
                );
                assert!(payload.get_item("error").unwrap().is_none());
                let rows = payload.get_item("attempts").unwrap();
                assert_eq!(rows.len().unwrap(), diagnostics.requests().len());
                for (index, request) in diagnostics.requests().iter().enumerate() {
                    let row = rows.get_item(index).unwrap();
                    assert_eq!(
                        row.get_item("driver_status_code")
                            .unwrap()
                            .extract::<u16>()
                            .unwrap(),
                        u16::from(request.status().status_code())
                    );
                    assert_eq!(
                        row.get_item("execution_context")
                            .unwrap()
                            .extract::<String>()
                            .unwrap(),
                        request.execution_context().as_str()
                    );
                    assert_eq!(
                        row.get_item("failed").unwrap().extract::<bool>().unwrap(),
                        !request.status().is_success()
                    );
                    assert_eq!(
                        row.get_item("request_charge")
                            .unwrap()
                            .extract::<f64>()
                            .unwrap(),
                        request.request_charge().value()
                    );
                    assert_eq!(
                        row.get_item("region")
                            .unwrap()
                            .extract::<Option<String>>()
                            .unwrap(),
                        request.region().map(|region| region.as_str().to_string())
                    );
                    let start = row.get_item("start_ns").unwrap().extract::<u64>().unwrap();
                    let end = row.get_item("end_ns").unwrap().extract::<u64>().unwrap();
                    assert_eq!(
                        u128::from(end - start),
                        request
                            .completed_at()
                            .unwrap()
                            .duration_since(request.started_at())
                            .as_nanos()
                    );
                }
            });
        }
    }

    #[tokio::test]
    async fn attempt_tracing_preserves_responseless_errors_and_available_diagnostics() {
        crate::test_support::prepare_python();
        let (_, _, conflict) = create_read_and_conflict().await;
        let diagnostics = conflict.diagnostics().unwrap();
        assert!(diagnostics.request_count() > 0);
        Python::with_gil(|py| {
            for status in [
                azure_core::http::StatusCode::BadRequest,
                azure_core::http::StatusCode::PreconditionFailed,
                azure_core::http::StatusCode::RequestTimeout,
            ] {
                let error = CosmosError::builder()
                    .with_status(CosmosStatus::new(status))
                    .with_message("synthetic error with retained diagnostics")
                    .with_diagnostics(diagnostics.clone())
                    .build();
                assert!(error.response().is_none());
                let ordinary = tuple_from_result(py, Err(error.clone()));
                let result = tuple_from_result_with_attempts(py, Err(error));
                let payload = if status == azure_core::http::StatusCode::RequestTimeout {
                    let error = result.unwrap_err();
                    let ordinary = ordinary.unwrap_err();
                    assert!(error.is_instance_of::<_DriverTransportError>(py));
                    assert_eq!(error.to_string(), ordinary.to_string());
                    assert!(error
                        .value_bound(py)
                        .getattr("args")
                        .unwrap()
                        .eq(ordinary.value_bound(py).getattr("args").unwrap())
                        .unwrap());
                    assert!(!ordinary
                        .value_bound(py)
                        .hasattr("_cosmos_attempt_payload")
                        .unwrap());
                    error
                        .value_bound(py)
                        .getattr("_cosmos_attempt_payload")
                        .unwrap()
                } else {
                    let envelope = result.unwrap();
                    assert!(envelope.get_item(0).unwrap().eq(ordinary.unwrap()).unwrap());
                    assert_eq!(
                        envelope
                            .get_item(0)
                            .unwrap()
                            .get_item(0)
                            .unwrap()
                            .extract::<u16>()
                            .unwrap(),
                        u16::from(status)
                    );
                    envelope.get_item(1).unwrap()
                };
                assert_eq!(
                    payload
                        .get_item("request_count")
                        .unwrap()
                        .extract::<usize>()
                        .unwrap(),
                    diagnostics.request_count()
                );
                assert_eq!(
                    payload
                        .get_item("retained_request_count")
                        .unwrap()
                        .extract::<usize>()
                        .unwrap(),
                    diagnostics.retained_request_count()
                );
                let attempts = payload.get_item("attempts").unwrap();
                assert_eq!(attempts.len().unwrap(), diagnostics.requests().len());
                for (index, request) in diagnostics.requests().iter().enumerate() {
                    let row = attempts.get_item(index).unwrap();
                    assert_eq!(
                        row.get_item("driver_status_code")
                            .unwrap()
                            .extract::<u16>()
                            .unwrap(),
                        u16::from(request.status().status_code())
                    );
                    let start = row.get_item("start_ns").unwrap().extract::<u64>().unwrap();
                    let end = row.get_item("end_ns").unwrap().extract::<u64>().unwrap();
                    assert_eq!(
                        u128::from(end - start),
                        request
                            .completed_at()
                            .unwrap()
                            .duration_since(request.started_at())
                            .as_nanos()
                    );
                }
            }
        });
    }

    #[test]
    fn attempt_exception_without_diagnostics_keeps_original_error() {
        crate::test_support::prepare_python();
        Python::with_gil(|py| {
            let error = CosmosError::builder()
                .with_status(CosmosStatus::new(
                    azure_core::http::StatusCode::RequestTimeout,
                ))
                .with_message("driver failure without diagnostics")
                .build();
            let ordinary = tuple_from_result(py, Err(error.clone())).unwrap_err();
            let error = tuple_from_result_with_attempts(py, Err(error)).unwrap_err();
            assert!(error.is_instance_of::<_DriverTransportError>(py));
            assert_eq!(error.to_string(), ordinary.to_string());
            assert!(!error
                .value_bound(py)
                .hasattr("_cosmos_attempt_payload")
                .unwrap());
        });
    }

    #[test]
    fn attempt_attachment_keeps_exception_identity_args_and_message() {
        crate::test_support::prepare_python();
        Python::with_gil(|py| {
            let error = _DriverTransportError::new_err("driver failure");
            let original = error.value_bound(py).clone();
            let args = original.getattr("args").unwrap();
            let message = error.to_string();
            let payload = attempt_payload_or_error(
                py,
                Err(pyo3::exceptions::PyValueError::new_err("PRIVATE")),
            );
            attach_attempt_payload(py, &error, payload);
            assert!(error.value_bound(py).is(&original));
            assert!(error.value_bound(py).getattr("args").unwrap().is(&args));
            assert_eq!(error.to_string(), message);
            assert_eq!(
                error
                    .value_bound(py)
                    .getattr("_cosmos_attempt_payload")
                    .unwrap()
                    .extract::<String>()
                    .unwrap(),
                "attempt payload conversion failed"
            );
        });
    }

    #[test]
    fn attempt_attachment_failure_reports_without_replacing_error() {
        crate::test_support::prepare_python();
        Python::with_gil(|py| {
            let module = pyo3::types::PyModule::from_code_bound(
                py,
                r#"
class RejectDiagnostics(RuntimeError):
    def __setattr__(self, name, value):
        raise RuntimeError("PRIVATE")

warnings = []
unraisable = []

def record_warning(message, *args, **kwargs):
    warnings.append(str(message))

def record_unraisable(args):
    unraisable.append(str(args.exc_value))
"#,
                "test_attempt_attachment.py",
                "test_attempt_attachment",
            )
            .unwrap();
            let warnings = py.import_bound("warnings").unwrap();
            let sys = py.import_bound("sys").unwrap();
            for action in ["always", "error"] {
                let error = PyErr::from_value_bound(
                    module
                        .getattr("RejectDiagnostics")
                        .unwrap()
                        .call1(("driver failure",))
                        .unwrap(),
                );
                let original = error.value_bound(py).clone();
                let context = warnings.call_method0("catch_warnings").unwrap();
                context.call_method0("__enter__").unwrap();
                warnings.call_method1("simplefilter", (action,)).unwrap();
                warnings
                    .setattr("showwarning", module.getattr("record_warning").unwrap())
                    .unwrap();
                let original_hook = sys.getattr("unraisablehook").unwrap();
                sys.setattr(
                    "unraisablehook",
                    module.getattr("record_unraisable").unwrap(),
                )
                .unwrap();

                attach_attempt_payload(py, &error, "PRIVATE".into_py(py));

                sys.setattr("unraisablehook", original_hook).unwrap();
                context
                    .call_method1("__exit__", (py.None(), py.None(), py.None()))
                    .unwrap();
                assert!(error.value_bound(py).is(&original));
                assert_eq!(
                    original
                        .getattr("args")
                        .unwrap()
                        .extract::<(String,)>()
                        .unwrap(),
                    ("driver failure".to_string(),)
                );
                assert!(!original.hasattr("_cosmos_attempt_payload").unwrap());
            }
            for name in ["warnings", "unraisable"] {
                let messages = module
                    .getattr(name)
                    .unwrap()
                    .extract::<Vec<String>>()
                    .unwrap();
                assert_eq!(messages.len(), 1);
                assert!(messages[0].contains("could not attach diagnostics"));
                assert!(!messages[0].contains("PRIVATE"));
            }
        });
    }

    #[test]
    fn attempt_conversion_error_is_reportable_data_not_a_database_error() {
        crate::test_support::prepare_python();
        Python::with_gil(|py| {
            let payload = attempt_payload_or_error(
                py,
                Err(pyo3::exceptions::PyValueError::new_err(
                    "private conversion details",
                )),
            );
            assert_eq!(
                payload.extract::<String>(py).unwrap(),
                "attempt payload conversion failed"
            );
        });
    }

    #[test]
    fn attempt_envelope_preserves_synthetic_error_without_attempt_diagnostics() {
        crate::test_support::prepare_python();
        Python::with_gil(|py| {
            let error = CosmosError::builder()
                .with_status(CosmosStatus::new(azure_core::http::StatusCode::BadRequest))
                .with_message("invalid request")
                .build();
            let envelope = tuple_from_result_with_attempts(py, Err(error)).unwrap();
            assert_eq!(envelope.len(), 2);
            assert!(envelope.get_item(1).unwrap().is_none());
            assert_eq!(
                envelope
                    .get_item(0)
                    .unwrap()
                    .get_item(0)
                    .unwrap()
                    .extract::<u16>()
                    .unwrap(),
                400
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
    async fn database_feed_attempt_envelope_preserves_results_and_errors() {
        crate::test_support::prepare_python();
        let (_, read, conflict) = create_read_and_conflict().await;
        let diagnostics = read.diagnostics();
        Python::with_gil(|py| {
            for result in [Ok(Some(read)), Err(conflict), Ok(None)] {
                let expected_count = match &result {
                    Ok(Some(response)) => Some(response.diagnostics().request_count()),
                    Err(error) => error.diagnostics().map(|d| d.request_count()),
                    Ok(None) => None,
                };
                let ordinary = tuple_from_database_feed_result(py, result.clone()).unwrap();
                let envelope = tuple_from_database_feed_result_with_attempts(py, result).unwrap();
                assert!(envelope.get_item(0).unwrap().eq(ordinary).unwrap());
                let payload = envelope.get_item(1).unwrap();
                if let Some(count) = expected_count {
                    assert_eq!(
                        payload
                            .get_item("request_count")
                            .unwrap()
                            .extract::<usize>()
                            .unwrap(),
                        count
                    );
                } else {
                    assert!(payload.is_none());
                }
            }
            for status in [
                CosmosStatus::new(azure_core::http::StatusCode::RequestTimeout),
                CosmosStatus::new(azure_core::http::StatusCode::RequestTimeout)
                    .with_sub_status(status_codes::substatus::CLIENT_OPERATION_TIMEOUT.value()),
            ] {
                let error = CosmosError::builder()
                    .with_status(status)
                    .with_diagnostics(diagnostics.clone())
                    .build();
                let ordinary = tuple_from_database_feed_result(py, Err(error.clone())).unwrap_err();
                let recorded =
                    tuple_from_database_feed_result_with_attempts(py, Err(error)).unwrap_err();
                assert!(ordinary.get_type_bound(py).is(&recorded.get_type_bound(py)));
                assert_eq!(ordinary.to_string(), recorded.to_string());
                assert_eq!(
                    recorded
                        .value_bound(py)
                        .getattr("_cosmos_attempt_payload")
                        .unwrap()
                        .get_item("request_count")
                        .unwrap()
                        .extract::<usize>()
                        .unwrap(),
                    diagnostics.request_count()
                );
            }
        });
    }

    #[test]
    fn database_feed_service_errors_preserve_wire_tuple_fields() {
        crate::test_support::prepare_python();
        Python::with_gil(|py| {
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
                    "synthetic diagnostics",
                )
                .expect("service error should map to a Python backend tuple");

                assert_eq!(
                    tuple.get_item(0).unwrap().extract::<u16>().unwrap(),
                    u16::from(status_code)
                );
                assert_eq!(tuple.get_item(1).unwrap().extract::<u16>().unwrap(), 1002);
                let tuple_headers = tuple.get_item(2).unwrap();
                let tuple_headers = tuple_headers.downcast::<PyDict>().unwrap();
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
                assert_eq!(
                    tuple.get_item(4).unwrap().extract::<String>().unwrap(),
                    "synthetic diagnostics"
                );
            }
        });
    }

    #[tokio::test]
    async fn metadata_query_attempt_envelope_preserves_results_and_errors() {
        crate::test_support::prepare_python();
        let (_, read, conflict) = create_read_and_conflict().await;
        let diagnostics = read.diagnostics();
        Python::with_gil(|py| {
            for (convert, convert_with_attempts) in [
                tuple_from_query_databases_result,
                tuple_from_query_containers_result,
            ]
            .into_iter()
            .zip([
                tuple_from_query_databases_result_with_attempts,
                tuple_from_query_containers_result_with_attempts,
            ]) {
                for result in [Ok(Some(read.clone())), Err(conflict.clone()), Ok(None)] {
                    let exhausted = matches!(&result, Ok(None));
                    let ordinary = convert(py, result.clone()).unwrap();
                    let envelope = convert_with_attempts(py, result).unwrap();
                    assert!(envelope.get_item(0).unwrap().eq(ordinary).unwrap());
                    assert_eq!(envelope.len(), 2);
                    assert_eq!(envelope.get_item(1).unwrap().is_none(), exhausted);
                }
                for status in [
                    status_codes::CLIENT_UNSUPPORTED_QUERY_FEATURE,
                    CosmosStatus::new(azure_core::http::StatusCode::RequestTimeout),
                    CosmosStatus::new(azure_core::http::StatusCode::RequestTimeout)
                        .with_sub_status(status_codes::substatus::CLIENT_OPERATION_TIMEOUT.value()),
                ] {
                    for include_diagnostics in [false, true] {
                        let mut builder = CosmosError::builder()
                            .with_status(status)
                            .with_message("metadata query failed");
                        if include_diagnostics {
                            builder = builder.with_diagnostics(diagnostics.clone());
                        }
                        let error = builder.build();
                        let ordinary = convert(py, Err(error.clone())).unwrap_err();
                        let recorded = convert_with_attempts(py, Err(error)).unwrap_err();
                        assert!(ordinary.get_type_bound(py).is(&recorded.get_type_bound(py)));
                        assert_eq!(ordinary.to_string(), recorded.to_string());
                        let payload = recorded.value_bound(py).getattr("_cosmos_attempt_payload");
                        if include_diagnostics {
                            assert_eq!(
                                payload
                                    .unwrap()
                                    .get_item("request_count")
                                    .unwrap()
                                    .extract::<usize>()
                                    .unwrap(),
                                diagnostics.request_count()
                            );
                        } else {
                            assert!(payload.is_err());
                        }
                    }
                }
            }
        });
    }

    #[test]
    fn unsupported_query_feature_raises_unsupported_query_error() {
        crate::test_support::prepare_python();
        Python::with_gil(|py| {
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

    #[tokio::test]
    async fn container_feed_attempt_envelope_preserves_results_and_errors() {
        crate::test_support::prepare_python();
        let (_, read, conflict) = create_read_and_conflict().await;
        let diagnostics = read.diagnostics();
        Python::with_gil(|py| {
            for result in [Ok(Some(read)), Err(conflict), Ok(None)] {
                let exhausted = matches!(&result, Ok(None));
                let ordinary = tuple_from_container_feed_result(py, result.clone()).unwrap();
                let envelope = tuple_from_container_feed_result_with_attempts(py, result).unwrap();
                assert_eq!(envelope.len(), 2);
                assert!(envelope.get_item(0).unwrap().eq(ordinary).unwrap());
                assert_eq!(envelope.get_item(1).unwrap().is_none(), exhausted);
            }
            for status in [
                CosmosStatus::new(azure_core::http::StatusCode::RequestTimeout),
                CosmosStatus::new(azure_core::http::StatusCode::RequestTimeout)
                    .with_sub_status(status_codes::substatus::CLIENT_OPERATION_TIMEOUT.value()),
            ] {
                for include_diagnostics in [false, true] {
                    let mut builder = CosmosError::builder().with_status(status);
                    if include_diagnostics {
                        builder = builder.with_diagnostics(diagnostics.clone());
                    }
                    let error = builder.build();
                    let ordinary =
                        tuple_from_container_feed_result(py, Err(error.clone())).unwrap_err();
                    let recorded =
                        tuple_from_container_feed_result_with_attempts(py, Err(error)).unwrap_err();
                    assert!(ordinary.get_type_bound(py).is(&recorded.get_type_bound(py)));
                    assert_eq!(ordinary.to_string(), recorded.to_string());
                    let payload = recorded.value_bound(py).getattr("_cosmos_attempt_payload");
                    if include_diagnostics {
                        assert_eq!(
                            payload
                                .unwrap()
                                .get_item("request_count")
                                .unwrap()
                                .extract::<usize>()
                                .unwrap(),
                            diagnostics.request_count()
                        );
                    } else {
                        assert!(payload.is_err());
                    }
                }
            }
        });
    }

    // ---- read_feed_ranges body parsing ----------------------------------------

    #[test]
    fn read_feed_ranges_tuple_does_not_invent_response_headers() {
        crate::test_support::prepare_python();
        Python::with_gil(|py| {
            let ranges = vec![PartitionKeyRange::new(
                "0".to_string(),
                EffectivePartitionKey::MIN,
                EffectivePartitionKey::MAX,
            )];
            let tuple = tuple_from_partition_key_ranges_result(py, Ok(Some(ranges)))
                .expect("successful read_feed_ranges should map to backend tuple");
            let headers_any = tuple.get_item(2).expect("headers slot must exist");
            let headers = headers_any
                .downcast::<PyDict>()
                .expect("headers slot must be a dict");
            assert!(headers.is_empty());
        });
    }

    #[test]
    fn read_feed_ranges_tuple_rejects_missing_routing_map() {
        crate::test_support::prepare_python();
        Python::with_gil(|py| {
            let err = tuple_from_partition_key_ranges_result(py, Ok(None))
                .expect_err("missing routing map must raise a transport error");
            assert!(
                err.to_string()
                    .contains("Reading feed ranges failed: no routing information is available for the container"),
                "unexpected error: {err}"
            );
        });
    }

    #[test]
    fn feed_range_payload_serializes_expected_shape() {
        let payload = FeedRangeFromPartitionKeyPayload {
            min: "3C".to_string(),
            max: "3CFF".to_string(),
            is_max_inclusive: false,
        };
        let body = feed_range_to_response_body(&payload).expect("serialization should succeed");
        let json: serde_json::Value =
            serde_json::from_slice(&body).expect("body must be valid JSON");
        assert_eq!(json["Range"]["min"], "3C");
        assert_eq!(json["Range"]["max"], "3CFF");
        assert_eq!(json["Range"]["isMinInclusive"], true);
        assert_eq!(json["Range"]["isMaxInclusive"], false);
    }

    #[test]
    fn response_headers_dict_maps_present_fields_and_skips_missing() {
        crate::test_support::prepare_python();
        Python::with_gil(|py| {
            let mut headers = CosmosResponseHeaders::new();
            headers.continuation = Some("ct-1".to_string());
            headers.item_count = Some(7);
            headers.server_duration_ms = Some(12.5);
            headers.lsn = Some(42);
            headers.retry_after_ms = Some(250);
            headers.gateway_version = Some("gateway/1".to_string());
            headers.service_version = Some("2026-07-01".to_string());
            headers.has_tentative_writes = Some(true);
            headers.partition_key_range_id = Some("3".to_string());
            headers.internal_partition_id = Some("p-1".to_string());
            headers.collection_index_transformation_progress = Some(88);
            headers.collection_lazy_indexing_progress = Some(91);

            let out = response_headers_dict(py, &headers).expect("header copy should succeed");

            // Expected strings for the headers set above.
            for (name, expected) in [
                ("x-ms-continuation", "ct-1"),
                ("x-ms-item-count", "7"),
                ("x-ms-request-duration-ms", "12.5"),
                ("lsn", "42"),
                ("x-ms-retry-after-ms", "250"),
                ("x-ms-gatewayversion", "gateway/1"),
                ("x-ms-serviceversion", "2026-07-01"),
                ("x-ms-cosmos-allow-tentative-writes", "True"),
                ("x-ms-documentdb-partitionkeyrangeid", "3"),
                ("x-ms-cosmos-internal-partition-id", "p-1"),
                (
                    "x-ms-documentdb-collection-index-transformation-progress",
                    "88",
                ),
                ("x-ms-documentdb-collection-lazy-indexing-progress", "91"),
            ] {
                assert_eq!(
                    out.get_item(name)
                        .expect("dict lookup should succeed")
                        .unwrap_or_else(|| panic!("{name} should be present"))
                        .extract::<String>()
                        .unwrap_or_else(|_| panic!("{name} must be a string")),
                    expected
                );
            }

            assert!(
                out.get_item("x-ms-activity-id")
                    .expect("dict lookup should succeed")
                    .is_none(),
                "missing driver fields must not be emitted"
            );
        });
    }

    #[test]
    fn response_headers_dict_reencodes_index_metrics_to_base64() {
        crate::test_support::prepare_python();
        Python::with_gil(|py| {
            let mut headers = CosmosResponseHeaders::new();
            // The driver stores this decoded; Python base64-decodes whatever we
            // hand it, so it has to leave here in the encoded wire form.
            headers.index_metrics = Some(r#"{"UtilizedIndexes":[]}"#.to_string());

            let out = response_headers_dict(py, &headers).expect("header copy should succeed");

            let emitted = out
                .get_item("x-ms-cosmos-index-utilization")
                .expect("dict lookup should succeed")
                .expect("index utilization should be present")
                .extract::<String>()
                .expect("index utilization must be a string");

            let decoded =
                azure_core::base64::decode(&emitted).expect("emitted value must be valid base64");
            assert_eq!(
                String::from_utf8(decoded).expect("decoded value must be utf-8"),
                r#"{"UtilizedIndexes":[]}"#
            );
        });
    }

    #[test]
    fn point_response_body_rejects_feed_shape() {
        let body = ResponseBody::from_items(vec![Bytes::from_static(br#"{"id":"a"}"#)]);
        let err = response_body_to_vec(body).expect_err("feed shape must not be flattened");
        assert!(
            err.to_string().contains("unexpected feed response body"),
            "unexpected error: {err}"
        );
    }

    // count_responseless_attempts tests --------------------------

    #[test]
    fn responseless_error_without_diagnostics_does_not_increment_counters() {
        crate::test_support::prepare_python();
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

    #[test]
    fn responseless_error_surfaces_transport_error_not_runtime_error() {
        crate::test_support::prepare_python();
        Python::with_gil(|py| {
            let error = CosmosError::builder()
                .with_status(CosmosStatus::new(
                    azure_core::http::StatusCode::RequestTimeout,
                ))
                .with_message("end-to-end operation timeout exceeded (5s)")
                .build();

            let py_error = tuple_from_result(py, Err(error)).unwrap_err();

            assert!(
                py_error.is_instance_of::<_DriverTransportError>(py),
                "response-less CosmosError must raise _DriverTransportError"
            );
        });
    }

    #[test]
    fn client_operation_timeout_requires_exact_status_without_message_matching() {
        crate::test_support::prepare_python();
        Python::with_gil(|py| {
            let timeout = CosmosStatus::new(azure_core::http::StatusCode::RequestTimeout)
                .with_sub_status(status_codes::substatus::CLIENT_OPERATION_TIMEOUT.value());
            for status in [
                timeout,
                CosmosStatus::new(azure_core::http::StatusCode::RequestTimeout),
                CosmosStatus::new(azure_core::http::StatusCode::RequestTimeout)
                    .with_sub_status(status_codes::substatus::TRANSIT_TIMEOUT.value()),
                CosmosStatus::new(azure_core::http::StatusCode::ServiceUnavailable)
                    .with_sub_status(status_codes::substatus::CLIENT_OPERATION_TIMEOUT.value()),
                status_codes::TRANSPORT_CONNECTION_FAILED,
            ] {
                for message in ["opaque detail", "408/20008 ClientOperationTimeout"] {
                    let error = CosmosError::builder()
                        .with_status(status)
                        .with_message(message)
                        .build();
                    for result in [
                        tuple_from_result(py, Err(error.clone())),
                        tuple_from_item_feed_result(py, Err(error.clone())),
                        tuple_from_database_feed_result(py, Err(error.clone())),
                        tuple_from_query_databases_result(py, Err(error.clone())),
                        tuple_from_container_feed_result(py, Err(error.clone())),
                        tuple_from_query_containers_result(py, Err(error.clone())),
                        tuple_from_database_feed_result_with_attempts(py, Err(error.clone())),
                        tuple_from_query_databases_result_with_attempts(py, Err(error.clone())),
                        tuple_from_container_feed_result_with_attempts(py, Err(error.clone())),
                        tuple_from_query_containers_result_with_attempts(py, Err(error.clone())),
                    ] {
                        let error = result.unwrap_err();
                        assert_eq!(
                            error.is_instance_of::<PyTimeoutError>(py),
                            status == timeout
                        );
                        assert_eq!(
                            error.is_instance_of::<_DriverTransportError>(py),
                            status != timeout
                        );
                        assert!(error.to_string().contains(message));
                        if status == timeout {
                            assert!(error
                                .value_bound(py)
                                .to_string()
                                .starts_with("Request timed out: "));
                        }
                    }
                }
            }
        });
    }

    #[tokio::test]
    async fn client_operation_timeout_retains_observed_throttle_status() {
        use azure_data_cosmos_driver::{
            fault_injection::{
                CustomResponseBuilder, FaultInjectionConditionBuilder, FaultInjectionResultBuilder,
                FaultInjectionRuleBuilder,
            },
            in_memory_emulator::{InMemoryEmulatorHttpClient, VirtualAccountConfig, VirtualRegion},
            models::{AccountReference, CosmosOperation, DatabaseReference},
            options::{DriverOptions, EndToEndOperationLatencyPolicy, OperationOptionsBuilder},
        };
        use std::{sync::Arc, time::Duration};

        crate::test_support::prepare_python();
        let url = azure_core::http::Url::parse("https://timeout-cause.emulator.local").unwrap();
        let emulator = Arc::new(InMemoryEmulatorHttpClient::new(
            VirtualAccountConfig::new(vec![VirtualRegion::new("East US", url.clone())]).unwrap(),
        ));
        emulator.store().create_database("sales");
        let rule = Arc::new(
            FaultInjectionRuleBuilder::new(
                "read-throttle",
                FaultInjectionResultBuilder::new()
                    .with_custom_response(
                        CustomResponseBuilder::new(azure_core::http::StatusCode::TooManyRequests)
                            .with_sub_status(3200)
                            .build(),
                    )
                    .with_delay(Duration::from_millis(100))
                    .with_probability(1.0)
                    .build(),
            )
            .with_condition(
                FaultInjectionConditionBuilder::new()
                    .with_container_id("sales")
                    .build(),
            )
            .build(),
        );
        let runtime = emulator
            .runtime_builder_with_fault_rules(vec![rule.clone()])
            .build()
            .await
            .unwrap();
        let driver = runtime
            .create_driver(
                DriverOptions::builder(AccountReference::with_account_key(url, "ZW11bGF0b3Ita2V5"))
                    .build(),
            )
            .await
            .unwrap();
        let error = driver
            .execute_singleton_operation(
                CosmosOperation::read_database(DatabaseReference::from_name(
                    driver.account().clone(),
                    "sales".to_string(),
                )),
                OperationOptionsBuilder::new()
                    .with_end_to_end_latency_policy(EndToEndOperationLatencyPolicy::new(
                        Duration::from_secs(1),
                    ))
                    .build(),
            )
            .await
            .unwrap_err();
        assert!(rule.hit_count() >= 2);
        assert_eq!(
            error.status().sub_status(),
            Some(status_codes::substatus::CLIENT_OPERATION_TIMEOUT)
        );
        Python::with_gil(|py| {
            for result in [
                tuple_from_result(py, Err(error.clone())),
                tuple_from_item_feed_result(py, Err(error.clone())),
                tuple_from_database_feed_result(py, Err(error.clone())),
                tuple_from_result_with_attempts(py, Err(error.clone())),
            ] {
                let timeout = result.unwrap_err();
                assert!(timeout.is_instance_of::<PyTimeoutError>(py));
                assert_eq!(
                    timeout
                        .value_bound(py)
                        .getattr("_cosmos_timeout_throttle_status")
                        .unwrap()
                        .extract::<(u16, u32)>()
                        .unwrap(),
                    (429, 3200),
                );
            }
        });
    }

    #[tokio::test]
    async fn client_operation_timeout_preserves_attached_response_and_diagnostics() {
        crate::test_support::prepare_python();
        let (_, _, conflict) = create_read_and_conflict().await;
        let diagnostics = conflict.diagnostics().unwrap();
        let timeout = CosmosStatus::new(azure_core::http::StatusCode::RequestTimeout)
            .with_sub_status(status_codes::substatus::CLIENT_OPERATION_TIMEOUT.value());
        Python::with_gil(|py| {
            let attached = CosmosError::builder()
                .with_status(timeout)
                .with_response(conflict.response().unwrap().clone())
                .build();
            let expected = tuple_from_result(py, Err(conflict.clone())).unwrap();
            assert!(tuple_from_result(py, Err(attached.clone()))
                .unwrap()
                .eq(expected)
                .unwrap());
            let expected_feed = tuple_from_item_feed_result(py, Err(conflict.clone())).unwrap();
            assert!(tuple_from_item_feed_result(py, Err(attached.clone()))
                .unwrap()
                .eq(expected_feed)
                .unwrap());
            for convert in [
                tuple_from_database_feed_result,
                tuple_from_query_databases_result,
                tuple_from_container_feed_result,
                tuple_from_query_containers_result,
            ] {
                let expected = convert(py, Err(conflict.clone())).unwrap();
                assert!(convert(py, Err(attached.clone()))
                    .unwrap()
                    .eq(expected)
                    .unwrap());
            }

            let error = CosmosError::builder()
                .with_status(timeout)
                .with_diagnostics(diagnostics.clone())
                .build();
            let before = ATTEMPT_COUNT.load(Ordering::Relaxed);
            let ordinary = tuple_from_result(py, Err(error.clone())).unwrap_err();
            assert!(!ordinary
                .value_bound(py)
                .hasattr("_cosmos_timeout_throttle_status")
                .unwrap());
            let traced = tuple_from_result_with_attempts(py, Err(error.clone())).unwrap_err();
            let fault = super::tuple_from_result_with_fault_diagnostics(py, Err(error.clone()))
                .unwrap_err();
            let feed = tuple_from_item_feed_result(py, Err(error)).unwrap_err();
            assert!(feed.is_instance_of::<PyTimeoutError>(py));
            assert_eq!(feed.to_string(), ordinary.to_string());
            for (observed, attribute) in [
                (traced, "_cosmos_attempt_payload"),
                (fault, "_cosmos_fault_diagnostics"),
            ] {
                assert!(observed.is_instance_of::<PyTimeoutError>(py));
                assert_eq!(observed.to_string(), ordinary.to_string());
                let payload = observed.value_bound(py).getattr(attribute).unwrap();
                assert_eq!(
                    payload
                        .get_item("request_count")
                        .unwrap()
                        .extract::<usize>()
                        .unwrap(),
                    diagnostics.request_count()
                );
            }
            assert!(
                ATTEMPT_COUNT.load(Ordering::Relaxed)
                    >= before + 4 * diagnostics.request_count() as u64
            );
        });
    }

    /// Run a create that always receives 403/3, so the driver returns its own
    /// 503/20311 error, with the 403/3 service response as the cause.
    async fn write_forbidden_create() -> CosmosError {
        use azure_data_cosmos_driver::{
            fault_injection::{
                FaultInjectionConditionBuilder, FaultInjectionErrorType,
                FaultInjectionResultBuilder, FaultInjectionRuleBuilder,
            },
            in_memory_emulator::{InMemoryEmulatorHttpClient, VirtualAccountConfig, VirtualRegion},
            models::{
                AccountReference, CosmosOperation, ItemReference, PartitionKey,
                PartitionKeyDefinition,
            },
            options::DriverOptions,
        };
        use std::sync::Arc;

        let url = azure_core::http::Url::parse("https://forbidden.emulator.local").unwrap();
        let emulator = Arc::new(InMemoryEmulatorHttpClient::new(
            VirtualAccountConfig::new(vec![VirtualRegion::new("East US", url.clone())]).unwrap(),
        ));
        emulator.store().create_database("sales");
        emulator.store().create_container(
            "sales",
            "orders",
            PartitionKeyDefinition::from("/customerId"),
        );
        let rule = Arc::new(
            FaultInjectionRuleBuilder::new(
                "write-forbidden",
                FaultInjectionResultBuilder::new()
                    .with_error(FaultInjectionErrorType::WriteForbidden)
                    .build(),
            )
            .with_condition(
                FaultInjectionConditionBuilder::new()
                    .with_operation_type("CreateItem".parse().unwrap())
                    .build(),
            )
            .build(),
        );
        let runtime = emulator.runtime_builder().build().await.unwrap();
        let driver = runtime
            .create_driver(
                DriverOptions::builder(AccountReference::with_account_key(url, "ZW11bGF0b3Ita2V5"))
                    .with_fault_injection_rules(vec![rule])
                    .unwrap()
                    .build(),
            )
            .await
            .unwrap();
        let container = driver
            .resolve_container("sales", "orders", Default::default())
            .await
            .unwrap();
        let create = CosmosOperation::create_item(ItemReference::from_name(
            &container,
            PartitionKey::from("customer-17"),
            "order-17",
        ))
        .with_body(br#"{"id":"order-17","customerId":"customer-17"}"#.to_vec());
        driver
            .execute_singleton_operation(create, Default::default())
            .await
            .unwrap_err()
    }

    #[tokio::test]
    async fn synthetic_terminal_errors_surface_as_http_errors_with_wire_headers() {
        crate::test_support::prepare_python();
        let error = write_forbidden_create().await;
        assert_eq!(error.status(), status_codes::CLIENT_WRITE_FORBIDDEN);
        assert!(error.response().is_none());
        let (_, _, conflict) = create_read_and_conflict().await;
        // A 503/20311 error whose cause is not a 403/3 service response stays a transport error.
        let mismatched = CosmosError::builder()
            .with_status(status_codes::CLIENT_WRITE_FORBIDDEN)
            .with_source(conflict)
            .build();
        Python::with_gil(|py| {
            for feed in [false, true] {
                let convert = |error| {
                    if feed {
                        tuple_from_item_feed_result(py, Err(error))
                    } else {
                        tuple_from_result(py, Err(error))
                    }
                };
                let tuple = convert(error.clone()).unwrap();
                assert_eq!(tuple.get_item(0).unwrap().extract::<i64>().unwrap(), 503);
                assert_eq!(tuple.get_item(1).unwrap().extract::<i64>().unwrap(), 20311);
                let headers = tuple.get_item(2).unwrap();
                let header =
                    |name: &str| headers.get_item(name).unwrap().extract::<String>().unwrap();
                assert_eq!(header("x-ms-substatus"), "20311");
                // Every other header comes from the wire 403/3 response.
                let wire = super::synthetic_terminal_error_response(&error).unwrap();
                let wire = response_headers_dict(py, wire.headers()).unwrap();
                assert_eq!(
                    wire.get_item("x-ms-substatus")
                        .unwrap()
                        .unwrap()
                        .extract::<String>()
                        .unwrap(),
                    "3"
                );
                for (name, value) in wire.iter() {
                    let name = name.extract::<String>().unwrap();
                    if name != "x-ms-substatus" {
                        assert!(headers.get_item(&name).unwrap().eq(value).unwrap());
                    }
                }
                let body = tuple.get_item(3).unwrap().extract::<Vec<u8>>().unwrap();
                assert!(String::from_utf8(body)
                    .unwrap()
                    .contains("no eligible write region"));

                let other = convert(mismatched.clone()).unwrap_err();
                assert!(other.is_instance_of::<_DriverTransportError>(py));
            }
        });
    }

    #[test]
    fn local_validation_and_precondition_errors_retain_status_and_message() {
        crate::test_support::prepare_python();
        Python::with_gil(|py| {
            for status in [
                status_codes::CLIENT_BAD_REQUEST,
                status_codes::SERIALIZATION_REQUEST_BODY_INVALID,
                CosmosStatus::new(azure_core::http::StatusCode::PreconditionFailed),
            ] {
                let error = CosmosError::builder()
                    .with_status(status)
                    .with_message("local patch rejected")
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
                assert!(body["message"]
                    .as_str()
                    .unwrap()
                    .contains("local patch rejected"));
                let headers = tuple.get_item(2).unwrap();
                let headers = headers.downcast::<PyDict>().unwrap();
                assert!(!headers.contains("etag").unwrap());
                assert!(!headers.contains("x-ms-request-charge").unwrap());
                assert!(!headers.contains("x-ms-activity-id").unwrap());
            }
        });
    }

    #[test]
    fn responseless_feed_bad_requests_preserve_http_status_and_message() {
        crate::test_support::prepare_python();
        Python::with_gil(|py| {
            for message in [
                "ReadConsistencyStrategy::GlobalStrong is only valid against accounts whose \
                 default consistency level is Strong",
                "opaque detail, not used for classification",
            ] {
                let error = CosmosError::builder()
                    .with_status(status_codes::CLIENT_BAD_REQUEST)
                    .with_message(message)
                    .build();
                let expected = tuple_from_result(py, Err(error.clone())).unwrap();
                for convert in [
                    tuple_from_item_feed_result,
                    tuple_from_database_feed_result,
                    tuple_from_query_databases_result,
                    tuple_from_container_feed_result,
                    tuple_from_query_containers_result,
                ] {
                    let response = convert(py, Err(error.clone())).unwrap();
                    assert!(response.eq(&expected).unwrap());
                    assert_eq!(response.get_item(0).unwrap().extract::<u16>().unwrap(), 400);
                }
            }
        });
    }

    #[test]
    fn feed_partition_key_with_too_many_values_keeps_status_and_sub_status() {
        crate::test_support::prepare_python();
        Python::with_gil(|py| {
            let error = CosmosError::builder()
                .with_status(status_codes::CLIENT_PARTITION_KEY_TOO_MANY_COMPONENTS)
                .with_message("Partition key supplies more components than the container declares")
                .build();
            let expected = tuple_from_result(py, Err(error.clone())).unwrap();
            let response = tuple_from_item_feed_result(py, Err(error)).unwrap();
            assert!(response.eq(&expected).unwrap());
            assert_eq!(response.get_item(0).unwrap().extract::<u16>().unwrap(), 400);
            assert_eq!(response.get_item(1).unwrap().extract::<u32>().unwrap(), 20101);
        });
    }

    #[test]
    fn specialized_feed_bad_requests_remain_validation_errors() {
        crate::test_support::prepare_python();
        Python::with_gil(|py| {
            for status in [
                status_codes::CLIENT_OPAQUE_TOKEN_INVALID_FOR_CROSS_PARTITION_QUERY,
                status_codes::CLIENT_BUFFERED_QUERY_REQUIRES_FINITE_WINDOW,
                status_codes::TRANSPORT_CONNECTION_FAILED,
            ] {
                let error = CosmosError::builder()
                    .with_status(status)
                    .with_message("opaque detail, not used for classification")
                    .build();
                for convert in [
                    tuple_from_item_feed_result,
                    tuple_from_database_feed_result,
                    tuple_from_query_databases_result,
                    tuple_from_container_feed_result,
                    tuple_from_query_containers_result,
                ] {
                    let converted = convert(py, Err(error.clone())).unwrap_err();
                    let invalid = status.status_code() == azure_core::http::StatusCode::BadRequest;
                    assert_eq!(converted.is_instance_of::<PyValueError>(py), invalid);
                    assert_eq!(
                        converted.is_instance_of::<_DriverTransportError>(py),
                        !invalid
                    );
                    assert!(converted.to_string().contains("opaque detail"));
                }
            }
        });
    }

    #[tokio::test]
    async fn feed_validation_preserves_service_responses_and_attempt_diagnostics() {
        crate::test_support::prepare_python();
        let (_, _, conflict) = create_read_and_conflict().await;
        Python::with_gil(|py| {
            let attached = CosmosError::builder()
                .with_status(status_codes::CLIENT_BUFFERED_QUERY_REQUIRES_FINITE_WINDOW)
                .with_response(conflict.response().unwrap().clone())
                .build();
            let expected = tuple_from_item_feed_result(py, Err(conflict.clone())).unwrap();
            assert!(tuple_from_item_feed_result(py, Err(attached))
                .unwrap()
                .eq(expected)
                .unwrap());
            let diagnostics = conflict.diagnostics().unwrap();
            let invalid = CosmosError::builder()
                .with_status(status_codes::CLIENT_BUFFERED_QUERY_REQUIRES_FINITE_WINDOW)
                .with_diagnostics(diagnostics.clone())
                .with_message("finite window required")
                .build();
            let error =
                tuple_from_database_feed_result_with_attempts(py, Err(invalid)).unwrap_err();
            assert!(error.is_instance_of::<PyValueError>(py));
            let payload = error
                .value_bound(py)
                .getattr("_cosmos_attempt_payload")
                .unwrap();
            assert_eq!(
                payload
                    .get_item("request_count")
                    .unwrap()
                    .extract::<usize>()
                    .unwrap(),
                diagnostics.request_count()
            );
            let bad_request = CosmosError::builder()
                .with_status(status_codes::CLIENT_BAD_REQUEST)
                .with_diagnostics(diagnostics.clone())
                .with_message("account consistency rejected")
                .build();
            let expected = tuple_from_result_with_attempts(py, Err(bad_request.clone())).unwrap();
            for convert in [
                tuple_from_database_feed_result_with_attempts,
                tuple_from_query_databases_result_with_attempts,
                tuple_from_container_feed_result_with_attempts,
                tuple_from_query_containers_result_with_attempts,
            ] {
                let envelope = convert(py, Err(bad_request.clone())).unwrap();
                assert!(envelope
                    .get_item(0)
                    .unwrap()
                    .eq(expected.get_item(0).unwrap())
                    .unwrap());
                let payload = envelope.get_item(1).unwrap();
                let expected_payload = expected.get_item(1).unwrap();
                for field in [
                    "request_count",
                    "retained_request_count",
                    "request_charge",
                    "status_code",
                    "sub_status_code",
                    "complete",
                    "incomplete_reasons",
                ] {
                    assert!(payload
                        .get_item(field)
                        .unwrap()
                        .eq(expected_payload.get_item(field).unwrap())
                        .unwrap());
                }
            }
        });
    }

    #[test]
    fn responseless_feed_error_surfaces_transport_error_not_runtime_error() {
        crate::test_support::prepare_python();
        Python::with_gil(|py| {
            let error = CosmosError::builder()
                .with_status(CosmosStatus::new(
                    azure_core::http::StatusCode::RequestTimeout,
                ))
                .with_message("end-to-end operation timeout exceeded (5s)")
                .build();

            let py_error = tuple_from_item_feed_result(py, Err(error)).unwrap_err();

            assert!(
                py_error.is_instance_of::<_DriverTransportError>(py),
                "response-less feed CosmosError must raise _DriverTransportError"
            );
        });
    }

    #[test]
    fn responseless_errors_use_customer_descriptions_and_preserve_details() {
        crate::test_support::prepare_python();
        Python::with_gil(|py| {
            let error = CosmosError::builder()
                .with_status(status_codes::TRANSPORT_CONNECTION_FAILED)
                .with_message("connection closed")
                .build();
            for (result, description) in [
                (tuple_from_result(py, Err(error.clone())), "Request failed"),
                (
                    tuple_from_item_feed_result(py, Err(error.clone())),
                    "Item feed request failed",
                ),
                (
                    tuple_from_database_feed_result(py, Err(error.clone())),
                    "Listing databases failed",
                ),
                (
                    tuple_from_query_databases_result(py, Err(error.clone())),
                    "Querying databases failed",
                ),
                (
                    tuple_from_container_feed_result(py, Err(error.clone())),
                    "Listing containers failed",
                ),
                (
                    tuple_from_query_containers_result(py, Err(error.clone())),
                    "Querying containers failed",
                ),
                (
                    tuple_from_partition_key_ranges_result(py, Err(error.clone())),
                    "Reading feed ranges failed",
                ),
                (
                    super::tuple_from_feed_range_from_partition_key_result(
                        py,
                        Err(super::FeedRangeFromPartitionKeyError::Cosmos(error.clone())),
                    ),
                    "Resolving the feed range for the partition key failed",
                ),
                (
                    super::tuple_from_offer_feed_result(py, Err(error.clone())),
                    "Throughput lookup failed",
                ),
            ] {
                let observed = result.unwrap_err();
                assert!(observed.is_instance_of::<_DriverTransportError>(py));
                assert_eq!(
                    observed.value_bound(py).to_string(),
                    format!("{description}: {error}")
                );
            }
        });
    }

    #[test]
    fn responseless_database_feed_error_surfaces_transport_error() {
        crate::test_support::prepare_python();
        Python::with_gil(|py| {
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
}
