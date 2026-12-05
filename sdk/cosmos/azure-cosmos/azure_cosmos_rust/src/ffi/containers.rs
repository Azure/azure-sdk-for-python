// Copyright (c) Microsoft Corporation. All rights reserved.
// Licensed under the MIT License.

//! Functions that read a container's details and create, read, delete,
//! replace, list and query containers.
//!
//! Most take a `PreparedRequest` whose `container_link` names the database and,
//! when needed, the container, for example `"dbs/sales/colls/orders"`.
//! `create_container` reads the database name from `item_id`.
//! `get_container_metadata` takes the container link directly. Each operation
//! has a sync form and an async form. The async form returns an awaitable.

use pyo3::prelude::*;
use pyo3::types::PyTuple;

use crate::wire::{
    extract_body_bytes, extract_container_feed_prepared_inputs,
    extract_container_point_prepared_inputs, extract_database_prepared_inputs,
    run_create_container_operation, run_create_container_operation_async,
    run_delete_container_operation, run_delete_container_operation_async,
    run_get_container_metadata_operation, run_get_container_metadata_operation_async,
    run_list_containers_operation, run_list_containers_operation_async,
    run_query_containers_operation, run_query_containers_operation_async,
    run_read_container_operation, run_read_container_operation_async,
    run_replace_container_operation, run_replace_container_operation_async,
};

const CREATE_CONTAINER_DATABASE_REQUIRED: &str =
    "create_container: PreparedRequest.item_id is required (the id of the database to create the container in)";

/// Look up the container named by `container_link`, for example
/// `"dbs/sales/colls/orders"`. Returns `(resource id, partition key paths, kind,
/// None)`, where kind is `"Hash"`, `"MultiHash"` or `"Range"`. The last value is
/// `None` because the SDK does not know the container's `systemKey` value. This
/// is not a response tuple.
#[pyfunction]
#[pyo3(signature = (driver_handle, container_link, *, timeout_seconds=None, include_attempts=false))]
pub(crate) fn get_container_metadata<'py>(
    py: Python<'py>,
    driver_handle: &Bound<'_, PyAny>,
    container_link: &str,
    timeout_seconds: Option<f64>,
    include_attempts: bool,
) -> PyResult<Bound<'py, PyTuple>> {
    run_get_container_metadata_operation(
        py,
        &*driver_handle.extract::<PyRef<'_, crate::runtime::DriverHandle>>()?,
        container_link,
        timeout_seconds,
        include_attempts,
    )
}

/// Async form of `get_container_metadata`. Returns an awaitable that gives the same result.
#[pyfunction]
#[pyo3(signature = (driver_handle, container_link, *, timeout_seconds=None, include_attempts=false))]
pub(crate) fn get_container_metadata_async<'py>(
    py: Python<'py>,
    driver_handle: &Bound<'_, PyAny>,
    container_link: &str,
    timeout_seconds: Option<f64>,
    include_attempts: bool,
) -> PyResult<Bound<'py, PyAny>> {
    run_get_container_metadata_operation_async(
        py,
        &*driver_handle.extract::<PyRef<'_, crate::runtime::DriverHandle>>()?,
        container_link,
        timeout_seconds,
        include_attempts,
    )
}

/// Create a container from the JSON in `PreparedRequest.body_bytes`, in the
/// database named in `PreparedRequest.item_id`. The response body is the new
/// container record. It is always requested, even if the request settings ask
/// for no response content.
#[pyfunction]
#[pyo3(signature = (driver_handle, prepared, *, timeout_seconds=None, include_attempts=false))]
pub(crate) fn create_container<'py>(
    py: Python<'py>,
    driver_handle: &Bound<'_, PyAny>,
    prepared: &Bound<'py, PyAny>,
    timeout_seconds: Option<f64>,
    include_attempts: bool,
) -> PyResult<Bound<'py, PyTuple>> {
    super::validate_prepared_operation(prepared, "create_container")?;
    let (database_id, modifiers) =
        extract_database_prepared_inputs(prepared, CREATE_CONTAINER_DATABASE_REQUIRED)?;
    let body_bytes = extract_body_bytes(prepared)?;
    run_create_container_operation(
        py,
        &*driver_handle.extract::<PyRef<'_, crate::runtime::DriverHandle>>()?,
        modifiers,
        database_id,
        body_bytes,
        "create_container",
        timeout_seconds,
        include_attempts,
    )
}

