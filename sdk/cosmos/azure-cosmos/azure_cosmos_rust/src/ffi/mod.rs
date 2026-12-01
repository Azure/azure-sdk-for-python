// Copyright (c) Microsoft Corporation. All rights reserved.
// Licensed under the MIT License.

//! Functions that the SDK's Python code calls to run operations. Each operation
//! has a sync form and an async form.
//!
//! Each function receives a driver handle and a `PreparedRequest`. For example,
//! to read the item "order-42", the Python code calls `read_item`. This module
//! checks that `PreparedRequest.op` matches the function that was called, and
//! reads the inputs the operation needs: container link, partition key, request
//! settings, item id, and body. Helpers in `wire/` then run the operation with
//! the `CosmosDriver` held by the handle and return the result as a tuple. The
//! Python code builds a `BackendResponse` from that tuple.
//!
//! Most functions take a `PreparedRequest`. Two are different:
//! `get_container_metadata` takes the container link as a direct argument, and
//! `is_feed_range_subset` compares two feed ranges without contacting the
//! service backend.
//!
//! A customer app sets one timeout for a call. It reaches this module in two
//! forms:
//!
//! - `prepared.settings.timeout_seconds` is the full timeout the customer app
//!   set. It becomes the driver's timeout for the request.
//! - The keyword argument `timeout_seconds` is the time still left after the
//!   Python code finished its own work. It is the deadline for all the work this
//!   function starts, which can be more than one driver call.
//!
//! Example: a customer app reads an item with `timeout=5`. If preparing the
//! request and getting the driver handle took 2 seconds, the settings field is
//! 5 and the keyword is 3. Neither timeout can undo work the service backend
//! has already done, and neither can stop a sync call that is already running.
//!
//! Async functions check basic inputs before returning an awaitable. Checks
//! that need container metadata run in the background task. For example, if
//! the partition key does not match the container's key paths, awaiting the
//! result raises the error.
//!
//! The request inputs belong to one call only.

use crate::wire::partition_key_input::{extract_partition_key, BindingPartitionKey};
use pyo3::types::PyTuple;
use pyo3::{exceptions::PyValueError, prelude::*};

#[cfg(test)]
mod adapter_contract_tests;
#[cfg(test)]
mod request_boundary_benchmark;

use azure_data_cosmos_driver::models::CosmosOperation;

use crate::wire::{
    execute_item_operation_async, execute_item_operation_sync, extract_body_bytes,
    extract_create_item_id, extract_database_prepared_inputs, extract_item_operation_inputs,
    extract_read_feed_ranges_force_refresh, extract_required_item_id,
    run_create_database_operation, run_create_database_operation_async,
    run_delete_database_operation, run_delete_database_operation_async,
    run_feed_range_from_partition_key_operation, run_feed_range_from_partition_key_operation_async,
    run_get_throughput_operation, run_get_throughput_operation_async,
    run_is_feed_range_subset_operation, run_is_feed_range_subset_operation_async,
    run_list_databases_operation, run_list_databases_operation_async,
    run_query_databases_operation, run_query_databases_operation_async, run_query_operation,
    run_query_operation_async, run_read_database_operation, run_read_database_operation_async,
    run_read_feed_ranges_operation, run_read_feed_ranges_operation_async,
    run_replace_throughput_operation, run_replace_throughput_operation_async,
    settings::extract_settings, RequestHeadersAndOptions,
};

const REPLACE_ITEM_ID_REQUIRED: &str = "replace_item: PreparedRequest.item_id is required (the id of the document to overwrite, resolved from the `item` argument)";
const REPLACE_THROUGHPUT_ID_REQUIRED: &str = "replace_throughput: PreparedRequest.item_id is required (the offer RID to overwrite, resolved from the throughput offer's `_self`)";
const DELETE_ITEM_ID_REQUIRED: &str =
    "delete_item: PreparedRequest.item_id is required for delete operations";
const DELETE_DATABASE_ID_REQUIRED: &str =
    "delete_database: PreparedRequest.item_id is required (the id of the database to delete)";
const READ_DATABASE_ID_REQUIRED: &str =
    "read_database: PreparedRequest.item_id is required (the id of the database to read)";
const READ_ITEM_ID_REQUIRED: &str =
    "read_item: PreparedRequest.item_id is required for read operations";
const DELETE_ITEM_PARTITION_KEY_REQUIRED: &str = "delete_item requires an explicit partition key";
const READ_ITEM_PARTITION_KEY_REQUIRED: &str = "read_item requires an explicit partition key";
const PATCH_ITEM_ID_REQUIRED: &str = "patch_item: PreparedRequest.item_id is required (the id of the document to patch, resolved from the `item` argument)";

type ReadFeedRangesInputs = (String, bool);
type FeedRangeFromPartitionKeyInputs = (String, BindingPartitionKey);

/// Inputs for reading or deleting one item.
struct ItemInputs {
    container_link: String,
    partition_key: BindingPartitionKey,
    modifiers: RequestHeadersAndOptions,
    target: crate::wire::ItemTarget,
}

