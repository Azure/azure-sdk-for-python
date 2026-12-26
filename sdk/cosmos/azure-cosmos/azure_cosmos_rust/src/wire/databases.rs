// Copyright (c) Microsoft Corporation. All rights reserved.
// Licensed under the MIT License.

//! Database operations: create, read, delete, list, and query databases.
//!
//! These calls need only a database name. They do not look up a container or
//! use a partition key. List and query return one page at a time.

use std::{future::Future, sync::Arc, time::Duration};

use pyo3::prelude::*;
use pyo3::types::PyTuple;

use azure_data_cosmos_driver::{
    driver::CosmosDriver,
    error::CosmosError,
    models::{CosmosOperation, CosmosResponse, DatabaseReference},
    options::ContentResponseOnWrite,
};

use super::deadline::{parse_remaining_timeout, with_page_timeout, with_timeout_error};
use super::driver_runner::{run_driver_operation_async, run_driver_operation_sync};
use super::request::RequestHeadersAndOptions;
use super::response::{
    tuple_from_database_feed_result, tuple_from_query_databases_result, tuple_from_result,
};

/// Create a database. Used by `CosmosClient.create_database`.
pub(crate) fn run_create_database_operation<'py>(
    py: Python<'py>,
    driver_handle: &crate::runtime::DriverHandle,
    request_settings: RequestHeadersAndOptions,
    body_bytes: Vec<u8>,
    operation_name: &str,
    timeout_seconds: Option<f64>,
) -> PyResult<Bound<'py, PyTuple>> {
    let timeout = parse_remaining_timeout(timeout_seconds)?;
    run_driver_operation_sync(
        py,
        driver_handle,
        operation_name,
        move |driver| {
            with_timeout_error(
                timeout,
                run_create_database_future(driver, request_settings, body_bytes),
                "Database creation timed out",
            )
        },
        |py, result| tuple_from_result(py, result?),
    )
}

/// Async form of `run_create_database_operation`. Returns an awaitable that
/// gives the same result.
pub(crate) fn run_create_database_operation_async<'py>(
    py: Python<'py>,
    driver_handle: &crate::runtime::DriverHandle,
    request_settings: RequestHeadersAndOptions,
    body_bytes: Vec<u8>,
    operation_name: &str,
    timeout_seconds: Option<f64>,
) -> PyResult<Bound<'py, PyAny>> {
    let timeout = parse_remaining_timeout(timeout_seconds)?;
    run_driver_operation_async(
        py,
        driver_handle,
        operation_name,
        move |driver| {
            with_timeout_error(
                timeout,
                run_create_database_future(driver, request_settings, body_bytes),
                "Database creation timed out",
            )
        },
        |py, result| tuple_from_result(py, result?),
    )
}

/// Read a database. Used by `DatabaseProxy.read`.
pub(crate) fn run_read_database_operation<'py>(
    py: Python<'py>,
    driver_handle: &crate::runtime::DriverHandle,
    request_settings: RequestHeadersAndOptions,
    database_id: String,
    operation_name: &str,
    timeout_seconds: Option<f64>,
) -> PyResult<Bound<'py, PyTuple>> {
    let timeout = parse_remaining_timeout(timeout_seconds)?;
    run_driver_operation_sync(
        py,
        driver_handle,
        operation_name,
        move |driver| {
            with_timeout_error(
                timeout,
                run_read_database_future(driver, request_settings, database_id),
                "Database read timed out",
            )
        },
        |py, result| tuple_from_result(py, result?),
    )
}

/// Async form of `run_read_database_operation`. Returns an awaitable that
/// gives the same result.
pub(crate) fn run_read_database_operation_async<'py>(
    py: Python<'py>,
    driver_handle: &crate::runtime::DriverHandle,
    request_settings: RequestHeadersAndOptions,
    database_id: String,
    operation_name: &str,
    timeout_seconds: Option<f64>,
) -> PyResult<Bound<'py, PyAny>> {
    let timeout = parse_remaining_timeout(timeout_seconds)?;
    run_driver_operation_async(
        py,
        driver_handle,
        operation_name,
        move |driver| {
            with_timeout_error(
                timeout,
                run_read_database_future(driver, request_settings, database_id),
                "Database read timed out",
            )
        },
        |py, result| tuple_from_result(py, result?),
    )
}

