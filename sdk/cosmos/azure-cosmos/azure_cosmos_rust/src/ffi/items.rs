// Copyright (c) Microsoft Corporation. All rights reserved.
// Licensed under the MIT License.

//! Functions for single items: create, upsert, replace, delete, read, and
//! patch. Each has a sync form and an async form.

use super::*;
use crate::wire::{execute_item_operation_async, execute_item_operation_sync};
use azure_core::http::headers::HeaderName;
use azure_data_cosmos_driver::models::{
    CosmosOperation, ItemReference, PatchInstructions, PatchTrackingId, Precondition,
};
use azure_data_cosmos_driver::options::PatchStrategy;
use pyo3::exceptions::PyTypeError;
use std::str::FromStr;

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

/// Read an optional text attribute and parse it. A value that does not parse
/// raises ValueError with the message built by `message`.
fn extract_parsed_attr<T: FromStr>(
    prepared: &Bound<'_, PyAny>,
    name: &str,
    message: impl FnOnce(T::Err) -> String,
) -> PyResult<Option<T>> {
    prepared
        .getattr(name)?
        .extract::<Option<String>>()?
        .as_deref()
        .map(str::parse::<T>)
        .transpose()
        .map_err(|error| PyValueError::new_err(message(error)))
}

/// Check the patch conditions and return the If-Match condition, if any.
///
/// - An If-None-Match header raises TypeError.
/// - A body `"condition"` must be a string and defaults to server-side PATCH.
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
        return Err(PyTypeError::new_err(
            "patch_item does not support If-None-Match.",
        ));
    }
    let payload: serde_json::Value = serde_json::from_slice(body)
        .map_err(|error| PyValueError::new_err(format!("Invalid patch body: {error}")))?;
    let default_strategy = if let Some(condition) = payload.get("condition") {
        if !condition.is_string() {
            return Err(PyValueError::new_err(
                "patch_item condition must be a string.",
            ));
        }
        PatchStrategy::ServerSide
    } else {
        PatchStrategy::Auto
    };
    // Leaving this unset would let AZURE_COSMOS_PATCH_STRATEGY override Python's default.
    let strategy = *modifiers.patch_strategy.get_or_insert(default_strategy);
    modifiers.patch_tracking_id =
        effective_tracking_id(strategy, payload, modifiers.patch_tracking_id);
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

// Never generate an ID here. On a fallback read the driver treats any supplied ID
// as a possible retry, and cannot rule out a previous commit from a missing marker.
fn effective_tracking_id(
    strategy: PatchStrategy,
    payload: serde_json::Value,
    supplied: Option<PatchTrackingId>,
) -> Option<PatchTrackingId> {
    let id = supplied?;
    if strategy == PatchStrategy::ServerSide || payload.get("condition").is_some() {
        return None;
    }
    if strategy == PatchStrategy::ClientSide {
        return Some(id);
    }
    // Leave malformed instructions to the driver's normal validation path.
    let spec = serde_json::from_value::<PatchInstructions>(payload).ok()?;
    // Mirror Auto routing until the driver exposes MAX_SERVER_SIDE_PATCH_OPERATIONS.
    const MAX_SERVER_SIDE_PATCH_OPERATIONS: usize = 10;
    (spec.operations.len() > MAX_SERVER_SIDE_PATCH_OPERATIONS || !spec.is_retry_safe())
        .then_some(id)
}

/// Build the patch operation, adding the If-Match condition when there is one.
fn patch_operation(
    item: ItemReference,
    body: Vec<u8>,
    precondition: Option<Precondition>,
    tracking_id: Option<PatchTrackingId>,
) -> CosmosOperation {
    let mut operation = CosmosOperation::patch_item(item).with_body(body);
    if let Some(id) = tracking_id {
        operation = operation.with_patch_tracking_id(id);
    }
    match precondition {
        Some(precondition) => operation.with_precondition(precondition),
        None => operation,
    }
}

/// Everything a patch call needs, read and checked once for the sync and async forms.
struct PatchInputs {
    container_link: String,
    partition_key: BindingPartitionKey,
    modifiers: RequestHeadersAndOptions,
    target: ItemTarget,
    body_bytes: PyBackedBytes,
    precondition: Option<Precondition>,
}

