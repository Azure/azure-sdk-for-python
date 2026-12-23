// Copyright (c) Microsoft Corporation. All rights reserved.
// Licensed under the MIT License.

//! Runs one item operation: read, create, replace, upsert, delete, or patch.
//! The item is found by its id, or by its `_self` link when the customer passed
//! the item as a dict.

use super::partition_key_input::BindingPartitionKey;
use std::future::Future;
use std::sync::Arc;

use pyo3::exceptions::PyValueError;
use pyo3::prelude::*;
use pyo3::types::PyTuple;

use azure_data_cosmos_driver::{
    driver::CosmosDriver,
    error::{status_codes::substatus, CosmosError},
    models::{
        ContainerReference, CosmosOperation, CosmosResponse, ItemReference, PartitionKey,
        ResponseBody,
    },
    options::{OperationOptions, ReadConsistencyStrategy},
};

use super::container_metadata::{metadata_error, record_container, remember_used_container};
use super::deadline::{check_before_send, deadline_error, driver_time_limit, with_deadline};
use super::driver_runner::{
    run_prepared_driver_operation_async, run_prepared_driver_operation_sync, ResponseTupleConverter,
};
use super::request::{
    build_operation_options, extract_partition_key_from_body, parse_container_link,
    with_request_ids, RequestHeadersAndOptions,
};
use super::response::tuple_from_result;
#[cfg(feature = "test-probes")]
use super::response::tuple_from_result_with_fault_diagnostics;

/// Which item to use: by id, or by its `_self` link.
#[derive(Clone)]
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

/// Picks the response builder for an item call. A test-probes build can also
/// ask for fault diagnostics.
fn item_converter(
    operation_name: &str,
    #[cfg(feature = "test-probes")] include_fault_diagnostics: bool,
) -> ResponseTupleConverter<ItemResult> {
    #[cfg(feature = "test-probes")]
    if include_fault_diagnostics {
        return |py, result| tuple_from_result_with_fault_diagnostics(py, result?);
    }
    if operation_name == "patch_item" {
        return |py, result| {
            let result = result?;
            let id = match &result {
                Ok(response) => response.patch_tracking_id(),
                Err(error) => error.patch_tracking_id(),
            };
            let converted = tuple_from_result(py, result);
            let Some(id) = id else { return converted };
            match converted {
                Ok(tuple) => {
                    let mut fields: Vec<_> = tuple.iter().map(Bound::unbind).collect();
                    fields.push(id.to_string().into_pyobject(py)?.into_any().unbind());
                    PyTuple::new(py, fields)
                }
                Err(error) => {
                    error
                        .value(py)
                        .setattr("patch_tracking_id", id.to_string())?;
                    Err(error)
                }
            }
        };
    }
    |py, result| tuple_from_result(py, result?)
}

/// Reads the container link and partition key, and returns the item operation
/// with the call's time limit applied. Shared by the sync and async versions.
#[allow(clippy::too_many_arguments)]
fn timed_item_future(
    driver: Arc<CosmosDriver>,
    container_link: &str,
    partition_key_input: BindingPartitionKey,
    item_target: ItemTarget,
    body_bytes: impl AsRef<[u8]> + Send + 'static,
    modifiers: RequestHeadersAndOptions,
    honor_content_response: bool,
    build_op: impl Fn(ItemReference, Vec<u8>) -> CosmosOperation + Send,
) -> PyResult<impl Future<Output = ItemResult> + Send> {
    let deadline = modifiers
        .remaining_binding_timeout
        .map(|timeout| tokio::time::Instant::now() + timeout);
    let (database_name, container_name) = parse_container_link(container_link)?;
    let partition_key = partition_key_input.into_item_key()?;
    let tracking_id = modifiers.patch_tracking_id;
    let timed = with_deadline(
        deadline,
        execute_item_on_driver(
            driver,
            database_name,
            container_name,
            partition_key,
            item_target,
            body_bytes,
            modifiers,
            honor_content_response,
            build_op,
            deadline,
        ),
    );
    Ok(async move {
        let elapsed = match timed.await {
            Ok(result) => return result,
            Err(elapsed) => elapsed,
        };
        let error = deadline_error(elapsed);
        if let Some(id) = tracking_id {
            Python::attach(|py| error.value(py).setattr("patch_tracking_id", id.to_string()))?;
        }
        Err(error)
    })
}

