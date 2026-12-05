// Copyright (c) Microsoft Corporation. All rights reserved.
// Licensed under the MIT License.

//! Turns a request's diagnostics into:
//! - the text the SDK adds to the `x-ms-cosmos-sdk-diagnostics` response header,
//! - the attempt data the SDK's tracing reads,
//! - test-only data and counters.

#[cfg(any(test, feature = "test-probes"))]
use std::sync::atomic::{AtomicU64, Ordering};
use std::sync::Arc;
use std::time::{Instant, SystemTime, UNIX_EPOCH};

#[cfg(any(test, feature = "test-probes"))]
use azure_data_cosmos_driver::diagnostics::ExecutionContext;
use azure_data_cosmos_driver::diagnostics::{DiagnosticsContext, RequestDiagnostics};
use pyo3::prelude::*;
use pyo3::types::{PyDict, PyList};

/// Converts an attempt time into nanoseconds since 1 Jan 1970. Uses two clock
/// readings taken together. Returns an error text instead of panicking.
fn epoch_nanos(
    instant: Instant,
    reference_instant: Instant,
    reference_system: SystemTime,
) -> Result<u64, &'static str> {
    let elapsed = reference_instant
        .checked_duration_since(instant)
        .ok_or("attempt timestamp is after the clock reference")?;
    let absolute = reference_system
        .checked_sub(elapsed)
        .ok_or("attempt timestamp subtraction overflowed")?;
    let nanos = absolute
        .duration_since(UNIX_EPOCH)
        .map_err(|_| "attempt timestamp precedes the Unix epoch")?
        .as_nanos();
    u64::try_from(nanos).map_err(|_| "attempt timestamp exceeds u64 nanoseconds")
}

/// Test-only. Lists each attempt for the fault-injection tests: endpoint,
/// region, status, and which fault rules ran. It has full endpoint URLs, so
/// tracing never uses it.
#[cfg(any(test, feature = "test-probes"))]
pub(super) fn fault_payload<'py>(
    py: Python<'py>,
    diagnostics: &DiagnosticsContext,
) -> PyResult<Bound<'py, PyDict>> {
    let payload = PyDict::new_bound(py);
    payload.set_item("activity_id", diagnostics.activity_id().to_string())?;
    payload.set_item("request_count", diagnostics.request_count())?;
    payload.set_item(
        "retained_request_count",
        diagnostics.retained_request_count(),
    )?;
    let requests = PyList::empty_bound(py);
    for request in diagnostics.requests().iter() {
        let row = PyDict::new_bound(py);
        row.set_item("endpoint", request.endpoint())?;
        row.set_item("region", request.region().map(|region| region.as_str()))?;
        row.set_item("pipeline", request.pipeline_type().as_str())?;
        row.set_item("status", u16::from(request.status().status_code()))?;
        row.set_item(
            "sub_status",
            request
                .status()
                .sub_status()
                .map(|status| status.value())
                .unwrap_or(0),
        )?;
        let evaluations = PyList::empty_bound(py);
        for evaluation in request.fault_injection_evaluations() {
            let entry = PyDict::new_bound(py);
            entry.set_item("rule_id", evaluation.rule_id())?;
            entry.set_item("applied", evaluation.was_applied())?;
            evaluations.append(entry)?;
        }
        row.set_item("evaluations", evaluations)?;
        requests.append(row)?;
    }
    payload.set_item("requests", requests)?;
    Ok(payload)
}

/// Returns only the host name of an endpoint URL. Tracing uses it as the
/// `server.address` attribute.
fn server_address(endpoint: &str) -> Option<String> {
    url::Url::parse(endpoint)
        .ok()
        .and_then(|url| url.host_str().map(str::to_string))
}