fn prepare_patch(
    prepared: &Bound<'_, PyAny>,
    timeout_seconds: Option<f64>,
) -> PyResult<PatchInputs> {
    validate_prepared_operation(prepared, "patch_item")?;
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
    modifiers.patch_strategy =
        extract_parsed_attr::<PatchStrategy>(prepared, "patch_strategy", |error| {
            error.to_string()
        })?;
    modifiers.patch_tracking_id =
        extract_parsed_attr::<PatchTrackingId>(prepared, "patch_tracking_id", |error| {
            format!("Invalid patch_tracking_id: {error}")
        })?;
    let precondition = patch_precondition(&mut modifiers, &body_bytes)?;
    if matches!(partition_key, BindingPartitionKey::Extract) {
        return Err(PyValueError::new_err(
            "patch_item requires an explicit partition key",
        ));
    }
    Ok(PatchInputs {
        container_link,
        partition_key,
        modifiers,
        target,
        body_bytes,
        precondition,
    })
}

/// Defines the Python function `$name` on top of `$body`. Test-probe builds
/// accept one extra keyword, `include_fault_diagnostics`; normal builds do not
/// know about it, so passing it there raises a `TypeError`.
macro_rules! test_probe_entry_point {
    ($(#[$doc:meta])* $name:ident => $body:ident -> $ret:ident) => {
        $(#[$doc])*
        #[cfg(not(feature = "test-probes"))]
        #[pyfunction]
        #[pyo3(signature = (driver_handle, prepared, *, timeout_seconds=None))]
        pub(crate) fn $name<'py>(
            py: Python<'py>,
            driver_handle: &Bound<'_, PyAny>,
            prepared: &Bound<'py, PyAny>,
            timeout_seconds: Option<f64>,
        ) -> PyResult<Bound<'py, $ret>> {
            $body(py, driver_handle, prepared, timeout_seconds)
        }

        $(#[$doc])*
        #[cfg(feature = "test-probes")]
        #[pyfunction]
        #[pyo3(signature = (driver_handle, prepared, *, timeout_seconds=None, include_fault_diagnostics=false))]
        pub(crate) fn $name<'py>(
            py: Python<'py>,
            driver_handle: &Bound<'_, PyAny>,
            prepared: &Bound<'py, PyAny>,
            timeout_seconds: Option<f64>,
            include_fault_diagnostics: bool,
        ) -> PyResult<Bound<'py, $ret>> {
            $body(
                py,
                driver_handle,
                prepared,
                timeout_seconds,
                include_fault_diagnostics,
            )
        }
    };
}

test_probe_entry_point! {
    /// Create a new item. Fails if an item with the same id and partition key
    /// already exists. The id comes from `item_id`; if that is None or empty, it is
    /// read from the `"id"` field of the body.
    create_item => create_item_impl -> PyTuple
}

fn create_item_impl<'py>(
    py: Python<'py>,
    driver_handle: &Bound<'_, PyAny>,
    prepared: &Bound<'py, PyAny>,
    timeout_seconds: Option<f64>,
    #[cfg(feature = "test-probes")] include_fault_diagnostics: bool,
) -> PyResult<Bound<'py, PyTuple>> {
    validate_prepared_operation(prepared, "create_item")?;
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
        #[cfg(feature = "test-probes")]
        include_fault_diagnostics,
        |item_ref, body| CosmosOperation::create_item(item_ref).with_body(body),
    )
}

test_probe_entry_point! {
    /// Create the item, or replace it if an item with the same id and partition key
    /// already exists. If-Match and If-None-Match headers are sent unchanged.
    upsert_item => upsert_item_impl -> PyTuple
}

fn upsert_item_impl<'py>(
    py: Python<'py>,
    driver_handle: &Bound<'_, PyAny>,
    prepared: &Bound<'py, PyAny>,
    timeout_seconds: Option<f64>,
    #[cfg(feature = "test-probes")] include_fault_diagnostics: bool,
) -> PyResult<Bound<'py, PyTuple>> {
    validate_prepared_operation(prepared, "upsert_item")?;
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
#[pyo3(signature = (driver_handle, prepared, *, timeout_seconds=None))]
pub(crate) fn replace_item<'py>(
    py: Python<'py>,
    driver_handle: &Bound<'_, PyAny>,
    prepared: &Bound<'py, PyAny>,
    timeout_seconds: Option<f64>,
) -> PyResult<Bound<'py, PyTuple>> {
    validate_prepared_operation(prepared, "replace_item")?;
    let BodyInputs {
        container_link,
        partition_key,
        mut modifiers,
        body_bytes,
    } = extract_body_inputs(prepared)?;
    let target = item_target(prepared, || {
        extract_required_item_id(prepared, REPLACE_ITEM_ID_REQUIRED)
    })?;
    modifiers.remaining_binding_timeout =
        crate::wire::deadline::parse_remaining_timeout(timeout_seconds)?;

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
        #[cfg(feature = "test-probes")]
        false,
        |item_ref, body| CosmosOperation::replace_item(item_ref).with_body(body),
    )
}

