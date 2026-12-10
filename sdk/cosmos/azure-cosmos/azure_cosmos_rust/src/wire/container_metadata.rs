// Copyright (c) Microsoft Corporation. All rights reserved.
// Licensed under the MIT License.

//! Looks up the container details that an item operation needs, such as the
//! partition key paths of the "orders" container.
//!
//! Success returns `(resource_id, partition_key_paths, kind, system_key)`.
//! If the binding converts a driver error to a response tuple, `_DriverResponseError`
//! carries it in `args[0]`. Other failures need not have a response tuple.
//! For example, an expired operation timeout raises `TimeoutError`, and an
//! exception from the Python credential is passed back unchanged.

use pyo3::exceptions::PyRuntimeError;
use pyo3::prelude::*;
use pyo3::types::PyTuple;

use super::deadline::{parse_remaining_timeout, with_operation_timeout};
use super::driver_runner::{async_task_error, block_on_with_signals};
use super::errors::{_DriverResponseError, catch_operation_panic};
use super::request::{build_operation_options, parse_container_link};
use super::response::tuple_from_result;
use super::AbortOnDrop;
use crate::runtime::require_runtime_context;
use azure_data_cosmos_driver::options::{EndToEndOperationLatencyPolicy, OperationOptions};
use azure_data_cosmos_driver::{
    driver::CosmosDriver,
    error::CosmosError,
    models::{ContainerReference, PartitionKeyKind},
};
use std::{sync::Arc, time::Duration};

/// Turns the lookup result into the 4-field tuple, or into a Python error.
fn metadata_result<'py>(
    py: Python<'py>,
    result: Result<ContainerReference, CosmosError>,
    include_attempts: bool,
) -> PyResult<Bound<'py, PyTuple>> {
    match result {
        Ok(container) => {
            let definition = container.partition_key_definition();
            let kind = match definition.kind() {
                PartitionKeyKind::Hash => "Hash",
                PartitionKeyKind::MultiHash => "MultiHash",
                PartitionKeyKind::Range => "Range",
                _ => return Err(PyRuntimeError::new_err("Unsupported partition-key kind")),
            };
            let paths = PyTuple::new_bound(py, definition.paths().iter().map(|path| path.as_ref()));
            // The driver does not keep systemKey. None means unknown, not false.
            Ok(PyTuple::new_bound(
                py,
                [
                    container.rid().into_py(py),
                    paths.into_any().unbind(),
                    kind.into_py(py),
                    py.None(),
                ],
            ))
        }
        Err(error) if include_attempts => Err(metadata_error_with_attempts(py, error)),
        Err(error) => Err(metadata_error(py, error)),
    }
}

/// Turns a failed container lookup into `_DriverResponseError`. If the error has
/// no response, returns the same Python error that other operations raise.
pub(crate) fn metadata_error(py: Python<'_>, error: CosmosError) -> PyErr {
    match tuple_from_result(py, Err(error)) {
        Ok(response) => _DriverResponseError::new_err((response.unbind(),)),
        Err(error) => error,
    }
}

/// Same as `metadata_error`, and also attaches attempt diagnostics. They are
/// marked incomplete because the lookup's diagnostics may not cover every request.
pub(super) fn metadata_error_with_attempts(py: Python<'_>, error: CosmosError) -> PyErr {
    let diagnostics = error.diagnostics();
    super::response::with_error_attempt_diagnostics(
        py,
        metadata_error(py, error),
        diagnostics,
        super::response::AttemptCoverage::Incomplete("metadata_diagnostics_unavailable"),
    )
}

/// Turns a failed driver setup into a Python error and attaches the diagnostics
/// the driver kept. These cover only one account read. For example, if the main
/// endpoint and its backup endpoints all fail, only the main endpoint's requests
/// are described. So the diagnostics are always marked incomplete.
pub(crate) fn driver_setup_error(py: Python<'_>, error: CosmosError) -> PyErr {
    let diagnostics = error.diagnostics();
    super::response::with_error_attempt_diagnostics(
        py,
        metadata_error(py, error),
        diagnostics,
        super::response::AttemptCoverage::Incomplete("setup_diagnostics_partial"),
    )
}

