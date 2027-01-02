// Copyright (c) Microsoft Corporation. All rights reserved.
// Licensed under the MIT License.

//! Creates driver runtimes.
//!
//! A driver runtime holds the network connections that drivers use, and their
//! settings, such as timeouts. There is one shared default runtime, created the
//! first time it is needed. The customer app can also create its own runtimes
//! with other settings. If creating the default runtime fails, the next call
//! tries again.

#[cfg(test)]
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::Arc;
use std::time::Duration;

#[cfg(feature = "test-probes")]
use azure_data_cosmos_driver::in_memory_emulator::InMemoryEmulatorHttpClient;
use azure_data_cosmos_driver::{driver::CosmosDriverRuntime, options::ConnectionPoolOptions};
use pyo3::{exceptions::PyValueError, prelude::*};
use tokio::sync::OnceCell;

use crate::runtime::{get_config_opt, runtime_context};

/// The shared default runtime, once created.
static DEFAULT_RUNTIME: OnceCell<RuntimeHandle> = OnceCell::const_new();

/// Tests only: makes the next runtime creation fail once.
#[cfg(test)]
static FAIL_NEXT_RUNTIME_BUILD: AtomicBool = AtomicBool::new(false);

/// Python class `_CosmosRuntime`. Holds the shared connection pool and its settings.
#[pyclass(name = "_CosmosRuntime", module = "azure.cosmos._rust", frozen)]
#[derive(Clone)]
pub(crate) struct RuntimeHandle {
    /// The driver runtime. Copies of this handle share it.
    pub(crate) driver_runtime: Arc<CosmosDriverRuntime>,
    #[cfg(feature = "test-probes")]
    emulator: Option<Arc<InMemoryEmulatorHttpClient>>,
}

impl RuntimeHandle {
    /// Wraps a driver runtime.
    pub(crate) fn new(driver_runtime: Arc<CosmosDriverRuntime>) -> Self {
        Self {
            driver_runtime,
            #[cfg(feature = "test-probes")]
            emulator: None,
        }
    }
}

#[pymethods]
impl RuntimeHandle {
    #[cfg(feature = "test-probes")]
    fn _split_partition(
        &self,
        py: Python<'_>,
        database: &str,
        container: &str,
        parent: u32,
    ) -> PyResult<()> {
        let emulator = self.emulator.as_ref().ok_or_else(|| {
            PyValueError::new_err("Splitting a partition requires an in-memory emulator runtime")
        })?;
        let store = emulator.store();
        py.detach(|| {
            runtime_context().tokio_rt.block_on(async {
                store.split_partition(database, container, parent, Duration::ZERO);
                store.drain_pending_control_plane().await;
            });
        });
        if store
            .child_partition_ids(database, container, &[parent])
            .len()
            != 2
        {
            return Err(PyValueError::new_err("Expected two child partitions"));
        }
        Ok(())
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
    #[cfg(test)]
    if FAIL_NEXT_RUNTIME_BUILD.swap(false, Ordering::SeqCst) {
        return Err(pyo3::exceptions::PyRuntimeError::new_err(
            "injected runtime build failure",
        ));
    }

    let driver_runtime = CosmosDriverRuntime::builder()
        .with_wrapping_sdk_identifier(concat!(
            "azsdk-python-cosmos/",
            env!("AZURE_COSMOS_PYTHON_VERSION")
        ))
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
    py.detach(|| context.tokio_rt.block_on(build_runtime(options)))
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
        Python::attach(|py| Py::new(py, runtime))
    })
}