/// Delete an item by its `_self` link or id. Needs an explicit partition key.
/// Sends no body.
#[pyfunction]
#[pyo3(signature = (driver_handle, prepared, *, timeout_seconds=None))]
pub(crate) fn delete_item<'py>(
    py: Python<'py>,
    driver_handle: &Bound<'_, PyAny>,
    prepared: &Bound<'py, PyAny>,
    timeout_seconds: Option<f64>,
) -> PyResult<Bound<'py, PyTuple>> {
    validate_prepared_operation(prepared, "delete_item")?;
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
        #[cfg(feature = "test-probes")]
        false,
        |item_ref, _| CosmosOperation::delete_item(item_ref),
    )
}

test_probe_entry_point! {
    /// Read an item by its `_self` link or id. Needs an explicit partition key.
    /// Sends no body. If-None-Match is sent as given.
    read_item => read_item_impl -> PyTuple
}

fn read_item_impl<'py>(
    py: Python<'py>,
    driver_handle: &Bound<'_, PyAny>,
    prepared: &Bound<'py, PyAny>,
    timeout_seconds: Option<f64>,
    #[cfg(feature = "test-probes")] include_fault_diagnostics: bool,
) -> PyResult<Bound<'py, PyTuple>> {
    validate_prepared_operation(prepared, "read_item")?;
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
        #[cfg(feature = "test-probes")]
        include_fault_diagnostics,
        |item_ref, _| CosmosOperation::read_item(item_ref),
    )
}

/// Change parts of an item without sending the whole item.
///
/// Patch requires a partition key and an item ID or self link. It accepts
/// If-Match, but not If-None-Match. A patch with a condition always runs on
/// the service backend; without one, the driver chooses how to run it.
#[pyfunction]
#[pyo3(signature = (driver_handle, prepared, *, timeout_seconds=None))]
pub(crate) fn patch_item<'py>(
    py: Python<'py>,
    driver_handle: &Bound<'_, PyAny>,
    prepared: &Bound<'py, PyAny>,
    timeout_seconds: Option<f64>,
) -> PyResult<Bound<'py, PyTuple>> {
    let PatchInputs {
        container_link,
        partition_key,
        modifiers,
        target,
        body_bytes,
        precondition,
    } = prepare_patch(prepared, timeout_seconds)?;
    let tracking_id = modifiers.patch_tracking_id;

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
        #[cfg(feature = "test-probes")]
        false,
        move |item_ref, body| patch_operation(item_ref, body, precondition.clone(), tracking_id),
    )
}

test_probe_entry_point! {
    /// Async form of `create_item`. Returns an awaitable that gives the same result.
    create_item_async => create_item_async_impl -> PyAny
}

fn create_item_async_impl<'py>(
    py: Python<'py>,
    driver_handle: &Bound<'_, PyAny>,
    prepared: &Bound<'py, PyAny>,
    timeout_seconds: Option<f64>,
    #[cfg(feature = "test-probes")] include_fault_diagnostics: bool,
) -> PyResult<Bound<'py, PyAny>> {
    validate_prepared_operation(prepared, "create_item")?;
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
        #[cfg(feature = "test-probes")]
        include_fault_diagnostics,
        #[cfg(feature = "test-probes")]
        None,
        |item_ref, body| CosmosOperation::create_item(item_ref).with_body(body),
    )
}

test_probe_entry_point! {
    /// Async form of `upsert_item`. Returns an awaitable that gives the same result.
    upsert_item_async => upsert_item_async_impl -> PyAny
}

