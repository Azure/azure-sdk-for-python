// Copyright (c) Microsoft Corporation. All rights reserved.
// Licensed under the MIT License.

//! Functions for single items, such as "order-42" in the container
//! sales/orders: create, upsert, replace, delete, read, and patch.
//!
//! Each function checks that the request is for the expected operation, reads
//! its inputs, and runs it. Async forms check their inputs before returning the
//! awaitable. Checks that need the container's details, such as reading the
//! partition key from the body, run when the awaitable runs.

use super::*;
use crate::wire::ItemTarget;
use azure_core::http::headers::HeaderName;
use azure_data_cosmos_driver::models::{ItemReference, Precondition};
use azure_data_cosmos_driver::options::PatchStrategy;
use pyo3::exceptions::{PyNotImplementedError, PyValueError};

/// Choose which item to target. Use the item's `_self` link when the SDK has it
/// (the customer passed the item as a dict). Otherwise use the item id.
pub(super) fn item_target(
    prepared: &Bound<'_, PyAny>,
    item_id: impl FnOnce() -> PyResult<String>,
) -> PyResult<ItemTarget> {
    match prepared
        .getattr("item_self_link")?
        .extract::<Option<String>>()?
    {
        Some(link) => ItemTarget::from_self_link(&link),
        None => Ok(item_id()?.into()),
    }
}

/// Read the inputs for `read_item`. Raises if neither an item id nor a `_self`
/// link is given, or if the partition key is missing.
fn extract_read_item_inputs(prepared: &Bound<'_, PyAny>) -> PyResult<ItemInputs> {
    extract_item_inputs(
        prepared,
        READ_ITEM_ID_REQUIRED,
        READ_ITEM_PARTITION_KEY_REQUIRED,
    )
}

/// Check the patch conditions and return the If-Match condition, if any.
///
/// - An If-None-Match header raises NotImplementedError.
/// - A body `"condition"` must be a string, and it makes the patch always run
///   on the service backend.
/// - An If-Match header is taken out of the custom headers and returned as a
///   typed condition. An empty value raises ValueError.
fn patch_precondition(
    modifiers: &mut RequestHeadersAndOptions,
    body: &[u8],
) -> PyResult<Option<Precondition>> {
    if modifiers
        .custom_headers
        .contains_key(&HeaderName::from_static("if-none-match"))
    {
        return Err(PyNotImplementedError::new_err(
            "patch_item does not support If-None-Match.",
        ));
    }
    let payload: serde_json::Value = serde_json::from_slice(body)
        .map_err(|error| PyValueError::new_err(format!("Invalid patch body: {error}")))?;
    if let Some(condition) = payload.get("condition") {
        if !condition.is_string() {
            return Err(PyValueError::new_err(
                "patch_item condition must be a string.",
            ));
        }
        // Auto can evaluate mutations locally, but cannot evaluate the SQL condition.
        modifiers.patch_strategy = Some(PatchStrategy::ServerSide);
    }
    modifiers
        .custom_headers
        .remove(&HeaderName::from_static("if-match"))
        .map(|value| {
            if value.as_str().trim().is_empty() {
                return Err(PyValueError::new_err(
                    "patch_item If-Match must be a non-empty ETag string.",
                ));
            }
            Ok(Precondition::if_match(value.as_str().to_owned()))
        })
        .transpose()
}

/// Build the patch operation, adding the If-Match condition when there is one.
fn patch_operation(
    item: ItemReference,
    body: Vec<u8>,
    precondition: Option<Precondition>,
) -> CosmosOperation {
    let operation = CosmosOperation::patch_item(item).with_body(body);
    match precondition {
        Some(precondition) => operation.with_precondition(precondition),
        None => operation,
    }
}

/// Create a new item. Fails if an item with the same id and partition key
/// already exists. The id comes from `item_id`; if that is None or empty, it is
/// read from the `"id"` field of the body.
#[cfg(not(feature = "test-probes"))]
#[pyfunction]
#[pyo3(signature = (driver_handle, prepared, *, timeout_seconds=None, include_attempts=false))]
pub(crate) fn create_item<'py>(
    py: Python<'py>,
    driver_handle: &Bound<'_, PyAny>,
    prepared: &Bound<'py, PyAny>,
    timeout_seconds: Option<f64>,
    include_attempts: bool,
) -> PyResult<Bound<'py, PyTuple>> {
    create_item_impl(
        py,
        driver_handle,
        prepared,
        timeout_seconds,
        include_attempts,
    )
}

#[cfg(feature = "test-probes")]
#[pyfunction]
#[pyo3(signature = (driver_handle, prepared, *, timeout_seconds=None, include_attempts=false, include_fault_diagnostics=false))]
pub(crate) fn create_item<'py>(
    py: Python<'py>,
    driver_handle: &Bound<'_, PyAny>,
    prepared: &Bound<'py, PyAny>,
    timeout_seconds: Option<f64>,
    include_attempts: bool,
    include_fault_diagnostics: bool,
) -> PyResult<Bound<'py, PyTuple>> {
    create_item_impl(
        py,
        driver_handle,
        prepared,
        timeout_seconds,
        include_attempts,
        include_fault_diagnostics,
    )
}

