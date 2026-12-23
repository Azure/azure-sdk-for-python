// Copyright (c) Microsoft Corporation. All rights reserved.
// Licensed under the MIT License.

//! Private operation logs and separate, test-only driver diagnostics.

use azure_data_cosmos_driver::diagnostics::{
    DiagnosticsContext, ExecutionContext, RequestDiagnostics, RequestEventType,
};
use azure_data_cosmos_driver::options::DiagnosticsVerbosity;
use pyo3::prelude::*;
#[cfg(any(test, feature = "test-probes"))]
use pyo3::types::{PyDict, PyList};
#[cfg(any(test, feature = "test-probes"))]
use std::sync::atomic::{AtomicU64, Ordering};
use std::sync::Arc;

tokio::task_local! {
    pub(crate) static CAPTURE_LOG_DIAGNOSTICS: bool;
    pub(super) static DRIVER_WALL_MS: Option<f64>;
}

pub(super) fn capture_enabled() -> bool {
    CAPTURE_LOG_DIAGNOSTICS
        .try_with(|enabled| *enabled)
        .unwrap_or(false)
}

// Python selects records using the indices in the summary before requesting
// any individual attempt. Never expose the driver's raw diagnostics or URLs.
type LogFacts = (
    Option<f64>,
    Vec<String>,
    usize,
    bool,
    bool,
    Option<usize>,
    Option<usize>,
    Option<f64>,
    (bool, Option<usize>, bool, Option<String>, usize, usize),
);
type LogAttempt = (
    Option<String>,
    &'static str,
    u16,
    Option<u16>,
    u64,
    Option<u64>,
    Option<f64>,
    &'static str,
    Option<String>,
    &'static str,
    Option<bool>,
    (Option<f64>, Option<u64>, u32),
);

fn is_retry(kind: ExecutionContext) -> bool {
    matches!(
        kind,
        ExecutionContext::OperationRetry | ExecutionContext::TransportRetry
    )
}

fn response_received(request: &RequestDiagnostics) -> Option<bool> {
    if request.status().is_transport_generated_503() || request.request_sent().definitely_not_sent()
    {
        Some(false)
    } else if request
        .events()
        .iter()
        .any(|event| event.event_type().indicates_request_sent())
    {
        Some(true)
    } else {
        None
    }
}

fn safe_region(name: &str) -> bool {
    !name.is_empty()
        && name.len() <= 64
        && name
            .bytes()
            .all(|b| b.is_ascii_alphanumeric() || matches!(b, b' ' | b'-'))
}

type HostMetrics = (Vec<f64>, Option<u64>, Option<usize>, Option<bool>);

// Driver 1.1.1 exposes host readings only in serialized diagnostics. Keep this
// adapter private and never pass raw diagnostics or arbitrary strings to Python.
fn host_metrics(summary: &str) -> Option<HostMetrics> {
    #[derive(serde::Deserialize)]
    struct Summary<'a> {
        #[serde(borrow)]
        system_usage: Usage<'a>,
    }
    #[derive(serde::Deserialize)]
    struct Usage<'a> {
        #[serde(borrow)]
        cpu: Option<Cpu<'a>>,
        memory_available_mb: Option<u64>,
        processor_count: Option<usize>,
        cpu_overloaded: Option<bool>,
    }
    #[derive(serde::Deserialize)]
    struct Cpu<'a> {
        #[serde(borrow)]
        samples: Vec<&'a str>,
    }
    let usage = serde_json::from_str::<Summary>(summary).ok()?.system_usage;
    let mut samples = Vec::new();
    if let Some(cpu) = usage.cpu {
        for sample in cpu.samples.iter().rev().take(6).rev() {
            let value = sample
                .strip_prefix('(')
                .and_then(|s| s.strip_suffix("%)"))
                .and_then(|s| s.parse::<f64>().ok())
                .filter(|v| (0.0..=100.0).contains(v));
            if let Some(percent) = value {
                samples.push(percent);
            }
        }
    }
    Some((
        samples,
        usage.memory_available_mb,
        usage.processor_count,
        usage.cpu_overloaded,
    ))
}

#[pyclass(name = "_LogDiagnostics")]
pub(super) struct LogDiagnostics {
    driver_wall_ms: Option<f64>,
    context: Option<Arc<DiagnosticsContext>>,
    pub(super) charge: Option<f64>,
}