fn upsert_item_async_impl<'py>(
    py: Python<'py>,
    driver_handle: &Bound<'_, PyAny>,
    prepared: &Bound<'py, PyAny>,
    timeout_seconds: Option<f64>,
    #[cfg(feature = "test-probes")] include_fault_diagnostics: bool,
) -> PyResult<Bound<'py, PyAny>> {
    validate_prepared_operation(prepared, "upsert_item")?;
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
        #[cfg(feature = "test-probes")]
        include_fault_diagnostics,
        #[cfg(feature = "test-probes")]
        None,
        |item_ref, body| CosmosOperation::upsert_item(item_ref).with_body(body),
    )
}

/// Async form of `replace_item`. Returns an awaitable that gives the same result.
#[pyfunction]
#[pyo3(signature = (driver_handle, prepared, *, timeout_seconds=None))]
pub(crate) fn replace_item_async<'py>(
    py: Python<'py>,
    driver_handle: &Bound<'_, PyAny>,
    prepared: &Bound<'py, PyAny>,
    timeout_seconds: Option<f64>,
) -> PyResult<Bound<'py, PyAny>> {
    validate_prepared_operation(prepared, "replace_item")?;
    let BodyInputs {
        container_link,
        partition_key,
        mut modifiers,
        body_bytes,
    } = extract_body_inputs(prepared)?;
    let target = item_target(prepared, || {
        extract_required_item_id(prepared, REPLACE_ITEM_ID_REQUIRED)
    })?;
    modifiers.remaining_binding_timeout =
        crate::wire::deadline::parse_remaining_timeout(timeout_seconds)?;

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
        #[cfg(feature = "test-probes")]
        false,
        #[cfg(feature = "test-probes")]
        None,
        |item_ref, body| CosmosOperation::replace_item(item_ref).with_body(body),
    )
}

/// Async form of `delete_item`. Returns an awaitable that gives the same result.
#[pyfunction]
#[pyo3(signature = (driver_handle, prepared, *, timeout_seconds=None))]
pub(crate) fn delete_item_async<'py>(
    py: Python<'py>,
    driver_handle: &Bound<'_, PyAny>,
    prepared: &Bound<'py, PyAny>,
    timeout_seconds: Option<f64>,
) -> PyResult<Bound<'py, PyAny>> {
    validate_prepared_operation(prepared, "delete_item")?;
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
#[pyo3(signature = (driver_handle, prepared, *, timeout_seconds=None))]
pub(crate) fn read_item_async<'py>(
    py: Python<'py>,
    driver_handle: &Bound<'_, PyAny>,
    prepared: &Bound<'py, PyAny>,
    timeout_seconds: Option<f64>,
) -> PyResult<Bound<'py, PyAny>> {
    read_item_async_impl(py, driver_handle, prepared, timeout_seconds)
}

/// Async form of `read_item`. Returns an awaitable that gives the same result.
/// Test-probe builds also accept `include_fault_diagnostics` and
/// `_debug_lifecycle`, a probe that records whether the read was scheduled,
/// running, completed or dropped.
#[cfg(feature = "test-probes")]
#[pyfunction]
#[pyo3(signature = (driver_handle, prepared, *, timeout_seconds=None, include_fault_diagnostics=false, _debug_lifecycle=None))]
pub(crate) fn read_item_async<'py>(
    py: Python<'py>,
    driver_handle: &Bound<'_, PyAny>,
    prepared: &Bound<'py, PyAny>,
    timeout_seconds: Option<f64>,
    include_fault_diagnostics: bool,
    _debug_lifecycle: Option<PyRef<'py, crate::wire::lifecycle::AsyncOperationProbe>>,
) -> PyResult<Bound<'py, PyAny>> {
    read_item_async_impl(
        py,
        driver_handle,
        prepared,
        timeout_seconds,
        include_fault_diagnostics,
        _debug_lifecycle.map(|probe| probe.state.clone()),
    )
}

fn read_item_async_impl<'py>(
    py: Python<'py>,
    driver_handle: &Bound<'_, PyAny>,
    prepared: &Bound<'py, PyAny>,
    timeout_seconds: Option<f64>,
    #[cfg(feature = "test-probes")] include_fault_diagnostics: bool,
    #[cfg(feature = "test-probes")] lifecycle_probe: Option<
        std::sync::Arc<std::sync::atomic::AtomicU8>,
    >,
) -> PyResult<Bound<'py, PyAny>> {
    validate_prepared_operation(prepared, "read_item")?;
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
        #[cfg(feature = "test-probes")]
        include_fault_diagnostics,
        #[cfg(feature = "test-probes")]
        lifecycle_probe,
        |item_ref, _| CosmosOperation::read_item(item_ref),
    )
}