fn create_item_impl<'py>(
    py: Python<'py>,
    driver_handle: &Bound<'_, PyAny>,
    prepared: &Bound<'py, PyAny>,
    timeout_seconds: Option<f64>,
    include_attempts: bool,
    #[cfg(feature = "test-probes")] include_fault_diagnostics: bool,
) -> PyResult<Bound<'py, PyTuple>> {
    super::validate_prepared_operation(prepared, "create_item")?;
    let ItemBodyInputs {
        container_link,
        partition_key,
        mut modifiers,
        item_id,
        body_bytes,
    } = extract_create_body_inputs(prepared)?;
    modifiers.remaining_binding_timeout =
        crate::wire::deadline::parse_remaining_timeout(timeout_seconds)?;

    execute_item_operation_sync(
        py,
        &*driver_handle.extract::<PyRef<'_, crate::runtime::DriverHandle>>()?,
        &container_link,
        partition_key,
        modifiers,
        item_id.into(),
        body_bytes,
        "create_item",
        true,
        include_attempts,
        #[cfg(feature = "test-probes")]
        include_fault_diagnostics,
        |item_ref, body| CosmosOperation::create_item(item_ref).with_body(body),
    )
}

/// Create the item, or replace it if an item with the same id and partition key
/// already exists. If-Match and If-None-Match headers are sent unchanged.
#[cfg(not(feature = "test-probes"))]
#[pyfunction]
#[pyo3(signature = (driver_handle, prepared, *, timeout_seconds=None, include_attempts=false))]
pub(crate) fn upsert_item<'py>(
    py: Python<'py>,
    driver_handle: &Bound<'_, PyAny>,
    prepared: &Bound<'py, PyAny>,
    timeout_seconds: Option<f64>,
    include_attempts: bool,
) -> PyResult<Bound<'py, PyTuple>> {
    upsert_item_impl(
        py,
        driver_handle,
        prepared,
        timeout_seconds,
        include_attempts,
    )
}

#[cfg(feature = "test-probes")]
#[pyfunction]
#[pyo3(signature = (driver_handle, prepared, *, timeout_seconds=None, include_attempts=false, include_fault_diagnostics=false))]
pub(crate) fn upsert_item<'py>(
    py: Python<'py>,
    driver_handle: &Bound<'_, PyAny>,
    prepared: &Bound<'py, PyAny>,
    timeout_seconds: Option<f64>,
    include_attempts: bool,
    include_fault_diagnostics: bool,
) -> PyResult<Bound<'py, PyTuple>> {
    upsert_item_impl(
        py,
        driver_handle,
        prepared,
        timeout_seconds,
        include_attempts,
        include_fault_diagnostics,
    )
}

fn upsert_item_impl<'py>(
    py: Python<'py>,
    driver_handle: &Bound<'_, PyAny>,
    prepared: &Bound<'py, PyAny>,
    timeout_seconds: Option<f64>,
    include_attempts: bool,
    #[cfg(feature = "test-probes")] include_fault_diagnostics: bool,
) -> PyResult<Bound<'py, PyTuple>> {
    super::validate_prepared_operation(prepared, "upsert_item")?;
    let ItemBodyInputs {
        container_link,
        partition_key,
        mut modifiers,
        item_id,
        body_bytes,
    } = extract_create_body_inputs(prepared)?;
    modifiers.remaining_binding_timeout =
        crate::wire::deadline::parse_remaining_timeout(timeout_seconds)?;

    execute_item_operation_sync(
        py,
        &*driver_handle.extract::<PyRef<'_, crate::runtime::DriverHandle>>()?,
        &container_link,
        partition_key,
        modifiers,
        item_id.into(),
        body_bytes,
        "upsert_item",
        true,
        include_attempts,
        #[cfg(feature = "test-probes")]
        include_fault_diagnostics,
        |item_ref, body| CosmosOperation::upsert_item(item_ref).with_body(body),
    )
}

/// Replace an existing item. The item to replace is chosen from the request,
/// not from the body: the `_self` link when the customer passed a dict,
/// otherwise `item_id`. A `_self` link can use resource IDs or names. With
/// resource IDs, a different item created later with the same id has a
/// different resource ID, so it is not replaced. With names, the link can
/// still match that new item.
///
/// Returns the saved item unless the customer set `no_response=True`. If-Match
/// and If-None-Match headers are sent unchanged.
#[pyfunction]
#[pyo3(signature = (driver_handle, prepared, *, timeout_seconds=None, include_attempts=false))]
pub(crate) fn replace_item<'py>(
    py: Python<'py>,
    driver_handle: &Bound<'_, PyAny>,
    prepared: &Bound<'py, PyAny>,
    timeout_seconds: Option<f64>,
    include_attempts: bool,
) -> PyResult<Bound<'py, PyTuple>> {
    super::validate_prepared_operation(prepared, "replace_item")?;
    let ItemBodyInputs {
        container_link,
        partition_key,
        mut modifiers,
        item_id,
        body_bytes,
    } = extract_replace_item_inputs(prepared, REPLACE_ITEM_ID_REQUIRED)?;
    modifiers.remaining_binding_timeout =
        crate::wire::deadline::parse_remaining_timeout(timeout_seconds)?;
    let target = item_target(prepared, || Ok(item_id))?;

    execute_item_operation_sync(
        py,
        &*driver_handle.extract::<PyRef<'_, crate::runtime::DriverHandle>>()?,
        &container_link,
        partition_key,
        modifiers,
        target,
        body_bytes,
        "replace_item",
        true,
        include_attempts,
        #[cfg(feature = "test-probes")]
        false,
        |item_ref, body| CosmosOperation::replace_item(item_ref).with_body(body),
    )
}

