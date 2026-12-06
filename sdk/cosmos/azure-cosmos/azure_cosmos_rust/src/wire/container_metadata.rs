// Copyright (c) Microsoft Corporation. All rights reserved.
// Licensed under the MIT License.
use std::collections::HashMap;
use std::future::Future;
use std::sync::{Arc, Mutex, MutexGuard, OnceLock, Weak};
use std::time::Duration;

use super::{
    _DriverResponseError,
    deadline::{parse_remaining_timeout, with_timeout},
    driver_runner::{async_task_error, block_on_with_signals},
    errors::catch_operation_panic,
    request::{build_operation_options, parse_container_link},
    response::tuple_from_result,
    AbortOnDrop,
};
use crate::runtime::{require_runtime_context, DriverHandle};
use azure_data_cosmos_driver::driver::CosmosDriver;
use azure_data_cosmos_driver::error::CosmosError;
use azure_data_cosmos_driver::models::ContainerReference;
use azure_data_cosmos_driver::options::{EndToEndOperationLatencyPolicy, ExcludedRegions};
use pyo3::prelude::*;

/// The containers each driver used for item operations, keyed by the driver's
/// address. `container.read()` checks this record, so it never asks the service
/// about a container that item operations have not used.
static USED_CONTAINERS: OnceLock<Mutex<HashMap<usize, DriverContainers>>> = OnceLock::new();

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

fn used_containers() -> MutexGuard<'static, HashMap<usize, DriverContainers>> {
    USED_CONTAINERS
        .get_or_init(Default::default)
        .lock()
        .unwrap_or_else(|e| e.into_inner())
}

fn driver_key(driver: &Arc<CosmosDriver>) -> usize {
    Arc::as_ptr(driver) as usize
}

/// Records the container that an item operation just used. When the record
/// already has this container, nothing is copied or added.
pub(super) fn remember_used_container(
    driver: &Arc<CosmosDriver>,
    database: &str,
    container_name: &str,
    container: &ContainerReference,
) {
    let mut used = used_containers();
    let record = used
        .entry(driver_key(driver))
        .or_insert_with(|| DriverContainers::new(driver));
    if record.driver.strong_count() == 0 {
        // A closed driver had this address; its containers don't apply.
        *record = DriverContainers::new(driver);
    }
    if record
        .get(database, container_name)
        .is_some_and(|known| known.rid() == container.rid())
    {
        return;
    }
    record
        .containers
        .entry(database.to_owned())
        .or_default()
        .insert(container_name.to_owned(), container.clone());
}

fn used_container(
    driver: &Arc<CosmosDriver>,
    database: &str,
    container: &str,
) -> Option<ContainerReference> {
    used_containers()
        .get(&driver_key(driver))?
        .get(database, container)
        .cloned()
}

/// Drops the record for a driver that no client uses anymore, and the records
/// of drivers that have closed. Called when the last client releases a driver,
/// so item requests never do this cleanup. A request still running at that
/// moment may add a record back; the next release drops it once that driver
/// has closed.
pub(crate) fn forget_used_containers(driver: &Arc<CosmosDriver>) {
    let mut used = used_containers();
    used.remove(&driver_key(driver));
    used.retain(|_, record| record.driver.strong_count() > 0);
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
    let options = build_operation_options(
        None,
        excluded,
        timeout.map(EndToEndOperationLatencyPolicy::new),
        None,
        None,
        None,
        None,
        Default::default(),
    );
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
    let timed = with_timeout(timeout, refresh);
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

/// Same as `metadata_error`, and also attaches attempt diagnostics. They are
/// marked incomplete because the lookup's diagnostics may not cover every request.
pub(super) fn metadata_error_with_attempts(py: Python<'_>, error: CosmosError) -> PyErr {
    let diagnostics = error.diagnostics();
    super::response::with_error_attempt_diagnostics(
        py,
        metadata_error(py, error),
        diagnostics,
        super::response::AttemptCoverage::Incomplete("metadata_diagnostics_unavailable"),
    )
}

/// Turns a failed driver setup into a Python error and attaches the diagnostics
/// the driver kept. These cover only one account read. For example, if the main
/// endpoint and its backup endpoints all fail, only the main endpoint's requests
/// are described. So the diagnostics are always marked incomplete.
pub(crate) fn driver_setup_error(py: Python<'_>, error: CosmosError) -> PyErr {
    let diagnostics = error.diagnostics();
    super::response::with_error_attempt_diagnostics(
        py,
        metadata_error(py, error),
        diagnostics,
        super::response::AttemptCoverage::Incomplete("setup_diagnostics_partial"),
    )
}
