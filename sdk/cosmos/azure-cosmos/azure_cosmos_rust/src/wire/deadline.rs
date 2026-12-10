// Copyright (c) Microsoft Corporation. All rights reserved.
// Licensed under the MIT License.

//! Applies the customer's time limit to an operation.
//!
//! The limit is counted from when the request reaches this module, so time spent
//! waiting to start uses up the same limit. For example, if an order read has
//! 50 ms left and waits 30 ms to start, it has 20 ms left to run, not another
//! 50 ms. A time limit cannot stop work that is already running inside the SDK,
//! and cannot undo requests already sent to the service backend.

use std::{future::Future, time::Duration};

use pyo3::{
    exceptions::{PyTimeoutError, PyValueError},
    PyResult,
};
use tokio::time::error::Elapsed;

/// Turns `timeout_seconds` into a `Duration`. `None` means no limit. Zero,
/// negative, NaN, infinity, and values too large for the system clock are
/// rejected with `ValueError`.
pub(crate) fn parse_remaining_timeout(seconds: Option<f64>) -> PyResult<Option<Duration>> {
    seconds
        .map(|seconds| {
            let duration = Duration::try_from_secs_f64(seconds).map_err(|_| {
                PyValueError::new_err("timeout_seconds must be finite and positive")
            })?;
            if duration.is_zero() {
                return Err(PyValueError::new_err("timeout_seconds must be positive"));
            }
            if std::time::Instant::now().checked_add(duration).is_none() {
                return Err(PyValueError::new_err(
                    "timeout_seconds exceeds the platform clock range",
                ));
            }
            Ok(duration)
        })
        .transpose()
}

/// Records the deadline now, not when the returned future first runs. If the time
/// runs out while waiting to start, the operation never runs.
pub(super) fn with_timeout<T>(
    timeout: Option<Duration>,
    operation: impl Future<Output = T>,
) -> impl Future<Output = Result<T, Elapsed>> {
    with_deadline(
        timeout.map(|duration| tokio::time::Instant::now() + duration),
        operation,
    )
}

/// Runs `operation` until `deadline`. If the deadline has already passed, the
/// operation never runs. Several steps of one call can share one deadline, so a
/// later step gets only the time left.
pub(super) async fn with_deadline<T>(
    deadline: Option<tokio::time::Instant>,
    operation: impl Future<Output = T>,
) -> Result<T, Elapsed> {
    match deadline {
        Some(deadline) if deadline <= tokio::time::Instant::now() => {
            // tokio runs the work once before checking the clock. Waiting on a
            // future that never finishes returns tokio's time-out value without
            // running the work.
            tokio::time::timeout_at(deadline, std::future::pending()).await
        }
        Some(deadline) => tokio::time::timeout_at(deadline, operation).await,
        None => Ok(operation.await),
    }
}

/// Same as `with_timeout`, but raises Python `TimeoutError` when the time runs out.
pub(super) fn with_operation_timeout<T>(
    timeout: Option<Duration>,
    operation: impl Future<Output = T>,
) -> impl Future<Output = PyResult<T>> {
    with_timeout_error(
        timeout,
        operation,
        "Operation timed out during metadata resolution or execution",
    )
}

/// Same as `with_operation_timeout`, with a message that names a feed page.
pub(super) fn with_page_timeout<T>(
    timeout: Option<Duration>,
    operation: impl Future<Output = T>,
) -> impl Future<Output = PyResult<T>> {
    with_timeout_error(timeout, operation, "Page operation timed out")
}

/// Same as `with_timeout`, but raises Python `TimeoutError` with `message` when
/// the time runs out.
pub(super) fn with_timeout_error<T>(
    timeout: Option<Duration>,
    operation: impl Future<Output = T>,
    message: &'static str,
) -> impl Future<Output = PyResult<T>> {
    let timed = with_timeout(timeout, operation);
    async move {
        timed
            .await
            .map_err(|error| PyTimeoutError::new_err(format!("{message}: {error}")))
    }
}