/// Delete a database. Used by `CosmosClient.delete_database`.
pub(crate) fn run_delete_database_operation<'py>(
    py: Python<'py>,
    driver_handle: &crate::runtime::DriverHandle,
    request_settings: RequestHeadersAndOptions,
    database_id: String,
    operation_name: &str,
    timeout_seconds: Option<f64>,
) -> PyResult<Bound<'py, PyTuple>> {
    let timeout = parse_remaining_timeout(timeout_seconds)?;
    run_driver_operation_sync(
        py,
        driver_handle,
        operation_name,
        move |driver| {
            with_timeout_error(
                timeout,
                run_delete_database_future(driver, request_settings, database_id),
                "Database deletion timed out",
            )
        },
        |py, result| tuple_from_result(py, result?),
    )
}

/// Async form of `run_delete_database_operation`. Returns an awaitable that
/// gives the same result.
pub(crate) fn run_delete_database_operation_async<'py>(
    py: Python<'py>,
    driver_handle: &crate::runtime::DriverHandle,
    request_settings: RequestHeadersAndOptions,
    database_id: String,
    operation_name: &str,
    timeout_seconds: Option<f64>,
) -> PyResult<Bound<'py, PyAny>> {
    let timeout = parse_remaining_timeout(timeout_seconds)?;
    run_driver_operation_async(
        py,
        driver_handle,
        operation_name,
        move |driver| {
            with_timeout_error(
                timeout,
                run_delete_database_future(driver, request_settings, database_id),
                "Database deletion timed out",
            )
        },
        |py, result| tuple_from_result(py, result?),
    )
}

/// Read one page of all databases in the account. Used by
/// `CosmosClient.list_databases`.
pub(crate) fn run_list_databases_operation<'py>(
    py: Python<'py>,
    driver_handle: &crate::runtime::DriverHandle,
    request_settings: RequestHeadersAndOptions,
    operation_name: &str,
    timeout_seconds: Option<f64>,
) -> PyResult<Bound<'py, PyTuple>> {
    let timeout = parse_remaining_timeout(timeout_seconds)?;
    run_driver_operation_sync(
        py,
        driver_handle,
        operation_name,
        move |driver| run_list_databases_future(driver, request_settings, timeout),
        |py, result| tuple_from_database_feed_result(py, result?),
    )
}

/// Async form of `run_list_databases_operation`. Returns an awaitable that
/// gives the same result.
pub(crate) fn run_list_databases_operation_async<'py>(
    py: Python<'py>,
    driver_handle: &crate::runtime::DriverHandle,
    request_settings: RequestHeadersAndOptions,
    operation_name: &str,
    timeout_seconds: Option<f64>,
) -> PyResult<Bound<'py, PyAny>> {
    let timeout = parse_remaining_timeout(timeout_seconds)?;
    run_driver_operation_async(
        py,
        driver_handle,
        operation_name,
        move |driver| run_list_databases_future(driver, request_settings, timeout),
        |py, result| tuple_from_database_feed_result(py, result?),
    )
}

/// Read one page of databases that match a query. Used by
/// `CosmosClient.query_databases`.
pub(crate) fn run_query_databases_operation<'py>(
    py: Python<'py>,
    driver_handle: &crate::runtime::DriverHandle,
    request_settings: RequestHeadersAndOptions,
    body_bytes: Vec<u8>,
    operation_name: &str,
    timeout_seconds: Option<f64>,
) -> PyResult<Bound<'py, PyTuple>> {
    let timeout = parse_remaining_timeout(timeout_seconds)?;
    run_driver_operation_sync(
        py,
        driver_handle,
        operation_name,
        move |driver| {
            with_page_timeout(
                timeout,
                run_query_databases_future(driver, request_settings, body_bytes),
            )
        },
        |py, result| tuple_from_query_databases_result(py, result?),
    )
}