/// Delete an item by its `_self` link or id. Needs an explicit partition key.
/// Sends no body.
#[pyfunction]
#[pyo3(signature = (driver_handle, prepared, *, timeout_seconds=None, include_attempts=false))]
pub(crate) fn delete_item<'py>(
    py: Python<'py>,
    driver_handle: &Bound<'_, PyAny>,
    prepared: &Bound<'py, PyAny>,
    timeout_seconds: Option<f64>,
    include_attempts: bool,
) -> PyResult<Bound<'py, PyTuple>> {
    super::validate_prepared_operation(prepared, "delete_item")?;
    let ItemInputs {
        container_link,
        partition_key,
        mut modifiers,
        target,
    } = extract_item_inputs(
        prepared,
        DELETE_ITEM_ID_REQUIRED,
        DELETE_ITEM_PARTITION_KEY_REQUIRED,
    )?;
    modifiers.remaining_binding_timeout =
        crate::wire::deadline::parse_remaining_timeout(timeout_seconds)?;

    execute_item_operation_sync(
        py,
        &*driver_handle.extract::<PyRef<'_, crate::runtime::DriverHandle>>()?,
        &container_link,
        partition_key,
        modifiers,
        target,
        Vec::new(),
        "delete_item",
        false,
        include_attempts,
        #[cfg(feature = "test-probes")]
        false,
        |item_ref, _| CosmosOperation::delete_item(item_ref),
    )
}

/// Read an item by its `_self` link or id. Needs an explicit partition key.
/// Sends no body. If-None-Match is sent as given.
#[cfg(not(feature = "test-probes"))]
#[pyfunction]
#[pyo3(signature = (driver_handle, prepared, *, timeout_seconds=None, include_attempts=false))]
pub(crate) fn read_item<'py>(
    py: Python<'py>,
    driver_handle: &Bound<'_, PyAny>,
    prepared: &Bound<'py, PyAny>,
    timeout_seconds: Option<f64>,
    include_attempts: bool,
) -> PyResult<Bound<'py, PyTuple>> {
    read_item_impl(
        py,
        driver_handle,
        prepared,
        timeout_seconds,
        include_attempts,
    )
}

#[cfg(feature = "test-probes")]
#[pyfunction]
#[pyo3(signature = (driver_handle, prepared, *, timeout_seconds=None, include_attempts=false, include_fault_diagnostics=false))]
pub(crate) fn read_item<'py>(
    py: Python<'py>,
    driver_handle: &Bound<'_, PyAny>,
    prepared: &Bound<'py, PyAny>,
    timeout_seconds: Option<f64>,
    include_attempts: bool,
    include_fault_diagnostics: bool,
) -> PyResult<Bound<'py, PyTuple>> {
    read_item_impl(
        py,
        driver_handle,
        prepared,
        timeout_seconds,
        include_attempts,
        include_fault_diagnostics,
    )
}

fn read_item_impl<'py>(
    py: Python<'py>,
    driver_handle: &Bound<'_, PyAny>,
    prepared: &Bound<'py, PyAny>,
    timeout_seconds: Option<f64>,
    include_attempts: bool,
    #[cfg(feature = "test-probes")] include_fault_diagnostics: bool,
) -> PyResult<Bound<'py, PyTuple>> {
    super::validate_prepared_operation(prepared, "read_item")?;
    let ItemInputs {
        container_link,
        partition_key,
        mut modifiers,
        target,
    } = extract_read_item_inputs(prepared)?;
    modifiers.remaining_binding_timeout =
        crate::wire::deadline::parse_remaining_timeout(timeout_seconds)?;

    execute_item_operation_sync(
        py,
        &*driver_handle.extract::<PyRef<'_, crate::runtime::DriverHandle>>()?,
        &container_link,
        partition_key,
        modifiers,
        target,
        Vec::new(),
        "read_item",
        false,
        include_attempts,
        #[cfg(feature = "test-probes")]
        include_fault_diagnostics,
        |item_ref, _| CosmosOperation::read_item(item_ref),
    )
}

