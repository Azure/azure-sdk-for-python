// Copyright (c) Microsoft Corporation. All rights reserved.
// Licensed under the MIT License.

//! Functions that create, read, delete, list and query databases.
//!
//! Databases belong to the account, so these functions need no container link
//! or partition key. The database name comes from `PreparedRequest.item_id`.
//! Each operation has a sync form and an async form. The async form returns an
//! awaitable.

use super::*;

/// Create a database from the JSON in `PreparedRequest.body_bytes`, for example
/// `{"id": "sales"}`. The response body is the new database record. It is always
/// requested, even if the request settings ask for no response content.
#[pyfunction]
#[pyo3(signature = (driver_handle, prepared, *, timeout_seconds=None, include_attempts=false))]
pub(crate) fn create_database<'py>(
    py: Python<'py>,
    driver_handle: &Bound<'_, PyAny>,
    prepared: &Bound<'py, PyAny>,
    timeout_seconds: Option<f64>,
    include_attempts: bool,
) -> PyResult<Bound<'py, PyTuple>> {
    super::validate_prepared_operation(prepared, "create_database")?;
    let (modifiers, body_bytes) = extract_account_body_inputs(prepared)?;
    run_create_database_operation(
        py,
        &*driver_handle.extract::<PyRef<'_, crate::runtime::DriverHandle>>()?,
        modifiers,
        body_bytes,
        "create_database",
        timeout_seconds,
        include_attempts,
    )
}

/// Async form of `create_database`. Returns an awaitable that gives the same result.
#[pyfunction]
#[pyo3(signature = (driver_handle, prepared, *, timeout_seconds=None, include_attempts=false))]
pub(crate) fn create_database_async<'py>(
    py: Python<'py>,
    driver_handle: &Bound<'_, PyAny>,
    prepared: &Bound<'py, PyAny>,
    timeout_seconds: Option<f64>,
    include_attempts: bool,
) -> PyResult<Bound<'py, PyAny>> {
    super::validate_prepared_operation(prepared, "create_database")?;
    let (modifiers, body_bytes) = extract_account_body_inputs(prepared)?;
    run_create_database_operation_async(
        py,
        &*driver_handle.extract::<PyRef<'_, crate::runtime::DriverHandle>>()?,
        modifiers,
        body_bytes,
        "create_database_async",
        timeout_seconds,
        include_attempts,
    )
}

/// Read the database named in `PreparedRequest.item_id`. The response body is
/// the database record. The SDK also calls this inside
/// `create_database_if_not_exists` to check whether the database exists; this
/// function only reads.
#[pyfunction]
#[pyo3(signature = (driver_handle, prepared, *, timeout_seconds=None, include_attempts=false))]
pub(crate) fn read_database<'py>(
    py: Python<'py>,
    driver_handle: &Bound<'_, PyAny>,
    prepared: &Bound<'py, PyAny>,
    timeout_seconds: Option<f64>,
    include_attempts: bool,
) -> PyResult<Bound<'py, PyTuple>> {
    super::validate_prepared_operation(prepared, "read_database")?;
    let (database_id, modifiers) =
        extract_database_prepared_inputs(prepared, READ_DATABASE_ID_REQUIRED)?;
    run_read_database_operation(
        py,
        &*driver_handle.extract::<PyRef<'_, crate::runtime::DriverHandle>>()?,
        modifiers,
        database_id,
        "read_database",
        timeout_seconds,
        include_attempts,
    )
}

/// Async form of `read_database`. Returns an awaitable that gives the same result.
#[pyfunction]
#[pyo3(signature = (driver_handle, prepared, *, timeout_seconds=None, include_attempts=false))]
pub(crate) fn read_database_async<'py>(
    py: Python<'py>,
    driver_handle: &Bound<'_, PyAny>,
    prepared: &Bound<'py, PyAny>,
    timeout_seconds: Option<f64>,
    include_attempts: bool,
) -> PyResult<Bound<'py, PyAny>> {
    super::validate_prepared_operation(prepared, "read_database")?;
    let (database_id, modifiers) =
        extract_database_prepared_inputs(prepared, READ_DATABASE_ID_REQUIRED)?;
    run_read_database_operation_async(
        py,
        &*driver_handle.extract::<PyRef<'_, crate::runtime::DriverHandle>>()?,
        modifiers,
        database_id,
        "read_database_async",
        timeout_seconds,
        include_attempts,
    )
}

/// Delete the database named in `PreparedRequest.item_id`.
#[pyfunction]
#[pyo3(signature = (driver_handle, prepared, *, timeout_seconds=None, include_attempts=false))]
pub(crate) fn delete_database<'py>(
    py: Python<'py>,
    driver_handle: &Bound<'_, PyAny>,
    prepared: &Bound<'py, PyAny>,
    timeout_seconds: Option<f64>,
    include_attempts: bool,
) -> PyResult<Bound<'py, PyTuple>> {
    super::validate_prepared_operation(prepared, "delete_database")?;
    let (database_id, modifiers) =
        extract_database_prepared_inputs(prepared, DELETE_DATABASE_ID_REQUIRED)?;
    run_delete_database_operation(
        py,
        &*driver_handle.extract::<PyRef<'_, crate::runtime::DriverHandle>>()?,
        modifiers,
        database_id,
        "delete_database",
        timeout_seconds,
        include_attempts,
    )
}