/// Async form of `run_query_databases_operation`. Returns an awaitable that
/// gives the same result.
pub(crate) fn run_query_databases_operation_async<'py>(
    py: Python<'py>,
    driver_handle: &crate::runtime::DriverHandle,
    request_settings: RequestHeadersAndOptions,
    body_bytes: Vec<u8>,
    operation_name: &str,
    timeout_seconds: Option<f64>,
) -> PyResult<Bound<'py, PyAny>> {
    let timeout = parse_remaining_timeout(timeout_seconds)?;
    run_driver_operation_async(
        py,
        driver_handle,
        operation_name,
        move |driver| {
            with_page_timeout(
                timeout,
                run_query_databases_future(driver, request_settings, body_bytes),
            )
        },
        |py, result| tuple_from_query_databases_result(py, result?),
    )
}

/// Send the create-database request to the service backend.
async fn run_create_database_future(
    driver: Arc<CosmosDriver>,
    request_settings: RequestHeadersAndOptions,
    body_bytes: Vec<u8>,
) -> Result<CosmosResponse, CosmosError> {
    let op = CosmosOperation::create_database(driver.account().clone()).with_body(body_bytes);
    let (op, options) = request_settings.into_operation(op, Some(ContentResponseOnWrite::Enabled));
    driver.execute_singleton_operation(op, options).await
}

/// Read a database by name.
async fn run_read_database_future(
    driver: Arc<CosmosDriver>,
    request_settings: RequestHeadersAndOptions,
    database_id: String,
) -> Result<CosmosResponse, CosmosError> {
    let database = DatabaseReference::from_name(driver.account().clone(), database_id);
    let (op, options) =
        request_settings.into_operation(CosmosOperation::read_database(database), None);
    driver.execute_singleton_operation(op, options).await
}

/// Delete a database by name.
async fn run_delete_database_future(
    driver: Arc<CosmosDriver>,
    request_settings: RequestHeadersAndOptions,
    database_id: String,
) -> Result<CosmosResponse, CosmosError> {
    let database = DatabaseReference::from_name(driver.account().clone(), database_id);
    let (op, options) =
        request_settings.into_operation(CosmosOperation::delete_database(database), None);
    driver.execute_singleton_operation(op, options).await
}

/// Send one page request for a database list or query. `None` means there is no
/// page to return.
async fn fetch_database_page(
    driver: Arc<CosmosDriver>,
    request_settings: RequestHeadersAndOptions,
    op: CosmosOperation,
) -> Result<Option<CosmosResponse>, CosmosError> {
    let (op, options) = request_settings.into_operation(op, None);
    driver.execute_operation(op, options).await
}

/// Start the page deadline before the driver task is scheduled.
fn run_list_databases_future(
    driver: Arc<CosmosDriver>,
    request_settings: RequestHeadersAndOptions,
    timeout: Option<Duration>,
) -> impl Future<Output = PyResult<Result<Option<CosmosResponse>, CosmosError>>> {
    with_timeout_error(
        timeout,
        async move {
            let op = CosmosOperation::read_all_databases(driver.account().clone());
            fetch_database_page(driver, request_settings, op).await
        },
        "Database listing timed out",
    )
}

/// Return one page of databases that match the query body.
async fn run_query_databases_future(
    driver: Arc<CosmosDriver>,
    request_settings: RequestHeadersAndOptions,
    body_bytes: Vec<u8>,
) -> Result<Option<CosmosResponse>, CosmosError> {
    let op = CosmosOperation::query_databases(driver.account().clone()).with_body(body_bytes);
    fetch_database_page(driver, request_settings, op).await
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::test_support::{account, connect, single_region_emulator};
    use pyo3::exceptions::PyTimeoutError;

    #[tokio::test(start_paused = true)]
    async fn list_databases_counts_scheduling_delay_against_the_page_timeout() {
        Python::initialize();
        let (emulator, url) = single_region_emulator("list-databases.emulator.local", "db", None);
        let driver = connect(emulator.runtime_builder(), account(url)).await;
        let page = run_list_databases_future(
            driver,
            RequestHeadersAndOptions::for_tests(),
            Some(Duration::from_millis(5)),
        );
        tokio::time::advance(Duration::from_millis(6)).await;
        let error = page.await.unwrap_err();
        Python::attach(|py| assert!(error.is_instance_of::<PyTimeoutError>(py)));
    }
}