impl LogDiagnostics {
    pub(super) fn new(context: Arc<DiagnosticsContext>) -> Self {
        // Without a response header the driver's zero may just be its initial value.
        let total = f64::from(context.total_request_charge());
        Self {
            charge: (total > 0.0).then_some(total),
            driver_wall_ms: DRIVER_WALL_MS.try_with(|v| *v).unwrap_or(None),
            context: Some(context),
        }
    }

    fn origin(&self) -> Option<std::time::Instant> {
        self.context
            .as_ref()?
            .requests()
            .first()
            .map(|attempt| attempt.started_at())
    }
}

const MAX_ATTEMPTS: usize = 16;
const MAX_REGIONS: usize = 16;

#[pyclass(name = "_DiagnosticSnapshot")]
#[derive(Clone, Default)]
pub(super) struct DiagnosticSnapshot {
    origin: Option<std::time::Instant>,
    has_sources: bool,
    facts: LogFacts,
    // Share immutable rows across merges without keeping the driver's context alive.
    rows: Vec<(usize, Arc<LogAttempt>)>,
    regions_truncated: bool,
}

impl DiagnosticSnapshot {
    pub(super) fn extend(&mut self, source: &LogDiagnostics) -> PyResult<()> {
        let next = source.facts();
        let (charge, regions, count, throttled, failed_over, throttle, failover, wall, routing) =
            &mut self.facts;
        let base = *count;
        self.origin = self.origin.or_else(|| source.origin());
        *charge = if self.has_sources {
            charge
                .zip(next.0)
                .map(|(previous, current)| previous + current)
        } else {
            next.0
        };
        self.has_sources = true;
        for region in next.1 {
            if !regions.contains(&region) {
                if regions.len() == MAX_REGIONS {
                    self.regions_truncated = true;
                    break;
                }
                regions.push(region);
            }
        }
        *count += next.2;
        *throttled |= next.3;
        *failed_over |= next.4;
        *throttle = throttle.or_else(|| next.5.map(|i| base + i));
        *failover = failover.or_else(|| next.6.map(|i| base + i));
        *wall = next.7;
        let (retried, retry, hedged, region, dispatches, replies) = routing;
        let (did_retry, position, did_hedge, response_region, sent, received) = next.8;
        *retried |= did_retry;
        *retry = retry.or_else(|| position.map(|i| base + i));
        *hedged |= did_hedge;
        *region = response_region;
        *dispatches += sent;
        *replies += received;
        if base == 0 {
            self.rows.reserve_exact(next.2.min(MAX_ATTEMPTS));
        }
        let highlights = [*throttle, *failover, *retry];
        // Keep both ends of the operation and the first example of each recovery.
        for index in base..*count {
            if index >= MAX_ATTEMPTS / 2
                && index < count.saturating_sub(MAX_ATTEMPTS / 2)
                && !highlights.contains(&Some(index))
            {
                continue;
            }
            let row = source.row(index - base, self.origin)?;
            if self.rows.len() == MAX_ATTEMPTS {
                let mut middle = MAX_ATTEMPTS / 2;
                while highlights.contains(&Some(self.rows[middle].0)) {
                    middle -= 1;
                }
                self.rows.remove(middle);
            }
            self.rows.push((index, Arc::new(row)));
        }
        Ok(())
    }
}

#[pymethods]
impl DiagnosticSnapshot {
    pub(super) fn facts(&self) -> LogFacts {
        self.facts.clone()
    }

    pub(super) fn attempts(&self) -> Vec<LogAttempt> {
        self.rows.iter().map(|(_, row)| (**row).clone()).collect()
    }

    #[getter]
    fn regions_truncated(&self) -> bool {
        self.regions_truncated
    }
}

#[pymethods]
impl LogDiagnostics {
    // Detach the latest context for a possible host lookup. Only the bounded copy escapes completion.
    #[pyo3(signature = (previous=None))]
    fn take(
        &mut self,
        previous: Option<PyRef<'_, DiagnosticSnapshot>>,
    ) -> PyResult<(Self, DiagnosticSnapshot, bool, bool, bool)> {
        let latest = Self {
            charge: self.charge.take(),
            driver_wall_ms: self.driver_wall_ms.take(),
            context: self.context.take(),
        };
        // Python keeps the previous evidence if conversion of a later response fails.
        let mut snapshot = previous.as_deref().cloned().unwrap_or_default();
        snapshot.extend(&latest)?;
        let (_, _, _, throttle, failover, _, _, _, (retry, _, _, _, _, _)) = snapshot.facts;
        Ok((latest, snapshot, throttle, failover, retry))
    }