/// Change parts of an item without sending the whole item. The body is
/// `{"operations": [...]}` with an optional `"condition"`. Needs an explicit
/// partition key and an item id or `_self` link.
///
/// If-None-Match is rejected and If-Match is checked as described in
/// `patch_precondition`. With a `"condition"`, the patch always runs on the
/// service backend; without one, the driver chooses how to run it.
#[pyfunction]
#[pyo3(signature = (driver_handle, prepared, *, timeout_seconds=None, include_attempts=false))]
pub(crate) fn patch_item<'py>(
    py: Python<'py>,
    driver_handle: &Bound<'_, PyAny>,
    prepared: &Bound<'py, PyAny>,
    timeout_seconds: Option<f64>,
    include_attempts: bool,
) -> PyResult<Bound<'py, PyTuple>> {
    super::validate_prepared_operation(prepared, "patch_item")?;
    let BodyInputs {
        container_link,
        partition_key,
        mut modifiers,
        body_bytes,
    } = extract_body_inputs(prepared)?;
    let target = item_target(prepared, || {
        extract_required_item_id(prepared, PATCH_ITEM_ID_REQUIRED)
    })?;
    modifiers.remaining_binding_timeout =
        crate::wire::deadline::parse_remaining_timeout(timeout_seconds)?;
    let precondition = patch_precondition(&mut modifiers, &body_bytes)?;
    if matches!(partition_key, BindingPartitionKey::Extract) {
        return Err(PyValueError::new_err(
            "patch_item requires an explicit partition key",
        ));
    }

    execute_item_operation_sync(
        py,
        &*driver_handle.extract::<PyRef<'_, crate::runtime::DriverHandle>>()?,
        &container_link,
        partition_key,
        modifiers,
        target,
        body_bytes,
        "patch_item",
        true,
        include_attempts,
        #[cfg(feature = "test-probes")]
        false,
        move |item_ref, body| patch_operation(item_ref, body, precondition),
    )
}

/// Async form of `create_item`. Returns an awaitable that gives the same result.
#[cfg(not(feature = "test-probes"))]
#[pyfunction]
#[pyo3(signature = (driver_handle, prepared, *, timeout_seconds=None, include_attempts=false))]
pub(crate) fn create_item_async<'py>(
    py: Python<'py>,
    driver_handle: &Bound<'_, PyAny>,
    prepared: &Bound<'py, PyAny>,
    timeout_seconds: Option<f64>,
    include_attempts: bool,
) -> PyResult<Bound<'py, PyAny>> {
    create_item_async_impl(
        py,
        driver_handle,
        prepared,
        timeout_seconds,
        include_attempts,
    )
}

#[cfg(feature = "test-probes")]
#[pyfunction]
#[pyo3(signature = (driver_handle, prepared, *, timeout_seconds=None, include_attempts=false, include_fault_diagnostics=false))]
pub(crate) fn create_item_async<'py>(
    py: Python<'py>,
    driver_handle: &Bound<'_, PyAny>,
    prepared: &Bound<'py, PyAny>,
    timeout_seconds: Option<f64>,
    include_attempts: bool,
    include_fault_diagnostics: bool,
) -> PyResult<Bound<'py, PyAny>> {
    create_item_async_impl(
        py,
        driver_handle,
        prepared,
        timeout_seconds,
        include_attempts,
        include_fault_diagnostics,
    )
}

fn create_item_async_impl<'py>(
    py: Python<'py>,
    driver_handle: &Bound<'_, PyAny>,
    prepared: &Bound<'py, PyAny>,
    timeout_seconds: Option<f64>,
    include_attempts: bool,
    #[cfg(feature = "test-probes")] include_fault_diagnostics: bool,
) -> PyResult<Bound<'py, PyAny>> {
    super::validate_prepared_operation(prepared, "create_item")?;
    let ItemBodyInputs {
        container_link,
        partition_key,
        mut modifiers,
        item_id,
        body_bytes,
    } = extract_create_body_inputs(prepared)?;
    modifiers.remaining_binding_timeout =
        crate::wire::deadline::parse_remaining_timeout(timeout_seconds)?;

    execute_item_operation_async(
        py,
        &*driver_handle.extract::<PyRef<'_, crate::runtime::DriverHandle>>()?,
        &container_link,
        partition_key,
        modifiers,
        item_id.into(),
        body_bytes,
        "create_item",
        true,
        include_attempts,
        #[cfg(feature = "test-probes")]
        include_fault_diagnostics,
        #[cfg(feature = "test-probes")]
        None,
        |item_ref, body| CosmosOperation::create_item(item_ref).with_body(body),
    )
}

/// Async form of `upsert_item`. Returns an awaitable that gives the same result.
#[cfg(not(feature = "test-probes"))]
#[pyfunction]
#[pyo3(signature = (driver_handle, prepared, *, timeout_seconds=None, include_attempts=false))]
pub(crate) fn upsert_item_async<'py>(
    py: Python<'py>,
    driver_handle: &Bound<'_, PyAny>,
    prepared: &Bound<'py, PyAny>,
    timeout_seconds: Option<f64>,
    include_attempts: bool,
) -> PyResult<Bound<'py, PyAny>> {
    upsert_item_async_impl(
        py,
        driver_handle,
        prepared,
        timeout_seconds,
        include_attempts,
    )
}

#[cfg(feature = "test-probes")]
#[pyfunction]
#[pyo3(signature = (driver_handle, prepared, *, timeout_seconds=None, include_attempts=false, include_fault_diagnostics=false))]
pub(crate) fn upsert_item_async<'py>(
    py: Python<'py>,
    driver_handle: &Bound<'_, PyAny>,
    prepared: &Bound<'py, PyAny>,
    timeout_seconds: Option<f64>,
    include_attempts: bool,
    include_fault_diagnostics: bool,
) -> PyResult<Bound<'py, PyAny>> {
    upsert_item_async_impl(
        py,
        driver_handle,
        prepared,
        timeout_seconds,
        include_attempts,
        include_fault_diagnostics,
    )
}