/// Builds the data the SDK's tracing reads (version 2). It never includes
/// request bodies, keys, or full URLs. If an attempt time can't be converted,
/// it sets `error` and sends no attempts, so tracing skips attempt details and
/// the operation result is not affected.
pub(super) fn attempt_payload<'py>(
    py: Python<'py>,
    diagnostics: &DiagnosticsContext,
) -> PyResult<Bound<'py, PyDict>> {
    let reference_instant = Instant::now();
    let reference_system = SystemTime::now();
    let payload = PyDict::new_bound(py);
    payload.set_item("schema_version", 2)?;
    payload.set_item("request_count", diagnostics.request_count())?;
    payload.set_item(
        "retained_request_count",
        diagnostics.retained_request_count(),
    )?;
    payload.set_item("error", py.None())?;
    let status = diagnostics.effective_status();
    payload.set_item(
        "status_code",
        status.map(|status| u16::from(status.status_code())),
    )?;
    payload.set_item(
        "sub_status_code",
        status.and_then(|status| status.sub_status().map(|sub| sub.value())),
    )?;
    payload.set_item("failed", diagnostics.is_failure())?;
    payload.set_item("request_charge", diagnostics.total_request_charge().value())?;
    payload.set_item(
        "contacted_regions",
        diagnostics
            .regions_contacted()
            .iter()
            .map(|region| region.as_str().to_string())
            .collect::<Vec<_>>(),
    )?;
    payload.set_item("machine_id", diagnostics.machine_id())?;
    payload.set_item("hedging_started", diagnostics.hedging_started())?;
    let hedge = diagnostics.hedge_diagnostics();
    payload.set_item(
        "hedge_region",
        hedge
            .and_then(|hedge| hedge.alternate_region())
            .map(|region| region.as_str().to_string()),
    )?;
    payload.set_item(
        "hedge_terminal_state",
        hedge.map(|hedge| hedge.terminal_state().as_str()),
    )?;
    payload.set_item(
        "requested_regions",
        diagnostics
            .requested_regions()
            .iter()
            .map(|requested| requested.region.as_str().to_string())
            .collect::<Vec<_>>(),
    )?;
    payload.set_item(
        "requested_regions_total",
        diagnostics.total_requested_regions(),
    )?;
    payload.set_item(
        "responded_regions",
        diagnostics
            .responded_regions()
            .iter()
            .map(|region| region.as_str().to_string())
            .collect::<Vec<_>>(),
    )?;
    payload.set_item(
        "responded_regions_total",
        diagnostics.total_responded_regions(),
    )?;
    let attempts = PyList::empty_bound(py);
    for request in diagnostics.requests().iter() {
        let (start, end) = match attempt_times(request, reference_instant, reference_system) {
            Ok(times) => times,
            Err(message) => {
                payload.set_item("error", message)?;
                payload.set_item("attempts", PyList::empty_bound(py))?;
                return Ok(payload);
            }
        };
        let row = PyDict::new_bound(py);
        row.set_item("start_ns", start)?;
        row.set_item("end_ns", end)?;
        // The status the driver recorded. The SDK can set it itself (for
        // example on a timeout), so it does not prove a response arrived.
        row.set_item(
            "driver_status_code",
            u16::from(request.status().status_code()),
        )?;
        row.set_item("execution_context", request.execution_context().as_str())?;
        row.set_item(
            "sub_status_code",
            request.status().sub_status().map(|sub| sub.value()),
        )?;
        row.set_item("failed", !request.status().is_success())?;
        row.set_item("request_charge", request.request_charge().value())?;
        row.set_item(
            "region",
            request.region().map(|region| region.as_str().to_string()),
        )?;
        row.set_item("server_address", server_address(request.endpoint()))?;
        row.set_item(
            "activity_id",
            request.activity_id().map(|id| id.as_str().to_string()),
        )?;
        row.set_item("operation_name", request.operation_name())?;
        attempts.append(row)?;
    }
    payload.set_item("attempts", attempts)?;
    Ok(payload)
}

/// Returns an attempt's start and end times in nanoseconds since 1 Jan 1970.
/// The end is `None` if the attempt has not finished.
fn attempt_times(
    request: &RequestDiagnostics,
    reference_instant: Instant,
    reference_system: SystemTime,
) -> Result<(u64, Option<u64>), &'static str> {
    let start = epoch_nanos(request.started_at(), reference_instant, reference_system)?;
    let end = request
        .completed_at()
        .map(|instant| epoch_nanos(instant, reference_instant, reference_system))
        .transpose()?;
    if end.is_some_and(|end| end < start) {
        return Err("attempt completion precedes its start");
    }
    Ok((start, end))
}

/// Test-only. An input error counts only if it happens after the operation
/// increments this counter. The count does not mean a request was sent.
/// Container metadata lookups are not counted.
#[cfg(any(test, feature = "test-probes"))]
pub(crate) static OPERATION_COUNT: AtomicU64 = AtomicU64::new(0);

/// Test-only. Adds up the attempts reported by the driver, including those
/// reported with an error when no response was received. An attempt does
/// not prove that the request reached the service backend.
#[cfg(any(test, feature = "test-probes"))]
pub(crate) static ATTEMPT_COUNT: AtomicU64 = AtomicU64::new(0);

/// Test-only. Counts kept attempt records that were not the first try (retries,
/// hedged requests, failovers). The driver may keep only some records, so this
/// can be lower than the real number.
#[cfg(any(test, feature = "test-probes"))]
pub(crate) static RETRY_COUNT: AtomicU64 = AtomicU64::new(0);

/// Returns `OPERATION_COUNT`.
#[pyfunction(name = "_debug_operation_count")]
#[cfg(feature = "test-probes")]
pub(crate) fn operation_count() -> u64 {
    OPERATION_COUNT.load(Ordering::Relaxed)
}