    fn last_reply(&self, status: u16) -> Option<(Option<String>, Option<bool>)> {
        let context = self.context.as_ref()?;
        let requests = context.requests();
        let request = requests.last()?;
        if u16::from(request.status().status_code()) != status {
            return None;
        }
        Some((
            request.activity_id().map(|id| id.as_str().to_owned()),
            response_received(request),
        ))
    }

    pub(super) fn host_metrics(&self) -> Option<HostMetrics> {
        let context = self.context.as_ref()?;
        #[cfg(feature = "test-probes")]
        DIAGNOSTICS_JSON_COUNT.fetch_add(1, Ordering::Relaxed);
        host_metrics(context.to_json_string(Some(DiagnosticsVerbosity::Summary)))
    }

    pub(super) fn facts(&self) -> LogFacts {
        let mut regions = Vec::new();
        let mut retained = 0;
        let (mut throttle, mut failover) = (None, None);
        let (mut throttled, mut failed_over) = (false, false);
        let (mut retried, mut retry, mut hedged) = (false, None, false);
        let (mut response_region, mut dispatches, mut replies) = (None, 0, 0);
        if let Some(context) = &self.context {
            dispatches += context.total_requested_regions();
            replies += context.total_responded_regions();
            hedged |= context.hedging_started();
            response_region = context
                .hedge_diagnostics()
                .and_then(|hedge| hedge.response_region())
                .map(|region| region.as_str())
                .filter(|name| safe_region(name))
                .map(str::to_owned);
            for region in context.regions_contacted() {
                let name = region.as_str();
                // One extra name lets Python detect truncation without copying the full list.
                if regions.len() <= MAX_REGIONS
                    && safe_region(name)
                    && !regions.iter().any(|r| r == name)
                {
                    regions.push(name.to_owned());
                }
            }
            for attempt in context.requests().iter() {
                if is_retry(attempt.execution_context()) || attempt.local_shard_retry_count() > 0 {
                    retry.get_or_insert(retained);
                }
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
                    retried |= is_retry(run.execution_context);
                    throttled |= run.status.is_throttled();
                    failed_over |= run.execution_context == ExecutionContext::RegionFailover;
                }
            }
        }
        (
            self.charge,
            regions,
            retained,
            throttled || throttle.is_some(),
            failed_over || failover.is_some(),
            throttle,
            failover,
            self.driver_wall_ms,
            (
                retried || retry.is_some(),
                retry,
                hedged,
                response_region,
                dispatches,
                replies,
            ),
        )
    }
}

impl LogDiagnostics {
    #[cfg(test)]
    pub(super) fn attempt(&self, index: usize, first: &Self) -> PyResult<LogAttempt> {
        self.row(index, first.origin())
    }