fn upsert_item_async_impl<'py>(
    py: Python<'py>,
    driver_handle: &Bound<'_, PyAny>,
    prepared: &Bound<'py, PyAny>,
    timeout_seconds: Option<f64>,
    include_attempts: bool,
    #[cfg(feature = "test-probes")] include_fault_diagnostics: bool,
) -> PyResult<Bound<'py, PyAny>> {
    super::validate_prepared_operation(prepared, "upsert_item")?;
    let ItemBodyInputs {
        container_link,
        partition_key,
        mut modifiers,
        item_id,
        body_bytes,
    } = extract_create_body_inputs(prepared)?;
    modifiers.remaining_binding_timeout =
        crate::wire::deadline::parse_remaining_timeout(timeout_seconds)?;

    execute_item_operation_async(
        py,
        &*driver_handle.extract::<PyRef<'_, crate::runtime::DriverHandle>>()?,
        &container_link,
        partition_key,
        modifiers,
        item_id.into(),
        body_bytes,
        "upsert_item",
        true,
        include_attempts,
        #[cfg(feature = "test-probes")]
        include_fault_diagnostics,
        #[cfg(feature = "test-probes")]
        None,
        |item_ref, body| CosmosOperation::upsert_item(item_ref).with_body(body),
    )
}

/// Async form of `replace_item`. Returns an awaitable that gives the same result.
#[pyfunction]
#[pyo3(signature = (driver_handle, prepared, *, timeout_seconds=None, include_attempts=false))]
pub(crate) fn replace_item_async<'py>(
    py: Python<'py>,
    driver_handle: &Bound<'_, PyAny>,
    prepared: &Bound<'py, PyAny>,
    timeout_seconds: Option<f64>,
    include_attempts: bool,
) -> PyResult<Bound<'py, PyAny>> {
    super::validate_prepared_operation(prepared, "replace_item")?;
    let ItemBodyInputs {
        container_link,
        partition_key,
        mut modifiers,
        item_id,
        body_bytes,
    } = extract_replace_item_inputs(prepared, REPLACE_ITEM_ID_REQUIRED)?;
    modifiers.remaining_binding_timeout =
        crate::wire::deadline::parse_remaining_timeout(timeout_seconds)?;
    let target = item_target(prepared, || Ok(item_id))?;

    execute_item_operation_async(
        py,
        &*driver_handle.extract::<PyRef<'_, crate::runtime::DriverHandle>>()?,
        &container_link,
        partition_key,
        modifiers,
        target,
        body_bytes,
        "replace_item",
        true,
        include_attempts,
        #[cfg(feature = "test-probes")]
        false,
        #[cfg(feature = "test-probes")]
        None,
        |item_ref, body| CosmosOperation::replace_item(item_ref).with_body(body),
    )
}

/// Async form of `delete_item`. Returns an awaitable that gives the same result.
#[pyfunction]
#[pyo3(signature = (driver_handle, prepared, *, timeout_seconds=None, include_attempts=false))]
pub(crate) fn delete_item_async<'py>(
    py: Python<'py>,
    driver_handle: &Bound<'_, PyAny>,
    prepared: &Bound<'py, PyAny>,
    timeout_seconds: Option<f64>,
    include_attempts: bool,
) -> PyResult<Bound<'py, PyAny>> {
    super::validate_prepared_operation(prepared, "delete_item")?;
    let ItemInputs {
        container_link,
        partition_key,
        mut modifiers,
        target,
    } = extract_item_inputs(
        prepared,
        DELETE_ITEM_ID_REQUIRED,
        DELETE_ITEM_PARTITION_KEY_REQUIRED,
    )?;
    modifiers.remaining_binding_timeout =
        crate::wire::deadline::parse_remaining_timeout(timeout_seconds)?;

    execute_item_operation_async(
        py,
        &*driver_handle.extract::<PyRef<'_, crate::runtime::DriverHandle>>()?,
        &container_link,
        partition_key,
        modifiers,
        target,
        Vec::new(),
        "delete_item",
        false,
        include_attempts,
        #[cfg(feature = "test-probes")]
        false,
        #[cfg(feature = "test-probes")]
        None,
        |item_ref, _| CosmosOperation::delete_item(item_ref),
    )
}

/// Async form of `read_item`. Returns an awaitable that gives the same result.
#[cfg(not(feature = "test-probes"))]
#[pyfunction]
#[pyo3(signature = (driver_handle, prepared, *, timeout_seconds=None, include_attempts=false))]
pub(crate) fn read_item_async<'py>(
    py: Python<'py>,
    driver_handle: &Bound<'_, PyAny>,
    prepared: &Bound<'py, PyAny>,
    timeout_seconds: Option<f64>,
    include_attempts: bool,
) -> PyResult<Bound<'py, PyAny>> {
    read_item_async_impl(
        py,
        driver_handle,
        prepared,
        timeout_seconds,
        include_attempts,
    )
}