/// Async form of `patch_item`. Returns an awaitable that gives the same result.
#[pyfunction]
#[pyo3(signature = (driver_handle, prepared, *, timeout_seconds=None))]
pub(crate) fn patch_item_async<'py>(
    py: Python<'py>,
    driver_handle: &Bound<'_, PyAny>,
    prepared: &Bound<'py, PyAny>,
    timeout_seconds: Option<f64>,
) -> PyResult<Bound<'py, PyAny>> {
    let PatchInputs {
        container_link,
        partition_key,
        modifiers,
        target,
        body_bytes,
        precondition,
    } = prepare_patch(prepared, timeout_seconds)?;
    let tracking_id = modifiers.patch_tracking_id;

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
        #[cfg(feature = "test-probes")]
        false,
        #[cfg(feature = "test-probes")]
        None,
        move |item_ref, body| patch_operation(item_ref, body, precondition.clone(), tracking_id),
    )
}

#[cfg(test)]
mod tests {
    use super::*;
    use azure_core::http::Url;
    use azure_data_cosmos_driver::{
        in_memory_emulator::{
            ContainerConfig, InMemoryEmulatorHttpClient, VirtualAccountConfig, VirtualRegion,
        },
        models::{AccountReference, PartitionKey, PartitionKeyDefinition, ResponseBody},
        options::{BinaryEncodingOptions, DriverOptions, OperationOptionsBuilder},
    };
    use pyo3::types::{PyBytes, PyDict};
    use std::sync::Arc;

    #[test]
    fn filtered_patch_preserves_if_match_and_runs_on_the_server() {
        let mut settings = RequestHeadersAndOptions::for_tests();
        let key = HeaderName::from_static("if-match");
        settings.custom_headers.insert(key.clone(), "\"v1\"".into());
        let guard = patch_precondition(
            &mut settings,
            br#"{"condition":"FROM c WHERE c.n = 0","operations":[]}"#,
        )
        .unwrap();
        assert_eq!(guard, Some(Precondition::if_match("\"v1\"")));
        assert!(!settings.custom_headers.contains_key(&key));
        assert_eq!(settings.patch_strategy, Some(PatchStrategy::ServerSide));
    }

