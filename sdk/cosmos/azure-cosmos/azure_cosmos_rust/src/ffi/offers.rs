// Copyright (c) Microsoft Corporation. All rights reserved.
// Licensed under the MIT License.

//! Functions that read or replace throughput.
//!
//! The throughput of a database or container is stored in an offer record.
//! Offers belong to the account, so these functions need no container link or
//! partition key. The SDK's Python code builds the query or the new offer body
//! before calling them.

use super::*;

/// Find offers with the query in `body_bytes`.
/// Every result page is read and combined, so the response body is one
/// `{"Offers": [...]}` list. The query headers `Content-Type` and
/// `x-ms-documentdb-isquery` are added if the request does not already have them.
#[pyfunction]
#[pyo3(signature = (driver_handle, prepared, *, timeout_seconds=None))]
pub(crate) fn get_throughput<'py>(
    py: Python<'py>,
    driver_handle: &Bound<'_, PyAny>,
    prepared: &Bound<'py, PyAny>,
    timeout_seconds: Option<f64>,
) -> PyResult<Bound<'py, PyTuple>> {
    super::validate_prepared_operation(prepared, "get_throughput")?;
    let (request_settings, body_bytes) = extract_account_body_inputs(prepared)?;
    run_get_throughput_operation(
        py,
        &*driver_handle.extract::<PyRef<'_, crate::runtime::DriverHandle>>()?,
        request_settings,
        body_bytes,
        "get_throughput",
        timeout_seconds,
    )
}

/// Replace the offer whose resource id is in `target_id` with the
/// offer in `body_bytes`. The response body is the updated offer
/// record, not an `Offers` list. The updated record is always requested, even if
/// the request settings ask for no response content.
#[pyfunction]
#[pyo3(signature = (driver_handle, prepared, *, timeout_seconds=None))]
pub(crate) fn replace_throughput<'py>(
    py: Python<'py>,
    driver_handle: &Bound<'_, PyAny>,
    prepared: &Bound<'py, PyAny>,
    timeout_seconds: Option<f64>,
) -> PyResult<Bound<'py, PyTuple>> {
    super::validate_prepared_operation(prepared, "replace_throughput")?;
    let OfferReplaceInputs {
        request_settings,
        offer_id,
        body_bytes,
    } = extract_replace_throughput_inputs(prepared)?;
    run_offer_operation(
        py,
        &*driver_handle.extract::<PyRef<'_, crate::runtime::DriverHandle>>()?,
        request_settings,
        offer_id,
        Some(body_bytes),
        "replace_throughput",
        timeout_seconds,
    )
}

/// Async form of `get_throughput`. Returns an awaitable that gives the same result.
#[pyfunction]
#[pyo3(signature = (driver_handle, prepared, *, timeout_seconds=None))]
pub(crate) fn get_throughput_async<'py>(
    py: Python<'py>,
    driver_handle: &Bound<'_, PyAny>,
    prepared: &Bound<'py, PyAny>,
    timeout_seconds: Option<f64>,
) -> PyResult<Bound<'py, PyAny>> {
    super::validate_prepared_operation(prepared, "get_throughput")?;
    let (request_settings, body_bytes) = extract_account_body_inputs(prepared)?;
    run_get_throughput_operation_async(
        py,
        &*driver_handle.extract::<PyRef<'_, crate::runtime::DriverHandle>>()?,
        request_settings,
        body_bytes,
        "get_throughput_async",
        timeout_seconds,
    )
}

/// Async form of `replace_throughput`. Returns an awaitable that gives the same result.
#[pyfunction]
#[pyo3(signature = (driver_handle, prepared, *, timeout_seconds=None))]
pub(crate) fn replace_throughput_async<'py>(
    py: Python<'py>,
    driver_handle: &Bound<'_, PyAny>,
    prepared: &Bound<'py, PyAny>,
    timeout_seconds: Option<f64>,
) -> PyResult<Bound<'py, PyAny>> {
    super::validate_prepared_operation(prepared, "replace_throughput")?;
    let OfferReplaceInputs {
        request_settings,
        offer_id,
        body_bytes,
    } = extract_replace_throughput_inputs(prepared)?;
    run_offer_operation_async(
        py,
        &*driver_handle.extract::<PyRef<'_, crate::runtime::DriverHandle>>()?,
        request_settings,
        offer_id,
        Some(body_bytes),
        "replace_throughput_async",
        timeout_seconds,
    )
}

#[pyfunction]
#[pyo3(signature = (driver_handle, prepared, *, timeout_seconds=None))]
pub(crate) fn read_offer<'py>(
    py: Python<'py>,
    driver_handle: &Bound<'_, PyAny>,
    prepared: &Bound<'py, PyAny>,
    timeout_seconds: Option<f64>,
) -> PyResult<Bound<'py, PyTuple>> {
    validate_prepared_operation(prepared, "read_offer")?;
    run_offer_operation(
        py,
        &*driver_handle.extract::<PyRef<'_, crate::runtime::DriverHandle>>()?,
        extract_settings(prepared)?,
        extract_required_target_id(prepared, "read_offer requires an offer id")?,
        None,
        "read_offer",
        timeout_seconds,
    )
}