/// Test-build form of `read_item_async`. Also accepts `_debug_lifecycle`, which
/// records whether the async work was created, scheduled, running, completed or
/// dropped.
#[cfg(feature = "test-probes")]
#[pyfunction]
#[pyo3(signature = (driver_handle, prepared, *, timeout_seconds=None, include_attempts=false, include_fault_diagnostics=false, _debug_lifecycle=None))]
pub(crate) fn read_item_async<'py>(
    py: Python<'py>,
    driver_handle: &Bound<'_, PyAny>,
    prepared: &Bound<'py, PyAny>,
    timeout_seconds: Option<f64>,
    include_attempts: bool,
    include_fault_diagnostics: bool,
    _debug_lifecycle: Option<PyRef<'py, crate::wire::lifecycle::AsyncOperationProbe>>,
) -> PyResult<Bound<'py, PyAny>> {
    read_item_async_impl(
        py,
        driver_handle,
        prepared,
        timeout_seconds,
        include_attempts,
        include_fault_diagnostics,
        _debug_lifecycle,
    )
}

fn read_item_async_impl<'py>(
    py: Python<'py>,
    driver_handle: &Bound<'_, PyAny>,
    prepared: &Bound<'py, PyAny>,
    timeout_seconds: Option<f64>,
    include_attempts: bool,
    #[cfg(feature = "test-probes")] include_fault_diagnostics: bool,
    #[cfg(feature = "test-probes")] lifecycle_probe: Option<
        PyRef<'py, crate::wire::lifecycle::AsyncOperationProbe>,
    >,
) -> PyResult<Bound<'py, PyAny>> {
    super::validate_prepared_operation(prepared, "read_item")?;
    let ItemInputs {
        container_link,
        partition_key,
        mut modifiers,
        target,
    } = extract_read_item_inputs(prepared)?;
    modifiers.remaining_binding_timeout =
        crate::wire::deadline::parse_remaining_timeout(timeout_seconds)?;

    execute_item_operation_async(
        py,
        &*driver_handle.extract::<PyRef<'_, crate::runtime::DriverHandle>>()?,
        &container_link,
        partition_key,
        modifiers,
        target,
        Vec::new(),
        "read_item",
        false,
        include_attempts,
        #[cfg(feature = "test-probes")]
        include_fault_diagnostics,
        #[cfg(feature = "test-probes")]
        lifecycle_probe.map(|probe| probe.state.clone()),
        |item_ref, _| CosmosOperation::read_item(item_ref),
    )
}

/// Async form of `patch_item`. Returns an awaitable that gives the same result.
#[pyfunction]
#[pyo3(signature = (driver_handle, prepared, *, timeout_seconds=None, include_attempts=false))]
pub(crate) fn patch_item_async<'py>(
    py: Python<'py>,
    driver_handle: &Bound<'_, PyAny>,
    prepared: &Bound<'py, PyAny>,
    timeout_seconds: Option<f64>,
    include_attempts: bool,
) -> PyResult<Bound<'py, PyAny>> {
    super::validate_prepared_operation(prepared, "patch_item")?;
    let BodyInputs {
        container_link,
        partition_key,
        mut modifiers,
        body_bytes,
    } = extract_body_inputs(prepared)?;
    let target = item_target(prepared, || {
        extract_required_item_id(prepared, PATCH_ITEM_ID_REQUIRED)
    })?;
    modifiers.remaining_binding_timeout =
        crate::wire::deadline::parse_remaining_timeout(timeout_seconds)?;
    let precondition = patch_precondition(&mut modifiers, &body_bytes)?;
    if matches!(partition_key, BindingPartitionKey::Extract) {
        return Err(PyValueError::new_err(
            "patch_item requires an explicit partition key",
        ));
    }

    execute_item_operation_async(
        py,
        &*driver_handle.extract::<PyRef<'_, crate::runtime::DriverHandle>>()?,
        &container_link,
        partition_key,
        modifiers,
        target,
        body_bytes,
        "patch_item",
        true,
        include_attempts,
        #[cfg(feature = "test-probes")]
        false,
        #[cfg(feature = "test-probes")]
        None,
        move |item_ref, body| patch_operation(item_ref, body, precondition),
    )
}

#[cfg(test)]
mod tests {
    use super::*;
    use azure_core::http::headers::HeaderValue;
    use azure_data_cosmos_driver::{
        in_memory_emulator::{
            ContainerConfig, InMemoryEmulatorHttpClient, VirtualAccountConfig, VirtualRegion,
        },
        models::{AccountReference, PartitionKey, PartitionKeyDefinition},
        options::{BinaryEncodingOptions, DriverOptions, OperationOptionsBuilder},
    };
    use pyo3::types::{PyBytes, PyDict};
    use std::{borrow::Cow, sync::Arc};