/// Inputs for writing one item when the item id is already known.
struct ItemBodyInputs {
    container_link: String,
    partition_key: BindingPartitionKey,
    modifiers: RequestHeadersAndOptions,
    item_id: String,
    body_bytes: Vec<u8>,
}

/// Inputs for a request that sends a body to a container.
struct BodyInputs {
    container_link: String,
    partition_key: BindingPartitionKey,
    modifiers: RequestHeadersAndOptions,
    body_bytes: Vec<u8>,
}

/// Inputs for replacing the throughput of a database or container.
struct OfferReplaceInputs {
    modifiers: RequestHeadersAndOptions,
    offer_id: String,
    body_bytes: Vec<u8>,
}

/// Check that the request uses protocol version 3 and that
/// `PreparedRequest.op` equals `expected`. Every operation calls this first.
pub(crate) fn validate_prepared_operation(
    prepared: &Bound<'_, PyAny>,
    expected: &str,
) -> PyResult<()> {
    crate::wire::settings::validate_request_protocol(prepared)?;
    if prepared.getattr("op")?.extract::<String>()? != expected {
        return Err(PyValueError::new_err(format!(
            "PreparedRequest.op does not match the operation {expected}"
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
/// `PreparedRequest.item_id`. If that field is None or empty, the id is read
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

/// Read the inputs for replacing one item. `PreparedRequest.item_id` is
/// required. The id inside the body is never used to choose the item, so a body
/// with a different id cannot make the replace change another item.
fn extract_replace_item_inputs(
    prepared: &Bound<'_, PyAny>,
    error_message: &'static str,
) -> PyResult<ItemBodyInputs> {
    let BodyInputs {
        container_link,
        partition_key,
        modifiers,
        body_bytes,
    } = extract_body_inputs(prepared)?;
    let item_id = extract_required_item_id(prepared, error_message)?;
    Ok(ItemBodyInputs {
        container_link,
        partition_key,
        modifiers,
        item_id,
        body_bytes,
    })
}

/// Read the container link, partition key, request settings, and body. Used by
/// item writes, patch, and queries.
fn extract_body_inputs(prepared: &Bound<'_, PyAny>) -> PyResult<BodyInputs> {
    let (container_link, partition_key, modifiers) = extract_item_operation_inputs(prepared)?;
    let body_bytes = extract_body_bytes(prepared)?;
    Ok(BodyInputs {
        container_link,
        partition_key,
        modifiers,
        body_bytes,
    })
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
/// from `PreparedRequest.item_id`, and the new throughput body.
fn extract_replace_throughput_inputs(prepared: &Bound<'_, PyAny>) -> PyResult<OfferReplaceInputs> {
    let (modifiers, body_bytes) = extract_account_body_inputs(prepared)?;
    let offer_id = extract_required_item_id(prepared, REPLACE_THROUGHPUT_ID_REQUIRED)?;
    Ok(OfferReplaceInputs {
        modifiers,
        offer_id,
        body_bytes,
    })
}

/// Read the container link and the force-refresh flag for `read_feed_ranges`.
fn extract_read_feed_ranges_inputs(prepared: &Bound<'_, PyAny>) -> PyResult<ReadFeedRangesInputs> {
    let container_link: String = prepared.getattr("container_link")?.extract()?;
    let force_refresh = extract_read_feed_ranges_force_refresh(prepared)?;
    Ok((container_link, force_refresh))
}

/// Read the container link and partition key used to compute a feed range.
fn extract_feed_range_from_partition_key_inputs(
    prepared: &Bound<'_, PyAny>,
) -> PyResult<FeedRangeFromPartitionKeyInputs> {
    let container_link: String = prepared.getattr("container_link")?.extract()?;
    let partition_key = extract_partition_key(prepared)?;
    Ok((container_link, partition_key))
}

// Operations, grouped by resource.

mod containers;
mod databases;
mod feed_range;
mod items;
mod offers;
mod query;

pub(crate) use containers::{
    create_container, create_container_async, delete_container, delete_container_async,
    get_container_metadata, get_container_metadata_async, list_containers, list_containers_async,
    query_containers, query_containers_async, read_container, read_container_async,
    replace_container, replace_container_async,
};
pub(crate) use databases::{
    create_database, create_database_async, delete_database, delete_database_async, list_databases,
    list_databases_async, query_databases, query_databases_async, read_database,
    read_database_async,
};
pub(crate) use feed_range::{
    feed_range_from_partition_key, feed_range_from_partition_key_async, is_feed_range_subset,
    is_feed_range_subset_async, read_feed_ranges, read_feed_ranges_async,
};
pub(crate) use items::{
    create_item, create_item_async, delete_item, delete_item_async, patch_item, patch_item_async,
    read_item, read_item_async, replace_item, replace_item_async, upsert_item, upsert_item_async,
};
pub(crate) use offers::{
    get_throughput, get_throughput_async, replace_throughput, replace_throughput_async,
};
pub(crate) use query::{query_items, query_items_async};