/// For work that runs inside the SDK and cannot be stopped partway. Raises
/// `TimeoutError` if the deadline has passed before the work starts. If the work
/// finishes after the deadline, its result is thrown away and `TimeoutError` is
/// raised.
pub(super) fn with_local_deadline<T>(
    deadline: Option<std::time::Instant>,
    operation: impl FnOnce() -> T,
) -> PyResult<T> {
    let check = || {
        if deadline.is_some_and(|deadline| deadline <= std::time::Instant::now()) {
            Err(PyTimeoutError::new_err("Local operation timed out"))
        } else {
            Ok(())
        }
    };
    check()?;
    let result = operation();
    check()?;
    Ok(result)
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::sync::{
        atomic::{AtomicBool, Ordering},
        Arc,
    };

    struct Dropped(Arc<AtomicBool>);
    impl Drop for Dropped {
        fn drop(&mut self) {
            self.0.store(true, Ordering::SeqCst);
        }
    }

    #[tokio::test(start_paused = true)]
    async fn one_subsecond_budget_cancels_lookup_and_read_together() {
        let dropped = Arc::new(AtomicBool::new(false));
        let read_started = Arc::new(AtomicBool::new(false));
        let future = {
            let dropped = dropped.clone();
            let read_started = read_started.clone();
            async move {
                let _guard = Dropped(dropped);
                tokio::time::sleep(Duration::from_millis(30)).await;
                read_started.store(true, Ordering::SeqCst);
                tokio::time::sleep(Duration::from_millis(40)).await;
            }
        };
        assert!(with_timeout(Some(Duration::from_millis(50)), future)
            .await
            .is_err());
        assert!(read_started.load(Ordering::SeqCst));
        assert!(dropped.load(Ordering::SeqCst));
    }

    #[tokio::test(start_paused = true)]
    async fn expired_lookup_does_not_start_read() {
        let read_started = AtomicBool::new(false);
        let future = async {
            std::future::pending::<()>().await;
            read_started.store(true, Ordering::SeqCst);
        };
        assert!(with_timeout(Some(Duration::from_millis(1)), future)
            .await
            .is_err());
        assert!(!read_started.load(Ordering::SeqCst));
    }

    #[tokio::test(start_paused = true)]
    async fn scheduling_delay_does_not_restart_budget_or_poll_work() {
        let called = AtomicBool::new(false);
        let timed = with_timeout(Some(Duration::from_millis(1)), async {
            called.store(true, Ordering::SeqCst);
        });
        tokio::time::advance(Duration::from_millis(2)).await;
        assert!(timed.await.is_err());
        assert!(!called.load(Ordering::SeqCst));
    }

    #[tokio::test]
    async fn successful_results_and_service_errors_are_not_rewritten() {
        assert_eq!(
            with_timeout(None, async { Ok::<_, u16>(304) })
                .await
                .unwrap(),
            Ok(304)
        );
        assert_eq!(
            with_timeout(Some(Duration::from_secs(1)), async { Err::<u16, _>(412) })
                .await
                .unwrap(),
            Err(412)
        );
    }

    #[test]
    fn fractional_seconds_are_kept_exactly() {
        assert_eq!(
            parse_remaining_timeout(Some(0.125)).unwrap(),
            Some(Duration::from_millis(125))
        );
    }

    #[test]
    fn local_work_checks_expiration_before_and_after_computation() {
        crate::test_support::prepare_python();
        let ran = AtomicBool::new(false);
        let expired = Some(std::time::Instant::now());
        let error = with_local_deadline(expired, || ran.store(true, Ordering::SeqCst)).unwrap_err();
        assert!(!ran.load(Ordering::SeqCst));
        pyo3::Python::with_gil(|py| assert!(error.is_instance_of::<PyTimeoutError>(py)));

        let deadline = Some(std::time::Instant::now() + Duration::from_millis(10));
        let error = with_local_deadline(deadline, || {
            std::thread::sleep(Duration::from_millis(20));
            42
        })
        .unwrap_err();
        pyo3::Python::with_gil(|py| assert!(error.is_instance_of::<PyTimeoutError>(py)));
        assert_eq!(with_local_deadline(None, || 42).unwrap(), 42);
    }

    #[tokio::test(start_paused = true)]
    async fn page_deadline_returns_python_timeout_and_drops_pending_work() {
        crate::test_support::prepare_python();
        let dropped = Arc::new(AtomicBool::new(false));
        let guard = Dropped(dropped.clone());
        let error = with_page_timeout(Some(Duration::from_millis(5)), async move {
            let _guard = guard;
            std::future::pending::<()>().await;
        })
        .await
        .unwrap_err();
        assert!(dropped.load(Ordering::SeqCst));
        pyo3::Python::with_gil(|py| assert!(error.is_instance_of::<PyTimeoutError>(py)));
    }
}