    #[test]
    fn patch_pins_auto_without_a_filter_and_preserves_explicit_strategies() {
        let mut settings = RequestHeadersAndOptions::for_tests();
        patch_precondition(&mut settings, br#"{"operations":[]}"#).unwrap();
        assert_eq!(settings.patch_strategy, Some(PatchStrategy::Auto));

        settings.patch_strategy = Some(PatchStrategy::ClientSide);
        patch_precondition(&mut settings, br#"{"operations":[]}"#).unwrap();
        assert_eq!(settings.patch_strategy, Some(PatchStrategy::ClientSide));

        settings.patch_strategy = Some(PatchStrategy::Auto);
        patch_precondition(&mut settings, br#"{"condition":"FROM c WHERE c.n = 0"}"#).unwrap();
        assert_eq!(settings.patch_strategy, Some(PatchStrategy::Auto));
    }

    #[test]
    fn retry_safe_patches_only_keep_supplied_ids_for_client_execution() {
        let id = PatchTrackingId::new();
        let patch = |count| {
            let set = serde_json::json!({"op": "set", "path": "/count", "value": 1});
            serde_json::json!({"operations": vec![set; count]})
        };
        use PatchStrategy::{Auto, ClientSide};
        assert_eq!(effective_tracking_id(ClientSide, patch(1), None), None);
        assert_eq!(
            effective_tracking_id(ClientSide, patch(1), Some(id)),
            Some(id)
        );
        assert_eq!(effective_tracking_id(Auto, patch(10), Some(id)), None);
        assert_eq!(effective_tracking_id(Auto, patch(11), Some(id)), Some(id));
    }

    #[test]
    fn patch_rejects_unsupported_or_malformed_guards() {
        pyo3::Python::initialize();
        Python::attach(|py| {
            for (header, value, body, type_error) in [
                (Some("if-none-match"), "*", b"{}".as_slice(), true),
                (Some("if-match"), " ", b"{}".as_slice(), false),
                (None, "", br#"{"condition":42}"#.as_slice(), false),
            ] {
                let mut settings = RequestHeadersAndOptions::for_tests();
                if let Some(header) = header {
                    settings
                        .custom_headers
                        .insert(HeaderName::from_static(header), value.into());
                }
                let error = patch_precondition(&mut settings, body).unwrap_err();
                if type_error {
                    assert!(error.is_instance_of::<PyTypeError>(py));
                } else {
                    assert!(error.is_instance_of::<PyValueError>(py));
                }
            }
        });
    }

    /// A patch request with the given headers and body. Every setting that the
    /// test does not set reads as None. consistency_level is missing, because
    /// any value for it, even None, is rejected.
    fn patch_request<'py>(
        py: Python<'py>,
        headers: &Bound<'py, PyDict>,
        body: &[u8],
    ) -> Bound<'py, PyAny> {
        let module = PyModule::from_code(
            py,
            c"class Unset:\n    def __getattr__(self, name):\n        if name == 'consistency_level':\n            raise AttributeError(name)\n        return None\n\n\
             def request(headers, body):\n    settings = Unset()\n    settings.protocol_version = 4\n\
             \x20   settings.item, settings.query, settings.resource = Unset(), Unset(), Unset()\n\
             \x20   key = Unset()\n    key.kind, key.values = 'components', ('pk',)\n\
             \x20   prepared = Unset()\n\
             \x20   prepared.__dict__.update(op='patch_item', protocol_version=4, container_link='dbs/db/colls/c',\n\
             \x20       item_id='item', item_self_link=None, partition_key=key, headers=headers,\n\
             \x20       body_bytes=body, settings=settings)\n    return prepared\n",
            c"patch_request.py",
            c"patch_request",
        )
        .unwrap();
        module
            .getattr("request")
            .unwrap()
            .call1((headers, PyBytes::new(py, body)))
            .unwrap()
    }

    #[test]
    fn create_keeps_the_original_python_bytes_for_key_extraction_and_retry() {
        pyo3::Python::initialize();
        Python::attach(|py| {
            let body = br#"{"id":"item","pk":"A"}"#;
            let request = patch_request(py, &PyDict::new(py), body);
            request.setattr("op", "create_item").unwrap();
            let key = request.getattr("partition_key").unwrap();
            key.setattr("kind", "extract").unwrap();
            key.setattr("values", PyTuple::empty(py)).unwrap();
            let original = request.getattr("body_bytes").unwrap();
            let bytes = original.cast::<PyBytes>().unwrap().as_bytes();
            let inputs = extract_create_body_inputs(&request).unwrap();
            assert_eq!(inputs.body_bytes.as_ptr(), bytes.as_ptr());
        });
    }

    #[test]
    fn patch_rejects_if_none_match_before_driver_lookup() {
        pyo3::Python::initialize();
        Python::attach(|py| {
            // The handle is not a driver, so reaching the driver lookup would
            // raise a different TypeError that does not name If-None-Match.
            let handle = pyo3::types::PyString::new(py, "not-a-driver");
            for body in [
                br#"{"operations":[{"op":"set","path":"/n","value":2}]}"#.as_slice(),
                br#"{"condition":"FROM c","operations":[{"op":"set","path":"/n","value":2}]}"#
                    .as_slice(),
            ] {
                let headers = PyDict::new(py);
                headers.set_item("IF-NONE-MATCH", "*").unwrap();
                let prepared = patch_request(py, &headers, body);
                for error in [
                    patch_item(py, handle.as_any(), &prepared, None)
                        .map(|_| ())
                        .unwrap_err(),
                    patch_item_async(py, handle.as_any(), &prepared, None)
                        .map(|_| ())
                        .unwrap_err(),
                ] {
                    assert!(error.is_instance_of::<PyTypeError>(py));
                    assert!(error.to_string().contains("If-None-Match"), "{error}");
                }
            }
        });
    }

    #[test]
    fn request_for_another_operation_is_rejected_before_driver_lookup() {
        pyo3::Python::initialize();
        Python::attach(|py| {
            let handle = pyo3::types::PyString::new(py, "not-a-driver");
            let prepared = patch_request(py, &PyDict::new(py), b"{}");
            let handle = handle.as_any();
            for error in [
                read_item(
                    py,
                    handle,
                    &prepared,
                    None,
                    #[cfg(feature = "test-probes")]
                    false,
                )
                .map(|_| ()),
                read_item_async(
                    py,
                    handle,
                    &prepared,
                    None,
                    #[cfg(feature = "test-probes")]
                    false,
                    #[cfg(feature = "test-probes")]
                    None,
                )
                .map(|_| ()),
                delete_item(py, handle, &prepared, None).map(|_| ()),
                create_item(
                    py,
                    handle,
                    &prepared,
                    None,
                    #[cfg(feature = "test-probes")]
                    false,
                )
                .map(|_| ()),
                crate::wire::batch::execute_item_batch(py, handle, &prepared, None).map(|_| ()),
                crate::wire::batch::execute_item_batch_async(py, handle, &prepared, None)
                    .map(|_| ()),
            ]
            .map(Result::unwrap_err)
            {
                assert!(error.is_instance_of::<PyValueError>(py));
                assert!(error.to_string().contains("does not match"), "{error}");
            }
        });
    }

    #[test]
    fn sync_and_async_batches_require_an_explicit_key_before_driver_lookup() {
        pyo3::Python::initialize();
        Python::attach(|py| {
            let module = pyo3::wrap_pymodule!(crate::_rust)(py).into_bound(py);
            let prepared = patch_request(py, &PyDict::new(py), b"[]");
            prepared.setattr("op", "execute_item_batch").unwrap();
            let key = prepared.getattr("partition_key").unwrap();
            key.setattr("kind", "extract").unwrap();
            key.setattr("values", pyo3::types::PyTuple::empty(py))
                .unwrap();
            for name in ["execute_item_batch", "execute_item_batch_async"] {
                let error = module
                    .getattr(name)
                    .unwrap()
                    .call1((py.None(), &prepared))
                    .unwrap_err();
                assert!(error.is_instance_of::<PyValueError>(py));
                assert!(error.to_string().contains("explicit partition key"));
            }
        });
    }

    #[tokio::test]
    async fn guarded_auto_patch_handles_server_and_client_side_mutations() {
        pyo3::Python::initialize();
        let url = Url::parse("https://patch.emulator.local").unwrap();
        let emulator = Arc::new(InMemoryEmulatorHttpClient::new(
            VirtualAccountConfig::new(vec![VirtualRegion::new("East US", url.clone())]).unwrap(),
        ));
        emulator.store().create_database("db");
        emulator.store().create_container_with_config(
            "db",
            "c",
            PartitionKeyDefinition::new(vec!["/pk".into()]),
            ContainerConfig::new()
                .with_partition_count(1)
                .build()
                .unwrap(),
        );
        let runtime = emulator.runtime_builder().build().await.unwrap();
        let driver = runtime
            .create_driver(
                DriverOptions::builder(AccountReference::with_account_key(url, "ZW11bGF0b3Ita2V5"))
                    .with_operation_options(
                        OperationOptionsBuilder::new()
                            .with_binary_encoding(BinaryEncodingOptions::new().with_enabled(false))
                            .build(),
                    )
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
            let etag = read.headers().etag.as_ref().unwrap().to_string();
            let body = serde_json::to_vec(&serde_json::json!({
                "operations": [{"op": op, "path": "/n", "value": 2}]
            }))
            .unwrap();
            let mut settings = RequestHeadersAndOptions::for_tests();
            settings
                .custom_headers
                .insert(HeaderName::from_static("if-match"), etag.into());
            let guard = patch_precondition(&mut settings, &body).unwrap();
            let success = driver
                .execute_singleton_operation(
                    patch_operation(item.clone(), body.clone(), guard.clone(), None),
                    Default::default(),
                )
                .await
                .unwrap();
            assert_eq!(u16::from(success.status().status_code()), 200);
            // The same condition is now out of date, so the patch must not run again.
            let rejected = driver
                .execute_singleton_operation(
                    patch_operation(item.clone(), body, guard, None),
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
        let ResponseBody::Bytes(bytes) = final_read.body() else {
            panic!("Expected a JSON item");
        };
        let stored: serde_json::Value = serde_json::from_slice(bytes).unwrap();
        // set 2, then incr 2. The two rejected patches changed nothing.
        assert_eq!(stored["n"], 4);
    }
}
