// Copyright (c) Microsoft Corporation. All rights reserved.
// Licensed under the MIT License.

//! Hand finished async results to Python without Tokio worker threads taking
//! the GIL.
//!
//! For example, 32 concurrent `read_item` calls finish on Tokio workers. Each
//! worker appends its raw driver result to its event loop's completion list
//! and writes one wake-up byte only when none is already unread. The event
//! loop's reader callback completes one future and schedules another wake-up
//! if results remain, so other Python tasks can run between completions.
//!
//! On by default for Unix event loops that support `add_reader`; other loops
//! use the pyo3-async-runtimes bridge. Setting
//! `AZURE_COSMOS_ASYNC_COMPLETION_QUEUE_ENABLED` to `false` or `0` also selects
//! the bridge.
//!
//! Used by point operations, transactional batch, and retained feed pages
//! (query, read_all, change feed, read_items) fetched with
//! `fetch_page_with_cursor_async`.

use std::collections::VecDeque;
use std::io::{ErrorKind, Read, Write};
use std::os::unix::io::AsRawFd;
use std::os::unix::net::UnixStream;
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::{Arc, Mutex, OnceLock};

use pyo3::exceptions::PyRuntimeError;
use pyo3::prelude::*;
use pyo3::sync::PyOnceLock;
use pyo3::types::PyTuple;

use super::driver_runner::async_task_error;
use super::errors::catch_operation_panic;

const ENV_FLAG: &str = "AZURE_COSMOS_ASYNC_COMPLETION_QUEUE_ENABLED";

/// Read once; later changes to the variable have no effect.
pub(super) fn enabled() -> bool {
    static ENABLED: OnceLock<bool> = OnceLock::new();
    *ENABLED.get_or_init(|| enabled_from(std::env::var(ENV_FLAG).ok().as_deref()))
}

fn enabled_from(value: Option<&str>) -> bool {
    !value.is_some_and(|value| {
        let value = value.trim();
        value.eq_ignore_ascii_case("false") || value == "0"
    })
}

type Completion = Box<dyn for<'py> FnOnce(Python<'py>) -> PyResult<Py<PyAny>> + Send>;

struct Pending {
    future: Py<PyAny>,
    complete: Completion,
}

struct Shared {
    pending: Mutex<VecDeque<Pending>>,
    // Only one socket notification or scheduled callback is needed per drain.
    wake_pending: AtomicBool,
    wake_tx: UnixStream,
    wake_rx: UnixStream,
    queue_ref: PyOnceLock<Py<PyAny>>,
    #[cfg(test)]
    fail_next_wake: AtomicBool,
}

impl Shared {
    fn new() -> std::io::Result<Self> {
        let (wake_tx, wake_rx) = UnixStream::pair()?;
        wake_tx.set_nonblocking(true)?;
        wake_rx.set_nonblocking(true)?;
        Ok(Self {
            pending: Mutex::new(VecDeque::new()),
            wake_pending: AtomicBool::new(false),
            wake_tx,
            wake_rx,
            queue_ref: PyOnceLock::new(),
            #[cfg(test)]
            fail_next_wake: AtomicBool::new(false),
        })
    }

    /// Called on a Tokio worker without the GIL.
    fn push(&self, item: Pending) {
        self.pending
            .lock()
            .unwrap_or_else(|poisoned| poisoned.into_inner())
            .push_back(item);
        self.wake();
    }

    fn notify(&self) -> std::io::Result<()> {
        #[cfg(test)]
        if self.fail_next_wake.swap(false, Ordering::SeqCst) {
            return Err(ErrorKind::BrokenPipe.into());
        }
        (&self.wake_tx).write_all(&[1])
    }

    fn wake(&self) {
        if self.wake_pending.swap(true, Ordering::SeqCst) || self.notify().is_ok() {
            return;
        }
        // The operation already finished. Schedule the same drain on the owning
        // loop, not another operation. Only this exceptional path needs Python.
        Python::attach(|py| {
            if let Err(error) = self.schedule_drain(py) {
                self.wake_pending.store(false, Ordering::SeqCst);
                error.print(py);
            }
        });
    }

    fn schedule_drain(&self, py: Python<'_>) -> PyResult<()> {
        let Some(queue_ref) = self.queue_ref.get(py) else {
            return Ok(());
        };
        let queue = queue_ref.bind(py).call0()?;
        if queue.is_none() {
            return Ok(());
        }
        let event_loop = queue
            .cast::<CompletionQueue>()?
            .borrow()
            .loop_ref
            .bind(py)
            .call0()?;
        event_loop.call_method1("call_soon_threadsafe", (queue.getattr("_drain")?,))?;
        Ok(())
    }
}

