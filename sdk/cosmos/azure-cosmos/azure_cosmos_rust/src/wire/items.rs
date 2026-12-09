// Copyright (c) Microsoft Corporation. All rights reserved.
// Licensed under the MIT License.

//! Runs one point read.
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

use super::container_metadata::metadata_error;
use super::deadline::{driver_time_limit, with_deadline};
use super::driver_runner::{
    run_prepared_driver_operation_async, run_prepared_driver_operation_sync,
};
use super::request::{
    build_operation_options, parse_container_link, with_request_ids, RequestHeadersAndOptions,
};
use super::response::tuple_from_result;

#[cfg(test)]
mod tests;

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
    modifiers: RequestHeadersAndOptions,
) -> PyResult<impl Future<Output = ItemResult> + Send> {
    let deadline = modifiers
        .remaining_binding_timeout
        .map(|timeout| tokio::time::Instant::now() + timeout);
    let (database_name, container_name) = parse_container_link(container_link)?;
    let partition_key = partition_key_input.into_item_key()?;
    let timed = with_deadline(
        deadline,
        execute_item_on_driver(
            driver,
            database_name,
            container_name,
            partition_key,
            item_target,
            modifiers,
            deadline,
        ),
    );
    Ok(async move {
        timed.await.map_err(|_| {
            PyTimeoutError::new_err(
                "The operation deadline expired before the driver returned diagnostics.",
            )
        })?
    })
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
    operation_name: &str,
) -> PyResult<Bound<'py, PyTuple>> {
    run_prepared_driver_operation_sync(
        py,
        driver_handle,
        operation_name,
        move |driver| {
            timed_item_future(
                driver,
                container_link,
                partition_key_input,
                item_target,
                modifiers,
            )
        },
        |py, result| tuple_from_result(py, result?),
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
    operation_name: &str,
) -> PyResult<Bound<'py, PyAny>> {
    run_prepared_driver_operation_async(
        py,
        driver_handle,
        operation_name,
        move |driver| {
            timed_item_future(
                driver,
                container_link,
                partition_key_input,
                item_target,
                modifiers,
            )
        },
        |py, result| tuple_from_result(py, result?),
    )
}

/// Looks up the container and sends a point read. A failed lookup is raised as a
/// Python error, so it can't be mistaken for the item's response.
fn execute_item_on_driver(
    driver: Arc<CosmosDriver>,
    database_name: String,
    container_name: String,
    partition_key: PartitionKey,
    item_target: ItemTarget,
    modifiers: RequestHeadersAndOptions,
    deadline: Option<tokio::time::Instant>,
) -> impl Future<Output = ItemResult> + Send {
    // Box the future so it stays small. The large_futures lint rejects large futures.
    Box::pin(async move {
        let resolution_options = build_operation_options(
            modifiers.excluded_regions_value.clone(),
            driver_time_limit(deadline, modifiers.configured_driver_timeout_policy.clone()),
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
        .map_err(|error| Python::with_gil(|py| metadata_error(py, error)))?;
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
            CosmosOperation::read_item(item_ref),
            modifiers.activity_header,
            modifiers.session_header,
        );
        // Give the driver only the time that is left, so it stops first and can
        // report its retries.
        let options = build_operation_options(
            modifiers.excluded_regions_value,
            driver_time_limit(deadline, modifiers.configured_driver_timeout_policy),
            modifiers.availability_strategy,
            modifiers.throughput_control,
            modifiers.utf8_decoding_mode,
            modifiers.read_consistency_strategy,
            modifiers.custom_headers,
        );

        Ok(driver.execute_singleton_operation(op, options).await)
    })
}
