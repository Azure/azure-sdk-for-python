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

/// Same as `with_operation_timeout`, with a message that names a feed page.
pub(super) fn with_page_timeout<T>(
    timeout: Option<Duration>,
    operation: impl Future<Output = T>,
) -> impl Future<Output = PyResult<T>> {
    with_timeout_error(timeout, operation, "Page operation timed out")
}
