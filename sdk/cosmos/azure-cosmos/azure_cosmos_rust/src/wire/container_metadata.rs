// Copyright (c) Microsoft Corporation. All rights reserved.
// Licensed under the MIT License.
use std::collections::HashMap;
use std::future::Future;
use std::hash::{BuildHasher, RandomState};
use std::sync::{Arc, LazyLock, Weak};
use std::time::Duration;

use super::{
    _DriverResponseError,
    deadline::{parse_remaining_timeout, with_deadline},
    driver_runner::{async_task_error, block_on_with_signals},
    errors::catch_operation_panic,
    request::{parse_container_link, RequestHeadersAndOptions},
    response::tuple_from_result,
    AbortOnDrop,
};
use crate::runtime::{require_runtime_context, DriverHandle};
use azure_data_cosmos_driver::driver::CosmosDriver;
use azure_data_cosmos_driver::error::CosmosError;
use azure_data_cosmos_driver::models::ContainerReference;
use azure_data_cosmos_driver::options::{EndToEndOperationLatencyPolicy, ExcludedRegions};
use parking_lot::RwLock;
use pyo3::prelude::*;

type DriverMap = RwLock<HashMap<usize, DriverContainers>>;

/// The containers each driver used for item operations, keyed by the driver's
/// address. `container.read()` checks this record, so it never asks the service
/// about a container that item operations have not used.
static USED_CONTAINERS: LazyLock<[DriverMap; 16]> =
    LazyLock::new(|| std::array::from_fn(|_| DriverMap::default()));

/// The containers one driver used, by database name and then container name.
struct DriverContainers {
    /// Tells whether the driver still exists. A new driver can get the address
    /// of a closed one, so the containers are used only while this driver lives.
    driver: Weak<CosmosDriver>,
    containers: HashMap<String, HashMap<String, ContainerReference>>,
}

impl DriverContainers {
    fn new(driver: &Arc<CosmosDriver>) -> Self {
        Self {
            driver: Arc::downgrade(driver),
            containers: HashMap::new(),
        }
    }

    fn get(&self, database: &str, container: &str) -> Option<&ContainerReference> {
        if self.driver.strong_count() == 0 {
            return None;
        }
        self.containers.get(database)?.get(container)
    }
}

fn driver_map(driver: &Arc<CosmosDriver>) -> (usize, &'static DriverMap) {
    // Hash the address because aligned pointers share their low bits.
    static HASHER: LazyLock<RandomState> = LazyLock::new(RandomState::new);
    let key = Arc::as_ptr(driver) as usize;
    let index = HASHER.hash_one(key) as usize % USED_CONTAINERS.len();
    (key, &USED_CONTAINERS[index])
}

/// Records the container that an item operation just used. When the record
/// already has this container, nothing is copied or added.
pub(super) fn remember_used_container(
    driver: &Arc<CosmosDriver>,
    database: &str,
    container_name: &str,
    container: &ContainerReference,
) {
    record_container(driver, database, container_name, container, true);
}

pub(super) fn record_container(
    driver: &Arc<CosmosDriver>,
    database: &str,
    container_name: &str,
    container: &ContainerReference,
    replace: bool,
) -> Option<ContainerReference> {
    let (key, map) = driver_map(driver);
    if map
        .read()
        .get(&key)
        .and_then(|record| record.get(database, container_name))
        .is_some_and(|known| known.rid() == container.rid())
    {
        return None;
    }
    // Another operation may have populated or refreshed the entry since the read.
    let mut used = map.write();
    let record = used
        .entry(key)
        .or_insert_with(|| DriverContainers::new(driver));
    if record.driver.strong_count() == 0 {
        // A closed driver had this address; its containers don't apply.
        *record = DriverContainers::new(driver);
    }
    if let Some(known) = record.get(database, container_name) {
        if known.rid() == container.rid() {
            return None;
        }
        if !replace {
            return Some(known.clone());
        }
    }
    record
        .containers
        .entry(database.to_owned())
        .or_default()
        .insert(container_name.to_owned(), container.clone());
    None
}

fn used_container(
    driver: &Arc<CosmosDriver>,
    database: &str,
    container: &str,
) -> Option<ContainerReference> {
    let (key, map) = driver_map(driver);
    map.read().get(&key)?.get(database, container).cloned()
}

/// Drops the record for a driver that no client uses anymore, and the records
/// of drivers that have closed. Called when a client's driver handle is
/// dropped, so item requests never do this cleanup. A request still running at
/// that moment may add a record back; the next cleanup drops it once that
/// driver has closed.
pub(crate) fn forget_used_containers(driver: &Arc<CosmosDriver>) {
    let (key, _) = driver_map(driver);
    for shard in USED_CONTAINERS.iter() {
        shard
            .write()
            .retain(|id, record| *id != key && record.driver.strong_count() > 0);
    }
}

