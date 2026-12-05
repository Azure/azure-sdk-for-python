// Copyright (c) Microsoft Corporation. All rights reserved.
// Licensed under the MIT License.

//! Database operations: create, read, delete, list, and query databases.
//!
//! These calls need only a database name. They do not look up a container or
//! use a partition key. List and query return one page at a time.

use std::sync::Arc;

use pyo3::prelude::*;
use pyo3::types::PyTuple;

use azure_data_cosmos_driver::{
    driver::CosmosDriver,
    error::CosmosError,
    models::{CosmosOperation, CosmosResponse, DatabaseReference},
    options::{ContentResponseOnWrite, OperationOptions},
};

use super::deadline::{parse_remaining_timeout, with_page_timeout, with_timeout_error};
use super::driver_runner::{
    run_driver_operation_async, run_driver_operation_sync, ResponseTupleConverter,
};
use super::request::{build_operation_options, with_request_ids, RequestHeadersAndOptions};
use super::response::{
    response_converter, tuple_from_database_feed_result,
    tuple_from_database_feed_result_with_attempts, tuple_from_query_databases_result,
    tuple_from_query_databases_result_with_attempts,
};

/// Create a database. Used by `CosmosClient.create_database` and
/// `CosmosClient.create_database_if_not_exists`.
pub(crate) fn run_create_database_operation<'py>(
    py: Python<'py>,
    driver_handle: &crate::runtime::DriverHandle,
    modifiers: RequestHeadersAndOptions,
    body_bytes: Vec<u8>,
    operation_name: &str,
    timeout_seconds: Option<f64>,
    include_attempts: bool,
) -> PyResult<Bound<'py, PyTuple>> {
    let timeout = parse_remaining_timeout(timeout_seconds)?;
    run_driver_operation_sync(
        py,
        driver_handle,
        operation_name,
        move |driver| {
            with_timeout_error(
                timeout,
                run_create_database_future(driver, modifiers, body_bytes),
                "Database creation timed out",
            )
        },
        response_converter(include_attempts),
    )
}

/// Async form of `run_create_database_operation`. Returns an awaitable that
/// gives the same result.
pub(crate) fn run_create_database_operation_async<'py>(
    py: Python<'py>,
    driver_handle: &crate::runtime::DriverHandle,
    modifiers: RequestHeadersAndOptions,
    body_bytes: Vec<u8>,
    operation_name: &str,
    timeout_seconds: Option<f64>,
    include_attempts: bool,
) -> PyResult<Bound<'py, PyAny>> {
    let timeout = parse_remaining_timeout(timeout_seconds)?;
    run_driver_operation_async(
        py,
        driver_handle,
        operation_name,
        move |driver| {
            with_timeout_error(
                timeout,
                run_create_database_future(driver, modifiers, body_bytes),
                "Database creation timed out",
            )
        },
        response_converter(include_attempts),
    )
}

/// Read a database. Used by `DatabaseProxy.read` and
/// `CosmosClient.create_database_if_not_exists`.
pub(crate) fn run_read_database_operation<'py>(
    py: Python<'py>,
    driver_handle: &crate::runtime::DriverHandle,
    modifiers: RequestHeadersAndOptions,
    database_id: String,
    operation_name: &str,
    timeout_seconds: Option<f64>,
    include_attempts: bool,
) -> PyResult<Bound<'py, PyTuple>> {
    let timeout = parse_remaining_timeout(timeout_seconds)?;
    run_driver_operation_sync(
        py,
        driver_handle,
        operation_name,
        move |driver| {
            with_timeout_error(
                timeout,
                run_read_database_future(driver, modifiers, database_id),
                "Database read timed out",
            )
        },
        response_converter(include_attempts),
    )
}

/// Async form of `run_read_database_operation`. Returns an awaitable that
/// gives the same result.
pub(crate) fn run_read_database_operation_async<'py>(
    py: Python<'py>,
    driver_handle: &crate::runtime::DriverHandle,
    modifiers: RequestHeadersAndOptions,
    database_id: String,
    operation_name: &str,
    timeout_seconds: Option<f64>,
    include_attempts: bool,
) -> PyResult<Bound<'py, PyAny>> {
    let timeout = parse_remaining_timeout(timeout_seconds)?;
    run_driver_operation_async(
        py,
        driver_handle,
        operation_name,
        move |driver| {
            with_timeout_error(
                timeout,
                run_read_database_future(driver, modifiers, database_id),
                "Database read timed out",
            )
        },
        response_converter(include_attempts),
    )
}