/// Async form of `delete_database`. Returns an awaitable that gives the same result.
#[pyfunction]
#[pyo3(signature = (driver_handle, prepared, *, timeout_seconds=None, include_attempts=false))]
pub(crate) fn delete_database_async<'py>(
    py: Python<'py>,
    driver_handle: &Bound<'_, PyAny>,
    prepared: &Bound<'py, PyAny>,
    timeout_seconds: Option<f64>,
    include_attempts: bool,
) -> PyResult<Bound<'py, PyAny>> {
    super::validate_prepared_operation(prepared, "delete_database")?;
    let (database_id, modifiers) =
        extract_database_prepared_inputs(prepared, DELETE_DATABASE_ID_REQUIRED)?;
    run_delete_database_operation_async(
        py,
        &*driver_handle.extract::<PyRef<'_, crate::runtime::DriverHandle>>()?,
        modifiers,
        database_id,
        "delete_database_async",
        timeout_seconds,
        include_attempts,
    )
}

/// Read one page of all databases in the account. The response body is
/// `{"Databases": [...]}`. To get the next page, the SDK passes the
/// `continuation` value from the previous response in the request settings.
#[pyfunction]
#[pyo3(signature = (driver_handle, prepared, *, timeout_seconds=None, include_attempts=false))]
pub(crate) fn list_databases<'py>(
    py: Python<'py>,
    driver_handle: &Bound<'_, PyAny>,
    prepared: &Bound<'py, PyAny>,
    timeout_seconds: Option<f64>,
    include_attempts: bool,
) -> PyResult<Bound<'py, PyTuple>> {
    super::validate_prepared_operation(prepared, "list_databases")?;
    let modifiers = extract_settings(prepared)?;
    run_list_databases_operation(
        py,
        &*driver_handle.extract::<PyRef<'_, crate::runtime::DriverHandle>>()?,
        modifiers,
        "list_databases",
        timeout_seconds,
        include_attempts,
    )
}

/// Async form of `list_databases`. Returns an awaitable that gives the same result.
#[pyfunction]
#[pyo3(signature = (driver_handle, prepared, *, timeout_seconds=None, include_attempts=false))]
pub(crate) fn list_databases_async<'py>(
    py: Python<'py>,
    driver_handle: &Bound<'_, PyAny>,
    prepared: &Bound<'py, PyAny>,
    timeout_seconds: Option<f64>,
    include_attempts: bool,
) -> PyResult<Bound<'py, PyAny>> {
    super::validate_prepared_operation(prepared, "list_databases")?;
    let modifiers = extract_settings(prepared)?;
    run_list_databases_operation_async(
        py,
        &*driver_handle.extract::<PyRef<'_, crate::runtime::DriverHandle>>()?,
        modifiers,
        "list_databases_async",
        timeout_seconds,
        include_attempts,
    )
}

/// Run the database query in `PreparedRequest.body_bytes` and return one page of
/// results as `{"Databases": [...]}`. Later pages work the same way as
/// `list_databases`.
#[pyfunction]
#[pyo3(signature = (driver_handle, prepared, *, timeout_seconds=None, include_attempts=false))]
pub(crate) fn query_databases<'py>(
    py: Python<'py>,
    driver_handle: &Bound<'_, PyAny>,
    prepared: &Bound<'py, PyAny>,
    timeout_seconds: Option<f64>,
    include_attempts: bool,
) -> PyResult<Bound<'py, PyTuple>> {
    super::validate_prepared_operation(prepared, "query_databases")?;
    let (modifiers, body_bytes) = extract_account_body_inputs(prepared)?;
    run_query_databases_operation(
        py,
        &*driver_handle.extract::<PyRef<'_, crate::runtime::DriverHandle>>()?,
        modifiers,
        body_bytes,
        "query_databases",
        timeout_seconds,
        include_attempts,
    )
}

/// Async form of `query_databases`. Returns an awaitable that gives the same result.
#[pyfunction]
#[pyo3(signature = (driver_handle, prepared, *, timeout_seconds=None, include_attempts=false))]
pub(crate) fn query_databases_async<'py>(
    py: Python<'py>,
    driver_handle: &Bound<'_, PyAny>,
    prepared: &Bound<'py, PyAny>,
    timeout_seconds: Option<f64>,
    include_attempts: bool,
) -> PyResult<Bound<'py, PyAny>> {
    super::validate_prepared_operation(prepared, "query_databases")?;
    let (modifiers, body_bytes) = extract_account_body_inputs(prepared)?;
    run_query_databases_operation_async(
        py,
        &*driver_handle.extract::<PyRef<'_, crate::runtime::DriverHandle>>()?,
        modifiers,
        body_bytes,
        "query_databases_async",
        timeout_seconds,
        include_attempts,
    )
}
