// Copyright (c) Microsoft Corporation. All rights reserved.
// Licensed under the MIT License.

//! Shared code that runs one operation on the driver, in sync or async form.
//!
//! For example, an item read gets the driver from its driver handle and builds
//! the operation. The sync form waits on the calling thread with Python's global
//! interpreter lock (GIL) released, so other Python threads can run. The async
//! form starts the operation as a background task and returns an awaitable. Both
//! turn the result into a Python tuple with the GIL held.

use std::future::Future;
use std::sync::atomic::{AtomicU8, Ordering};
use std::sync::Arc;
use std::time::{Duration, Instant};

use pyo3::exceptions::PyRuntimeError;
use pyo3::prelude::*;
use pyo3::types::PyTuple;

use azure_data_cosmos_driver::driver::CosmosDriver;

#[cfg(any(test, feature = "test-probes"))]
use super::diagnostics::OPERATION_COUNT;
use super::diagnostics::{CAPTURE_LOG_DIAGNOSTICS, DRIVER_WALL_MS};
use super::errors::{catch_operation_panic, operation_join_error};
use super::AbortOnDrop;
use crate::runtime::require_runtime_context;

const QUEUE: u8 = 1;
const BRIDGE: u8 = 2;
static COMPLETION_PATHS: AtomicU8 = AtomicU8::new(0);

// Process-wide evidence, not a counter. Avoid an atomic write on every call.
fn record_completion_path(path: u8) {
    if COMPLETION_PATHS.load(Ordering::Relaxed) & path == 0 {
        COMPLETION_PATHS.fetch_or(path, Ordering::Relaxed);
    }
}

#[pyfunction(name = "_async_completion_path")]
pub(crate) fn async_completion_path() -> &'static str {
    match COMPLETION_PATHS.load(Ordering::Relaxed) {
        0 => "unobserved",
        QUEUE => "queue",
        BRIDGE => "bridge",
        _ => "mixed",
    }
}

/// Turns the driver's result into the tuple returned to Python.
pub(super) type ResponseTupleConverter<R> =
    for<'py> fn(Python<'py>, R) -> PyResult<Bound<'py, PyTuple>>;

/// How often a sync wait checks for Ctrl+C.
const SIGNAL_CHECK_INTERVAL: Duration = Duration::from_millis(100);

// Time the driver task, not the wait to reacquire the GIL or the sum of parallel requests.
async fn run_timed<F: Future>(capture: bool, future: F) -> (F::Output, Option<f64>) {
    let start = capture.then(Instant::now);
    let result = CAPTURE_LOG_DIAGNOSTICS.scope(capture, future).await;
    (result, start.map(|s| s.elapsed().as_secs_f64() * 1000.0))
}

fn convert_timed<'py, R>(
    py: Python<'py>,
    (result, elapsed): (R, Option<f64>),
    convert: ResponseTupleConverter<R>,
) -> PyResult<Bound<'py, PyTuple>> {
    CAPTURE_LOG_DIAGNOSTICS.sync_scope(elapsed.is_some(), || {
        DRIVER_WALL_MS.sync_scope(elapsed, || convert(py, result))
    })
}

/// Waits for `future` while checking for Ctrl+C every 100 ms. If Ctrl+C raises an
/// error, the wait stops and the operation is dropped. Requests already sent to
/// the service backend are not undone. Only Python's main thread receives Ctrl+C.
pub(super) fn block_on_with_signals<F>(
    py: Python<'_>,
    runtime: &tokio::runtime::Runtime,
    future: F,
) -> PyResult<F::Output>
where
    F: Future + Send,
    F::Output: Send,
{
    let mut future = std::pin::pin!(future);
    loop {
        py.check_signals()?;
        let result = py.allow_threads(|| {
            runtime.block_on(async {
                // Each pass waits at most this long on the same future. The
                // operation keeps running and is not restarted.
                tokio::time::timeout(SIGNAL_CHECK_INTERVAL, future.as_mut()).await
            })
        });
        py.check_signals()?;
        if let Ok(result) = result {
            return Ok(result);
        }
    }
}