    fn prepared_request<'py>(py: Python<'py>, op: &str) -> Bound<'py, PyAny> {
        let prepared = py
            .import_bound("types")
            .unwrap()
            .getattr("SimpleNamespace")
            .unwrap()
            .call0()
            .unwrap();
        prepared
            .setattr("container_link", "dbs/db/colls/c")
            .unwrap();
        prepared
            .setattr(
                "partition_key",
                crate::wire::partition_key_input::test_partition_key(py, Some("[\"pk\"]")),
            )
            .unwrap();
        prepared.setattr("item_id", "item").unwrap();
        prepared.setattr("item_self_link", py.None()).unwrap();
        prepared.setattr("op", op).unwrap();
        prepared.setattr("protocol_version", 3).unwrap();
        prepared.setattr("headers", PyDict::new_bound(py)).unwrap();
        prepared
            .setattr("settings", crate::wire::settings::test_settings(py))
            .unwrap();
        prepared
    }

    fn modifiers(py: Python<'_>) -> RequestHeadersAndOptions {
        extract_item_operation_inputs(&prepared_request(py, "patch_item"))
            .unwrap()
            .2
    }

    fn read_error<'py>(py: Python<'py>, prepared: &Bound<'py, PyAny>, asynchronous: bool) -> PyErr {
        let handle = pyo3::types::PyString::new_bound(py, "invalid-driver-handle");
        let result = if asynchronous {
            read_item_async(
                py,
                handle.as_any(),
                prepared,
                None,
                false,
                #[cfg(feature = "test-probes")]
                false,
                #[cfg(feature = "test-probes")]
                None,
            )
            .map(|_| ())
        } else {
            read_item(
                py,
                handle.as_any(),
                prepared,
                None,
                false,
                #[cfg(feature = "test-probes")]
                false,
            )
            .map(|_| ())
        };
        result.unwrap_err()
    }

    #[test]
    fn read_prefers_self_link_and_rejects_bad_targets_before_driver_lookup() {
        crate::test_support::prepare_python();
        Python::with_gil(|py| {
            let prepared = prepared_request(py, "read_item");
            assert!(matches!(
                extract_read_item_inputs(&prepared).unwrap().target,
                ItemTarget::Name(id) if id == "item"
            ));
            prepared
                .setattr(
                    "item_self_link",
                    "dbs/AQAAAA==/colls/AQAAAIABAAA=/docs/AQAAAIABAAABAAAAAAAAAA==/",
                )
                .unwrap();
            for id in [py.None(), "different-item".into_py(py), 42.into_py(py)] {
                prepared.setattr("item_id", id).unwrap();
                assert!(matches!(
                    extract_read_item_inputs(&prepared).unwrap().target,
                    ItemTarget::SelfLink { item, by_rid: true, .. }
                        if item == "AQAAAIABAAABAAAAAAAAAA=="
                ));
                for asynchronous in [false, true] {
                    let error = read_error(py, &prepared, asynchronous);
                    assert!(error.to_string().contains("_DriverHandle"));
                }
            }
            prepared.delattr("item_id").unwrap();
            assert!(matches!(
                extract_read_item_inputs(&prepared).unwrap().target,
                ItemTarget::SelfLink { item, by_rid: true, .. }
                    if item == "AQAAAIABAAABAAAAAAAAAA=="
            ));
            prepared.setattr("item_id", "item").unwrap();
            for link in ["", "dbs/db/colls/c", "dbs/db/colls/c/docs/"] {
                prepared.setattr("item_self_link", link).unwrap();
                for asynchronous in [false, true] {
                    let error = read_error(py, &prepared, asynchronous);
                    assert!(error.is_instance_of::<PyValueError>(py));
                    assert!(error.to_string().contains("target _self"));
                }
            }
            prepared.setattr("item_self_link", py.None()).unwrap();
            prepared.setattr("item_id", py.None()).unwrap();
            for asynchronous in [false, true] {
                let error = read_error(py, &prepared, asynchronous);
                assert!(error.is_instance_of::<PyValueError>(py));
                assert!(error.to_string().contains("item_id is required"));
            }
        });
    }

    #[test]
    fn patch_guard_is_typed_and_removed_from_custom_headers() {
        crate::test_support::prepare_python();
        Python::with_gil(|py| {
            for etag in ["\"v1\"", "*"] {
                let mut modifiers = modifiers(py);
                modifiers
                    .custom_headers
                    .insert(HeaderName::from_static("if-match"), HeaderValue::from(etag));
                let guard = patch_precondition(&mut modifiers, br#"{"operations":[]}"#).unwrap();
                assert_eq!(guard, Some(Precondition::if_match(etag)));
                assert!(!modifiers
                    .custom_headers
                    .contains_key(&HeaderName::from_static("if-match")));
            }
        });
    }

    #[test]
    fn patch_rejects_if_none_match_before_driver_lookup() {
        crate::test_support::prepare_python();
        Python::with_gil(|py| {
            let prepared = prepared_request(py, "patch_item");
            for body in [
                br#"{"operations":[{"op":"set","path":"/n","value":2}]}"#.as_slice(),
                br#"{"condition":"FROM c","operations":[{"op":"set","path":"/n","value":2}]}"#
                    .as_slice(),
            ] {
                let headers = PyDict::new_bound(py);
                headers.set_item("IF-NONE-MATCH", "*").unwrap();
                prepared.setattr("headers", headers).unwrap();
                prepared
                    .setattr("body_bytes", PyBytes::new_bound(py, body))
                    .unwrap();
                for include_attempts in [false, true] {
                    assert!(patch_item(
                        py,
                        pyo3::types::PyString::new_bound(py, "unused-handle").as_any(),
                        &prepared,
                        None,
                        include_attempts
                    )
                    .unwrap_err()
                    .is_instance_of::<PyNotImplementedError>(py));
                    assert!(patch_item_async(
                        py,
                        pyo3::types::PyString::new_bound(py, "unused-handle").as_any(),
                        &prepared,
                        None,
                        include_attempts
                    )
                    .unwrap_err()
                    .is_instance_of::<PyNotImplementedError>(py));
                }
            }
        });
    }

    #[test]
    fn filtered_patch_selects_server_side_without_losing_if_match() {
        crate::test_support::prepare_python();
        Python::with_gil(|py| {
            for op in ["set", "incr"] {
                let body = serde_json::to_vec(&serde_json::json!({
                    "condition": "FROM c WHERE c.n = 0",
                    "operations": [{"op": op, "path": "/n", "value": 1}],
                }))
                .unwrap();
                let mut settings = modifiers(py);
                settings.custom_headers.insert(
                    HeaderName::from_static("if-match"),
                    HeaderValue::from_static("\"v1\""),
                );
                let guard = patch_precondition(&mut settings, &body).unwrap();
                assert_eq!(guard, Some(Precondition::if_match("\"v1\"")));
                assert_eq!(settings.patch_strategy, Some(PatchStrategy::ServerSide));
                assert!(settings.custom_headers.is_empty());
            }
            let mut settings = modifiers(py);
            patch_precondition(&mut settings, br#"{"operations":[]}"#).unwrap();
            assert_eq!(settings.patch_strategy, None);
            for body in [
                br#"{"condition":7,"operations":[]}"#.as_slice(),
                br#"{"condition":null,"operations":[]}"#.as_slice(),
                b"invalid",
            ] {
                assert!(patch_precondition(&mut modifiers(py), body)
                    .unwrap_err()
                    .is_instance_of::<PyValueError>(py));
            }
        });
    }

    #[tokio::test]
    async fn guarded_auto_patch_handles_server_and_client_side_mutations() {
        crate::test_support::prepare_python();
        let url = azure_core::http::Url::parse("https://patch.emulator.local").unwrap();
        let config =
            VirtualAccountConfig::new(vec![VirtualRegion::new("East US", url.clone())]).unwrap();
        let emulator = Arc::new(InMemoryEmulatorHttpClient::new(config));
        emulator.store().create_database("db");
        emulator.store().create_container_with_config(
            "db",
            "c",
            PartitionKeyDefinition::new(vec![Cow::Borrowed("/pk")]),
            ContainerConfig::new()
                .with_partition_count(1)
                .build()
                .unwrap(),
        );
        let runtime = emulator.runtime_builder().build().await.unwrap();
        let options = OperationOptionsBuilder::new()
            .with_binary_encoding(BinaryEncodingOptions::new().with_enabled(false))
            .build();
        let driver = runtime
            .create_driver(
                DriverOptions::builder(AccountReference::with_account_key(url, "ZW11bGF0b3Ita2V5"))
                    .with_operation_options(options)
                    .build(),
            )
            .await
            .unwrap();
        let container = driver
            .resolve_container("db", "c", Default::default())
            .await
            .unwrap();
        let item = ItemReference::from_name(&container, PartitionKey::from("pk"), "item");
        driver
            .execute_singleton_operation(
                CosmosOperation::create_item(item.clone())
                    .with_body(br#"{"id":"item","pk":"pk","n":0}"#.to_vec()),
                Default::default(),
            )
            .await
            .unwrap();
        for op in ["set", "incr"] {
            let read = driver
                .execute_singleton_operation(
                    CosmosOperation::read_item(item.clone()),
                    Default::default(),
                )
                .await
                .unwrap();
            let etag = read
                .headers()
                .to_raw_headers()
                .iter()
                .find(|(name, _)| name.as_str() == "etag")
                .map(|(_, value)| value.as_str().to_owned())
                .unwrap();
            let body = serde_json::to_vec(&serde_json::json!({
                "operations": [{"op": op, "path": "/n", "value": 2}]
            }))
            .unwrap();
            let guard = Python::with_gil(|py| {
                let mut modifiers = modifiers(py);
                modifiers.custom_headers.insert(
                    HeaderName::from_static("if-match"),
                    HeaderValue::from(etag.clone()),
                );
                patch_precondition(&mut modifiers, &body).unwrap()
            });
            let success = driver
                .execute_singleton_operation(
                    patch_operation(item.clone(), body.clone(), guard.clone()),
                    Default::default(),
                )
                .await
                .unwrap();
            assert_eq!(u16::from(success.status().status_code()), 200);
            let rejected = driver
                .execute_singleton_operation(
                    patch_operation(item.clone(), body, guard),
                    Default::default(),
                )
                .await
                .unwrap_err();
            assert_eq!(u16::from(rejected.status().status_code()), 412);
        }
        let final_read = driver
            .execute_singleton_operation(CosmosOperation::read_item(item), Default::default())
            .await
            .unwrap();
        let azure_data_cosmos_driver::models::ResponseBody::Bytes(bytes) = final_read.body() else {
            panic!("expected JSON point response");
        };
        let body: serde_json::Value = serde_json::from_slice(bytes).unwrap();
        assert_eq!(
            body["n"], 4,
            "rejected guards must never reapply a mutation"
        );
    }
}
