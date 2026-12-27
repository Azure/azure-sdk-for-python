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

use azure_data_cosmos_driver::options::EndToEndOperationLatencyPolicy;
use pyo3::{exceptions::PyValueError, PyResult};
use tokio::time::error::Elapsed;

pub(super) fn deadline_error(_: Elapsed) -> pyo3::PyErr {
    pyo3::exceptions::PyTimeoutError::new_err(
        "The operation deadline expired before the driver returned diagnostics.",
    )
}

pub(super) fn check_before_send(deadline: Option<tokio::time::Instant>) -> PyResult<()> {
    if deadline.is_some_and(|deadline| tokio::time::Instant::now() >= deadline) {
        return Err(pyo3::exceptions::PyTimeoutError::new_err(
            "The operation timed out before the request was sent.",
        ));
    }
    Ok(())
}

/// Give the driver slightly less time than is left, so it can finish and report
/// what happened before the SDK's own time limit ends.
const DRIVER_REPORT_MARGIN: Duration = Duration::from_millis(5);

/// The driver's time limit for a step that starts now. With a deadline, the
/// driver gets only the time left, so time already spent, for example looking
/// up the container, is not given to it again. The driver raises any limit
/// below one second to one second, so when less than about a second is left,
/// the SDK's own limit can stop the operation first. Without a deadline,
/// `configured` is used.
pub(super) fn driver_time_limit(
    deadline: Option<tokio::time::Instant>,
    configured: Option<EndToEndOperationLatencyPolicy>,
) -> Option<EndToEndOperationLatencyPolicy> {
    match deadline {
        Some(deadline) => {
            let remaining = deadline.saturating_duration_since(tokio::time::Instant::now());
            let timeout = remaining.saturating_sub(DRIVER_REPORT_MARGIN);
            Some(EndToEndOperationLatencyPolicy::new(
                configured.map_or(timeout, |policy| timeout.min(policy.timeout())),
            ))
        }
        None => configured,
    }
}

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

/// Apply the time limit and raise Python `TimeoutError` when the time runs out.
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

/// Apply the time limit and raise Python `TimeoutError` with `message` when
/// the time runs out.
pub(super) fn with_timeout_error<T>(
    timeout: Option<Duration>,
    operation: impl Future<Output = T>,
    message: &'static str,
) -> impl Future<Output = PyResult<T>> {
    let deadline = timeout.map(|duration| tokio::time::Instant::now() + duration);
    let timed = with_deadline(deadline, operation);
    async move {
        timed.await.map_err(|error| {
            pyo3::exceptions::PyTimeoutError::new_err(format!("{message}: {error}"))
        })
    }
}

/// Same as `with_operation_timeout`, with a message that names a feed page.
pub(super) fn with_page_timeout<T>(
    timeout: Option<Duration>,
    operation: impl Future<Output = T>,
) -> impl Future<Output = PyResult<T>> {
    with_timeout_error(timeout, operation, "Page operation timed out")
}