/// Runs one item operation and waits for the result. The container lookup and
/// the request share one time limit. Python's global interpreter lock (GIL) is
/// released while waiting.
#[allow(clippy::too_many_arguments)]
pub(crate) fn execute_item_operation_sync<'py>(
    py: Python<'py>,
    driver_handle: &crate::runtime::DriverHandle,
    container_link: &str,
    partition_key_input: BindingPartitionKey,
    modifiers: RequestHeadersAndOptions,
    item_target: ItemTarget,
    body_bytes: impl AsRef<[u8]> + Send + 'static,
    operation_name: &str,
    honor_content_response: bool,
    #[cfg(feature = "test-probes")] include_fault_diagnostics: bool,
    build_op: impl Fn(ItemReference, Vec<u8>) -> CosmosOperation + Send,
) -> PyResult<Bound<'py, PyTuple>> {
    let convert_response = item_converter(
        operation_name,
        #[cfg(feature = "test-probes")]
        include_fault_diagnostics,
    );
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
                body_bytes,
                modifiers,
                honor_content_response,
                build_op,
            )
        },
        convert_response,
    )
}

/// Same as `execute_item_operation_sync`, but returns an awaitable. Input
/// errors are raised right away. If the awaitable is cancelled, the operation
/// is cancelled too. A request already sent to the service backend may still
/// complete there.
#[allow(clippy::too_many_arguments)]
pub(crate) fn execute_item_operation_async<'py>(
    py: Python<'py>,
    driver_handle: &crate::runtime::DriverHandle,
    container_link: &str,
    partition_key_input: BindingPartitionKey,
    modifiers: RequestHeadersAndOptions,
    item_target: ItemTarget,
    body_bytes: impl AsRef<[u8]> + Send + 'static,
    operation_name: &str,
    honor_content_response: bool,
    #[cfg(feature = "test-probes")] include_fault_diagnostics: bool,
    #[cfg(feature = "test-probes")] lifecycle_probe: Option<Arc<std::sync::atomic::AtomicU8>>,
    build_op: impl Fn(ItemReference, Vec<u8>) -> CosmosOperation + Send + 'static,
) -> PyResult<Bound<'py, PyAny>> {
    let convert_response = item_converter(
        operation_name,
        #[cfg(feature = "test-probes")]
        include_fault_diagnostics,
    );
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
                build_op,
            )?;
            #[cfg(feature = "test-probes")]
            let future = super::lifecycle::LifecycleFuture::new(future, lifecycle_probe)?.run();
            Ok(future)
        },
        convert_response,
    )
}

async fn partitioned_container_is_current(
    driver: &CosmosDriver,
    container: &ContainerReference,
    options: &OperationOptions,
) -> PyResult<bool> {
    const UNSUPPORTED: &str = "This SDK does not support partitionless containers (containers created without a partition key).";
    let paths = container.partition_key_definition().paths();
    if paths.is_empty() {
        return Err(PyValueError::new_err(UNSUPPORTED));
    }
    // The driver drops systemKey. Only the legacy system path is ambiguous:
    // customers can also choose /_partitionKey as an ordinary partition key.
    if paths != ["/_partitionKey"] {
        return Ok(true);
    }
    let response = driver
        .execute_singleton_operation(
            CosmosOperation::read_container(container.clone()),
            options.clone(),
        )
        .await
        .map_err(|error| Python::attach(|py| metadata_error(py, error)))?;
    let ResponseBody::Bytes(body) = response.body() else {
        return Err(PyValueError::new_err("Missing container metadata"));
    };
    #[derive(serde::Deserialize)]
    struct Properties {
        #[serde(rename = "_rid")]
        rid: String,
        #[serde(rename = "partitionKey")]
        key: Key,
    }
    #[derive(serde::Deserialize)]
    struct Key {
        #[serde(default, rename = "systemKey")]
        system: bool,
    }
    let properties: Properties = serde_json::from_slice(body)
        .map_err(|error| PyValueError::new_err(format!("Invalid container metadata: {error}")))?;
    if properties.key.system {
        return Err(PyValueError::new_err(UNSUPPORTED));
    }
    Ok(properties.rid == container.rid())
}

