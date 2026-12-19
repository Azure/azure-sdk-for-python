// Copyright (c) Microsoft Corporation. All rights reserved.
// Licensed under the MIT License.

//! Python entry points for items, databases, containers, feed ranges, and
//! provisioned throughput. Each submodule has the functions for one kind of
//! resource. This file has the input readers that several of them share.
//!
//! Each function checks that the request is for the expected operation, reads
//! its inputs, and runs it. Async forms check their inputs before returning the
//! awaitable. Checks that need the container's details, such as reading the
//! partition key from the body, run when the awaitable runs.

#[cfg(test)]
mod adapter_contract_tests;
mod containers;
mod databases;
mod feed_ranges;
mod items;
mod offers;

use crate::wire::{
    extract_body_bytes, extract_create_item_id, extract_database_prepared_inputs,
    extract_item_operation_inputs, extract_required_item_id,
    partition_key_input::BindingPartitionKey, run_create_database_operation,
    run_create_database_operation_async, run_delete_database_operation,
    run_delete_database_operation_async, run_get_throughput_operation,
    run_get_throughput_operation_async, run_list_databases_operation,
    run_list_databases_operation_async, run_offer_operation, run_offer_operation_async,
    run_query_databases_operation, run_query_databases_operation_async,
    run_read_database_operation, run_read_database_operation_async, settings::extract_settings,
    ItemTarget, RequestHeadersAndOptions,
};
use pyo3::{exceptions::PyValueError, prelude::*, pybacked::PyBackedBytes, types::PyTuple};

pub(crate) use containers::{
    create_container, create_container_async, delete_container, delete_container_async,
    list_containers, list_containers_async, query_containers, query_containers_async,
    read_container, read_container_async, replace_container, replace_container_async,
};
pub(crate) use databases::{
    create_database, create_database_async, delete_database, delete_database_async, list_databases,
    list_databases_async, query_databases, query_databases_async, read_database,
    read_database_async,
};
pub(crate) use feed_ranges::{
    feed_range_from_partition_key, feed_range_from_partition_key_async, is_feed_range_subset,
    read_feed_ranges, read_feed_ranges_async,
};
pub(crate) use items::{
    create_item, create_item_async, delete_item, delete_item_async, patch_item, patch_item_async,
    read_item, read_item_async, replace_item, replace_item_async, upsert_item, upsert_item_async,
};
pub(crate) use offers::{
    get_throughput, get_throughput_async, read_offer, read_offer_async, replace_throughput,
    replace_throughput_async,
};

const REPLACE_THROUGHPUT_ID_REQUIRED: &str = "replace_throughput: item_id is required (the offer RID to overwrite, resolved from the throughput offer's `_self`)";
const DELETE_DATABASE_ID_REQUIRED: &str =
    "delete_database: item_id is required (the id of the database to delete)";
const READ_DATABASE_ID_REQUIRED: &str =
    "read_database: item_id is required (the id of the database to read)";

struct OfferReplaceInputs {
    modifiers: RequestHeadersAndOptions,
    offer_id: String,
    body_bytes: Vec<u8>,
}

/// Read the request settings and body for an account-level request, such as
/// creating or querying databases and reading throughput. No container link or
/// partition key is read.
fn extract_account_body_inputs(
    prepared: &Bound<'_, PyAny>,
) -> PyResult<(RequestHeadersAndOptions, Vec<u8>)> {
    let modifiers = extract_settings(prepared)?;
    let body_bytes = extract_body_bytes(prepared)?;
    Ok((modifiers, body_bytes))
}

/// Read the inputs for replacing throughput: request settings, the offer id
/// from `item_id`, and the new throughput body.
fn extract_replace_throughput_inputs(prepared: &Bound<'_, PyAny>) -> PyResult<OfferReplaceInputs> {
    let (modifiers, body_bytes) = extract_account_body_inputs(prepared)?;
    let offer_id = extract_required_item_id(prepared, REPLACE_THROUGHPUT_ID_REQUIRED)?;
    Ok(OfferReplaceInputs {
        modifiers,
        offer_id,
        body_bytes,
    })
}