/// Async form of `create_container`. Returns an awaitable that gives the same result.
#[pyfunction]
#[pyo3(signature = (driver_handle, prepared, *, timeout_seconds=None, include_attempts=false))]
pub(crate) fn create_container_async<'py>(
    py: Python<'py>,
    driver_handle: &Bound<'_, PyAny>,
    prepared: &Bound<'py, PyAny>,
    timeout_seconds: Option<f64>,
    include_attempts: bool,
) -> PyResult<Bound<'py, PyAny>> {
    super::validate_prepared_operation(prepared, "create_container")?;
    let (database_id, modifiers) =
        extract_database_prepared_inputs(prepared, CREATE_CONTAINER_DATABASE_REQUIRED)?;
    let body_bytes = extract_body_bytes(prepared)?;
    run_create_container_operation_async(
        py,
        &*driver_handle.extract::<PyRef<'_, crate::runtime::DriverHandle>>()?,
        modifiers,
        database_id,
        body_bytes,
        "create_container_async",
        timeout_seconds,
        include_attempts,
    )
}

/// Read the container named in `PreparedRequest.container_link`. The response
/// body is the container record. If the container was deleted and created again
/// with the same name, this also updates the container details the SDK has
/// saved, so later item requests use the new partition key.
#[pyfunction]
#[pyo3(signature = (driver_handle, prepared, *, timeout_seconds=None, include_attempts=false))]
pub(crate) fn read_container<'py>(
    py: Python<'py>,
    driver_handle: &Bound<'_, PyAny>,
    prepared: &Bound<'py, PyAny>,
    timeout_seconds: Option<f64>,
    include_attempts: bool,
) -> PyResult<Bound<'py, PyTuple>> {
    super::validate_prepared_operation(prepared, "read_container")?;
    let (database_id, container_id, modifiers) = extract_container_point_prepared_inputs(prepared)?;
    run_read_container_operation(
        py,
        &*driver_handle.extract::<PyRef<'_, crate::runtime::DriverHandle>>()?,
        modifiers,
        database_id,
        container_id,
        "read_container",
        timeout_seconds,
        include_attempts,
    )
}

/// Async form of `read_container`. Returns an awaitable that gives the same result.
#[pyfunction]
#[pyo3(signature = (driver_handle, prepared, *, timeout_seconds=None, include_attempts=false))]
pub(crate) fn read_container_async<'py>(
    py: Python<'py>,
    driver_handle: &Bound<'_, PyAny>,
    prepared: &Bound<'py, PyAny>,
    timeout_seconds: Option<f64>,
    include_attempts: bool,
) -> PyResult<Bound<'py, PyAny>> {
    super::validate_prepared_operation(prepared, "read_container")?;
    let (database_id, container_id, modifiers) = extract_container_point_prepared_inputs(prepared)?;
    run_read_container_operation_async(
        py,
        &*driver_handle.extract::<PyRef<'_, crate::runtime::DriverHandle>>()?,
        modifiers,
        database_id,
        container_id,
        "read_container_async",
        timeout_seconds,
        include_attempts,
    )
}

/// Delete the container named in `PreparedRequest.container_link`. The SDK first
/// looks up the container; one timeout covers the lookup and the delete.
#[pyfunction]
#[pyo3(signature = (driver_handle, prepared, *, timeout_seconds=None, include_attempts=false))]
pub(crate) fn delete_container<'py>(
    py: Python<'py>,
    driver_handle: &Bound<'_, PyAny>,
    prepared: &Bound<'py, PyAny>,
    timeout_seconds: Option<f64>,
    include_attempts: bool,
) -> PyResult<Bound<'py, PyTuple>> {
    super::validate_prepared_operation(prepared, "delete_container")?;
    let (database_id, container_id, mut modifiers) =
        extract_container_point_prepared_inputs(prepared)?;
    modifiers.remaining_binding_timeout =
        crate::wire::deadline::parse_remaining_timeout(timeout_seconds)?;
    run_delete_container_operation(
        py,
        &*driver_handle.extract::<PyRef<'_, crate::runtime::DriverHandle>>()?,
        modifiers,
        database_id,
        container_id,
        "delete_container",
        include_attempts,
    )
}