pub(super) async fn checked_partitioned_container(
    driver: &CosmosDriver,
    container: ContainerReference,
    options: OperationOptions,
    allow_refresh: bool,
) -> PyResult<ContainerReference> {
    if partitioned_container_is_current(driver, &container, &options).await? {
        return Ok(container);
    }
    if allow_refresh {
        if let Some(replacement) = driver
            .refresh_container_if_recreated(&container, options.clone())
            .await
            .map_err(|error| Python::attach(|py| metadata_error(py, error)))?
        {
            if partitioned_container_is_current(driver, &replacement, &options).await? {
                return Ok(replacement);
            }
        }
    }
    Err(PyValueError::new_err(
        "Container changed while checking its partition key",
    ))
}

/// Only name-based operations can follow a replacement container.
async fn refresh_point_container(
    driver: &Arc<CosmosDriver>,
    container: &ContainerReference,
    used_names: Option<&(String, String)>,
    mut options: OperationOptions,
    deadline: Option<tokio::time::Instant>,
) -> PyResult<Option<ContainerReference>> {
    let Some((database, name)) = used_names else {
        return Ok(None);
    };
    if deadline.is_some_and(|deadline| tokio::time::Instant::now() >= deadline) {
        return Ok(None);
    }
    options.end_to_end_latency_policy =
        driver_time_limit(deadline, options.end_to_end_latency_policy);
    let Ok(Some(replacement)) = driver
        .refresh_container_if_recreated(container, options.clone())
        .await
    else {
        return Ok(None);
    };
    if !partitioned_container_is_current(driver, &replacement, &options).await? {
        return Err(PyValueError::new_err(
            "Container changed again while checking its partition key",
        ));
    }
    remember_used_container(driver, database, name, &replacement);
    Ok(Some(replacement))
}

