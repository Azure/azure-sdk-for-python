// Copyright (c) Microsoft Corporation. All rights reserved.
// Licensed under the MIT License.

//! Profiling experiment: hand finished async results to Python without Tokio
//! worker threads taking the GIL.
//!
//! For example, 32 concurrent `read_item` calls finish on Tokio workers. Each
//! worker appends its raw driver result to its event loop's completion list
//! and writes one wake-up byte only when none is already unread. The event
//! loop's reader callback, which already holds the GIL, then converts every
//! listed result and completes its asyncio future.
//!
//! Enabled with `COSMOS_RUST_BATCHED_COMPLETIONS=1` on Unix event loops that
//! support `add_reader`; otherwise callers use the pyo3-async-runtimes bridge.
//! Used by point operations and by retained feed pages (query, read_all,
//! change feed, read_items) fetched with `fetch_page_with_cursor_async`.

use std::io::{ErrorKind, Read, Write};
use std::os::unix::io::AsRawFd;
use std::os::unix::net::UnixStream;
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::{Arc, Mutex, OnceLock};

use pyo3::exceptions::PyRuntimeError;
use pyo3::prelude::*;
use pyo3::sync::GILOnceCell;
use pyo3::types::PyTuple;

use super::driver_runner::async_task_error;
use super::errors::catch_operation_panic;

const ENV_FLAG: &str = "COSMOS_RUST_BATCHED_COMPLETIONS";
pub(super) fn enabled() -> bool {
    static ENABLED: OnceLock<bool> = OnceLock::new();
    *ENABLED.get_or_init(|| std::env::var(ENV_FLAG).is_ok_and(|value| value == "1"))
}

type Completion = Box<dyn for<'py> FnOnce(Python<'py>) -> PyResult<PyObject> + Send>;

struct Pending {
    future: Py<PyAny>,
    complete: Completion,
}

struct Shared {
    pending: Mutex<Vec<Pending>>,
    // True from a wake-up byte's write until the loop starts draining.
    wake_pending: AtomicBool,
    wake_tx: UnixStream,
    wake_rx: UnixStream,
}

impl Shared {
    fn new() -> std::io::Result<Self> {
        let (wake_tx, wake_rx) = UnixStream::pair()?;
        wake_tx.set_nonblocking(true)?;
        wake_rx.set_nonblocking(true)?;
        Ok(Self {
            pending: Mutex::new(Vec::new()),
            wake_pending: AtomicBool::new(false),
            wake_tx,
            wake_rx,
        })
    }

    /// Called on a Tokio worker without the GIL.
    fn push(&self, item: Pending) {
        self.pending
            .lock()
            .unwrap_or_else(|poisoned| poisoned.into_inner())
            .push(item);
        // The append happens before this swap, and the drain clears the flag
        // before taking the list, so every appended item is drained by the
        // wake-up that is pending or by the one written here.
        if !self.wake_pending.swap(true, Ordering::SeqCst) {
            // At most one unread byte exists, so the socket buffer cannot fill.
            (&self.wake_tx)
                .write_all(&[1])
                .expect("the completion queue owns both ends of the wake-up socket");
        }
    }
}

/// Per-event-loop completion list. The loop's reader callback is `_drain`.
#[pyclass(weakref)]
struct CompletionQueue {
    shared: Arc<Shared>,
}

#[pymethods]
impl CompletionQueue {
    fn _drain(&self, py: Python<'_>) {
        let mut buffer = [0_u8; 64];
        loop {
            match (&self.shared.wake_rx).read(&mut buffer) {
                Ok(0) => break,
                Ok(_) => continue,
                Err(error) if error.kind() == ErrorKind::Interrupted => continue,
                Err(_) => break,
            }
        }
        self.shared.wake_pending.store(false, Ordering::SeqCst);
        let items = std::mem::take(
            &mut *self
                .shared
                .pending
                .lock()
                .unwrap_or_else(|poisoned| poisoned.into_inner()),
        );
        for item in items {
            if let Err(error) = complete_future(py, item) {
                error.print(py);
            }
        }
    }
}