    fn row(&self, index: usize, origin: Option<std::time::Instant>) -> PyResult<LogAttempt> {
        let origin = origin
            .ok_or_else(|| pyo3::exceptions::PyIndexError::new_err("No first retained attempt"))?;
        if let Some(context) = self
            .context
            .as_ref()
            .filter(|c| index < c.retained_request_count())
        {
            let requests = context.requests();
            let request = &requests[index];
            let status = request.status();
            let charge = f64::from(request.request_charge());
            return Ok((
                request
                    .region()
                    .map(|r| r.as_str())
                    .filter(|name| safe_region(name))
                    .map(str::to_owned),
                request.execution_context().as_str(),
                u16::from(status.status_code()),
                status.sub_status().map(|s| s.value()),
                request
                    .started_at()
                    .saturating_duration_since(origin)
                    .as_millis() as u64,
                request.completed_at().map(|_| request.duration_ms()),
                (charge > 0.0 || (context.request_count() == 1 && self.charge == Some(0.0)))
                    .then_some(charge),
                request.transport_kind().as_str(),
                request
                    .activity_id()
                    .map(|id| id.as_str())
                    .filter(|id| id.len() == 36)
                    .map(str::to_owned),
                request.request_sent().as_str(),
                response_received(request),
                (
                    request.server_duration_ms(),
                    request
                        .events()
                        .iter()
                        .find(|event| {
                            matches!(
                                event.event_type(),
                                RequestEventType::ResponseHeadersReceived
                            )
                        })
                        .map(|event| {
                            event
                                .timestamp()
                                .saturating_duration_since(request.started_at())
                                .as_millis() as u64
                        }),
                    request.local_shard_retry_count(),
                ),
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
    let payload = PyDict::new(py);
    payload.set_item("activity_id", diagnostics.activity_id().to_string())?;
    payload.set_item("request_count", diagnostics.request_count())?;
    payload.set_item(
        "retained_request_count",
        diagnostics.retained_request_count(),
    )?;
    let requests = PyList::empty(py);
    for request in diagnostics.requests().iter() {
        let row = PyDict::new(py);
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
        let evaluations = PyList::empty(py);
        for evaluation in request.fault_injection_evaluations() {
            let entry = PyDict::new(py);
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

#[cfg(feature = "test-probes")]
static DIAGNOSTICS_JSON_COUNT: AtomicU64 = AtomicU64::new(0);

// Temporary CI coverage probe. Keep only target categories and transport versions.
#[cfg(feature = "test-probes")]
static HTTP_VERSIONS: parking_lot::Mutex<std::collections::BTreeSet<(&str, &str)>> =
    parking_lot::Mutex::new(std::collections::BTreeSet::new());

#[cfg(feature = "test-probes")]
#[pyfunction(name = "_debug_take_http_versions")]
pub(crate) fn take_http_versions() -> Vec<(&'static str, &'static str)> {
    std::mem::take(&mut *HTTP_VERSIONS.lock())
        .into_iter()
        .collect()
}

#[cfg(feature = "test-probes")]
fn observe_http_version(request: &RequestDiagnostics) {
    if !request.status().status_code().is_success()
        || request.request_sent().definitely_not_sent()
        || request
            .fault_injection_evaluations()
            .iter()
            .any(|rule| rule.was_applied())
    {
        return;
    }
    let Ok(endpoint) = url::Url::parse(request.endpoint()) else {
        return;
    };
    let target = match (endpoint.scheme(), endpoint.host_str()) {
        (_, Some("inmem.emulator.local") | None) => return,
        ("http", Some("localhost" | "127.0.0.1" | "[::1]")) => "local-http",
        ("https", Some("localhost" | "127.0.0.1" | "[::1]")) => "local-https",
        ("https", _) => "remote-https",
        _ => return,
    };
    HTTP_VERSIONS
        .lock()
        .insert((target, request.transport_http_version().as_str()));
}

#[pyfunction(name = "_debug_diagnostics_json_count")]
#[cfg(feature = "test-probes")]
pub(crate) fn diagnostics_json_count() -> u64 {
    DIAGNOSTICS_JSON_COUNT.load(Ordering::Relaxed)
}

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
    let mut retries = 0;
    for request in diagnostics.requests().iter() {
        #[cfg(feature = "test-probes")]
        observe_http_version(request);
        if request.execution_context() != ExecutionContext::Initial {
            retries += 1;
        }
    }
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
    fn host_metrics_keep_only_recent_numeric_readings() {
        let json = r#"{"machine_id":"private","system_usage":{
            "cpu":{"samples":["(1.0%)","(2.5%)","(NaN%)","private","(101%)","(0%)","(95.0%)"]},
            "memory_available_mb":4096,"processor_count":4,"cpu_overloaded":true}}"#;
        assert_eq!(
            host_metrics(json),
            Some((vec![2.5, 0.0, 95.0], Some(4096), Some(4), Some(true)))
        );
        assert_eq!(host_metrics(r#"{"truncated":true}"#), None);
        assert_eq!(
            host_metrics(r#"{"system_usage":{"cpu":{"samples":[]},"cpu_overloaded":false}}"#),
            Some((vec![], None, None, Some(false)))
        );
        assert_eq!(
            host_metrics(r#"{"system_usage":{"cpu":{"samples":[]}}}"#),
            Some((vec![], None, None, None))
        );
    }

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