/// Tests only: creates a runtime whose requests go to an in-memory emulator
/// instead of the network. `endpoint` is the account URL the client must use.
#[cfg(feature = "test-probes")]
#[pyfunction(name = "_create_in_memory_emulator_runtime")]
pub(crate) fn create_in_memory_emulator_runtime(
    py: Python<'_>,
    endpoint: &str,
) -> PyResult<RuntimeHandle> {
    use azure_data_cosmos_driver::in_memory_emulator::{VirtualAccountConfig, VirtualRegion};
    let url = url::Url::parse(endpoint)
        .map_err(|error| PyValueError::new_err(format!("Invalid endpoint: {error}")))?;
    let config = VirtualAccountConfig::new(vec![VirtualRegion::new("East US", url)])
        .map_err(|error| PyValueError::new_err(format!("Invalid emulator config: {error}")))?;
    let emulator = Arc::new(InMemoryEmulatorHttpClient::new(config));
    let context = runtime_context();
    let driver_runtime = py
        .detach(|| {
            context
                .tokio_rt
                .block_on(emulator.runtime_builder().build())
        })
        .map_err(|error| {
            pyo3::exceptions::PyRuntimeError::new_err(format!(
                "The SDK could not create the emulator runtime: {error}"
            ))
        })?;
    Ok(RuntimeHandle {
        driver_runtime,
        emulator: Some(emulator),
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn runtime_preserves_all_explicit_connection_pool_options() {
        crate::test_support::prepare_python();
        Python::attach(|py| {
            let module = PyModule::from_code(
                py,
                c"from types import SimpleNamespace\n\
                 options = SimpleNamespace(connection_timeout=2, \
                 data_http_request_timeout=8, metadata_http_request_timeout=20)",
                c"runtime_options.py",
                c"runtime_options",
            )
            .unwrap();
            let options = module.getattr("options").unwrap();
            for (idle_seconds, max_idle, proxy_allowed) in [(600, 17, false), (900, 23, true)] {
                options
                    .setattr("idle_connection_timeout", idle_seconds)
                    .unwrap();
                options
                    .setattr("max_idle_connections_per_endpoint", max_idle)
                    .unwrap();
                options.setattr("proxy_allowed", proxy_allowed).unwrap();

                let runtime = create_runtime(py, Some(&options)).unwrap();
                let pool = runtime.driver_runtime.connection_pool();
                assert_eq!(pool.max_connect_timeout(), Duration::from_secs(2));
                assert_eq!(pool.max_dataplane_request_timeout(), Duration::from_secs(8));
                assert_eq!(pool.max_metadata_request_timeout(), Duration::from_secs(20));
                assert_eq!(
                    pool.idle_connection_timeout(),
                    Some(Duration::from_secs(idle_seconds))
                );
                assert_eq!(pool.max_idle_connections_per_endpoint(), max_idle);
                assert_eq!(pool.proxy_allowed(), proxy_allowed);
            }
        });
    }

    #[test]
    fn default_is_shared_but_explicit_runtimes_are_distinct() {
        runtime_context().tokio_rt.block_on(async {
            let (first, second) = tokio::join!(default_runtime(), default_runtime());
            let first = first.unwrap();
            let second = second.unwrap();
            assert!(Arc::ptr_eq(&first.driver_runtime, &second.driver_runtime));
            let custom = build_runtime(connection_pool_options(None).unwrap())
                .await
                .unwrap();
            assert!(!Arc::ptr_eq(&first.driver_runtime, &custom.driver_runtime));
        });
    }

    #[test]
    fn failed_default_initialization_can_retry() {
        const CHILD_ENV: &str = "AZURE_COSMOS_RUNTIME_RETRY_TEST_CHILD";
        if std::env::var_os(CHILD_ENV).is_none() {
            // Run this test in a separate process, so its injected failure and
            // the shared default runtime do not affect other tests.
            let output = std::process::Command::new(std::env::current_exe().unwrap())
                .args([
                    "--exact",
                    "driver_runtime::tests::failed_default_initialization_can_retry",
                    "--nocapture",
                    "--test-threads=1",
                ])
                .env(CHILD_ENV, "1")
                .output()
                .expect("start isolated runtime initialization test");
            let stdout = String::from_utf8_lossy(&output.stdout);
            assert!(
                output.status.success() && stdout.contains("1 passed"),
                "isolated runtime initialization test failed:\n{stdout}\n{}",
                String::from_utf8_lossy(&output.stderr),
            );
            return;
        }

        crate::test_support::prepare_python();
        runtime_context().tokio_rt.block_on(async {
            assert!(default_configuration().is_none());
            FAIL_NEXT_RUNTIME_BUILD.store(true, Ordering::SeqCst);
            let error = default_runtime()
                .await
                .err()
                .expect("runtime build failure must reach the caller");
            Python::attach(|py| {
                assert!(error.is_instance_of::<pyo3::exceptions::PyRuntimeError>(py));
                assert_eq!(
                    error.value(py).to_string(),
                    "injected runtime build failure"
                );
            });
            assert!(default_configuration().is_none());

            let recovered = default_runtime().await.unwrap();
            assert_eq!(default_configuration(), Some(recovered.timeouts()));

            FAIL_NEXT_RUNTIME_BUILD.store(true, Ordering::SeqCst);
            let reused = default_runtime().await.unwrap();
            assert!(Arc::ptr_eq(
                &recovered.driver_runtime,
                &reused.driver_runtime
            ));
            assert!(
                FAIL_NEXT_RUNTIME_BUILD.swap(false, Ordering::SeqCst),
                "cached runtime must not invoke the builder again"
            );
        });
    }
}