/// Reads the inputs shared by the sync and async lookups.
fn prepare_lookup(
    driver_handle: &crate::runtime::DriverHandle,
    container_link: &str,
    timeout_seconds: Option<f64>,
) -> PyResult<(
    Option<Duration>,
    Arc<CosmosDriver>,
    String,
    String,
    OperationOptions,
)> {
    let timeout = parse_remaining_timeout(timeout_seconds)?;
    let options = build_operation_options(
        None,
        None,
        timeout.map(EndToEndOperationLatencyPolicy::new),
        None,
        None,
        None,
        None,
        Default::default(),
    );
    let driver = driver_handle.driver();
    let (database_name, container_name) = parse_container_link(container_link)?;
    Ok((timeout, driver, database_name, container_name, options))
}

/// Looks up a container and returns its 4-field details tuple.
pub(crate) fn run_get_container_metadata_operation<'py>(
    py: Python<'py>,
    driver_handle: &crate::runtime::DriverHandle,
    container_link: &str,
    timeout_seconds: Option<f64>,
    include_attempts: bool,
) -> PyResult<Bound<'py, PyTuple>> {
    let (timeout, driver, database_name, container_name, options) =
        prepare_lookup(driver_handle, container_link, timeout_seconds)?;
    let runtime_ctx = require_runtime_context("get_container_metadata")?;
    let result = catch_operation_panic(|| {
        block_on_with_signals(
            py,
            runtime_ctx.tokio_rt,
            with_operation_timeout(
                timeout,
                driver.resolve_container(&database_name, &container_name, options),
            ),
        )
    })??;
    catch_operation_panic(|| metadata_result(py, result, include_attempts))
}

/// Async form of `run_get_container_metadata_operation`. Returns an awaitable
/// that gives the same result.
pub(crate) fn run_get_container_metadata_operation_async<'py>(
    py: Python<'py>,
    driver_handle: &crate::runtime::DriverHandle,
    container_link: &str,
    timeout_seconds: Option<f64>,
    include_attempts: bool,
) -> PyResult<Bound<'py, PyAny>> {
    let (timeout, driver, database_name, container_name, options) =
        prepare_lookup(driver_handle, container_link, timeout_seconds)?;
    let runtime_ctx = require_runtime_context("get_container_metadata_async")?;
    let operation = async move {
        driver
            .resolve_container(&database_name, &container_name, options)
            .await
    };
    let join = runtime_ctx
        .tokio_rt
        .spawn(with_operation_timeout(timeout, operation));
    let abort_guard = AbortOnDrop(join.abort_handle());

    pyo3_async_runtimes::tokio::future_into_py(py, async move {
        let _abort_guard = abort_guard;
        let result = join.await.map_err(async_task_error)??;
        Python::with_gil(|py| {
            catch_operation_panic(|| metadata_result(py, result, include_attempts))
                .map(|tuple| tuple.into_any().unbind())
        })
    })
}

#[cfg(test)]
mod tests {
    use super::*;
    use azure_core::http::Url;
    use azure_data_cosmos_driver::{
        in_memory_emulator::{
            ContainerConfig, InMemoryEmulatorHttpClient, VirtualAccountConfig, VirtualRegion,
        },
        models::{AccountReference, PartitionKeyDefinition},
        options::DriverOptions,
    };
    use std::sync::Arc;

