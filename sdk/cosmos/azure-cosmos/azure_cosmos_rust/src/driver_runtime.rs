// Copyright (c) Microsoft Corporation. All rights reserved.
// Licensed under the MIT License.

//! Creates driver runtimes.
//!
//! A driver runtime holds the network connections that drivers use, and their
//! settings, such as timeouts. There is one shared default runtime, created the
//! first time it is needed. The customer app can also create its own runtimes
//! with other settings. If creating the default runtime fails, the next call
//! tries again.

use std::sync::{
    atomic::{AtomicU64, Ordering},
    Arc,
};
use std::time::Duration;

use azure_data_cosmos_driver::{driver::CosmosDriverRuntime, options::ConnectionPoolOptions};
use pyo3::{exceptions::PyValueError, prelude::*};
use tokio::sync::OnceCell;

use crate::runtime::{get_config_opt, runtime_context};

/// The shared default runtime, once created.
static DEFAULT_RUNTIME: OnceCell<RuntimeHandle> = OnceCell::const_new();

/// The id given to the next runtime.
static NEXT_RUNTIME_ID: AtomicU64 = AtomicU64::new(1);

/// Python class `_CosmosRuntime`. Holds one driver runtime and an id. The id is
/// part of the driver cache key, so drivers made for different runtimes stay
/// separate.
#[pyclass(name = "_CosmosRuntime", module = "azure.cosmos._rust", frozen)]
#[derive(Clone)]
pub(crate) struct RuntimeHandle {
    /// The driver runtime. Copies of this handle share it.
    pub(crate) driver_runtime: Arc<CosmosDriverRuntime>,
    /// A number that no other runtime in this process has.
    pub(crate) id: u64,
}

impl RuntimeHandle {
    /// Wraps a driver runtime and gives it the next id.
    pub(crate) fn new(driver_runtime: Arc<CosmosDriverRuntime>) -> Self {
        Self {
            driver_runtime,
            id: NEXT_RUNTIME_ID.fetch_add(1, Ordering::Relaxed),
        }
    }
}

#[pymethods]
impl RuntimeHandle {
    /// The id of this runtime.
    #[getter]
    fn id(&self) -> u64 {
        self.id
    }

    /// The connect, data request, and metadata request timeouts, in seconds.
    #[getter]
    fn timeouts(&self) -> (f64, f64, f64) {
        let options = self.driver_runtime.connection_pool();
        (
            options.max_connect_timeout().as_secs_f64(),
            options.max_dataplane_request_timeout().as_secs_f64(),
            options.max_metadata_request_timeout().as_secs_f64(),
        )
    }
}

/// Reads an optional number of seconds from `options`. Raises `ValueError` if
/// it is negative or not finite.
fn optional_seconds(options: &Bound<'_, PyAny>, name: &str) -> PyResult<Option<Duration>> {
    get_config_opt::<f64>(options, name)?
        .map(|seconds| {
            Duration::try_from_secs_f64(seconds).map_err(|_| {
                PyValueError::new_err(format!(
                    "{name} must be a finite number of seconds, 0 or more."
                ))
            })
        })
        .transpose()
}

/// Builds connection settings from the Python options object. Any setting that
/// is missing keeps its default. `None` gives all defaults.
fn connection_pool_options(options: Option<&Bound<'_, PyAny>>) -> PyResult<ConnectionPoolOptions> {
    let mut builder = ConnectionPoolOptions::builder();
    if let Some(options) = options {
        if let Some(value) = optional_seconds(options, "connection_timeout")? {
            builder = builder.with_max_connect_timeout(value);
        }
        if let Some(value) = optional_seconds(options, "data_http_request_timeout")? {
            builder = builder.with_max_dataplane_request_timeout(value);
        }
        if let Some(value) = optional_seconds(options, "metadata_http_request_timeout")? {
            builder = builder.with_max_metadata_request_timeout(value);
        }
        if let Some(value) = optional_seconds(options, "idle_connection_timeout")? {
            builder = builder.with_idle_connection_timeout(value);
        }
        if let Some(value) = get_config_opt::<usize>(options, "max_idle_connections_per_endpoint")?
        {
            builder = builder.with_max_idle_connections_per_endpoint(value);
        }
        if let Some(value) = get_config_opt::<bool>(options, "proxy_allowed")? {
            builder = builder.with_proxy_allowed(value);
        }
    }
    builder.build().map_err(|error| {
        PyValueError::new_err(format!("The connection settings are not valid: {error}"))
    })
}

/// Creates a new driver runtime.
async fn build_runtime(options: ConnectionPoolOptions) -> PyResult<RuntimeHandle> {
    let driver_runtime = CosmosDriverRuntime::builder()
        .with_connection_pool(options)
        .build()
        .await
        .map_err(|error| {
            pyo3::exceptions::PyRuntimeError::new_err(format!(
                "The SDK could not create the driver runtime: {error}"
            ))
        })?;
    Ok(RuntimeHandle::new(driver_runtime))
}

/// Returns the shared default runtime and creates it on first use. Calls made at
/// the same time share one creation. After a failure, the next call tries again.
pub(crate) async fn default_runtime() -> PyResult<RuntimeHandle> {
    DEFAULT_RUNTIME
        .get_or_try_init(|| async { build_runtime(connection_pool_options(None)?).await })
        .await
        .cloned()
}

/// Returns the default runtime's timeouts, or `None` if it does not exist yet.
pub(crate) fn default_configuration() -> Option<(f64, f64, f64)> {
    DEFAULT_RUNTIME.get().map(RuntimeHandle::timeouts)
}

/// Creates a runtime with the given options. Python's global interpreter lock
/// (GIL) is released while the runtime is created.
#[pyfunction(name = "_create_runtime")]
#[pyo3(signature = (options=None))]
pub(crate) fn create_runtime(
    py: Python<'_>,
    options: Option<&Bound<'_, PyAny>>,
) -> PyResult<RuntimeHandle> {
    let options = connection_pool_options(options)?;
    let context = runtime_context();
    py.allow_threads(|| context.tokio_rt.block_on(build_runtime(options)))
}

/// Async form of `create_runtime`. The options are checked right away. The
/// awaitable gives the new runtime.
#[pyfunction(name = "_create_runtime_async")]
#[pyo3(signature = (options=None))]
pub(crate) fn create_runtime_async<'py>(
    py: Python<'py>,
    options: Option<&Bound<'_, PyAny>>,
) -> PyResult<Bound<'py, PyAny>> {
    let options = connection_pool_options(options)?;
    // Record the shared Tokio runtime so later operations can find it, as the
    // sync form does.
    runtime_context();
    pyo3_async_runtimes::tokio::future_into_py(py, async move {
        let runtime = build_runtime(options).await?;
        Python::with_gil(|py| Py::new(py, runtime))
    })
}
