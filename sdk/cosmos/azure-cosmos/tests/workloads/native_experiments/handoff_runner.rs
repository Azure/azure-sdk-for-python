// Copyright (c) Microsoft Corporation. All rights reserved.
// Licensed under the MIT License.

#[cfg(test)]
static BRIDGE_USED: std::sync::atomic::AtomicBool = std::sync::atomic::AtomicBool::new(false);

#[cfg(test)]
#[pyfunction]
pub(crate) fn completion_path() -> Option<&'static str> {
    BRIDGE_USED
        .swap(false, Ordering::Relaxed)
        .then_some("pyo3_future_into_py")
}

#[cfg(test)]
pub(crate) fn run_handoff<'py, R, F, Fut>(
    py: Python<'py>,
    driver_handle: &crate::runtime::DriverHandle,
    prepare: F,
    convert_response: ResponseTupleConverter<R>,
    slot: Option<usize>,
) -> PyResult<Bound<'py, PyAny>>
where
    F: FnOnce(Arc<CosmosDriver>) -> PyResult<Fut>,
    Fut: Future<Output = R> + Send + 'static,
    R: Send + 'static,
{
    let mark = move |phase| {
        if let Some(slot) = slot {
            crate::handoff_experiment::mark(slot, phase);
        }
    };
    OPERATION_COUNT.fetch_add(1, Ordering::Relaxed);
    let driver = driver_handle.driver();
    let future = catch_operation_panic(|| prepare(driver))?;
    let runtime_ctx = require_runtime_context("handoff_experiment")?;
    let capture = driver_handle.capture_log_diagnostics(py)?;
    let join = runtime_ctx.tokio_rt.spawn(async move {
        let result = run_timed(capture, future).await;
        mark(0);
        result
    });
    let abort_guard = AbortOnDrop(join.abort_handle());
    let future = pyo3_async_runtimes::tokio::future_into_py(py, async move {
        let _abort_guard = abort_guard;
        let joined = join.await;
        mark(1);
        let response_result = joined.map_err(async_task_error)?;
        mark(2);
        Python::with_gil(|py| {
            mark(3);
            let result =
                catch_operation_panic(|| convert_timed(py, response_result, convert_response))
                    .map(|tuple| tuple.into_any().unbind());
            mark(4);
            result
        })
    })?;
    BRIDGE_USED.store(true, Ordering::Relaxed);
    Ok(future)
}