/// Async form of `delete_container`. Returns an awaitable that gives the same result.
#[pyfunction]
#[pyo3(signature = (driver_handle, prepared, *, timeout_seconds=None, include_attempts=false))]
pub(crate) fn delete_container_async<'py>(
    py: Python<'py>,
    driver_handle: &Bound<'_, PyAny>,
    prepared: &Bound<'py, PyAny>,
    timeout_seconds: Option<f64>,
    include_attempts: bool,
) -> PyResult<Bound<'py, PyAny>> {
    super::validate_prepared_operation(prepared, "delete_container")?;
    let (database_id, container_id, mut modifiers) =
        extract_container_point_prepared_inputs(prepared)?;
    modifiers.remaining_binding_timeout =
        crate::wire::deadline::parse_remaining_timeout(timeout_seconds)?;
    run_delete_container_operation_async(
        py,
        &*driver_handle.extract::<PyRef<'_, crate::runtime::DriverHandle>>()?,
        modifiers,
        database_id,
        container_id,
        "delete_container_async",
        include_attempts,
    )
}

/// Replace the container named in `PreparedRequest.container_link` with the JSON
/// in `PreparedRequest.body_bytes`. The SDK first looks up the container; one
/// timeout covers the lookup and the replace. The response body is the updated
/// container record, which is always requested.
#[pyfunction]
#[pyo3(signature = (driver_handle, prepared, *, timeout_seconds=None, include_attempts=false))]
pub(crate) fn replace_container<'py>(
    py: Python<'py>,
    driver_handle: &Bound<'_, PyAny>,
    prepared: &Bound<'py, PyAny>,
    timeout_seconds: Option<f64>,
    include_attempts: bool,
) -> PyResult<Bound<'py, PyTuple>> {
    super::validate_prepared_operation(prepared, "replace_container")?;
    let (database_id, container_id, mut modifiers) =
        extract_container_point_prepared_inputs(prepared)?;
    modifiers.remaining_binding_timeout =
        crate::wire::deadline::parse_remaining_timeout(timeout_seconds)?;
    let body_bytes = extract_body_bytes(prepared)?;
    run_replace_container_operation(
        py,
        &*driver_handle.extract::<PyRef<'_, crate::runtime::DriverHandle>>()?,
        modifiers,
        database_id,
        container_id,
        body_bytes,
        "replace_container",
        include_attempts,
    )
}

/// Async form of `replace_container`. Returns an awaitable that gives the same result.
#[pyfunction]
#[pyo3(signature = (driver_handle, prepared, *, timeout_seconds=None, include_attempts=false))]
pub(crate) fn replace_container_async<'py>(
    py: Python<'py>,
    driver_handle: &Bound<'_, PyAny>,
    prepared: &Bound<'py, PyAny>,
    timeout_seconds: Option<f64>,
    include_attempts: bool,
) -> PyResult<Bound<'py, PyAny>> {
    super::validate_prepared_operation(prepared, "replace_container")?;
    let (database_id, container_id, mut modifiers) =
        extract_container_point_prepared_inputs(prepared)?;
    modifiers.remaining_binding_timeout =
        crate::wire::deadline::parse_remaining_timeout(timeout_seconds)?;
    let body_bytes = extract_body_bytes(prepared)?;
    run_replace_container_operation_async(
        py,
        &*driver_handle.extract::<PyRef<'_, crate::runtime::DriverHandle>>()?,
        modifiers,
        database_id,
        container_id,
        body_bytes,
        "replace_container_async",
        include_attempts,
    )
}

