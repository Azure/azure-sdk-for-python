// Copyright (c) Microsoft Corporation. All rights reserved.
// Licensed under the MIT License.

//! Runs one item operation: read, create, replace, upsert, delete, or patch.
//! The item is found by its id, or by its `_self` link when the customer passed
//! the item as a dict.

use super::partition_key_input::BindingPartitionKey;
use std::future::Future;
use std::sync::Arc;

use pyo3::exceptions::{PyTimeoutError, PyValueError};
use pyo3::prelude::*;
use pyo3::types::PyTuple;

use azure_data_cosmos_driver::{
    driver::CosmosDriver,
    error::CosmosError,
    models::{CosmosOperation, CosmosResponse, ItemReference, PartitionKey},
};

use super::container_metadata::{metadata_error, metadata_error_with_attempts};
use super::deadline::with_operation_timeout;
use super::driver_runner::{
    run_prepared_driver_operation_async, run_prepared_driver_operation_sync,
};
use super::request::{
    build_operation_options, parse_container_link, with_request_ids, RequestHeadersAndOptions,
};
use super::response::resolved_response_converter;
/// Which item to use: by id, or by its `_self` link.
pub(crate) enum ItemTarget {
    Name(String),
    SelfLink {
        database: String,
        container: String,
        item: String,
        /// True when the link uses resource IDs instead of names.
        by_rid: bool,
    },
}

impl From<String> for ItemTarget {
    fn from(id: String) -> Self {
        Self::Name(id)
    }
}

impl From<&str> for ItemTarget {
    fn from(id: &str) -> Self {
        Self::Name(id.to_owned())
    }
}

impl ItemTarget {
    /// Reads a `_self` link such as `dbs/<db>/colls/<container>/docs/<item>`.
    pub(crate) fn from_self_link(link: &str) -> PyResult<Self> {
        let parts: Vec<_> = link.trim_matches('/').split('/').collect();
        match parts.as_slice() {
            ["dbs", database, "colls", container, "docs", item]
                if !database.is_empty() && !container.is_empty() && !item.is_empty() =>
            {
                Ok(Self::SelfLink {
                    database: (*database).to_owned(),
                    container: (*container).to_owned(),
                    item: (*item).to_owned(),
                    by_rid: azure_data_cosmos_driver::models::is_database_rid(database),
                })
            }
            _ => Err(PyValueError::new_err(
                "Item target _self must identify 'dbs/<db>/colls/<container>/docs/<item>'",
            )),
        }
    }
}

type ItemResult = PyResult<Result<CosmosResponse, CosmosError>>;

/// Reads the container link and partition key, and returns the item operation
/// with the call's time limit applied. Shared by the sync and async versions.
fn timed_item_future(
    driver: Arc<CosmosDriver>,
    container_link: &str,
    partition_key_input: BindingPartitionKey,
    item_target: ItemTarget,
    body_bytes: Vec<u8>,
    modifiers: RequestHeadersAndOptions,
    honor_content_response: bool,
    include_attempts: bool,
    build_op: impl FnOnce(ItemReference, Vec<u8>) -> CosmosOperation + Send,
) -> PyResult<impl Future<Output = PyResult<ItemResult>> + Send> {
    let (database_name, container_name) = parse_container_link(container_link)?;
    let partition_key = partition_key_input.into_item_key()?;
    Ok(with_operation_timeout(
        modifiers.remaining_binding_timeout,
        execute_item_on_driver(
            driver,
            database_name,
            container_name,
            partition_key,
            item_target,
            body_bytes,
            modifiers,
            honor_content_response,
            include_attempts,
            build_op,
        ),
    ))
}

/// Runs one item operation and waits for the result. The container lookup and
/// the request share one time limit. Python's global interpreter lock (GIL) is
/// released while waiting.
pub(crate) fn execute_item_operation_sync<'py>(
    py: Python<'py>,
    driver_handle: &crate::runtime::DriverHandle,
    container_link: &str,
    partition_key_input: BindingPartitionKey,
    modifiers: RequestHeadersAndOptions,
    item_target: ItemTarget,
    body_bytes: Vec<u8>,
    operation_name: &str,
    honor_content_response: bool,
    include_attempts: bool,
    build_op: impl FnOnce(ItemReference, Vec<u8>) -> CosmosOperation + Send,
) -> PyResult<Bound<'py, PyTuple>> {
    let convert_response = resolved_response_converter(include_attempts);
    run_prepared_driver_operation_sync(
        py,
        driver_handle,
        operation_name,
        move |driver| {
            let future = timed_item_future(
                driver,
                container_link,
                partition_key_input,
                item_target,
                body_bytes,
                modifiers,
                honor_content_response,
                include_attempts,
                build_op,
            )?;
            Ok(async move { future.await? })
        },
        convert_response,
    )
}

