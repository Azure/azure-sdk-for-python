// Copyright (c) Microsoft Corporation. All rights reserved.
// Licensed under the MIT License.

//! Fetches one page of an item query without keeping a feed cursor.
//!
//! The query scope comes from the partition key: one partition, or the whole
//! container. Feeds that keep a cursor between pages are handled by the item feed module.

use super::partition_key_input::BindingPartitionKey;
use std::future::Future;
use std::sync::Arc;
use std::time::Duration;

use pyo3::prelude::*;
use pyo3::types::PyTuple;

use azure_data_cosmos_driver::{
    driver::CosmosDriver,
    error::CosmosError,
    models::{CosmosOperation, CosmosResponse, FeedRange, PartitionKey},
};

use super::deadline::{parse_remaining_timeout, with_page_timeout};
use super::driver_runner::{
    run_prepared_driver_operation_async, run_prepared_driver_operation_sync,
};
use super::request::{
    build_operation_options, parse_container_link, with_request_ids, RequestHeadersAndOptions,
};
use super::response::tuple_from_item_feed_result;

/// The scope of the query, worked out from `PreparedRequest.partition_key`.
/// A supplied key is converted to a feed range using the container definition.
pub(super) enum QueryTarget {
    /// Search the range derived from the supplied partition-key components.
    Partition(PartitionKey),
    /// Search the full container.
    CrossPartition,
}

/// Fetches one page of an item query and returns it as a response tuple. Bad
/// input is rejected before anything runs. The time limit covers both looking up
/// the container and running the query.
pub(crate) fn run_query_operation<'py>(
    py: Python<'py>,
    driver_handle: &crate::runtime::DriverHandle,
    container_link: &str,
    partition_key_input: BindingPartitionKey,
    modifiers: RequestHeadersAndOptions,
    body_bytes: Vec<u8>,
    operation_name: &str,
    timeout_seconds: Option<f64>,
) -> PyResult<Bound<'py, PyTuple>> {
    let timeout = parse_remaining_timeout(timeout_seconds)?;
    run_prepared_driver_operation_sync(
        py,
        driver_handle,
        operation_name,
        move |driver| {
            prepare_query_page(
                driver,
                container_link,
                partition_key_input,
                modifiers,
                body_bytes,
                timeout,
            )
        },
        |py, result| tuple_from_item_feed_result(py, result?),
    )
}

/// Async form of `run_query_operation`. Returns an awaitable that gives the same
/// result.
pub(crate) fn run_query_operation_async<'py>(
    py: Python<'py>,
    driver_handle: &crate::runtime::DriverHandle,
    container_link: &str,
    partition_key_input: BindingPartitionKey,
    modifiers: RequestHeadersAndOptions,
    body_bytes: Vec<u8>,
    operation_name: &str,
    timeout_seconds: Option<f64>,
) -> PyResult<Bound<'py, PyAny>> {
    let timeout = parse_remaining_timeout(timeout_seconds)?;
    run_prepared_driver_operation_async(
        py,
        driver_handle,
        operation_name,
        move |driver| {
            prepare_query_page(
                driver,
                container_link,
                partition_key_input,
                modifiers,
                body_bytes,
                timeout,
            )
        },
        |py, result| tuple_from_item_feed_result(py, result?),
    )
}

/// Checks the inputs shared by the sync and async forms and returns the timed
/// page future.
fn prepare_query_page(
    driver: Arc<CosmosDriver>,
    container_link: &str,
    partition_key_input: BindingPartitionKey,
    modifiers: RequestHeadersAndOptions,
    body_bytes: Vec<u8>,
    timeout: Option<Duration>,
) -> PyResult<
    impl Future<Output = PyResult<Result<Option<CosmosResponse>, CosmosError>>> + Send + 'static,
> {
    let (database_name, container_name) = parse_container_link(container_link)?;
    let query_target = partition_key_input.into_query_target()?;
    Ok(with_page_timeout(
        timeout,
        fetch_query_page(
            driver,
            database_name,
            container_name,
            query_target,
            modifiers,
            body_bytes,
        ),
    ))
}

/// Looks up the container, limits the search to one partition or the whole
/// container, and runs the query from `body_bytes`. Sends the session token,
/// activity id, excluded regions, time limit and custom headers from
/// `modifiers`. Returns one page.
async fn fetch_query_page(
    driver: Arc<CosmosDriver>,
    database_name: String,
    container_name: String,
    query_target: QueryTarget,
    modifiers: RequestHeadersAndOptions,
    body_bytes: Vec<u8>,
) -> Result<Option<CosmosResponse>, CosmosError> {
    let container = driver
        .resolve_container(&database_name, &container_name, Default::default())
        .await?;
    let feed_range = match query_target {
        QueryTarget::Partition(partition_key) => {
            FeedRange::for_partition(partition_key, container.partition_key_definition())
        }
        QueryTarget::CrossPartition => FeedRange::full(),
    };
    let op = with_request_ids(
        CosmosOperation::query_items(container, Some(feed_range)).with_body(body_bytes),
        modifiers.activity_header,
        modifiers.session_header,
    );

    let options = build_operation_options(
        None,
        modifiers.excluded_regions_value,
        modifiers.configured_driver_timeout_policy,
        modifiers.availability_strategy,
        modifiers.throughput_control,
        modifiers.utf8_decoding_mode,
        modifiers.read_consistency_strategy,
        modifiers.custom_headers,
    );
    driver.execute_operation(op, options).await
}