    #[tokio::test]
    async fn metadata_success_is_a_typed_tuple_and_missing_container_is_an_error() {
        crate::test_support::prepare_python();
        let url = Url::parse("https://metadata.emulator.local").unwrap();
        let config =
            VirtualAccountConfig::new(vec![VirtualRegion::new("East US", url.clone())]).unwrap();
        let emulator = Arc::new(InMemoryEmulatorHttpClient::new(config));
        emulator.store().create_database("db");
        for (name, definition) in [
            ("hash", r#"{"paths":["/pk"],"kind":"Hash","version":2}"#),
            (
                "single-hpk",
                r#"{"paths":["/pk"],"kind":"MultiHash","version":2}"#,
            ),
            (
                "hpk",
                r#"{"paths":["/tenant","/id"],"kind":"MultiHash","version":2}"#,
            ),
        ] {
            let definition: PartitionKeyDefinition = serde_json::from_str(definition).unwrap();
            emulator.store().create_container_with_config(
                "db",
                name,
                definition,
                ContainerConfig::new()
                    .with_partition_count(1)
                    .build()
                    .unwrap(),
            );
        }
        let runtime = emulator.runtime_builder().build().await.unwrap();
        let driver = runtime
            .create_driver(
                DriverOptions::builder(AccountReference::with_account_key(url, "ZW11bGF0b3Ita2V5"))
                    .build(),
            )
            .await
            .unwrap();
        for (name, paths, kind) in [
            ("hash", vec!["/pk"], "Hash"),
            ("single-hpk", vec!["/pk"], "MultiHash"),
            ("hpk", vec!["/tenant", "/id"], "MultiHash"),
        ] {
            for _ in 0..2 {
                let container = driver
                    .resolve_container("db", name, Default::default())
                    .await
                    .unwrap();
                let rid = container.rid().to_owned();
                Python::with_gil(|py| {
                    let result = metadata_result(py, Ok(container), false).unwrap();
                    assert_eq!(result.len(), 4);
                    assert_eq!(
                        result.get_item(0).unwrap().extract::<String>().unwrap(),
                        rid
                    );
                    assert!(result.get_item(1).unwrap().is_instance_of::<PyTuple>());
                    assert_eq!(
                        result
                            .get_item(1)
                            .unwrap()
                            .extract::<Vec<String>>()
                            .unwrap(),
                        paths
                    );
                    assert_eq!(
                        result.get_item(2).unwrap().extract::<String>().unwrap(),
                        kind
                    );
                    assert!(result.get_item(3).unwrap().is_none());
                });
            }
        }
        let missing = driver
            .resolve_container("db", "missing", Default::default())
            .await;
        Python::with_gil(|py| {
            let error = metadata_result(py, missing, false).unwrap_err();
            assert!(error.is_instance_of::<_DriverResponseError>(py));
            let response = error
                .value_bound(py)
                .getattr("args")
                .unwrap()
                .get_item(0)
                .unwrap();
            assert_eq!(response.len().unwrap(), 5);
            assert_eq!(response.get_item(0).unwrap().extract::<u16>().unwrap(), 404);
            assert!(!response
                .get_item(3)
                .unwrap()
                .extract::<Vec<u8>>()
                .unwrap()
                .is_empty());
            assert!(!error
                .value_bound(py)
                .hasattr("_cosmos_attempt_payload")
                .unwrap());
        });
        // A traced lookup and a driver setup both attach a payload marked incomplete.
        for (setup, reason) in [
            (false, "metadata_diagnostics_unavailable"),
            (true, "setup_diagnostics_partial"),
        ] {
            let missing = driver
                .resolve_container("db", "missing", Default::default())
                .await
                .err()
                .expect("the container does not exist");
            Python::with_gil(|py| {
                let error = if setup {
                    driver_setup_error(py, missing)
                } else {
                    metadata_result(py, Err(missing), true).unwrap_err()
                };
                assert!(error.is_instance_of::<_DriverResponseError>(py));
                let payload = error
                    .value_bound(py)
                    .getattr("_cosmos_attempt_payload")
                    .unwrap();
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
                    vec![reason]
                );
                assert!(
                    payload
                        .get_item("request_count")
                        .unwrap()
                        .extract::<u64>()
                        .unwrap()
                        >= 1
                );
            });
        }
    }
}
