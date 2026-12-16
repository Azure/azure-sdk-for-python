// Copyright (c) Microsoft Corporation. All rights reserved.
// Licensed under the MIT License.

//! Private operation logs and separate, test-only driver diagnostics.

use azure_data_cosmos_driver::diagnostics::{DiagnosticsContext, ExecutionContext};
use pyo3::prelude::*;
#[cfg(any(test, feature = "test-probes"))]
use pyo3::types::{PyDict, PyList};
#[cfg(any(test, feature = "test-probes"))]
use std::sync::atomic::{AtomicU64, Ordering};
use std::sync::Arc;

tokio::task_local! {
    pub(crate) static CAPTURE_LOG_DIAGNOSTICS: bool;
}

pub(super) fn capture_enabled() -> bool {
    CAPTURE_LOG_DIAGNOSTICS
        .try_with(|enabled| *enabled)
        .unwrap_or(false)
}

// Python selects records using the indices in the summary before requesting
// any individual attempt. Never expose the driver's raw diagnostics or URLs.
type LogFacts = (
    f64,
    Vec<String>,
    usize,
    bool,
    bool,
    Option<usize>,
    Option<usize>,
);
type LogAttempt = (
    Option<String>,
    &'static str,
    u16,
    u16,
    u64,
    Option<u64>,
    f64,
    &'static str,
    Option<String>,
);

fn safe_region(name: &str) -> bool {
    !name.is_empty()
        && name.len() <= 64
        && name
            .bytes()
            .all(|b| b.is_ascii_alphanumeric() || matches!(b, b' ' | b'-'))
}

#[pyclass(name = "_LogDiagnostics")]
pub(super) struct LogDiagnostics {
    first: Option<Arc<DiagnosticsContext>>,
    // Only get_throughput joins multiple driver responses in the binding.
    pages: Vec<Arc<DiagnosticsContext>>,
}

impl LogDiagnostics {
    pub(super) fn new(first: Arc<DiagnosticsContext>) -> Self {
        Self {
            first: Some(first),
            pages: Vec::new(),
        }
    }

    pub(super) fn append(&mut self, page: Self) {
        self.pages.extend(page.first);
        self.pages.extend(page.pages);
    }

    fn contexts(&self) -> impl Iterator<Item = &Arc<DiagnosticsContext>> {
        self.first.iter().chain(&self.pages)
    }
}

#[pymethods]
impl LogDiagnostics {
    // The original tuple or exception may outlive the call through a traceback.
    // Detach its driver data even when the operation did not opt into logging.
    fn take(&mut self, enabled: bool) -> Option<Self> {
        let first = self.first.take();
        let pages = std::mem::take(&mut self.pages);
        enabled.then_some(Self { first, pages })
    }

    pub(super) fn facts(&self) -> LogFacts {
        let mut charge = 0.0;
        let mut regions = Vec::new();
        let mut retained = 0;
        let (mut throttle, mut failover) = (None, None);
        let (mut throttled, mut failed_over) = (false, false);
        for context in self.contexts() {
            charge += f64::from(context.total_request_charge());
            for region in context.regions_contacted() {
                let name = region.as_str();
                if safe_region(name) && !regions.iter().any(|r| r == name) {
                    regions.push(name.to_owned());
                }
            }
            for attempt in context.requests().iter() {
                if attempt.status().is_throttled() {
                    throttle.get_or_insert(retained);
                }
                if attempt.execution_context() == ExecutionContext::RegionFailover {
                    failover.get_or_insert(retained);
                }
                retained += 1;
            }
            if let Some(compaction) = context.compaction() {
                for run in &compaction.runs {
                    throttled |= run.status.is_throttled();
                    failed_over |= run.execution_context == ExecutionContext::RegionFailover;
                }
            }
        }
        (
            charge,
            regions,
            retained,
            throttled || throttle.is_some(),
            failed_over || failover.is_some(),
            throttle,
            failover,
        )
    }