fn complete_future(py: Python<'_>, item: Pending) -> PyResult<()> {
    let future = item.future.bind(py);
    // A cancelled future is already done; its result is discarded.
    if future.call_method0("done")?.is_truthy()? {
        return Ok(());
    }
    match (item.complete)(py) {
        Ok(value) => future.call_method1("set_result", (value,))?,
        Err(error) => future.call_method1("set_exception", (error.into_value(py),))?,
    };
    Ok(())
}

/// Abort the operation task when Python cancels the returned future.
#[pyclass]
struct AbortOnCancel {
    handle: tokio::task::AbortHandle,
}

#[pymethods]
impl AbortOnCancel {
    fn __call__(&self, future: &Bound<'_, PyAny>) -> PyResult<()> {
        if future.call_method0("cancelled")?.is_truthy()? {
            self.handle.abort();
        }
        Ok(())
    }
}

/// Aborts the operation if setup fails before Python owns its future.
/// `disarm` releases the handle without aborting; `mem::forget` would leak the
/// handle's task reference, so Tokio would never free the finished task.
struct SetupGuard(Option<tokio::task::AbortHandle>);

impl SetupGuard {
    fn disarm(mut self) {
        self.0.take();
    }
}

impl Drop for SetupGuard {
    fn drop(&mut self) {
        if let Some(handle) = self.0.take() {
            handle.abort();
        }
    }
}

static QUEUES: GILOnceCell<Py<PyAny>> = GILOnceCell::new();

/// Return the running loop's queue, or None when the loop has no `add_reader`.
fn queue_for(py: Python<'_>, event_loop: &Bound<'_, PyAny>) -> PyResult<Option<Arc<Shared>>> {
    let queues = QUEUES
        .get_or_try_init(py, || -> PyResult<Py<PyAny>> {
            Ok(py
                .import_bound("weakref")?
                .getattr("WeakKeyDictionary")?
                .call0()?
                .unbind())
        })?
        .bind(py);
    let existing = queues.call_method1("get", (event_loop,))?;
    if !existing.is_none() {
        if let Some(queue) = existing
            .call0()?
            .extract::<Option<PyRef<'_, CompletionQueue>>>()?
        {
            return Ok(Some(queue.shared.clone()));
        }
    }
    if !event_loop.hasattr("add_reader")? {
        return Ok(None);
    }
    let shared = Arc::new(
        Shared::new()
            .map_err(|error| PyRuntimeError::new_err(format!("wake-up socket: {error}")))?,
    );
    let queue = Bound::new(
        py,
        CompletionQueue {
            shared: shared.clone(),
        },
    )?;
    let fd = shared.wake_rx.as_raw_fd();
    match event_loop.call_method1("add_reader", (fd, queue.getattr("_drain")?)) {
        Ok(_) => {}
        Err(error) if error.is_instance_of::<pyo3::exceptions::PyNotImplementedError>(py) => {
            return Ok(None)
        }
        Err(error) => return Err(error),
    }
    // The registered reader owns the queue. Closing the loop removes the reader;
    // the cache must not keep an undeliverable future (and its loop) alive.
    queues.set_item(
        event_loop,
        py.import_bound("weakref")?.call_method1("ref", (queue,))?,
    )?;
    Ok(Some(shared))
}