#[pyfunction]
#[pyo3(signature = (driver_handle, prepared, *, timeout_seconds=None))]
pub(crate) fn read_offer_async<'py>(
    py: Python<'py>,
    driver_handle: &Bound<'_, PyAny>,
    prepared: &Bound<'py, PyAny>,
    timeout_seconds: Option<f64>,
) -> PyResult<Bound<'py, PyAny>> {
    validate_prepared_operation(prepared, "read_offer")?;
    run_offer_operation_async(
        py,
        &*driver_handle.extract::<PyRef<'_, crate::runtime::DriverHandle>>()?,
        extract_settings(prepared)?,
        extract_required_target_id(prepared, "read_offer requires an offer id")?,
        None,
        "read_offer_async",
        timeout_seconds,
    )
}

#[cfg(test)]
mod tests {
    use super::*;
    use azure_core::http::headers::HeaderName;
    use pyo3::exceptions::PyTypeError;

    fn prepared_offer(py: Python<'_>) -> Bound<'_, PyAny> {
        let helper = PyModule::from_code(
            py,
            cr#"
class OfferRequest:
    protocol_version = 4
    op = "get_throughput"
    headers = {"x-app": "retained"}
    body_bytes = b'{"query":"SELECT * FROM c"}'
    target_id = "offer-rid"

    @property
    def container_link(self):
        raise AssertionError("offer extraction must not read container_link")

    @property
    def partition_key(self):
        raise AssertionError("offer extraction must not read partition_key")
"#,
            c"offer_input_test.py",
            c"offer_input_test",
        )
        .unwrap();
        let prepared = helper.getattr("OfferRequest").unwrap().call0().unwrap();
        prepared
            .setattr("settings", crate::wire::settings::test_settings(py))
            .unwrap();
        prepared
    }

    #[test]
    fn account_scoped_offer_inputs_preserve_settings_body_and_replacement_id() {
        pyo3::Python::initialize();
        Python::attach(|py| {
            let prepared = prepared_offer(py);
            let (request_settings, body) = extract_account_body_inputs(&prepared).unwrap();
            assert_eq!(body, br#"{"query":"SELECT * FROM c"}"#);
            assert_eq!(
                request_settings.custom_headers[&HeaderName::from_static("x-app")].as_str(),
                "retained",
            );
            let OfferReplaceInputs {
                offer_id: id,
                body_bytes: replacement,
                ..
            } = extract_replace_throughput_inputs(&prepared).unwrap();
            assert_eq!(id, "offer-rid");
            assert_eq!(replacement, body);
        });
    }

    #[test]
    fn offer_exports_ignore_item_routing_before_validating_the_driver_handle() {
        pyo3::Python::initialize();
        Python::attach(|py| {
            let exports = PyModule::new(py, "offer_input_exports").unwrap();
            crate::_rust(&exports).unwrap();
            for operation in ["get_throughput", "replace_throughput"] {
                for suffix in ["", "_async"] {
                    let prepared = prepared_offer(py);
                    prepared.setattr("op", operation).unwrap();
                    let name = format!("{operation}{suffix}");
                    let error = exports
                        .getattr(name.as_str())
                        .unwrap()
                        .call1((py.None(), prepared))
                        .unwrap_err();
                    assert!(error.is_instance_of::<PyTypeError>(py), "{name}: {error}");
                    assert!(
                        error.to_string().contains("_DriverHandle"),
                        "{name}: {error}"
                    );
                }
            }
        });
    }

    #[test]
    fn offer_extraction_still_rejects_invalid_required_inputs() {
        pyo3::Python::initialize();
        Python::attach(|py| {
            let prepared = prepared_offer(py);
            prepared.setattr("protocol_version", 0).unwrap();
            assert!(extract_account_body_inputs(&prepared)
                .err()
                .unwrap()
                .is_instance_of::<PyValueError>(py));

            let prepared = prepared_offer(py);
            prepared
                .getattr("settings")
                .unwrap()
                .setattr("protocol_version", 0)
                .unwrap();
            assert!(extract_account_body_inputs(&prepared)
                .err()
                .unwrap()
                .is_instance_of::<PyValueError>(py));

            let prepared = prepared_offer(py);
            prepared.setattr("body_bytes", "not bytes").unwrap();
            assert!(extract_account_body_inputs(&prepared)
                .err()
                .unwrap()
                .is_instance_of::<PyTypeError>(py));

            let prepared = prepared_offer(py);
            prepared.setattr("target_id", py.None()).unwrap();
            assert!(extract_replace_throughput_inputs(&prepared)
                .err()
                .unwrap()
                .is_instance_of::<PyValueError>(py));
        });
    }
}