/// Per-event-loop completion list. The loop's reader callback is `_drain`.
#[pyclass(weakref)]
struct CompletionQueue {
    shared: Arc<Shared>,
    loop_ref: Py<PyAny>,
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
        // Clear before checking the queue so a concurrent push either becomes
        // visible here or requests its own wake-up.
        self.shared.wake_pending.store(false, Ordering::SeqCst);
        let mut pending = self
            .shared
            .pending
            .lock()
            .unwrap_or_else(|poisoned| poisoned.into_inner());
        let item = pending.pop_front();
        let more = !pending.is_empty();
        drop(pending);
        if more {
            self.shared.wake();
        }
        if let Some(item) = item {
            let future = item.future.clone_ref(py);
            if let Err(error) = complete_future(py, item) {
                fail_future(py, future.bind(py), error);
            }
        }
    }
}

/// Fail the awaiting call with `error` so it does not wait forever. The error
/// is printed only when no call is left to receive it.
fn fail_future(py: Python<'_>, future: &Bound<'_, PyAny>, error: PyErr) {
    let delivered = future
        .call_method0("done")
        .and_then(|done| done.is_truthy())
        .and_then(|done| {
            if done {
                return Ok(false);
            }
            future
                .call_method1("set_exception", (error.clone_ref(py).into_value(py),))
                .map(|_| true)
        });
    if !matches!(delivered, Ok(true)) {
        error.print(py);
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

static QUEUES: PyOnceLock<Py<PyAny>> = PyOnceLock::new();

/// Return the running loop's queue, or None when the loop has no `add_reader`.
fn queue_for(py: Python<'_>, event_loop: &Bound<'_, PyAny>) -> PyResult<Option<Arc<Shared>>> {
    if !event_loop.hasattr("add_reader")? {
        return Ok(None);
    }
    // Loop equality and hashing are user-defined. Check the weak identity too,
    // since a new loop can reuse the address of a collected loop.
    let key = event_loop.as_ptr() as usize;
    let queues = QUEUES
        .get_or_try_init(py, || -> PyResult<Py<PyAny>> {
            Ok(py
                .import("weakref")?
                .getattr("WeakValueDictionary")?
                .call0()?
                .unbind())
        })?
        .bind(py);
    let existing = queues.call_method1("get", (key,))?;
    if let Some(queue) = existing.extract::<Option<PyRef<'_, CompletionQueue>>>()? {
        if queue.loop_ref.bind(py).call0()?.is(event_loop) {
            return Ok(Some(queue.shared.clone()));
        }
    }
    let weakref = py.import("weakref")?.getattr("ref")?;
    let loop_ref = weakref.call1((event_loop,))?;
    let shared = Arc::new(
        Shared::new()
            .map_err(|error| PyRuntimeError::new_err(format!("wake-up socket: {error}")))?,
    );
    let queue = Bound::new(
        py,
        CompletionQueue {
            shared: shared.clone(),
            loop_ref: loop_ref.unbind(),
        },
    )?;
    shared
        .queue_ref
        .get_or_try_init(py, || weakref.call1((&queue,)).map(Bound::unbind))?;
    let fd = shared.wake_rx.as_raw_fd();
    // asyncio captures the registration context for the lifetime of the reader.
    let context = py.import("contextvars")?.getattr("Context")?.call0()?;
    let add_reader = event_loop.getattr("add_reader")?;
    match context.call_method1("run", (add_reader, fd, queue.getattr("_drain")?)) {
        Ok(_) => {}
        Err(error) if error.is_instance_of::<pyo3::exceptions::PyNotImplementedError>(py) => {
            return Ok(None)
        }
        Err(error) => return Err(error),
    }
    // The registered reader owns the queue. Closing the loop removes the reader;
    // the cache must not keep an undeliverable future (and its loop) alive.
    if let Err(error) = queues.set_item(key, queue) {
        event_loop.call_method1("remove_reader", (fd,))?;
        return Err(error);
    }
    Ok(Some(shared))
}

/// Same contract as `future_into_py` over the operation task in `join`.
/// Returns `Err(join)` when the running loop cannot watch the wake-up socket,
/// or setting up the queue fails, so the caller can fall back to the
/// pyo3-async-runtimes bridge.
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
    let event_loop = py.import("asyncio")?.call_method0("get_running_loop")?;
    let Ok(Some(shared)) = queue_for(py, &event_loop) else {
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
    use pyo3::IntoPyObjectExt;

    #[test]
    fn enabled_unless_turned_off() {
        for value in [None, Some(""), Some("true"), Some("1")] {
            assert!(enabled_from(value), "{value:?}");
        }
        for value in ["false", "FALSE", " False ", "0"] {
            assert!(!enabled_from(Some(value)), "{value:?}");
        }
    }

    #[pyfunction]
    fn enqueue_all(py: Python<'_>, event_loop: &Bound<'_, PyAny>) -> PyResult<Vec<Py<PyAny>>> {
        let shared = queue_for(py, event_loop)?.expect("the selector loop supports batching");
        let mut futures = Vec::new();
        for value in 0..256 {
            let future = event_loop.call_method0("create_future")?;
            shared.push(Pending {
                future: future.clone().unbind(),
                complete: Box::new(move |py| value.into_py_any(py)),
            });
            futures.push(future.unbind());
        }
        Ok(futures)
    }

    #[test]
    fn drains_one_result_per_callback_without_another_reply() {
        pyo3::Python::initialize();
        Python::attach(|py| {
            let module = PyModule::from_code(
                py,
                cr#"
import asyncio

async def run(enqueue_all):
    loop = asyncio.get_running_loop()
    register = loop.add_reader
    completed = []

    def observe(fd, callback):
        def drain():
            callback()
            completed.append(sum(f.done() for f in futures))
        register(fd, drain)

    loop.add_reader = observe
    futures = enqueue_all(loop)
    assert not completed
    assert await asyncio.wait_for(asyncio.gather(*futures), 5) == list(range(256))
    assert completed == list(range(1, 257))

def check(enqueue_all):
    asyncio.run(run(enqueue_all))
"#,
                c"completion_wake_test.py",
                c"completion_wake_test",
            )
            .unwrap();
            module
                .getattr("check")
                .unwrap()
                .call1((pyo3::wrap_pyfunction!(enqueue_all, py).unwrap(),))
                .unwrap();
        });
    }

    #[pyfunction]
    fn enqueue_to(
        py: Python<'_>,
        event_loop: &Bound<'_, PyAny>,
        future: Py<PyAny>,
    ) -> PyResult<()> {
        let shared = queue_for(py, event_loop)?.expect("the selector loop supports batching");
        shared.push(Pending {
            future,
            complete: Box::new(|py| 1.into_py_any(py)),
        });
        Ok(())
    }

    #[test]
    fn a_result_that_cannot_be_delivered_fails_the_waiting_call() {
        pyo3::Python::initialize();
        Python::attach(|py| {
            let module = PyModule::from_code(
                py,
                cr#"
import asyncio

class RejectsResults:
    error = None
    def done(self):
        return self.error is not None
    def set_result(self, value):
        raise RuntimeError("result rejected")
    def set_exception(self, error):
        self.error = error

async def run(enqueue_to):
    waiting = RejectsResults()
    enqueue_to(asyncio.get_running_loop(), waiting)
    while waiting.error is None:
        await asyncio.sleep(0.01)
    assert str(waiting.error) == "result rejected"

def check(enqueue_to):
    asyncio.run(asyncio.wait_for(run(enqueue_to), 5))
"#,
                c"completion_failure_test.py",
                c"completion_failure_test",
            )
            .unwrap();
            module
                .getattr("check")
                .unwrap()
                .call1((pyo3::wrap_pyfunction!(enqueue_to, py).unwrap(),))
                .unwrap();
        });
    }

    #[pyfunction]
    fn submit(py: Python<'_>, value: i32) -> PyResult<Bound<'_, PyAny>> {
        let runtime = pyo3_async_runtimes::tokio::get_runtime();
        let join = runtime.spawn(async move { value });
        match try_future_into_py(py, runtime, join, |py, value| {
            if value < 0 {
                return Err(PyRuntimeError::new_err("conversion failed"));
            }
            PyTuple::new(py, [value])
        })? {
            Ok(future) => Ok(future),
            Err(join) => pyo3_async_runtimes::tokio::future_into_py(py, async move {
                join.await.map_err(async_task_error)
            }),
        }
    }

    #[pyfunction]
    fn fail_next_wake(py: Python<'_>, event_loop: &Bound<'_, PyAny>) -> PyResult<()> {
        let shared = queue_for(py, event_loop)?.expect("the selector loop supports batching");
        shared.fail_next_wake.store(true, Ordering::SeqCst);
        Ok(())
    }

    #[test]
    fn failed_wake_delivers_the_result_and_allows_later_completions() {
        pyo3::Python::initialize();
        Python::attach(|py| {
            let module = PyModule::from_code(
                py,
                cr#"
import asyncio

async def run(submit, fail_next_wake, enqueue_all):
    loop = asyncio.get_running_loop()
    fail_next_wake(loop)
    assert await submit(1) == (1,)

    # The first wake is already pending. Fail the next one as the loop drains the batch.
    futures = enqueue_all(loop)
    fail_next_wake(loop)
    assert await asyncio.gather(*futures) == list(range(256))
    assert await submit(2) == (2,)

def check(submit, fail_next_wake, enqueue_all):
    asyncio.run(asyncio.wait_for(run(submit, fail_next_wake, enqueue_all), 5))
"#,
                c"failed_wake_test.py",
                c"failed_wake_test",
            )
            .unwrap();
            module
                .getattr("check")
                .unwrap()
                .call1((
                    pyo3::wrap_pyfunction!(submit, py).unwrap(),
                    pyo3::wrap_pyfunction!(fail_next_wake, py).unwrap(),
                    pyo3::wrap_pyfunction!(enqueue_all, py).unwrap(),
                ))
                .unwrap();
        });
    }

    #[pyfunction]
    fn pending(py: Python<'_>) -> PyResult<(Bound<'_, PyAny>, Bound<'_, PyAny>)> {
        let runtime = pyo3_async_runtimes::tokio::get_runtime();
        let (sender, receiver) = tokio::sync::oneshot::channel::<()>();
        let join = runtime.spawn(async move {
            std::future::pending::<()>().await;
            drop(sender);
        });
        let future = try_future_into_py(py, runtime, join, |py, ()| Ok(PyTuple::empty(py)))?
            .expect("the selector loop supports batching");
        let dropped =
            pyo3_async_runtimes::tokio::future_into_py(
                py,
                async move { Ok(receiver.await.is_err()) },
            )?;
        Ok((future, dropped))
    }

    #[test]
    fn queue_cache_uses_identity_without_hashing_loops() {
        pyo3::Python::initialize();
        Python::attach(|py| {
            let module = PyModule::from_code(
                py,
                cr#"
class Loop:
    def add_reader(self, fd, callback):
        self.reader = callback
    def __eq__(self, other):
        return True
    def __hash__(self):
        return 1

class Unhashable(Loop):
    __hash__ = None

class Unsupported:
    __slots__ = ()
    __hash__ = None
"#,
                c"queue_cache_test.py",
                c"queue_cache_test",
            )
            .unwrap();
            let new_loop = |name: &str| module.getattr(name).unwrap().call0().unwrap();
            let first = new_loop("Loop");
            let second = new_loop("Loop");
            let unhashable = new_loop("Unhashable");
            let lookup = |event_loop| queue_for(py, event_loop).unwrap().unwrap();
            assert!(!Arc::ptr_eq(&lookup(&first), &lookup(&second)));
            assert!(Arc::ptr_eq(&lookup(&unhashable), &lookup(&unhashable)));
            assert!(queue_for(py, &new_loop("Unsupported")).unwrap().is_none());
        });
    }

    #[test]
    fn delivers_results_and_errors_on_each_running_loop() {
        pyo3::Python::initialize();
        Python::attach(|py| {
            let module = PyModule::from_code(
                py,
                cr#"
import asyncio
import contextvars
import gc
import weakref

async def check_reader_context(submit):
    class Request:
        pass

    current = contextvars.ContextVar("request")
    token = current.set(Request())
    request = weakref.ref(current.get())
    assert await submit(1) == (1,)
    assert current.get() is request()
    current.reset(token)
    await asyncio.sleep(0)
    gc.collect()
    assert request() is None, "reader retained the first request"
    assert await submit(2) == (2,)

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

async def fallback_on_setup_error(submit):
    def broken(*args):
        raise OSError("cannot watch the socket")
    asyncio.get_running_loop().add_reader = broken
    assert await submit(43) == 43

def check(submit, pending):
    asyncio.run(asyncio.wait_for(check_reader_context(submit), 5))
    for _ in range(2):
        asyncio.run(asyncio.wait_for(run(submit, pending), 10))
    asyncio.run(asyncio.wait_for(fallback(submit), 5))
    asyncio.run(asyncio.wait_for(fallback_on_setup_error(submit), 5))
"#,
                c"batched_completion_test.py",
                c"batched_completion_test",
            )
            .unwrap();
            module
                .getattr("check")
                .unwrap()
                .call1((
                    pyo3::wrap_pyfunction!(submit, py).unwrap(),
                    pyo3::wrap_pyfunction!(pending, py).unwrap(),
                ))
                .unwrap();
        });
    }
}