/// Returns `ATTEMPT_COUNT`.
#[pyfunction(name = "_debug_attempt_count")]
#[cfg(feature = "test-probes")]
pub(crate) fn attempt_count() -> u64 {
    ATTEMPT_COUNT.load(Ordering::Relaxed)
}

/// Returns `RETRY_COUNT`.
#[pyfunction(name = "_debug_retry_count")]
#[cfg(feature = "test-probes")]
pub(crate) fn retry_count() -> u64 {
    RETRY_COUNT.load(Ordering::Relaxed)
}

// Test hook: `record_diagnostics` calls it, so tests can check that other
// Python threads keep running while the text is built.
#[cfg(test)]
std::thread_local! {
    pub(super) static RECORD_DIAGNOSTICS_OBSERVER: std::cell::Cell<Option<fn()>> =
        const { std::cell::Cell::new(None) };
}

/// Builds the header text: the driver's summary plus
/// `transports=[pipeline/transport,...]`, one entry per kept attempt record.
/// The driver may keep only some records, so the list can be shorter than the
/// attempt count. Test builds also add to the counters. Repeat calls are not
/// detected, so call it once per result.
pub(super) fn record_diagnostics(diagnostics: Arc<DiagnosticsContext>) -> String {
    #[cfg(test)]
    RECORD_DIAGNOSTICS_OBSERVER.with(|observer| {
        if let Some(observe) = observer.take() {
            observe();
        }
    });
    #[cfg(any(test, feature = "test-probes"))]
    count_attempts(&diagnostics);
    let requests = diagnostics.requests();
    let mut summary = diagnostics.to_string();
    append_transport_summary(
        &mut summary,
        requests.iter().map(|request| {
            (
                request.pipeline_type().as_str(),
                request.transport_kind().as_str(),
            )
        }),
    );
    summary
}

/// Test builds only: adds the operation's attempts and retries to the
/// counters. Repeat calls are not detected, so call it once per result.
#[cfg(any(test, feature = "test-probes"))]
pub(super) fn count_attempts(diagnostics: &DiagnosticsContext) {
    ATTEMPT_COUNT.fetch_add(diagnostics.request_count() as u64, Ordering::Relaxed);
    let retries = diagnostics
        .requests()
        .iter()
        .filter(|request| request.execution_context() != ExecutionContext::Initial)
        .count() as u64;
    RETRY_COUNT.fetch_add(retries, Ordering::Relaxed);
}

/// Appends ` transports=[pipeline/transport,...]` to `summary`.
fn append_transport_summary<'a>(
    summary: &mut String,
    attempts: impl IntoIterator<Item = (&'a str, &'a str)>,
) {
    summary.push_str(" transports=[");
    for (index, (pipeline_type, transport_kind)) in attempts.into_iter().enumerate() {
        if index > 0 {
            summary.push(',');
        }
        summary.push_str(pipeline_type);
        summary.push('/');
        summary.push_str(transport_kind);
    }
    summary.push(']');
}

#[cfg(test)]
mod tests {
    use super::{append_transport_summary, epoch_nanos, server_address};
    use std::time::{Duration, Instant, UNIX_EPOCH};

    #[test]
    fn server_address_exports_only_the_endpoint_host() {
        assert_eq!(
            server_address("https://acct-westus.documents.azure.com:443/dbs/x?sig=secret")
                .as_deref(),
            Some("acct-westus.documents.azure.com")
        );
        assert_eq!(server_address("not a url"), None);
    }

    #[test]
    fn attempt_times_use_checked_clock_translation() {
        let reference = Instant::now();
        let system = UNIX_EPOCH + Duration::from_secs(10);
        assert_eq!(
            epoch_nanos(reference - Duration::from_millis(25), reference, system),
            Ok(9_975_000_000)
        );
        // Windows Instant resolution can round a one-nanosecond increment away.
        assert!(epoch_nanos(reference + Duration::from_millis(1), reference, system).is_err());
        assert!(epoch_nanos(reference - Duration::from_secs(11), reference, system).is_err());
    }

    #[test]
    fn transport_summary_preserves_attempt_order_and_pipeline() {
        let mut summary = "activity=test requests=2".to_string();
        append_transport_summary(
            &mut summary,
            [("metadata", "gateway"), ("data_plane", "gateway_v2")],
        );

        assert_eq!(
            summary,
            "activity=test requests=2 transports=[metadata/gateway,data_plane/gateway_v2]"
        );
    }

    #[test]
    fn transport_summary_marks_operations_without_wire_attempts() {
        let mut summary = "activity=test requests=0".to_string();
        append_transport_summary(&mut summary, std::iter::empty());

        assert_eq!(summary, "activity=test requests=0 transports=[]");
    }
}