/// Prepare the request before waiting for the driver with the GIL released.
pub(super) fn run_prepared_driver_operation_sync<'py, R, F, Fut>(
    py: Python<'py>,
    driver_handle: &crate::runtime::DriverHandle,
    operation_name: &str,
    prepare: F,
    convert_response: ResponseTupleConverter<R>,
) -> PyResult<Bound<'py, PyTuple>>
where
    F: FnOnce(Arc<CosmosDriver>) -> PyResult<Fut>,
    Fut: Future<Output = R> + Send,
    R: Send,
{
    catch_operation_panic(|| {
        #[cfg(any(test, feature = "test-probes"))]
        OPERATION_COUNT.fetch_add(1, Ordering::Relaxed);
        let driver = driver_handle.driver();
        let future = prepare(driver)?;
        let runtime_ctx = require_runtime_context(operation_name)?;
        let capture = driver_handle.capture_log_diagnostics(py)?;
        let result = block_on_with_signals(py, runtime_ctx.tokio_rt, run_timed(capture, future))?;
        convert_timed(py, result, convert_response)
    })
}

/// Prepare the request before returning an awaitable so input errors are immediate.
pub(super) fn run_prepared_driver_operation_async<'py, R, F, Fut>(
    py: Python<'py>,
    driver_handle: &crate::runtime::DriverHandle,
    operation_name: &str,
    prepare: F,
    convert_response: ResponseTupleConverter<R>,
) -> PyResult<Bound<'py, PyAny>>
where
    F: FnOnce(Arc<CosmosDriver>) -> PyResult<Fut>,
    Fut: Future<Output = R> + Send + 'static,
    R: Send + 'static,
{
    #[cfg(any(test, feature = "test-probes"))]
    OPERATION_COUNT.fetch_add(1, Ordering::Relaxed);
    let driver = driver_handle.driver();
    let future = catch_operation_panic(|| prepare(driver))?;
    let runtime_ctx = require_runtime_context(operation_name)?;
    // A metadata error may be converted inside the driver task. The final
    // response is converted on a different task, possibly on another thread.
    let capture = driver_handle.capture_log_diagnostics(py)?;
    let join = runtime_ctx.tokio_rt.spawn(run_timed(capture, future));
    #[cfg(unix)]
    let join = if super::batched_completion::enabled() {
        match super::batched_completion::try_future_into_py(
            py,
            runtime_ctx.tokio_rt,
            join,
            move |py, result| convert_timed(py, result, convert_response),
        )? {
            Ok(awaitable) => {
                record_completion_path(QUEUE);
                return Ok(awaitable);
            }
            Err(join) => join,
        }
    } else {
        join
    };
    let abort_guard = AbortOnDrop(join.abort_handle());
    let awaitable = pyo3_async_runtimes::tokio::future_into_py(py, async move {
        let _abort_guard = abort_guard;
        let response_result = join.await.map_err(async_task_error)?;
        Python::with_gil(|py| {
            catch_operation_panic(|| convert_timed(py, response_result, convert_response))
                .map(|tuple| tuple.into_any().unbind())
        })
    })?;
    record_completion_path(BRIDGE);
    Ok(awaitable)
}

/// Turns a failed background task into a Python `RuntimeError`.
pub(super) fn async_task_error(join_error: tokio::task::JoinError) -> PyErr {
    operation_join_error(join_error, |join_error| {
        if join_error.is_cancelled() {
            PyRuntimeError::new_err("The async operation was cancelled before it finished.")
        } else {
            PyRuntimeError::new_err(format!("The async operation failed: {join_error}"))
        }
    })
}

/// Runs an operation and waits for its result. The GIL is released while
/// waiting, but the calling thread is blocked.
pub(super) fn run_driver_operation_sync<'py, R, F, Fut>(
    py: Python<'py>,
    driver_handle: &crate::runtime::DriverHandle,
    operation_name: &str,
    operation_future_factory: F,
    convert_response: ResponseTupleConverter<R>,
) -> PyResult<Bound<'py, PyTuple>>
where
    F: FnOnce(Arc<CosmosDriver>) -> Fut + Send,
    Fut: Future<Output = R> + Send,
    R: Send,
{
    run_prepared_driver_operation_sync(
        py,
        driver_handle,
        operation_name,
        move |driver| Ok(operation_future_factory(driver)),
        convert_response,
    )
}

/// Starts an operation as a background task and returns an awaitable. If the
/// customer app cancels the awaitable, the task is cancelled too.
pub(super) fn run_driver_operation_async<'py, R, F, Fut>(
    py: Python<'py>,
    driver_handle: &crate::runtime::DriverHandle,
    operation_name: &str,
    operation_future_factory: F,
    convert_response: ResponseTupleConverter<R>,
) -> PyResult<Bound<'py, PyAny>>
where
    F: FnOnce(Arc<CosmosDriver>) -> Fut + Send + 'static,
    Fut: Future<Output = R> + Send + 'static,
    R: Send + 'static,
{
    run_prepared_driver_operation_async(
        py,
        driver_handle,
        operation_name,
        move |driver| Ok(operation_future_factory(driver)),
        convert_response,
    )
}
