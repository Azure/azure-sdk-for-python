// Copyright (c) Microsoft Corporation. All rights reserved.
// Licensed under the MIT License.

//! Test-only diagnostics: the summary text tests read, the fault payload, and
//! counters. Other builds do not format diagnostics.

#[cfg(any(test, feature = "test-probes"))]
use azure_data_cosmos_driver::diagnostics::DiagnosticsContext;
#[cfg(any(test, feature = "test-probes"))]
use azure_data_cosmos_driver::diagnostics::ExecutionContext;
#[cfg(any(test, feature = "test-probes"))]
use pyo3::prelude::*;
#[cfg(any(test, feature = "test-probes"))]
use pyo3::types::{PyDict, PyList};
#[cfg(any(test, feature = "test-probes"))]
use std::sync::atomic::{AtomicU64, Ordering};
#[cfg(any(test, feature = "test-probes"))]
use std::sync::Arc;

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