/// Delete a database. Used by `CosmosClient.delete_database`.
pub(crate) fn run_delete_database_operation<'py>(
    py: Python<'py>,
    driver_handle: &crate::runtime::DriverHandle,
    modifiers: RequestHeadersAndOptions,
    database_id: String,
    operation_name: &str,
    timeout_seconds: Option<f64>,
    include_attempts: bool,
) -> PyResult<Bound<'py, PyTuple>> {
    let timeout = parse_remaining_timeout(timeout_seconds)?;
    run_driver_operation_sync(
        py,
        driver_handle,
        operation_name,
        move |driver| {
            with_timeout_error(
                timeout,
                run_delete_database_future(driver, modifiers, database_id),
                "Database deletion timed out",
            )
        },
        response_converter(include_attempts),
    )
}

/// Async form of `run_delete_database_operation`. Returns an awaitable that
/// gives the same result.
pub(crate) fn run_delete_database_operation_async<'py>(
    py: Python<'py>,
    driver_handle: &crate::runtime::DriverHandle,
    modifiers: RequestHeadersAndOptions,
    database_id: String,
    operation_name: &str,
    timeout_seconds: Option<f64>,
    include_attempts: bool,
) -> PyResult<Bound<'py, PyAny>> {
    let timeout = parse_remaining_timeout(timeout_seconds)?;
    run_driver_operation_async(
        py,
        driver_handle,
        operation_name,
        move |driver| {
            with_timeout_error(
                timeout,
                run_delete_database_future(driver, modifiers, database_id),
                "Database deletion timed out",
            )
        },
        response_converter(include_attempts),
    )
}

/// Read one page of all databases in the account. Used by
/// `CosmosClient.list_databases`.
pub(crate) fn run_list_databases_operation<'py>(
    py: Python<'py>,
    driver_handle: &crate::runtime::DriverHandle,
    modifiers: RequestHeadersAndOptions,
    operation_name: &str,
    timeout_seconds: Option<f64>,
    include_attempts: bool,
) -> PyResult<Bound<'py, PyTuple>> {
    let timeout = parse_remaining_timeout(timeout_seconds)?;
    run_driver_operation_sync(
        py,
        driver_handle,
        operation_name,
        // The time limit starts when the task first runs, not when it is created.
        move |driver| async move {
            with_timeout_error(
                timeout,
                run_list_databases_future(driver, modifiers),
                "Database listing timed out",
            )
            .await
        },
        database_list_converter(include_attempts),
    )
}

/// Async form of `run_list_databases_operation`. Returns an awaitable that
/// gives the same result.
pub(crate) fn run_list_databases_operation_async<'py>(
    py: Python<'py>,
    driver_handle: &crate::runtime::DriverHandle,
    modifiers: RequestHeadersAndOptions,
    operation_name: &str,
    timeout_seconds: Option<f64>,
    include_attempts: bool,
) -> PyResult<Bound<'py, PyAny>> {
    let timeout = parse_remaining_timeout(timeout_seconds)?;
    run_driver_operation_async(
        py,
        driver_handle,
        operation_name,
        // The time limit starts when the task first runs, not when it is created.
        move |driver| async move {
            with_timeout_error(
                timeout,
                run_list_databases_future(driver, modifiers),
                "Database listing timed out",
            )
            .await
        },
        database_list_converter(include_attempts),
    )
}

/// Read one page of databases that match a query. Used by
/// `CosmosClient.query_databases`.
pub(crate) fn run_query_databases_operation<'py>(
    py: Python<'py>,
    driver_handle: &crate::runtime::DriverHandle,
    modifiers: RequestHeadersAndOptions,
    body_bytes: Vec<u8>,
    operation_name: &str,
    timeout_seconds: Option<f64>,
    include_attempts: bool,
) -> PyResult<Bound<'py, PyTuple>> {
    let timeout = parse_remaining_timeout(timeout_seconds)?;
    run_driver_operation_sync(
        py,
        driver_handle,
        operation_name,
        move |driver| {
            with_page_timeout(
                timeout,
                run_query_databases_future(driver, modifiers, body_bytes),
            )
        },
        database_query_converter(include_attempts),
    )
}

/// Async form of `run_query_databases_operation`. Returns an awaitable that
/// gives the same result.
pub(crate) fn run_query_databases_operation_async<'py>(
    py: Python<'py>,
    driver_handle: &crate::runtime::DriverHandle,
    modifiers: RequestHeadersAndOptions,
    body_bytes: Vec<u8>,
    operation_name: &str,
    timeout_seconds: Option<f64>,
    include_attempts: bool,
) -> PyResult<Bound<'py, PyAny>> {
    let timeout = parse_remaining_timeout(timeout_seconds)?;
    run_driver_operation_async(
        py,
        driver_handle,
        operation_name,
        move |driver| {
            with_page_timeout(
                timeout,
                run_query_databases_future(driver, modifiers, body_bytes),
            )
        },
        database_query_converter(include_attempts),
    )
}