/// Same contract as `future_into_py` over the operation task in `join`.
/// Returns `Err(join)` when the running loop cannot watch the wake-up socket,
/// so the caller can fall back to the pyo3-async-runtimes bridge.
pub(super) fn try_future_into_py<'py, R>(
    py: Python<'py>,
    runtime: &tokio::runtime::Runtime,
    join: tokio::task::JoinHandle<R>,
    convert_response: impl for<'a> FnOnce(Python<'a>, R) -> PyResult<Bound<'a, PyTuple>>
        + Send
        + 'static,
) -> PyResult<Result<Bound<'py, PyAny>, tokio::task::JoinHandle<R>>>
where
    R: Send + 'static,
{
    let setup_guard = SetupGuard(Some(join.abort_handle()));
    let event_loop = py
        .import_bound("asyncio")?
        .call_method0("get_running_loop")?;
    let Some(shared) = queue_for(py, &event_loop)? else {
        setup_guard.disarm();
        return Ok(Err(join));
    };
    let future = event_loop.call_method0("create_future")?;
    future.call_method1(
        "add_done_callback",
        (AbortOnCancel {
            handle: join.abort_handle(),
        },),
    )?;
    setup_guard.disarm();
    let future_ref = future.clone().unbind();
    runtime.spawn(async move {
        let complete: Completion = match join.await {
            Ok(response) => Box::new(move |py: Python<'_>| {
                catch_operation_panic(|| convert_response(py, response))
                    .map(|tuple: Bound<'_, PyTuple>| tuple.into_any().unbind())
            }),
            Err(join_error) => Box::new(move |_py: Python<'_>| Err(async_task_error(join_error))),
        };
        shared.push(Pending {
            future: future_ref,
            complete,
        });
    });
    Ok(Ok(future))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[pyfunction]
    fn submit(py: Python<'_>, value: i32) -> PyResult<Bound<'_, PyAny>> {
        let runtime = pyo3_async_runtimes::tokio::get_runtime();
        let join = runtime.spawn(async move { value });
        match try_future_into_py(py, runtime, join, |py, value| {
            if value < 0 {
                return Err(PyRuntimeError::new_err("conversion failed"));
            }
            Ok(PyTuple::new_bound(py, [value]))
        })? {
            Ok(future) => Ok(future),
            Err(join) => pyo3_async_runtimes::tokio::future_into_py(py, async move {
                join.await.map_err(async_task_error)
            }),
        }
    }

    #[pyfunction]
    fn pending(py: Python<'_>) -> PyResult<(Bound<'_, PyAny>, Bound<'_, PyAny>)> {
        let runtime = pyo3_async_runtimes::tokio::get_runtime();
        let (sender, receiver) = tokio::sync::oneshot::channel::<()>();
        let join = runtime.spawn(async move {
            std::future::pending::<()>().await;
            drop(sender);
        });
        let future = try_future_into_py(py, runtime, join, |py, ()| Ok(PyTuple::empty_bound(py)))?
            .expect("the selector loop supports batching");
        let dropped =
            pyo3_async_runtimes::tokio::future_into_py(
                py,
                async move { Ok(receiver.await.is_err()) },
            )?;
        Ok((future, dropped))
    }

    #[test]
    fn delivers_results_and_errors_on_each_running_loop() {
        pyo3::prepare_freethreaded_python();
        Python::with_gil(|py| {
            let module = PyModule::from_code_bound(
                py,
                r#"
import asyncio

async def run(submit, pending):
    results = await asyncio.wait_for(asyncio.gather(
        *(submit(i) for i in range(-1, 64)), return_exceptions=True), 5)
    assert isinstance(results[0], RuntimeError) and str(results[0]) == "conversion failed"
    assert results[1:] == [(i,) for i in range(64)]
    cancelled, operation_dropped = pending()
    cancelled.cancel()
    assert await operation_dropped
    assert await submit(101) == (101,)
    assert cancelled.cancelled()

async def fallback(submit):
    def unsupported(*args):
        raise NotImplementedError()
    asyncio.get_running_loop().add_reader = unsupported
    assert await submit(42) == 42

def check(submit, pending):
    for _ in range(2):
        asyncio.run(asyncio.wait_for(run(submit, pending), 10))
    asyncio.run(asyncio.wait_for(fallback(submit), 5))
"#,
                "batched_completion_test.py",
                "batched_completion_test",
            )
            .unwrap();
            module
                .getattr("check")
                .unwrap()
                .call1((
                    pyo3::wrap_pyfunction_bound!(submit, py).unwrap(),
                    pyo3::wrap_pyfunction_bound!(pending, py).unwrap(),
                ))
                .unwrap();
        });
    }
}