/// Read one page of the containers in a database. `PreparedRequest.container_link`
/// holds the database link, for example `"dbs/sales"`. The response body is
/// `{"DocumentCollections": [...]}`. Later pages work the same way as
/// `list_databases`.
#[pyfunction]
#[pyo3(signature = (driver_handle, prepared, *, timeout_seconds=None, include_attempts=false))]
pub(crate) fn list_containers<'py>(
    py: Python<'py>,
    driver_handle: &Bound<'_, PyAny>,
    prepared: &Bound<'py, PyAny>,
    timeout_seconds: Option<f64>,
    include_attempts: bool,
) -> PyResult<Bound<'py, PyTuple>> {
    super::validate_prepared_operation(prepared, "list_containers")?;
    let (database_id, modifiers) = extract_container_feed_prepared_inputs(prepared)?;
    run_list_containers_operation(
        py,
        &*driver_handle.extract::<PyRef<'_, crate::runtime::DriverHandle>>()?,
        modifiers,
        database_id,
        "list_containers",
        timeout_seconds,
        include_attempts,
    )
}

/// Async form of `list_containers`. Returns an awaitable that gives the same result.
#[pyfunction]
#[pyo3(signature = (driver_handle, prepared, *, timeout_seconds=None, include_attempts=false))]
pub(crate) fn list_containers_async<'py>(
    py: Python<'py>,
    driver_handle: &Bound<'_, PyAny>,
    prepared: &Bound<'py, PyAny>,
    timeout_seconds: Option<f64>,
    include_attempts: bool,
) -> PyResult<Bound<'py, PyAny>> {
    super::validate_prepared_operation(prepared, "list_containers")?;
    let (database_id, modifiers) = extract_container_feed_prepared_inputs(prepared)?;
    run_list_containers_operation_async(
        py,
        &*driver_handle.extract::<PyRef<'_, crate::runtime::DriverHandle>>()?,
        modifiers,
        database_id,
        "list_containers_async",
        timeout_seconds,
        include_attempts,
    )
}

/// Run the container query in `PreparedRequest.body_bytes` against the database
/// in `PreparedRequest.container_link` (`"dbs/sales"`). Returns one page as
/// `{"DocumentCollections": [...]}`.
#[pyfunction]
#[pyo3(signature = (driver_handle, prepared, *, timeout_seconds=None, include_attempts=false))]
pub(crate) fn query_containers<'py>(
    py: Python<'py>,
    driver_handle: &Bound<'_, PyAny>,
    prepared: &Bound<'py, PyAny>,
    timeout_seconds: Option<f64>,
    include_attempts: bool,
) -> PyResult<Bound<'py, PyTuple>> {
    super::validate_prepared_operation(prepared, "query_containers")?;
    let (database_id, modifiers) = extract_container_feed_prepared_inputs(prepared)?;
    let body_bytes = extract_body_bytes(prepared)?;
    run_query_containers_operation(
        py,
        &*driver_handle.extract::<PyRef<'_, crate::runtime::DriverHandle>>()?,
        modifiers,
        database_id,
        body_bytes,
        "query_containers",
        timeout_seconds,
        include_attempts,
    )
}

/// Async form of `query_containers`. Returns an awaitable that gives the same result.
#[pyfunction]
#[pyo3(signature = (driver_handle, prepared, *, timeout_seconds=None, include_attempts=false))]
pub(crate) fn query_containers_async<'py>(
    py: Python<'py>,
    driver_handle: &Bound<'_, PyAny>,
    prepared: &Bound<'py, PyAny>,
    timeout_seconds: Option<f64>,
    include_attempts: bool,
) -> PyResult<Bound<'py, PyAny>> {
    super::validate_prepared_operation(prepared, "query_containers")?;
    let (database_id, modifiers) = extract_container_feed_prepared_inputs(prepared)?;
    let body_bytes = extract_body_bytes(prepared)?;
    run_query_containers_operation_async(
        py,
        &*driver_handle.extract::<PyRef<'_, crate::runtime::DriverHandle>>()?,
        modifiers,
        database_id,
        body_bytes,
        "query_containers_async",
        timeout_seconds,
        include_attempts,
    )
}