/// Pick the response builder for a database list page, with or without attempt
/// details.
fn database_list_converter(
    include_attempts: bool,
) -> ResponseTupleConverter<PyResult<Result<Option<CosmosResponse>, CosmosError>>> {
    if include_attempts {
        |py, result| tuple_from_database_feed_result_with_attempts(py, result?)
    } else {
        |py, result| tuple_from_database_feed_result(py, result?)
    }
}

/// Pick the response builder for a database query page, with or without attempt
/// details.
fn database_query_converter(
    include_attempts: bool,
) -> ResponseTupleConverter<PyResult<Result<Option<CosmosResponse>, CosmosError>>> {
    if include_attempts {
        |py, result| tuple_from_query_databases_result_with_attempts(py, result?)
    } else {
        |py, result| tuple_from_query_databases_result(py, result?)
    }
}

/// Add the activity ID and session token when given, and build the request
/// options.
fn prepare_database_operation(
    op: CosmosOperation,
    modifiers: RequestHeadersAndOptions,
    content_response: Option<ContentResponseOnWrite>,
) -> (CosmosOperation, OperationOptions) {
    let op = with_request_ids(op, modifiers.activity_header, modifiers.session_header);
    let options = build_operation_options(
        content_response,
        modifiers.excluded_regions_value,
        modifiers.configured_driver_timeout_policy,
        modifiers.availability_strategy,
        modifiers.throughput_control,
        modifiers.utf8_decoding_mode,
        modifiers
            .read_consistency_strategy
            .filter(|_| op.is_read_only()),
        modifiers.custom_headers,
    );
    (op, options)
}

/// Send the create-database request to the service backend.
async fn run_create_database_future(
    driver: Arc<CosmosDriver>,
    modifiers: RequestHeadersAndOptions,
    body_bytes: Vec<u8>,
) -> Result<CosmosResponse, CosmosError> {
    let op = CosmosOperation::create_database(driver.account().clone()).with_body(body_bytes);
    let (op, options) =
        prepare_database_operation(op, modifiers, Some(ContentResponseOnWrite::Enabled));
    driver.execute_singleton_operation(op, options).await
}

/// Read a database by name.
async fn run_read_database_future(
    driver: Arc<CosmosDriver>,
    modifiers: RequestHeadersAndOptions,
    database_id: String,
) -> Result<CosmosResponse, CosmosError> {
    let database = DatabaseReference::from_name(driver.account().clone(), database_id);
    let (op, options) =
        prepare_database_operation(CosmosOperation::read_database(database), modifiers, None);
    driver.execute_singleton_operation(op, options).await
}

/// Delete a database by name.
async fn run_delete_database_future(
    driver: Arc<CosmosDriver>,
    modifiers: RequestHeadersAndOptions,
    database_id: String,
) -> Result<CosmosResponse, CosmosError> {
    let database = DatabaseReference::from_name(driver.account().clone(), database_id);
    let (op, options) =
        prepare_database_operation(CosmosOperation::delete_database(database), modifiers, None);
    driver.execute_singleton_operation(op, options).await
}

/// Send one page request for a database list or query. `None` means there is no
/// page to return.
async fn fetch_database_page(
    driver: Arc<CosmosDriver>,
    modifiers: RequestHeadersAndOptions,
    op: CosmosOperation,
) -> Result<Option<CosmosResponse>, CosmosError> {
    let (op, options) = prepare_database_operation(op, modifiers, None);
    driver.execute_operation(op, options).await
}

/// Read one page of all databases in the account.
async fn run_list_databases_future(
    driver: Arc<CosmosDriver>,
    modifiers: RequestHeadersAndOptions,
) -> Result<Option<CosmosResponse>, CosmosError> {
    let op = CosmosOperation::read_all_databases(driver.account().clone());
    fetch_database_page(driver, modifiers, op).await
}

/// Return one page of databases that match the query body.
async fn run_query_databases_future(
    driver: Arc<CosmosDriver>,
    modifiers: RequestHeadersAndOptions,
    body_bytes: Vec<u8>,
) -> Result<Option<CosmosResponse>, CosmosError> {
    let op = CosmosOperation::query_databases(driver.account().clone()).with_body(body_bytes);
    fetch_database_page(driver, modifiers, op).await
}