/// Same as `execute_item_operation_sync`, but returns an awaitable. Input
/// errors are raised right away. If the awaitable is cancelled, the operation
/// is cancelled too. A request already sent to the service backend may still
/// complete there.
pub(crate) fn execute_item_operation_async<'py>(
    py: Python<'py>,
    driver_handle: &crate::runtime::DriverHandle,
    container_link: &str,
    partition_key_input: BindingPartitionKey,
    modifiers: RequestHeadersAndOptions,
    item_target: ItemTarget,
    body_bytes: Vec<u8>,
    operation_name: &str,
    honor_content_response: bool,
    include_attempts: bool,
    build_op: impl FnOnce(ItemReference, Vec<u8>) -> CosmosOperation + Send + 'static,
) -> PyResult<Bound<'py, PyAny>> {
    let convert_response = resolved_response_converter(include_attempts);
    run_prepared_driver_operation_async(
        py,
        driver_handle,
        operation_name,
        move |driver| {
            let future = timed_item_future(
                driver,
                container_link,
                partition_key_input,
                item_target,
                body_bytes,
                modifiers,
                honor_content_response,
                include_attempts,
                build_op,
            )?;
            Ok(async move { future.await? })
        },
        convert_response,
    )
}

/// Looks up the container, gets the partition key (from the body if none was
/// given), builds the request, and sends it. A failed lookup is raised as a
/// Python error, so it can't be mistaken for the item's response.
fn execute_item_on_driver(
    driver: Arc<CosmosDriver>,
    database_name: String,
    container_name: String,
    partition_key: Option<PartitionKey>,
    item_target: ItemTarget,
    body_bytes: Vec<u8>,
    modifiers: RequestHeadersAndOptions,
    honor_content_response: bool,
    include_attempts: bool,
    build_op: impl FnOnce(ItemReference, Vec<u8>) -> CosmosOperation + Send,
) -> impl Future<Output = ItemResult> + Send {
    let deadline = modifiers
        .remaining_binding_timeout
        .map(|timeout| tokio::time::Instant::now() + timeout);
    // Boxed so the timeout future stays small.
    Box::pin(async move {
        let resolution_options = build_operation_options(
            None,
            modifiers.excluded_regions_value.clone(),
            modifiers.configured_driver_timeout_policy.clone(),
            None,
            None,
            modifiers.utf8_decoding_mode,
            None,
            Default::default(),
        );
        let container = match &item_target {
            ItemTarget::Name(_) => {
                driver
                    .resolve_container(&database_name, &container_name, resolution_options)
                    .await
            }
            ItemTarget::SelfLink {
                container,
                by_rid: true,
                ..
            } => {
                driver
                    .resolve_container_by_rid(container, resolution_options)
                    .await
            }
            ItemTarget::SelfLink {
                database,
                container,
                ..
            } => {
                driver
                    .resolve_container(database, container, resolution_options)
                    .await
            }
        }
        .map_err(|error| {
            Python::with_gil(|py| {
                if include_attempts {
                    metadata_error_with_attempts(py, error)
                } else {
                    metadata_error(py, error)
                }
            })
        })?;
        if let ItemTarget::SelfLink {
            database,
            by_rid: true,
            ..
        } = &item_target
        {
            if container.database_rid() != database {
                return Err(PyValueError::new_err(
                    "The item's _self value names a container that is not in the database it names.",
                ));
            }
        }
        let partition_key = match partition_key {
            Some(key) => key,
            None => super::request::extract_partition_key_from_body(
                container.partition_key_definition(),
                &body_bytes,
            )?,
        };
        // Stop if the time ran out during the lookup or while reading the key
        // from the body, so a request is not started late.
        if deadline.is_some_and(|deadline| tokio::time::Instant::now() >= deadline) {
            return Err(PyTimeoutError::new_err(
                "The operation timed out before the request was sent.",
            ));
        }
        let item_ref = match item_target {
            ItemTarget::Name(id) => ItemReference::from_name(&container, partition_key, id),
            ItemTarget::SelfLink {
                item, by_rid: true, ..
            } => ItemReference::from_rid(&container, partition_key, item),
            ItemTarget::SelfLink { item, .. } => {
                ItemReference::from_name(&container, partition_key, item)
            }
        };
        let op = with_request_ids(
            build_op(item_ref, body_bytes),
            modifiers.activity_header,
            modifiers.session_header,
        );

        // no_response=True only applies to create, upsert, replace and patch.
        // Read and delete leave the default response setting unchanged.
        let content_response = if honor_content_response {
            Some(modifiers.content_response_on_write)
        } else {
            None
        };
        let read_consistency = if op.is_read_only() {
            modifiers.read_consistency_strategy
        } else {
            None
        };
        let mut options = build_operation_options(
            content_response,
            modifiers.excluded_regions_value,
            modifiers.configured_driver_timeout_policy,
            modifiers.availability_strategy,
            modifiers.throughput_control,
            modifiers.utf8_decoding_mode,
            read_consistency,
            modifiers.custom_headers,
        );
        options.patch_strategy = modifiers.patch_strategy;

        Ok(driver.execute_singleton_operation(op, options).await)
    })
}

#[cfg(test)]
mod tests;