const READ_ITEM_ID_REQUIRED: &str = "read_item requires an item id or a _self link";
const READ_ITEM_PARTITION_KEY_REQUIRED: &str = "read_item requires an explicit partition key";
const REPLACE_ITEM_ID_REQUIRED: &str = "replace_item requires an item id or a _self link";
const DELETE_ITEM_ID_REQUIRED: &str = "delete_item requires an item id or a _self link";
const DELETE_ITEM_PARTITION_KEY_REQUIRED: &str = "delete_item requires an explicit partition key";
const PATCH_ITEM_ID_REQUIRED: &str = "patch_item requires an item id or a _self link";

/// Inputs for reading or deleting one item.
struct ItemInputs {
    container_link: String,
    partition_key: BindingPartitionKey,
    modifiers: RequestHeadersAndOptions,
    target: ItemTarget,
}

/// Inputs for writing one item when the item id is already known.
struct ItemBodyInputs {
    container_link: String,
    partition_key: BindingPartitionKey,
    modifiers: RequestHeadersAndOptions,
    item_id: String,
    body_bytes: PyBackedBytes,
}

/// Inputs for a request that sends a body to a container.
struct BodyInputs {
    container_link: String,
    partition_key: BindingPartitionKey,
    modifiers: RequestHeadersAndOptions,
    body_bytes: PyBackedBytes,
}

/// Check that the request uses the binding protocol version and that
/// `op` equals `expected`. Every operation calls this first.
pub(crate) fn validate_prepared_operation(
    prepared: &Bound<'_, PyAny>,
    expected: &str,
) -> PyResult<()> {
    crate::wire::settings::validate_request_protocol(prepared)?;
    if prepared.getattr("op")?.extract::<String>()? != expected {
        return Err(PyValueError::new_err(format!(
            "The prepared request's op does not match the operation {expected}"
        )));
    }
    Ok(())
}

/// Read the inputs for reading or deleting one item. The partition key must be
/// given explicitly. If the request has `item_self_link`, that link chooses the
/// item; otherwise the item id does. The caller passes error messages that name
/// its operation.
fn extract_item_inputs(
    prepared: &Bound<'_, PyAny>,
    item_id_error: &'static str,
    partition_key_error: &'static str,
) -> PyResult<ItemInputs> {
    let (container_link, partition_key, modifiers) = extract_item_operation_inputs(prepared)?;
    if matches!(partition_key, BindingPartitionKey::Extract) {
        return Err(PyValueError::new_err(partition_key_error));
    }
    let target = items::item_target(prepared, || {
        extract_required_item_id(prepared, item_id_error)
    })?;
    Ok(ItemInputs {
        container_link,
        partition_key,
        modifiers,
        target,
    })
}

/// Read the inputs for creating or upserting one item. The item id comes from
/// `item_id`. If that field is None or empty, the id is read
/// from the body. If the field is missing or has the wrong type, this raises an
/// error instead of using the body.
fn extract_create_body_inputs(prepared: &Bound<'_, PyAny>) -> PyResult<ItemBodyInputs> {
    let BodyInputs {
        container_link,
        partition_key,
        modifiers,
        body_bytes,
    } = extract_body_inputs(prepared)?;
    let item_id = extract_create_item_id(prepared, &body_bytes)?;
    Ok(ItemBodyInputs {
        container_link,
        partition_key,
        modifiers,
        item_id,
        body_bytes,
    })
}

/// Read the container link, partition key, request settings, and body. Used by item writes.
fn extract_body_inputs(prepared: &Bound<'_, PyAny>) -> PyResult<BodyInputs> {
    let (container_link, partition_key, modifiers) = extract_item_operation_inputs(prepared)?;
    let body_bytes = prepared
        .getattr("body_bytes")?
        .downcast_into::<pyo3::types::PyBytes>()?
        .into();
    Ok(BodyInputs {
        container_link,
        partition_key,
        modifiers,
        body_bytes,
    })
}