/// Looks up the container, gets the partition key (from the body if none was
/// given), builds the request, and sends it. A failed lookup is raised as a
/// Python error, so it can't be mistaken for the item's response.
///
/// If the key came from the body and the service says it doesn't match, the
/// container may have been deleted and created again with another key path.
/// For example, `orders` used `/PK` and now uses `/partkey`. In that case the
/// container is looked up again, and if it really was recreated, the key is
/// read from the body again and the request is sent once more.
#[allow(clippy::too_many_arguments)]
fn execute_item_on_driver(
    driver: Arc<CosmosDriver>,
    database_name: String,
    container_name: String,
    partition_key: Option<PartitionKey>,
    item_target: ItemTarget,
    body_bytes: impl AsRef<[u8]> + Send + 'static,
    modifiers: RequestHeadersAndOptions,
    honor_content_response: bool,
    build_op: impl Fn(ItemReference, Vec<u8>) -> CosmosOperation + Send,
    deadline: Option<tokio::time::Instant>,
) -> impl Future<Output = ItemResult> + Send {
    // Box the future so it stays small. The large_futures lint rejects large futures.
    Box::pin(async move {
        let mut resolution_options = build_operation_options(
            None,
            modifiers.excluded_regions_value.clone(),
            driver_time_limit(deadline, modifiers.configured_driver_timeout_policy.clone()),
            None,
            None,
            modifiers.utf8_decoding_mode,
            Some(ReadConsistencyStrategy::Default),
            Default::default(),
        );
        let mut container = match &item_target {
            ItemTarget::Name(_) => {
                driver
                    .resolve_container(&database_name, &container_name, resolution_options.clone())
                    .await
            }
            ItemTarget::SelfLink {
                database,
                container,
                by_rid: true,
                ..
            } => {
                let resolved = driver
                    .resolve_container_by_rid(container, resolution_options.clone())
                    .await;
                if matches!(&resolved, Err(error) if error.status().sub_status() == Some(substatus::CLIENT_TOPOLOGY_RESOLUTION_FAILED)) {
                    // A deleted container can still be cached by RID. Check that exact
                    // RID before reporting 404. Never retry the item against its replacement.
                    check_before_send(deadline)?;
                    resolution_options.end_to_end_latency_policy =
                        driver_time_limit(deadline, modifiers.configured_driver_timeout_policy.clone());
                    let read = CosmosOperation::read_container_by_rid(
                        driver.account().clone(), database.clone(), container.clone(),
                    );
                    if let Err(error) = driver.execute_singleton_operation(read, resolution_options.clone()).await {
                        if error.status().status_code() == azure_core::http::StatusCode::NotFound {
                            return Err(Python::attach(|py| metadata_error(py, error)));
                        }
                    }
                }
                resolved
            }
            ItemTarget::SelfLink {
                database,
                container,
                ..
            } => {
                driver
                    .resolve_container(database, container, resolution_options.clone())
                    .await
            }
        }
        .map_err(|error| Python::attach(|py| metadata_error(py, error)))?;
        let used_names = match &item_target {
            ItemTarget::Name(_) => Some((database_name, container_name)),
            ItemTarget::SelfLink {
                by_rid: false,
                database,
                container,
                ..
            } => Some((database.clone(), container.clone())),
            ItemTarget::SelfLink { by_rid: true, .. } => None,
        };
        if let Some((database, name)) = &used_names {
            // Another client can refresh the shared metadata while this driver still
            // has session tokens for the old container. Remap them before sending.
            if let Some(previous) = record_container(&driver, database, name, &container, false) {
                resolution_options.end_to_end_latency_policy =
                    driver_time_limit(deadline, modifiers.configured_driver_timeout_policy.clone());
                container = driver
                    .refresh_container_if_recreated(&previous, resolution_options.clone())
                    .await
                    .map_err(|error| Python::attach(|py| metadata_error(py, error)))?
                    .unwrap_or(previous);
                remember_used_container(&driver, database, name, &container);
            }
        }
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
        let current =
            partitioned_container_is_current(&driver, &container, &resolution_options).await?;
        if !current {
            container = refresh_point_container(
                &driver,
                &container,
                used_names.as_ref(),
                resolution_options.clone(),
                deadline,
            )
            .await?
            .ok_or_else(|| {
                PyValueError::new_err("Container changed while checking its partition key")
            })?;
        }
        let mut retry_on_mismatch = false;
        let partition_key = match partition_key {
            Some(key) => key,
            None => match extract_partition_key_from_body(
                container.partition_key_definition(),
                body_bytes.as_ref(),
            ) {
                Ok(key) => {
                    retry_on_mismatch = current;
                    key
                }
                Err(original) if !current => return Err(original),
                Err(original) => {
                    // The old path may select an invalid value before a write
                    // can reach the service. Spend the one refresh here instead.
                    container = refresh_point_container(
                        &driver,
                        &container,
                        used_names.as_ref(),
                        resolution_options.clone(),
                        deadline,
                    )
                    .await?
                    .ok_or(original)?;
                    extract_partition_key_from_body(
                        container.partition_key_definition(),
                        body_bytes.as_ref(),
                    )?
                }
            },
        };
        // Stop if the time ran out during the lookup or while reading the key
        // from the body, so a request is not started late.
        check_before_send(deadline)?;
        // The driver takes ownership of each send. Keep the original Python bytes for a possible retry.
        let request_body = body_bytes.as_ref().to_vec();
        let retry = retry_on_mismatch.then(|| {
            (
                item_target.clone(),
                body_bytes,
                modifiers.activity_header.clone(),
                modifiers.session_header.clone(),
            )
        });
        let op = with_request_ids(
            build_op(
                item_reference(&container, partition_key, item_target),
                request_body,
            ),
            modifiers.activity_header,
            modifiers.session_header,
        );

        // no_response=True only applies to create, upsert, replace and patch.
        // Read and delete leave the default response setting unchanged.
        let content_response = if honor_content_response {
            modifiers.content_response_on_write
        } else {
            None
        };
        let read_consistency = if op.is_read_only() {
            modifiers.read_consistency_strategy
        } else {
            None
        };
        // Give the driver only the time that is left, so it stops first and can
        // report its retries.
        let mut options = build_operation_options(
            content_response,
            modifiers.excluded_regions_value,
            driver_time_limit(deadline, modifiers.configured_driver_timeout_policy.clone()),
            modifiers.availability_strategy,
            modifiers.throughput_control,
            modifiers.utf8_decoding_mode,
            read_consistency,
            modifiers.custom_headers,
        );
        options.patch_strategy = modifiers.patch_strategy;

        // TODO: When the driver refreshes stale key paths, test point read, patch, and
        // delete with a key that fits the recreated container but not the old one.
        let result = driver
            .execute_singleton_operation(op, options.clone())
            .await;
        let Some((item_target, body_bytes, activity, session)) = retry else {
            return Ok(result);
        };
        if !is_partition_key_mismatch(&result) {
            return Ok(result);
        }
        let Some(replacement) = refresh_point_container(
            &driver,
            &container,
            used_names.as_ref(),
            resolution_options,
            deadline,
        )
        .await?
        else {
            return Ok(result);
        };
        let Ok(partition_key) = extract_partition_key_from_body(
            replacement.partition_key_definition(),
            body_bytes.as_ref(),
        ) else {
            return Ok(result);
        };
        if deadline.is_some_and(|deadline| tokio::time::Instant::now() >= deadline) {
            return Ok(result);
        }
        // The first attempt used part of the time, so give the driver only what is left.
        options.end_to_end_latency_policy =
            driver_time_limit(deadline, modifiers.configured_driver_timeout_policy);
        let op = with_request_ids(
            build_op(
                item_reference(&replacement, partition_key, item_target),
                body_bytes.as_ref().to_vec(),
            ),
            activity,
            session,
        );
        Ok(driver.execute_singleton_operation(op, options).await)
    })
}

/// Builds the item address from its id or `_self` link.
fn item_reference(
    container: &ContainerReference,
    partition_key: PartitionKey,
    item_target: ItemTarget,
) -> ItemReference {
    match item_target {
        ItemTarget::Name(id) => ItemReference::from_name(container, partition_key, id),
        ItemTarget::SelfLink {
            item, by_rid: true, ..
        } => ItemReference::from_rid(container, partition_key, item),
        ItemTarget::SelfLink { item, .. } => {
            ItemReference::from_name(container, partition_key, item)
        }
    }
}

/// True when the service rejected the request because the partition key in the
/// request doesn't match the one in the body (400, sub-status 1001).
fn is_partition_key_mismatch(result: &Result<CosmosResponse, CosmosError>) -> bool {
    let Err(error) = result else {
        return false;
    };
    let status = error.status();
    status.status_code() == azure_core::http::StatusCode::BadRequest
        && status.sub_status() == Some(substatus::PARTITION_KEY_MISMATCH)
}

#[cfg(test)]
mod tests;