/// If a container was deleted and created again with the same name, update the
/// driver's copy of it.
///
/// For example, item operations used `orders` when its partition key path was
/// `/PK`. Then `orders` was recreated with `/partkey`. After `container.read()`
/// returns the new resource ID, the next write must use `/partkey`.
///
/// Nothing is sent to the service unless item operations used this container
/// with a different resource ID. If a request is needed, it uses the time left
/// in `timeout_seconds` and skips `excluded_locations`. Returns `True` when the
/// driver's copy was replaced. A failed or timed-out refresh returns `False`,
/// because the read already succeeded.
#[pyfunction]
#[pyo3(signature = (driver_handle, container_link, rid, timeout_seconds=None, excluded_locations=None))]
pub(crate) fn refresh_container_if_recreated(
    py: Python<'_>,
    driver_handle: &Bound<'_, PyAny>,
    container_link: &str,
    rid: &str,
    timeout_seconds: Option<f64>,
    excluded_locations: Option<Vec<String>>,
) -> PyResult<bool> {
    let refresh = prepare_refresh(
        driver_handle,
        container_link,
        rid,
        timeout_seconds,
        excluded_locations,
    )?;
    catch_operation_panic(|| {
        let runtime_ctx = require_runtime_context("refresh_container_if_recreated")?;
        block_on_with_signals(py, runtime_ctx.tokio_rt, refresh)
    })
}

/// Async form of `refresh_container_if_recreated`. Returns an awaitable that
/// gives the same result.
#[pyfunction]
#[pyo3(signature = (driver_handle, container_link, rid, timeout_seconds=None, excluded_locations=None))]
pub(crate) fn refresh_container_if_recreated_async<'py>(
    py: Python<'py>,
    driver_handle: &Bound<'_, PyAny>,
    container_link: &str,
    rid: &str,
    timeout_seconds: Option<f64>,
    excluded_locations: Option<Vec<String>>,
) -> PyResult<Bound<'py, PyAny>> {
    let refresh = prepare_refresh(
        driver_handle,
        container_link,
        rid,
        timeout_seconds,
        excluded_locations,
    )?;
    let runtime_ctx = require_runtime_context("refresh_container_if_recreated")?;
    let join = runtime_ctx.tokio_rt.spawn(refresh);
    let abort_guard = AbortOnDrop(join.abort_handle());
    pyo3_async_runtimes::tokio::future_into_py(py, async move {
        let _abort_guard = abort_guard;
        join.await.map_err(async_task_error)
    })
}

/// Checks the inputs and starts the time limit now, so time spent waiting to
/// start counts against it.
fn prepare_refresh(
    driver_handle: &Bound<'_, PyAny>,
    container_link: &str,
    rid: &str,
    timeout_seconds: Option<f64>,
    excluded_locations: Option<Vec<String>>,
) -> PyResult<impl Future<Output = bool> + Send + 'static> {
    let driver = driver_handle.extract::<PyRef<'_, DriverHandle>>()?.driver();
    let (database, container) = parse_container_link(container_link)?;
    let timeout = parse_remaining_timeout(timeout_seconds)?;
    let excluded =
        excluded_locations.map(|regions| regions.into_iter().collect::<ExcludedRegions>());
    Ok(refresh_used_container(
        driver,
        database,
        container,
        rid.to_owned(),
        timeout,
        excluded,
    ))
}

/// Updates the driver's copy of a container when item operations used it with a
/// resource ID other than `rid`. Returns `true` when the copy was replaced.
/// The time limit starts now.
pub(super) fn refresh_used_container(
    driver: Arc<CosmosDriver>,
    database: String,
    container: String,
    rid: String,
    timeout: Option<Duration>,
    excluded: Option<ExcludedRegions>,
) -> impl Future<Output = bool> + Send + 'static {
    let options = RequestHeadersAndOptions {
        excluded_regions: excluded,
        configured_timeout_policy: timeout.map(EndToEndOperationLatencyPolicy::new),
        ..Default::default()
    }
    .into_operation_options(None);
    let refresh = async move {
        let Some(previous) = used_container(&driver, &database, &container) else {
            return false;
        };
        if previous.rid() == rid {
            return false;
        }
        let Ok(Some(replacement)) = driver
            .refresh_container_if_recreated(&previous, options)
            .await
        else {
            return false;
        };
        remember_used_container(&driver, &database, &container, &replacement);
        true
    };
    let timed = with_deadline(
        timeout.map(|duration| tokio::time::Instant::now() + duration),
        refresh,
    );
    async move { timed.await.unwrap_or(false) }
}

/// Turns a failed container lookup into `_DriverResponseError`. If the error has
/// no response, returns the same Python error that other operations raise.
pub(crate) fn metadata_error(py: Python<'_>, error: CosmosError) -> PyErr {
    match tuple_from_result(py, Err(error)) {
        Ok(response) => _DriverResponseError::new_err((response.unbind(),)),
        Err(error) => error,
    }
}
