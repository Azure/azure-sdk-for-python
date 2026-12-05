// Copyright (c) Microsoft Corporation. All rights reserved.
// Licensed under the MIT License.

use crate::wire::partition_key_input::BindingPartitionKey;
use crate::wire::{
    execute_item_operation_async, execute_item_operation_sync, extract_item_operation_inputs,
    extract_required_item_id, ItemTarget, RequestHeadersAndOptions,
};

use pyo3::types::PyTuple;
use pyo3::{exceptions::PyValueError, prelude::*};

const READ_ITEM_ID_REQUIRED: &str =
    "read_item: PreparedRequest.item_id is required for read operations";
const READ_ITEM_PARTITION_KEY_REQUIRED: &str = "read_item requires an explicit partition key";

/// Inputs shared by sync and async reads.
struct ItemInputs {
    container_link: String,
    partition_key: BindingPartitionKey,
    modifiers: RequestHeadersAndOptions,
    target: ItemTarget,
}

fn extract_read_item_inputs(prepared: &Bound<'_, PyAny>) -> PyResult<ItemInputs> {
    crate::wire::settings::validate_request_protocol(prepared)?;
    if prepared.getattr("op")?.extract::<String>()? != "read_item" {
        return Err(PyValueError::new_err(
            "PreparedRequest.op does not match the operation read_item",
        ));
    }
    let (container_link, partition_key, modifiers) = extract_item_operation_inputs(prepared)?;
    if matches!(partition_key, BindingPartitionKey::Extract) {
        return Err(PyValueError::new_err(READ_ITEM_PARTITION_KEY_REQUIRED));
    }
    let target = item_target(prepared, || {
        extract_required_item_id(prepared, READ_ITEM_ID_REQUIRED)
    })?;
    Ok(ItemInputs {
        container_link,
        partition_key,
        modifiers,
        target,
    })
}

/// Choose which item to target. Use the item's `_self` link when the SDK has it
/// (the customer passed the item as a dict). Otherwise use the item id.
fn item_target(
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

/// Read an item by its `_self` link or id. Needs an explicit partition key.
/// Sends no body. If-None-Match is sent as given.
#[pyfunction]
#[pyo3(signature = (driver_handle, prepared, *, timeout_seconds=None, include_attempts=false))]
pub(crate) fn read_item<'py>(
    py: Python<'py>,
    driver_handle: &Bound<'_, PyAny>,
    prepared: &Bound<'py, PyAny>,
    timeout_seconds: Option<f64>,
    include_attempts: bool,
) -> PyResult<Bound<'py, PyTuple>> {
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
        "read_item",
        include_attempts,
    )
}

/// Async form of `read_item`. Returns an awaitable that gives the same result.
#[pyfunction]
#[pyo3(signature = (driver_handle, prepared, *, timeout_seconds=None, include_attempts=false))]
pub(crate) fn read_item_async<'py>(
    py: Python<'py>,
    driver_handle: &Bound<'_, PyAny>,
    prepared: &Bound<'py, PyAny>,
    timeout_seconds: Option<f64>,
    include_attempts: bool,
) -> PyResult<Bound<'py, PyAny>> {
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
        "read_item",
        include_attempts,
    )
}