    pub(super) fn attempt(&self, mut index: usize, first: &Self) -> PyResult<LogAttempt> {
        let origin = first
            .contexts()
            .find_map(|context| {
                context
                    .requests()
                    .first()
                    .map(|attempt| attempt.started_at())
            })
            .ok_or_else(|| pyo3::exceptions::PyIndexError::new_err("No first retained attempt"))?;
        for context in self.contexts() {
            if index >= context.retained_request_count() {
                index -= context.retained_request_count();
                continue;
            }
            let requests = context.requests();
            let request = &requests[index];
            let status = request.status();
            return Ok((
                request
                    .region()
                    .map(|r| r.as_str())
                    .filter(|name| safe_region(name))
                    .map(str::to_owned),
                request.execution_context().as_str(),
                u16::from(status.status_code()),
                status.sub_status().map(|s| s.value()).unwrap_or(0),
                request
                    .started_at()
                    .saturating_duration_since(origin)
                    .as_millis() as u64,
                request.completed_at().map(|_| request.duration_ms()),
                f64::from(request.request_charge()),
                request.transport_kind().as_str(),
                request
                    .activity_id()
                    .map(|id| id.as_str())
                    .filter(|id| id.len() == 36)
                    .map(str::to_owned),
            ));
        }
        Err(pyo3::exceptions::PyIndexError::new_err(
            "No retained attempt at this index",
        ))
    }
}

/// Test-only. Lists each attempt for the fault-injection tests: endpoint,
/// region, pipeline, transport, status, and which fault rules were checked and
/// applied. It has full endpoint URLs, so only test builds include it.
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
        row.set_item("transport", request.transport_kind().as_str())?;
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

/// Test-only. Counts operations when they start, including ones that then
/// fail before any request is sent. Starting an operation does not mean a
/// request reached the service.
#[cfg(any(test, feature = "test-probes"))]
pub(crate) static OPERATION_COUNT: AtomicU64 = AtomicU64::new(0);

/// Test-only. Adds up the attempts the driver reports, including attempts
/// reported with an error when no response came back. An attempt does not
/// prove that the request reached the service.
#[cfg(any(test, feature = "test-probes"))]
pub(crate) static ATTEMPT_COUNT: AtomicU64 = AtomicU64::new(0);

/// Test-only. Counts kept attempt records that were not the first try, such
/// as retries, hedged requests, and failovers. The driver may keep only some
/// records, so this can be lower than the real number.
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

/// Test-only. Counts the attempts, then builds the summary text: the driver's summary, then
/// `transports=[pipeline/transport,...]` with one entry per kept attempt record,
/// then `regions=[...]` with each region the operation contacted, in order.
/// The driver may keep only some records, so the transport list can be shorter
/// than the attempt count.
#[cfg(any(test, feature = "test-probes"))]
pub(super) fn record_diagnostics(diagnostics: Arc<DiagnosticsContext>) -> String {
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
    let regions = diagnostics.regions_contacted();
    append_region_summary(&mut summary, regions.iter().map(|region| region.as_str()));
    summary
}

/// Test builds only: adds the operation's attempts and retries to the
/// counters. Calling it twice for one result counts that result twice.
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
#[cfg(any(test, feature = "test-probes"))]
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

/// Appends ` regions=[region,...]` to `summary`.
#[cfg(any(test, feature = "test-probes"))]
fn append_region_summary<'a>(summary: &mut String, regions: impl IntoIterator<Item = &'a str>) {
    summary.push_str(" regions=[");
    for (index, region) in regions.into_iter().enumerate() {
        if index > 0 {
            summary.push(',');
        }
        summary.push_str(region);
    }
    summary.push(']');
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn summary_lists_transports_and_regions_in_order() {
        let mut summary = String::from("status=200");
        append_transport_summary(&mut summary, [("data_plane", "gateway")]);
        append_region_summary(&mut summary, ["West US 2", "East US"]);
        assert_eq!(
            summary,
            "status=200 transports=[data_plane/gateway] regions=[West US 2,East US]"
        );
    }

    #[test]
    fn summary_shows_empty_lists_when_nothing_was_recorded() {
        let mut summary = String::new();
        append_transport_summary(&mut summary, []);
        append_region_summary(&mut summary, []);
        assert_eq!(summary, " transports=[] regions=[]");
    }
}
