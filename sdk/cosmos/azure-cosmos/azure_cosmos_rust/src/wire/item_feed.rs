// Copyright (c) Microsoft Corporation. All rights reserved.
// Licensed under the MIT License.

//! Item query and read-all paging.
//!
//! The Python part of the SDK creates one feed cursor for each page iterator
//! and passes it with every page request. On the first page this module finds
//! the container and builds a plan for the whole read. The cursor keeps that
//! plan, and each later page continues from it, so the read is not planned
//! again for every page. A continuation token is a separate value: the
//! customer app can save it and later start a new cursor from that point.

use std::{
    future::Future,
    num::NonZeroU32,
    sync::{
        atomic::{AtomicU8, Ordering},
        Arc,
    },
};

use azure_data_cosmos_driver::{
    driver::{CosmosDriver, OperationPlan},
    error::{status_codes, CosmosError},
    models::{
        ContainerReference, ContinuationToken, CosmosOperation, CosmosResponse, FeedRange,
        MaxItemCountHint, PartitionKey, ResponseBody,
    },
    options::{FullTextScoreScope, OperationOptions, PlanOptions},
};
use pyo3::{
    exceptions::{PyRuntimeError, PyTypeError, PyValueError},
    prelude::*,
    types::{PyDict, PyInt, PyTuple},
};
use serde::Deserialize;
use tokio::sync::Mutex;

#[cfg(test)]
use super::partition_key_input::partition_key_from_json;
use super::partition_key_input::BindingPartitionKey;
use super::{
    deadline::{parse_remaining_timeout, with_timeout_error},
    driver_runner::{async_task_error, block_on_with_signals},
    errors::catch_operation_panic,
    request::{
        build_operation_options, extract_item_operation_inputs, parse_container_link,
        with_request_ids, RequestHeadersAndOptions,
    },
    response::{feed_result_diagnostics, tuple_from_item_feed_result, with_attempt_diagnostics},
    AbortOnDrop,
};
use crate::runtime::require_runtime_context;

/// What a cursor keeps between pages once its plan is built.
struct FeedProgress {
    /// The plan for the whole read. Each page continues from it.
    plan: OperationPlan,
    /// The container the plan was built for.
    container: ContainerReference,
    /// The client cache key and the container link. Every later page must
    /// pass the same pair.
    identity: (String, String),
    /// The continuation token returned with the last page. The next page must
    /// pass the same token.
    continuation: Option<String>,
    /// The read the plan was built for. Every later page must describe the
    /// same read.
    request: FeedRequest,
    /// True for a query that targets one partition key. For such a query the
    /// continuation token comes from the service backend's response header,
    /// not from the plan.
    service_continuation: bool,
}

/// The kind of paged read, with the inputs that define it.
#[derive(Clone, PartialEq)]
enum FeedRequest {
    /// `read_all_items`: every item in the container.
    ReadAll,
    /// `query_items`.
    Query(QueryRequest),
}

/// The inputs of a `query_items` call that affect its plan.
#[derive(Clone, PartialEq)]
struct QueryRequest {
    /// The query text and parameters, as JSON.
    body: Vec<u8>,
    partition_key: Option<PartitionKey>,
    feed_range: Option<(String, String)>,
    allow_cross_partition: bool,
    continuation_limit_kb: Option<i64>,
    max_buffered_query_window: Option<u64>,
    full_text_score_scope: FullTextScoreScope,
    max_item_count: Option<MaxItemCountHint>,
    hybrid_search_max_items: Option<String>,
    vector_search_max_items: Option<String>,
}

/// The parts of the service backend's query plan that this module checks
/// before it accepts a query.
#[derive(Deserialize)]
#[serde(rename_all = "camelCase")]
struct QueryAdmissionPlan {
    hybrid_search_query_info: Option<HybridLimitWindow>,
    query_info: Option<QueryAggregateInfo>,
    #[serde(default)]
    query_ranges: Vec<QueryPlanRange>,
}

/// One key range from the query plan. The query reads only items whose
/// partition key falls in one of these ranges.
#[derive(Deserialize)]
struct QueryPlanRange {
    // Plans from the service backend use hex strings; plans built by the SDK
    // can use other JSON values.
    min: serde_json::Value,
    max: serde_json::Value,
}

/// Builds the SDK's usual error for a query that needs to read more than one
/// partition key while cross-partition queries are turned off.
fn cross_partition_disabled_error() -> PyErr {
    Python::with_gil(|py| {
        match py
            .import_bound("azure.cosmos.exceptions")
            .and_then(|module| module.getattr("_cross_partition_disabled_error"))
            .and_then(|factory| factory.call0())
        {
            Ok(error) => PyErr::from_value_bound(error),
            Err(error) => error,
        }
    })
}

/// Facts about the query's shape, taken from the query plan.
#[derive(Deserialize)]
#[serde(rename_all = "camelCase")]
struct QueryAggregateInfo {
    #[serde(default, deserialize_with = "query_plan_bool")]
    has_non_streaming_order_by: bool,
    #[serde(default, deserialize_with = "query_plan_bool")]
    has_select_value: bool,
    #[serde(default)]
    aggregates: Vec<String>,
    #[serde(default)]
    group_by_expressions: Vec<String>,
}

/// Reads a query-plan flag that can be written as `true`/`false` or `1`/`0`.
fn query_plan_bool<'de, D: serde::Deserializer<'de>>(deserializer: D) -> Result<bool, D::Error> {
    // Plans from the service backend use booleans; plans built by the SDK use 0/1.
    #[derive(Deserialize)]
    #[serde(untagged)]
    enum Value {
        Bool(bool),
        Integer(i64),
    }
    Ok(match Value::deserialize(deserializer)? {
        Value::Bool(value) => value,
        Value::Integer(value) => value != 0,
    })
}

impl QueryAdmissionPlan {
    /// For a vector search query that must sort all results on the client,
    /// returns the most items the SDK may hold in memory. `maximum` is the
    /// customer's setting as text. Returns `None` for other queries.
    fn vector_buffer_limit(&self, maximum: Option<&str>) -> PyResult<Option<u64>> {
        let Some(maximum) = maximum.filter(|_| {
            self.query_info
                .as_ref()
                .is_some_and(|info| info.has_non_streaming_order_by)
        }) else {
            return Ok(None);
        };
        Python::with_gil(|py| {
            py.get_type_bound::<PyInt>()
                .call1((maximum,))?
                .extract::<u64>()
                .map(Some)
                .map_err(|_| {
                    PyValueError::new_err(
                        "AZURE_COSMOS_MAX_ITEM_BUFFER_VECTOR_SEARCH must be a nonnegative u64",
                    )
                })
        })
    }

    /// True for a `SELECT VALUE AVG(...)` query with no `GROUP BY`.
    fn is_value_average(&self) -> bool {
        self.query_info.as_ref().is_some_and(|info| {
            info.has_select_value
                && matches!(info.aggregates.as_slice(), [aggregate] if aggregate == "Average" || aggregate == "Avg")
                && info.group_by_expressions.is_empty()
        })
    }

    /// When cross-partition queries are turned off, a query may still run if
    /// its filter selects one full partition key. In that case the plan has a
    /// single range whose start and end are the same.
    fn targets_one_partition_key(&self) -> bool {
        matches!(self.query_ranges.as_slice(), [range] if range.min == range.max)
    }
}

/// The `OFFSET` (skip) and `TOP`/`LIMIT` (take) of a hybrid search query,
/// taken from the query plan.
#[derive(Deserialize)]
struct HybridLimitWindow {
    skip: Option<u64>,
    take: Option<u64>,
}

impl HybridLimitWindow {
    /// Checks the query against the customer's maximum (`maximum`, as text)
    /// and returns how many items the SDK may hold in memory: skip plus take.
    /// A query without `TOP` or `LIMIT`, or with a take above the maximum, is
    /// rejected.
    fn admitted_window(&self, maximum: &str) -> PyResult<u64> {
        let take = self.take.filter(|take| *take != 0).ok_or_else(|| {
            PyValueError::new_err(
                "Executing a hybrid search query without TOP or LIMIT can consume many \
                 RUs very fast and have long runtimes. Please ensure you are using one \
                 of the two filters with your hybrid search query.",
            )
        })?;
        Python::with_gil(|py| {
            let maximum = py.get_type_bound::<PyInt>().call1((maximum,))?;
            if maximum.lt(take)? {
                return Err(PyValueError::new_err(
                    "Executing a hybrid search query with more items than the max is not allowed. \
                     Please ensure you are using a limit smaller than the max, or change the max.",
                ));
            }
            Ok(())
        })?;
        self.skip
            .unwrap_or(0)
            .checked_add(take)
            .ok_or_else(|| PyValueError::new_err("Hybrid search OFFSET plus take exceeds u64."))
    }
}

/// Parses the query plan returned by the service backend.
fn decode_query_admission_plan(body: &[u8]) -> Result<QueryAdmissionPlan, CosmosError> {
    serde_json::from_slice::<QueryAdmissionPlan>(body).map_err(|error| {
        CosmosError::builder()
            .with_status(status_codes::SERIALIZATION_RESPONSE_BODY_INVALID)
            .with_message("Invalid query plan while checking query admission")
            .with_source(error)
            .build()
    })
}

/// Asks the service backend for the plan of `operation`'s query.
async fn query_admission_plan(
    driver: &CosmosDriver,
    container: ContainerReference,
    operation: &CosmosOperation,
    options: &OperationOptions,
) -> Result<QueryAdmissionPlan, CosmosError> {
    // List the query features this SDK supports. The SDK reads the hybrid
    // search limits and key ranges from this plan, because the plan built for
    // running the query does not expose them.
    let plan_operation = CosmosOperation::query_plan(
        container,
        std::borrow::Cow::Borrowed(
            "Aggregate,DCount,Distinct,GroupBy,HybridSearch,MultipleAggregates,MultipleOrderBy,NonStreamingOrderBy,NonValueAggregate,OffsetAndLimit,OrderBy,Top,WeightedRankFusion",
        ),
    )
    .with_body(operation.body().unwrap_or_default().to_vec());
    let response = driver
        .execute_operation(plan_operation, options.clone())
        .await?;
    match response.as_ref().map(CosmosResponse::body) {
        Some(ResponseBody::Bytes(body)) => decode_query_admission_plan(body),
        _ => Err(CosmosError::builder()
            .with_status(status_codes::SERIALIZATION_RESPONSE_BODY_INVALID)
            .with_message("Missing query plan body while checking query admission")
            .build()),
    }
}

/// Converts the customer's `max_item_count`. `-1` lets the service backend
/// choose the page size.
fn query_page_size(value: Option<i64>) -> PyResult<Option<MaxItemCountHint>> {
    match value {
        None => Ok(None),
        Some(-1) => Ok(Some(MaxItemCountHint::ServerDecides)),
        Some(value) => u32::try_from(value)
            .ok()
            .and_then(NonZeroU32::new)
            .map(|count| Some(MaxItemCountHint::Limit(count)))
            .ok_or_else(|| {
                PyValueError::new_err(
                    "max_item_count must be -1 or a positive number no larger than 4294967295.",
                )
            }),
    }
}

/// Turns a planning error into the vector search limit error when the query
/// needed more memory than the customer's limit (`maximum`) allows. Other
/// errors are returned unchanged.
fn query_planning_error(error: CosmosError, maximum: Option<u64>) -> PyResult<CosmosError> {
    if maximum.is_some()
        && error.status() == status_codes::CLIENT_BUFFERED_QUERY_REQUIRES_FINITE_WINDOW
    {
        return Err(PyValueError::new_err(
            "Executing a vector search query with more items than the max is not allowed. \
             Please ensure you are using a limit smaller than the max, or change the max.",
        ));
    }
    Ok(error)
}

/// Builds a feed range from its hex start and end. A bad value becomes
/// `ValueError`.
fn feed_range_from_bounds(min: &str, max: &str) -> PyResult<FeedRange> {
    (|| FeedRange::new(min.try_into()?, max.try_into()?))()
        .map_err(|error: CosmosError| PyValueError::new_err(error.to_string()))
}

/// Returns the part of the container a read covers: one partition key, one
/// feed range, or the whole container when neither is given.
fn scope_feed_range(
    partition_key: &Option<PartitionKey>,
    feed_range: &Option<(String, String)>,
    container: &ContainerReference,
) -> PyResult<FeedRange> {
    match (partition_key, feed_range) {
        (Some(key), None) => Ok(FeedRange::for_partition(
            key.clone(),
            container.partition_key_definition(),
        )),
        (None, Some((min, max))) => feed_range_from_bounds(min, max),
        (None, None) => Ok(FeedRange::full()),
        _ => Err(PyValueError::new_err(
            "partition_key and feed_range are exclusive",
        )),
    }
}

/// Finds how many of the container's current partitions overlap `scope`.
/// `Ok(None)` means the partition list was not available.
async fn count_overlapping_ranges(
    driver: &CosmosDriver,
    container: &ContainerReference,
    scope: &FeedRange,
) -> Result<Option<usize>, CosmosError> {
    driver
        .resolve_all_partition_key_ranges(container, false)
        .await
        .map(|ranges| {
            ranges.map(|ranges| {
                ranges
                    .iter()
                    .filter(|range| {
                        range.max_exclusive > *scope.min_inclusive()
                            && range.min_inclusive < *scope.max_exclusive()
                    })
                    .count()
            })
        })
}

impl QueryRequest {
    /// Rejects a partition key with more values than the container has paths.
    /// The driver checks this for point operations (400/20101) but not for
    /// queries, where it fails later with 500/20302, so the same 400/20101 is
    /// returned here.
    fn partition_key_error(&self, container: &ContainerReference) -> Option<CosmosError> {
        let key = self.partition_key.as_ref()?;
        (self.feed_range.is_none()
            && key.len() > container.partition_key_definition().paths().len())
        .then(|| {
            CosmosError::builder()
                .with_status(status_codes::CLIENT_PARTITION_KEY_TOO_MANY_COMPONENTS)
                .with_message(
                    "Partition key supplies more components than the container's \
                     partition-key definition declares",
                )
                .build()
        })
    }

    /// Builds the query operation for `container`.
    fn operation(&self, container: ContainerReference) -> PyResult<CosmosOperation> {
        if let (Some(key), None) = (&self.partition_key, &self.feed_range) {
            if key.is_empty() {
                return Err(PyValueError::new_err("Query partition key cannot be empty"));
            }
        }
        let range = scope_feed_range(&self.partition_key, &self.feed_range, &container)?;
        let mut operation =
            CosmosOperation::query_items(container, Some(range)).with_body(self.body.clone());
        if let Some(count) = self.max_item_count {
            operation = operation.with_max_item_count(count);
        }
        Ok(operation)
    }

    /// True when the query must be checked against the cross-partition rule:
    /// cross-partition queries are turned off and the call gave no
    /// `partition_key` or `feed_range` to limit the scope.
    fn needs_cross_partition_admission(&self) -> bool {
        !self.allow_cross_partition && self.partition_key.is_none() && self.feed_range.is_none()
    }
}

/// `published_status` bit: another page may follow.
const HAS_MORE_BIT: u8 = 1;
/// `published_status` bit: this read cannot return continuation tokens.
const CONTINUATION_UNSUPPORTED_BIT: u8 = 2;

/// The state behind a feed cursor. Only one page fetch may hold it at a time.
#[derive(Default)]
struct CursorState {
    /// True once a page has started running. After that, setup cannot be
    /// repeated.
    started: bool,
    /// The plan and its checks. `None` before the first page, after the last
    /// page, after a failed page, and while a fetch is running.
    progress: Option<FeedProgress>,
    /// Whether another page may follow the last completed page.
    has_more: bool,
    /// Whether this read cannot return continuation tokens.
    continuation_unsupported: bool,
    /// `has_more` and `continuation_unsupported` as bits, so the cursor's
    /// properties can be read without waiting for a running fetch.
    published_status: Arc<AtomicU8>,
}

/// The feed cursor kept by a page iterator in the Python part of the SDK.
/// A running fetch keeps its own reference to the cursor's state, so the plan
/// stays alive until that fetch ends even if Python drops the cursor.
#[pyclass(name = "_ItemFeedCursor", module = "azure.cosmos._rust")]
pub(crate) struct ItemFeedCursor {
    state: Arc<Mutex<CursorState>>,
    published_status: Arc<AtomicU8>,
}

impl Default for ItemFeedCursor {
    fn default() -> Self {
        let state = CursorState::default();
        Self {
            published_status: state.published_status.clone(),
            state: Arc::new(Mutex::new(state)),
        }
    }
}

#[pymethods]
impl ItemFeedCursor {
    #[new]
    fn new() -> Self {
        Self::default()
    }

    #[getter]
    /// Whether the last completed fetch allows another fetch, not a promise of rows.
    /// False before the first completed fetch.
    fn has_more(&self) -> bool {
        self.published_status.load(Ordering::Acquire) & HAS_MORE_BIT != 0
    }

    #[getter]
    /// Whether the published cursor state supports continuation tokens.
    /// True before the first completed fetch; this does not guarantee a token is available.
    fn continuation_supported(&self) -> bool {
        self.published_status.load(Ordering::Acquire) & CONTINUATION_UNSUPPORTED_BIT == 0
    }

    #[getter]
    /// Whether no page has started running and no fetch is running now. The
    /// Python part of the SDK makes more checks before it retries, so this
    /// alone does not allow retrying every timeout or cancellation.
    fn can_retry_setup(&self) -> bool {
        self.state.try_lock().is_ok_and(|state| !state.started)
    }
}

/// The outcome of one page fetch: the result (`Ok(None)` means there are no
/// more pages), the continuation token to return, and whether the result's
/// diagnostics describe every attempt of the fetch.
type PageResult = (
    Result<Option<CosmosResponse>, CosmosError>,
    Option<String>,
    bool,
);

/// Test builds only. Fetches the next `read_all_items` page with a plan from
/// the service backend.
#[cfg(test)]
async fn fetch_next_read_all_page(
    driver: Arc<CosmosDriver>,
    state: Arc<Mutex<CursorState>>,
    identity: (String, String),
    continuation: Option<String>,
    modifiers: RequestHeadersAndOptions,
) -> PyResult<PageResult> {
    fetch_next_page(
        driver,
        state,
        identity,
        continuation,
        modifiers,
        FeedRequest::ReadAll,
        PlanOptions::default()
            .with_query_plan_mode(azure_data_cosmos_driver::options::QueryPlanMode::GatewayOnly),
    )
    .await
}

async fn fetch_next_page(
    driver: Arc<CosmosDriver>,
    state: Arc<Mutex<CursorState>>,
    identity: (String, String),
    continuation: Option<String>,
    mut modifiers: RequestHeadersAndOptions,
    request: FeedRequest,
    plan_options: PlanOptions,
) -> PyResult<PageResult> {
    let mut state = state
        .try_lock()
        .map_err(|_| PyRuntimeError::new_err("Concurrent use of a retained feed cursor"))?;
    // Take ownership before awaiting. A cancelled/failed fetch must not leave a
    // partly advanced plan available for another fetch to skip undelivered rows.
    let progress = state.progress.take();
    // Successful resolution and planning do not return diagnostics through this
    // path, so the first execution cannot describe the complete fetch.
    let diagnostics_complete = progress.is_some();
    if state.started && progress.is_none() {
        return Err(PyRuntimeError::new_err(if state.continuation_unsupported {
            "Feed cursor failed; start a new operation from the beginning"
        } else {
            "Feed cursor failed; resume using the last delivered continuation token"
        }));
    }
    modifiers
        .custom_headers
        .retain(|name, _| name.as_str() != "x-ms-continuation");
    let options = build_operation_options(
        None,
        modifiers.excluded_regions_value,
        modifiers.configured_driver_timeout_policy,
        modifiers.availability_strategy,
        modifiers.throughput_control,
        modifiers.utf8_decoding_mode,
        modifiers.read_consistency_strategy,
        modifiers.custom_headers,
    );
    let container = if let Some(progress) = &progress {
        if progress.identity != identity || progress.continuation != continuation {
            return Err(PyValueError::new_err(
                "Feed cursor does not match the client, container, query, scope, or continuation",
            ));
        }
        progress.container.clone()
    } else {
        let (database, name) = parse_container_link(&identity.1)?;
        match driver
            .resolve_container(&database, &name, Default::default())
            .await
        {
            Ok(container) => {
                super::container_metadata::remember_used_container(
                    &driver, &database, &name, &container,
                );
                container
            }
            Err(error) => return Ok((Err(error), None, false)),
        }
    };
    let mut progress = if let Some(progress) = progress {
        if progress.request != request {
            return Err(PyValueError::new_err(
                "Feed cursor does not match the client, container, query, scope, or continuation",
            ));
        }
        progress
    } else {
        let mut operation = match &request {
            FeedRequest::Query(request) => {
                if let Some(error) = request.partition_key_error(&container) {
                    return Ok((Err(error), None, false));
                }
                request.operation(container.clone())?
            }
            FeedRequest::ReadAll => CosmosOperation::read_many(
                container.clone(),
                azure_data_cosmos_driver::read_many::ItemScope::FeedRanges(vec![FeedRange::full()]),
            ),
        };
        operation = with_request_ids(
            operation,
            modifiers.activity_header,
            modifiers.session_header,
        );
        let service_continuation =
            matches!(request, FeedRequest::Query(_)) && operation.is_trivial();
        let mut buffer_window = match &request {
            FeedRequest::Query(query) => query.max_buffered_query_window,
            _ => None,
        };
        let mut hybrid_limit_applied = false;
        let mut range_average = false;
        if let FeedRequest::Query(query) = &request {
            if !operation.is_trivial()
                && (query.hybrid_search_max_items.is_some()
                    || query.vector_search_max_items.is_some()
                    || query.feed_range.is_some()
                    || query.needs_cross_partition_admission())
            {
                let admission =
                    match query_admission_plan(&driver, container.clone(), &operation, &options)
                        .await
                    {
                        Ok(plan) => plan,
                        Err(error) => return Ok((Err(error), None, false)),
                    };
                if query.needs_cross_partition_admission() && !admission.targets_one_partition_key()
                {
                    return Err(cross_partition_disabled_error());
                }
                range_average = query.feed_range.is_some() && admission.is_value_average();
                buffer_window = admission
                    .vector_buffer_limit(query.vector_search_max_items.as_deref())?
                    .or(buffer_window);
                if let (Some(window), Some(limit)) = (
                    admission.hybrid_search_query_info,
                    query.hybrid_search_max_items.as_deref(),
                ) {
                    buffer_window = Some(window.admitted_window(limit)?);
                    hybrid_limit_applied = true;
                }
            }
        }
        let plan_options = match buffer_window {
            Some(window) => plan_options.with_max_buffered_query_window(window),
            None => plan_options,
        };
        // A query or read-all can span every partition in the container.
        let plan_options = plan_options.with_max_fan_out(u32::MAX);
        let plan_options = match &request {
            FeedRequest::ReadAll => plan_options,
            FeedRequest::Query(query) => {
                plan_options.with_full_text_score_scope(query.full_text_score_scope)
            }
        };
        let token = continuation.map(ContinuationToken::from_string);
        let plan = match driver
            .plan_operation(operation, &options, token.as_ref(), &plan_options)
            .await
        {
            Ok(plan) => plan,
            Err(error) => {
                if range_average && error.status() == status_codes::CLIENT_UNSUPPORTED_QUERY_FEATURE
                {
                    if let FeedRequest::Query(query) = &request {
                        if let Some((min, max)) = &query.feed_range {
                            let scope = feed_range_from_bounds(min, max)?;
                            let width =
                                match count_overlapping_ranges(&driver, &container, &scope).await {
                                    Ok(Some(width)) => width,
                                    Ok(None) => {
                                        return Err(PyRuntimeError::new_err(
                                            "Could not resolve the query scope",
                                        ))
                                    }
                                    Err(error) => return Ok((Err(error), None, false)),
                                };
                            if width > 1 {
                                return Err(PyValueError::new_err(
                                    "Unsupported query shape for range-scoped pagination: \
                                     SELECT VALUE AVG(...) cannot be merged client-side when the query \
                                     scope spans multiple physical partitions.",
                                ));
                            }
                        }
                    }
                }
                let vector_maximum = if hybrid_limit_applied {
                    None
                } else {
                    buffer_window
                };
                return Ok((
                    Err(query_planning_error(error, vector_maximum)?),
                    None,
                    false,
                ));
            }
        };
        FeedProgress {
            plan,
            container,
            identity,
            continuation: None,
            request,
            service_continuation,
        }
    };
    // Until a page starts running, a later fetch can repeat setup. Running a
    // page can move the plan forward even if it fails or is cancelled, so that
    // plan is never put back for another fetch.
    state.started = true;
    if matches!(progress.request, FeedRequest::ReadAll) {
        state.continuation_unsupported = true;
    }
    let response = match driver
        .execute_plan(
            &mut progress.plan,
            Some(progress.container.clone()),
            options,
        )
        .await
    {
        Ok(response) => response,
        Err(error) => return Ok((Err(error), None, diagnostics_complete)),
    };
    let token = if response.is_some() && !state.continuation_unsupported {
        match progress.plan.to_continuation_token() {
            Ok(_) if progress.service_continuation => response
                .as_ref()
                .and_then(|page| page.headers().continuation.clone()),
            Ok(token) => Some(token.as_str().to_owned()),
            Err(error)
                if matches!(progress.request, FeedRequest::Query(_))
                    && error.status()
                        == status_codes::CLIENT_BUFFERED_QUERY_CONTINUATION_UNSUPPORTED =>
            {
                state.continuation_unsupported = true;
                // Ranked queries can buffer results even with a complete partition key.
                progress.service_continuation = false;
                None
            }
            Err(error) => return Ok((Err(error), None, false)),
        }
    } else {
        None
    };
    progress.continuation = token.clone();
    state.has_more = response.is_some() && (!progress.service_continuation || token.is_some());
    state.progress = if response.is_some() {
        Some(progress)
    } else {
        None
    };
    // Properties describe the last completed page, even during another fetch.
    state.published_status.store(
        (if state.has_more { HAS_MORE_BIT } else { 0 })
            | (if state.continuation_unsupported {
                CONTINUATION_UNSUPPORTED_BIT
            } else {
                0
            }),
        Ordering::Release,
    );
    Ok((Ok(response), token, diagnostics_complete))
}

/// Reads the inputs that define the paged read from the prepared request.
/// `scope` is the partition key the call gave, if any.
fn extract_feed_request(
    prepared: &Bound<'_, PyAny>,
    scope: BindingPartitionKey,
) -> PyResult<FeedRequest> {
    let op: String = prepared.getattr("op")?.extract()?;
    let key = match scope {
        BindingPartitionKey::CrossPartition => None,
        BindingPartitionKey::Components(key) => Some(key),
        _ => {
            return Err(PyValueError::new_err(
                "Invalid partition-key scope for a query",
            ))
        }
    };
    if op == "read_all_items" {
        if key.is_some() {
            return Err(PyValueError::new_err(
                "read_all_items cursor requires whole-container scope",
            ));
        }
        return Ok(FeedRequest::ReadAll);
    }
    let body = super::request::extract_body_bytes(prepared)?;
    if op == "query_items" {
        let scope = prepared.getattr("query_scope")?;
        if scope.is_none() {
            return Err(PyTypeError::new_err(
                "Retained queries require typed query_scope",
            ));
        }
        let query_settings = prepared.getattr("settings")?.getattr("query")?;
        let full_text_score_scope = match query_settings
            .getattr("full_text_score_scope")?
            .extract::<Option<String>>()?
            .as_deref()
        {
            None | Some("Global") => FullTextScoreScope::Global,
            Some("Local") => FullTextScoreScope::Local,
            _ => {
                return Err(PyValueError::new_err(
                    "full_text_score_scope must be 'Local' or 'Global'.",
                ))
            }
        };
        return Ok(FeedRequest::Query(QueryRequest {
            body,
            partition_key: key,
            feed_range: scope.getattr("feed_range")?.extract()?,
            allow_cross_partition: scope.getattr("allow_cross_partition")?.extract()?,
            continuation_limit_kb: query_settings.getattr("continuation_limit_kb")?.extract()?,
            max_buffered_query_window: query_settings
                .getattr("max_buffered_query_window")?
                .extract()?,
            full_text_score_scope,
            max_item_count: query_page_size(query_settings.getattr("max_item_count")?.extract()?)?,
            hybrid_search_max_items: query_settings
                .getattr("hybrid_search_max_items")?
                .extract()?,
            vector_search_max_items: query_settings
                .getattr("vector_search_max_items")?
                .extract()?,
        }));
    }
    Err(PyValueError::new_err("Unsupported item feed operation"))
}

/// Turns a page result into the response tuple returned to Python. The
/// `x-ms-continuation` header is set to the cursor's token, or removed when
/// there is none. With `include_attempts`, the attempt diagnostics are added.
fn finish_page<'py>(
    py: Python<'py>,
    result: PageResult,
    include_attempts: bool,
) -> PyResult<Bound<'py, PyTuple>> {
    let (result, continuation, complete) = result;
    let diagnostics = if include_attempts {
        feed_result_diagnostics(&result)
    } else {
        None
    };
    let response = (|| {
        let tuple = tuple_from_item_feed_result(py, result)?;
        let headers = tuple.get_item(2)?;
        let headers = headers.downcast::<PyDict>()?;
        if let Some(token) = continuation {
            headers.set_item("x-ms-continuation", token)?;
        } else if headers.contains("x-ms-continuation")? {
            headers.del_item("x-ms-continuation")?;
        }
        Ok(tuple)
    })();
    if include_attempts {
        let coverage = if complete {
            super::response::AttemptCoverage::Complete
        } else {
            super::response::AttemptCoverage::Incomplete("feed_preparation_diagnostics_unavailable")
        };
        with_attempt_diagnostics(py, response, diagnostics, coverage)
    } else {
        response
    }
}

/// Reads the container link, request settings, continuation token and
/// partition key scope from the prepared request, and rejects tokens the
/// read cannot use.
fn extract_cursor_inputs(
    prepared: &Bound<'_, PyAny>,
) -> PyResult<(
    String,
    RequestHeadersAndOptions,
    Option<String>,
    BindingPartitionKey,
)> {
    let (link, scope, modifiers) = extract_item_operation_inputs(prepared)?;
    let continuation: Option<String> = prepared
        .getattr("settings")?
        .getattr("query")?
        .getattr("continuation")?
        .extract()?;
    let op: String = prepared.getattr("op")?.extract()?;
    if op == "read_all_items" && continuation.is_some() {
        return Err(PyValueError::new_err(format!(
            "{op} does not support continuation tokens; continue the live iterator",
        )));
    }
    Ok((link, modifiers, continuation, scope))
}

/// Checks the inputs and builds the future that fetches the cursor's next
/// page within the time limit. `name` is used in the error raised when the
/// SDK's runtime is not available.
fn prepare_page(
    driver_handle: &crate::runtime::DriverHandle,
    prepared: &Bound<'_, PyAny>,
    cursor: &ItemFeedCursor,
    timeout_seconds: Option<f64>,
    name: &'static str,
) -> PyResult<(
    &'static crate::runtime::RuntimeContext,
    impl Future<Output = PyResult<PyResult<PageResult>>> + Send + 'static,
)> {
    let (link, modifiers, token, scope) = extract_cursor_inputs(prepared)?;
    let timeout = parse_remaining_timeout(timeout_seconds)?;
    let request = extract_feed_request(prepared, scope)?;
    let identity = (driver_handle.cache_key().to_owned(), link);
    let runtime = require_runtime_context(name)?;
    let future = with_timeout_error(
        timeout,
        fetch_next_page(
            driver_handle.driver(),
            cursor.state.clone(),
            identity,
            token,
            modifiers,
            request,
            PlanOptions::default(),
        ),
        "Feed page timed out during metadata, planning, or execution",
    );
    Ok((runtime, future))
}

/// Fetches the cursor's next page and returns the response tuple, with
/// attempt diagnostics when `include_attempts` is set. On the first page the
/// plan is built and kept in the cursor. Python's global interpreter lock
/// (GIL) is released while waiting. A second fetch on the same cursor while
/// one is running fails.
#[pyfunction]
#[pyo3(signature = (driver_handle, prepared, cursor, *, timeout_seconds=None, include_attempts=false))]
pub(crate) fn fetch_page_with_cursor<'py>(
    py: Python<'py>,
    driver_handle: &crate::runtime::DriverHandle,
    prepared: &Bound<'py, PyAny>,
    cursor: PyRef<'py, ItemFeedCursor>,
    timeout_seconds: Option<f64>,
    include_attempts: bool,
) -> PyResult<Bound<'py, PyTuple>> {
    let (runtime, future) = prepare_page(
        driver_handle,
        prepared,
        &cursor,
        timeout_seconds,
        "fetch_page_with_cursor",
    )?;
    let result = catch_operation_panic(|| block_on_with_signals(py, runtime.tokio_rt, future))???;
    catch_operation_panic(|| finish_page(py, result, include_attempts))
}

/// Async version of `fetch_page_with_cursor`. Checks the inputs right away
/// and returns an awaitable for the next page. Cancelling the awaitable asks
/// the fetch to stop. It does not undo work already done, such as requests
/// already sent. Dropping the awaitable without cancelling it does not stop the
/// fetch, so it can still finish and move the cursor forward.
#[pyfunction]
#[pyo3(signature = (driver_handle, prepared, cursor, *, timeout_seconds=None, include_attempts=false))]
pub(crate) fn fetch_page_with_cursor_async<'py>(
    py: Python<'py>,
    driver_handle: &crate::runtime::DriverHandle,
    prepared: &Bound<'py, PyAny>,
    cursor: PyRef<'py, ItemFeedCursor>,
    timeout_seconds: Option<f64>,
    include_attempts: bool,
) -> PyResult<Bound<'py, PyAny>> {
    let (runtime, future) = prepare_page(
        driver_handle,
        prepared,
        &cursor,
        timeout_seconds,
        "fetch_page_with_cursor_async",
    )?;
    let join = runtime.tokio_rt.spawn(future);
    let abort = AbortOnDrop(join.abort_handle());
    pyo3_async_runtimes::tokio::future_into_py(py, async move {
        let _abort = abort;
        let result = join.await.map_err(async_task_error)???;
        Python::with_gil(|py| {
            catch_operation_panic(|| finish_page(py, result, include_attempts))
                .map(|value| value.into_any().unbind())
        })
    })
}

#[cfg(test)]
mod tests {
    use super::*;
    use azure_core::http::{
        headers::{HeaderName, HeaderValue},
        Url,
    };
    use azure_data_cosmos_driver::{
        in_memory_emulator::{
            ContainerConfig, InMemoryEmulatorHttpClient, VirtualAccountConfig, VirtualRegion,
        },
        models::{AccountReference, ItemReference, PartitionKey, PartitionKeyDefinition},
        options::{DriverOptions, EndToEndOperationLatencyPolicy, QueryPlanMode},
    };
    use std::{
        borrow::Cow,
        collections::{BTreeSet, HashMap},
        time::Duration,
    };

    #[test]
    fn cross_partition_disabled_error_preserves_python_contract() {
        pyo3::prepare_freethreaded_python();
        Python::with_gil(|py| {
            // Use this checkout and the binding compiled into this test program.
            let sys = py.import_bound("sys").unwrap();
            sys.getattr("path")
                .unwrap()
                .call_method1("insert", (0, concat!(env!("CARGO_MANIFEST_DIR"), "/..")))
                .unwrap();
            sys.getattr("modules")
                .unwrap()
                .set_item("azure.cosmos._rust", pyo3::wrap_pymodule!(crate::_rust)(py))
                .unwrap();
            let error = cross_partition_disabled_error();
            let error_type = py
                .import_bound("azure.cosmos.exceptions")
                .unwrap()
                .getattr("CosmosHttpResponseError")
                .unwrap();
            let value = error.value_bound(py);
            assert!(value.is_instance(&error_type).unwrap());
            assert_eq!(
                value
                    .getattr("status_code")
                    .unwrap()
                    .extract::<u16>()
                    .unwrap(),
                400
            );
            assert!(value
                .getattr("http_error_message")
                .unwrap()
                .extract::<String>()
                .unwrap()
                .starts_with("Cross partition query is required but disabled."));
        });
    }

    #[test]
    fn explicit_feed_bounds_preserve_valid_hex_and_reject_invalid_values() {
        let full = feed_range_from_bounds("", "ff").unwrap();
        assert_eq!(full, FeedRange::full());
        let range = feed_range_from_bounds("3f00", "7f00").unwrap();
        assert_eq!(range.min_inclusive().to_hex(), "3F00");
        assert_eq!(range.max_exclusive().to_hex(), "7F00");
        for (min, max) in [
            ("3", "7F"),
            ("GG", "7F"),
            ("3F", "7"),
            ("3F", "GG"),
            ("7F", "3F"),
        ] {
            assert!(feed_range_from_bounds(min, max).is_err());
        }
    }

    /// Builds an in-memory emulator and driver with `count` items in
    /// container `c`, partitioned on `/pk`, across 3 partitions.
    async fn setup(count: usize) -> (Arc<InMemoryEmulatorHttpClient>, Arc<CosmosDriver>) {
        setup_with_definition(
            count,
            PartitionKeyDefinition::new(vec![Cow::Borrowed("/pk")]),
        )
        .await
    }

    /// Like `setup`, with a chosen partition key definition.
    async fn setup_with_definition(
        count: usize,
        definition: PartitionKeyDefinition,
    ) -> (Arc<InMemoryEmulatorHttpClient>, Arc<CosmosDriver>) {
        pyo3::prepare_freethreaded_python();
        let url = Url::parse("https://read-all.emulator.local").unwrap();
        let config =
            VirtualAccountConfig::new(vec![VirtualRegion::new("East US", url.clone())]).unwrap();
        let emulator = Arc::new(InMemoryEmulatorHttpClient::new(config));
        emulator.store().create_database("db");
        emulator.store().create_container_with_config(
            "db",
            "c",
            definition.clone(),
            ContainerConfig::new()
                .with_partition_count(3)
                .build()
                .unwrap(),
        );
        let runtime = emulator.runtime_builder().build().await.unwrap();
        let account = AccountReference::with_account_key(url, "ZW11bGF0b3Ita2V5");
        let driver = runtime
            .create_driver(
                DriverOptions::builder(account)
                    .with_partition_failover_options(
                        crate::runtime::partition_failover_options().unwrap(),
                    )
                    .build(),
            )
            .await
            .unwrap();
        let container = driver
            .resolve_container("db", "c", Default::default())
            .await
            .unwrap();
        for i in 0..count {
            let key = format!("key-{i}");
            let mut body = serde_json::json!({"id": i.to_string(), "pk": key});
            let partition_key = if definition.paths().len() == 2 {
                let tenant = format!("tenant-{}", i % 2);
                body["tenant"] = serde_json::json!(tenant);
                partition_key_from_json(&serde_json::json!([tenant, key]).to_string()).unwrap()
            } else {
                PartitionKey::from(key)
            };
            driver
                .execute_operation(
                    CosmosOperation::create_item(ItemReference::from_name(
                        &container,
                        partition_key,
                        i.to_string(),
                    ))
                    .with_body(serde_json::to_vec(&body).unwrap()),
                    Default::default(),
                )
                .await
                .unwrap();
        }
        (emulator, driver)
    }

    /// Request settings for these tests: pages of at most 2 items, so small
    /// containers still return several pages, and a 1-second time limit for
    /// each request.
    fn two_item_page_settings() -> RequestHeadersAndOptions {
        RequestHeadersAndOptions {
            configured_driver_timeout_policy: Some(EndToEndOperationLatencyPolicy::new(
                Duration::from_secs(1),
            )),
            custom_headers: HashMap::from([(
                HeaderName::from_static("x-ms-max-item-count"),
                HeaderValue::from_static("2"),
            )]),
            ..RequestHeadersAndOptions::for_tests()
        }
    }

    #[tokio::test]
    async fn retained_fetch_diagnostics_preserve_pages_and_mark_initial_setup_incomplete() {
        let (_emulator, driver) = setup(7).await;
        let cursor = ItemFeedCursor::default();
        let mut token = None;
        let mut fetches = 0;
        loop {
            let result = fetch_next_read_all_page(
                driver.clone(),
                cursor.state.clone(),
                ("test".into(), "dbs/db/colls/c".into()),
                token,
                two_item_page_settings(),
            )
            .await
            .unwrap();
            assert_eq!(result.2, fetches != 0);
            let exhausted = result.0.as_ref().unwrap().is_none();
            token = result.1.clone();
            assert!(token.is_none());
            Python::with_gil(|py| {
                let ordinary = finish_page(py, result.clone(), false).unwrap();
                let envelope = finish_page(py, result, true).unwrap();
                assert_eq!(envelope.len(), 2);
                assert!(envelope.get_item(0).unwrap().eq(&ordinary).unwrap());
                let payload = envelope.get_item(1).unwrap();
                assert_eq!(payload.is_none(), exhausted);
                if !exhausted {
                    if fetches == 0 {
                        assert!(!payload
                            .get_item("complete")
                            .unwrap()
                            .extract::<bool>()
                            .unwrap());
                    } else {
                        assert!(payload
                            .get_item("complete")
                            .unwrap()
                            .extract::<bool>()
                            .unwrap());
                        assert!(payload
                            .get_item("incomplete_reasons")
                            .unwrap()
                            .extract::<Vec<String>>()
                            .unwrap()
                            .is_empty());
                    }
                }
                assert!(!ordinary
                    .get_item(2)
                    .unwrap()
                    .contains("x-ms-continuation")
                    .unwrap());
            });
            fetches += 1;
            if exhausted {
                break;
            }
            assert!(fetches < 100);
        }
        assert!(fetches > 2);
    }

    #[tokio::test]
    async fn cursor_properties_remain_readable_during_a_fetch() {
        let (_emulator, driver) = setup(3).await;
        let cursor = ItemFeedCursor::default();
        assert!(!cursor.has_more());
        assert!(cursor.continuation_supported());
        assert!(cursor.can_retry_setup());
        {
            let _setup_in_flight = cursor.state.lock().await;
            assert!(!cursor.can_retry_setup());
        }
        let (rows, _) = fetch_read_all_ids(&driver, &cursor.state, None).await;
        assert!(rows.is_some());
        assert!(!cursor.can_retry_setup());
        let _in_flight = cursor.state.lock().await;
        assert!(cursor.has_more());
        assert!(!cursor.continuation_supported());
    }

    #[test]
    fn cursor_status_is_local_to_each_pager_and_reports_unsupported_continuations() {
        let first = ItemFeedCursor::default();
        let second = ItemFeedCursor::default();
        first.published_status.store(
            HAS_MORE_BIT | CONTINUATION_UNSUPPORTED_BIT,
            Ordering::Release,
        );
        let _in_flight = first.state.try_lock().unwrap();
        assert!(first.has_more());
        assert!(!first.continuation_supported());
        assert!(!second.has_more());
        assert!(second.continuation_supported());
        assert!(!first.can_retry_setup());
        assert!(second.can_retry_setup());
    }

    /// Fetches the next `read_all_items` page of container `c` and returns the
    /// item IDs (`None` when there are no more pages) and the token.
    async fn fetch_read_all_ids(
        driver: &Arc<CosmosDriver>,
        state: &Arc<Mutex<CursorState>>,
        token: Option<String>,
    ) -> (Option<Vec<String>>, Option<String>) {
        let (response, token, _) = fetch_next_read_all_page(
            driver.clone(),
            state.clone(),
            ("test".into(), "dbs/db/colls/c".into()),
            token,
            two_item_page_settings(),
        )
        .await
        .unwrap();
        let rows = response.unwrap().map(|response| {
            let documents = match response.body().clone() {
                azure_data_cosmos_driver::models::ResponseBody::Bytes(bytes) => {
                    let envelope: serde_json::Value = serde_json::from_slice(&bytes).unwrap();
                    envelope["Documents"].as_array().unwrap().clone()
                }
                body => body.into_items::<serde_json::Value>().unwrap(),
            };
            documents
                .iter()
                .map(|row| row["id"].as_str().unwrap().to_owned())
                .collect()
        });
        (rows, token)
    }

    /// Reads every remaining `read_all_items` page and returns all item IDs.
    async fn drain_read_all_ids(
        driver: &Arc<CosmosDriver>,
        state: &Arc<Mutex<CursorState>>,
        mut token: Option<String>,
    ) -> Vec<String> {
        let mut rows = Vec::new();
        for _ in 0..100 {
            let (page, next) = fetch_read_all_ids(driver, state, token).await;
            assert!(next.is_none());
            token = next;
            match page {
                Some(page) => rows.extend(page),
                None => return rows,
            }
        }
        panic!("read-all did not drain");
    }

    /// A cross-partition query request for `sql` with default settings.
    fn query_request(sql: &str) -> FeedRequest {
        FeedRequest::Query(QueryRequest {
            body: serde_json::to_vec(&serde_json::json!({"query": sql})).unwrap(),
            partition_key: None,
            feed_range: None,
            allow_cross_partition: true,
            continuation_limit_kb: None,
            max_buffered_query_window: None,
            full_text_score_scope: FullTextScoreScope::Global,
            max_item_count: None,
            hybrid_search_max_items: None,
            vector_search_max_items: None,
        })
    }

    #[test]
    fn disabled_cross_partition_admits_only_one_point_query_range() {
        for body in [
            br#"{"queryRanges":[{"min":"24AB","max":"24AB","isMinInclusive":true,"isMaxInclusive":true}]}"#.as_slice(),
            br#"{"queryRanges":[{"min":["customer-501"],"max":["customer-501"]}]}"#,
        ] {
            assert!(decode_query_admission_plan(body).unwrap().targets_one_partition_key());
        }
        for body in [
            br#"{"queryRanges":[{"min":"","max":"FF","isMinInclusive":true,"isMaxInclusive":false}]}"#.as_slice(),
            br#"{"queryRanges":[{"min":"24AB","max":"24AB"},{"min":"5C01","max":"5C01"}]}"#,
            br#"{"queryRanges":[]}"#,
            br#"{}"#,
        ] {
            assert!(!decode_query_admission_plan(body).unwrap().targets_one_partition_key());
        }
    }

    #[test]
    fn range_average_uses_plan_shape_not_sql_text() {
        let average = decode_query_admission_plan(
            br#"{"queryInfo":{"hasSelectValue":true,"aggregates":["Average"],"groupByExpressions":[]}}"#,
        ).unwrap();
        assert!(average.is_value_average());
        assert!(decode_query_admission_plan(
            br#"{"queryInfo":{"hasSelectValue":1,"aggregates":["Average"],"groupByExpressions":[]}}"#,
        ).unwrap().is_value_average());
        assert!(decode_query_admission_plan(
            br#"{"queryInfo":{"hasSelectValue":true,"aggregates":["Avg"]}}"#,
        )
        .unwrap()
        .is_value_average());
        for body in [
            br#"{"queryInfo":{"hasSelectValue":true,"aggregates":["Count"]}}"#.as_slice(),
            br#"{"queryInfo":{"hasSelectValue":false,"aggregates":["Average"]}}"#,
            br#"{"queryInfo":{"hasSelectValue":0,"aggregates":["Average"]}}"#,
            br#"{"queryInfo":{"hasSelectValue":true,"aggregates":["Average","Sum"]}}"#,
            br#"{"queryInfo":{"hasSelectValue":true,"aggregates":["Average"],"groupByExpressions":["c.pk"]}}"#,
            br#"{"queryInfo":{"hasSelectValue":true,"aggregates":[]}}"#,
            br#"{}"#,
        ] {
            assert!(!decode_query_admission_plan(body).unwrap().is_value_average());
        }
    }

    #[test]
    fn hybrid_limit_checks_take_and_buffers_skipped_rows() {
        pyo3::prepare_freethreaded_python();
        let window = HybridLimitWindow {
            skip: Some(10),
            take: Some(5),
        };
        assert_eq!(window.admitted_window("5").unwrap(), 15);
        assert!(window.admitted_window("4").is_err());
        assert!(HybridLimitWindow {
            skip: None,
            take: None
        }
        .admitted_window("5")
        .is_err());
    }

    #[test]
    fn vector_limit_only_applies_to_non_streaming_plans() {
        pyo3::prepare_freethreaded_python();
        let ordinary = decode_query_admission_plan(br#"{"queryInfo":{"top":2}}"#).unwrap();
        assert_eq!(ordinary.vector_buffer_limit(Some("invalid")).unwrap(), None);
        let vector =
            decode_query_admission_plan(br#"{"queryInfo":{"hasNonStreamingOrderBy":1}}"#).unwrap();
        assert_eq!(vector.vector_buffer_limit(Some("5")).unwrap(), Some(5));
        assert!(vector.vector_buffer_limit(Some("-1")).is_err());
    }

    #[test]
    fn query_page_size_preserves_server_choice_and_checks_typed_limit() {
        pyo3::prepare_freethreaded_python();
        assert_eq!(query_page_size(None).unwrap(), None);
        assert_eq!(
            query_page_size(Some(-1)).unwrap(),
            Some(MaxItemCountHint::ServerDecides)
        );
        assert_eq!(
            query_page_size(Some(5)).unwrap(),
            Some(MaxItemCountHint::Limit(NonZeroU32::new(5).unwrap()))
        );
        for value in [0, -2, i64::from(u32::MAX) + 1] {
            assert!(query_page_size(Some(value)).is_err());
        }
    }

    #[tokio::test]
    async fn retained_query_rejects_changed_body_or_scope_and_cannot_be_reused_afterward() {
        let (_emulator, driver) = setup(12).await;
        let original = query_request("SELECT * FROM c");
        for change in [
            "body",
            "feed_range",
            "allow_cross_partition",
            "partition_key",
            "full_text_score_scope",
            "max_item_count",
            "hybrid_search_max_items",
        ] {
            let state = Arc::new(Mutex::new(CursorState::default()));
            let (page, token) = fetch_feed_rows(&driver, &state, &original, None).await;
            assert!(page.is_some());
            let mut changed = original.clone();
            let FeedRequest::Query(ref mut query) = changed else {
                unreachable!();
            };
            match change {
                "body" => query.body = br#"{"query":"SELECT c.id FROM c"}"#.to_vec(),
                "feed_range" => query.feed_range = Some(("00".into(), "AA".into())),
                "allow_cross_partition" => query.allow_cross_partition = false,
                "partition_key" => query.partition_key = Some(PartitionKey::from("key-5")),
                "full_text_score_scope" => query.full_text_score_scope = FullTextScoreScope::Local,
                "hybrid_search_max_items" => query.hybrid_search_max_items = Some("0".into()),
                "max_item_count" => query.max_item_count = Some(MaxItemCountHint::ServerDecides),
                _ => unreachable!(),
            }
            let error = fetch_next_page(
                driver.clone(),
                state.clone(),
                ("query-test".into(), "dbs/db/colls/c".into()),
                token.clone(),
                two_item_page_settings(),
                changed,
                PlanOptions::default().with_query_plan_mode(QueryPlanMode::GatewayOnly),
            )
            .await
            .err()
            .expect("changed query must be rejected");
            assert!(
                error.to_string().contains("does not match"),
                "{change}: {error}"
            );
            assert!(state.lock().await.progress.is_none());
            let error = fetch_next_page(
                driver.clone(),
                state.clone(),
                ("query-test".into(), "dbs/db/colls/c".into()),
                token,
                two_item_page_settings(),
                original.clone(),
                PlanOptions::default().with_query_plan_mode(QueryPlanMode::GatewayOnly),
            )
            .await
            .err()
            .expect("failed cursor must not be reused");
            assert!(
                error.to_string().contains("Feed cursor failed"),
                "{change}: {error}"
            );
        }
    }

    async fn fetch_feed_rows(
        driver: &Arc<CosmosDriver>,
        state: &Arc<Mutex<CursorState>>,
        request: &FeedRequest,
        token: Option<String>,
    ) -> (Option<Vec<serde_json::Value>>, Option<String>) {
        let mut options = two_item_page_settings();
        if let FeedRequest::Query(query) = request {
            if let Some(limit) = query.continuation_limit_kb.filter(|limit| *limit > 0) {
                options.custom_headers.insert(
                    HeaderName::from_static("x-ms-documentdb-responsecontinuationtokenlimitinkb"),
                    HeaderValue::from(limit.to_string()),
                );
            }
        }
        let (response, token, _) = fetch_next_page(
            driver.clone(),
            state.clone(),
            ("query-test".into(), "dbs/db/colls/c".into()),
            token,
            options,
            request.clone(),
            PlanOptions::default().with_query_plan_mode(QueryPlanMode::GatewayOnly),
        )
        .await
        .unwrap();
        let rows = response
            .unwrap()
            .map(|response| match response.body().clone() {
                azure_data_cosmos_driver::models::ResponseBody::Bytes(bytes) => {
                    let envelope: serde_json::Value = serde_json::from_slice(&bytes).unwrap();
                    envelope["Documents"].as_array().unwrap().clone()
                }
                body => body.into_items::<serde_json::Value>().unwrap(),
            });
        (rows, token)
    }

    /// Reads every remaining page of `request` on a new cursor and returns all
    /// rows.
    async fn drain_feed_rows(
        driver: &Arc<CosmosDriver>,
        request: &FeedRequest,
        mut token: Option<String>,
    ) -> Vec<serde_json::Value> {
        let state = Arc::new(Mutex::new(CursorState::default()));
        let mut all = Vec::new();
        for _ in 0..100 {
            let (rows, next) = fetch_feed_rows(driver, &state, request, token).await;
            token = next;
            match rows {
                Some(rows) => all.extend(rows),
                None => {
                    assert!(!state.lock().await.has_more);
                    return all;
                }
            }
        }
        panic!("query did not drain");
    }

    #[tokio::test]
    async fn container_read_refreshes_a_container_used_only_for_queries() {
        let (emulator, driver) = setup(1).await;
        let rows = drain_feed_rows(&driver, &query_request("SELECT * FROM c"), None).await;
        assert_eq!(rows.len(), 1);
        emulator
            .store()
            .create_container("db", "c", PartitionKeyDefinition::from("/new"));
        assert!(
            super::super::container_metadata::refresh_used_container(
                driver.clone(),
                "db".into(),
                "c".into(),
                "new-rid".into(),
                None,
                None,
            )
            .await
        );
        let container = driver
            .resolve_container("db", "c", Default::default())
            .await
            .unwrap();
        assert_eq!(container.partition_key_definition().paths(), &["/new"]);
    }

    #[tokio::test]
    async fn value_max_with_no_matches_returns_no_rows() {
        let (_, driver) = setup(3).await;
        let request = query_request("SELECT VALUE MAX(c.version) FROM c WHERE c.isComplete = true");
        let rows = drain_feed_rows(&driver, &request, None).await;
        assert!(rows.is_empty(), "{rows:?}");
    }

    #[tokio::test]
    async fn queries_retain_order_limits_parameters_and_every_continuation_token() {
        let (_emulator, driver) = setup(23).await;
        for sql in [
            "SELECT * FROM c",
            "SELECT c.id FROM c ORDER BY c.id",
            "SELECT TOP 7 c.id FROM c ORDER BY c.id DESC",
            "SELECT c.id FROM c ORDER BY c.id OFFSET 3 LIMIT 7",
        ] {
            let request = query_request(sql);
            let expected = drain_feed_rows(&driver, &request, None).await;
            assert_eq!(
                expected.len(),
                if sql.contains('7') { 7 } else { 23 },
                "{sql}"
            );
            if sql.contains("ORDER BY") {
                let mut ids: Vec<_> = (0..23).map(|i| i.to_string()).collect();
                ids.sort();
                if sql.contains("DESC") {
                    ids.reverse();
                }
                let offset = if sql.contains("OFFSET") { 3 } else { 0 };
                let count = if sql.contains('7') { 7 } else { 23 };
                assert_eq!(
                    expected,
                    ids.into_iter()
                        .skip(offset)
                        .take(count)
                        .map(|id| serde_json::json!({"id":id}))
                        .collect::<Vec<_>>(),
                    "{sql}"
                );
            }
            let state = Arc::new(Mutex::new(CursorState::default()));
            let mut all = Vec::new();
            let mut token = None;
            for _ in 0..100 {
                let (page, next) = fetch_feed_rows(&driver, &state, &request, token).await;
                token = next;
                let Some(page) = page else { break };
                all.extend(page);
                assert_eq!(
                    drain_feed_rows(&driver, &request, token.clone()).await,
                    expected[all.len()..],
                    "{sql}"
                );
            }
            assert_eq!(all, expected, "{sql}");
        }
        let mut request = query_request("SELECT * FROM c WHERE c.id = @id");
        if let FeedRequest::Query(ref mut query) = request {
            query.body = serde_json::to_vec(&serde_json::json!({
                "query": "SELECT * FROM c WHERE c.id = @id",
                "parameters": [{"name":"@id","value":"5"}]
            }))
            .unwrap();
        }
        let rows = drain_feed_rows(&driver, &request, None).await;
        assert_eq!(rows.len(), 1);
        assert_eq!(rows[0]["id"], "5");
    }

    #[tokio::test]
    async fn complete_key_query_preserves_service_token_and_resumes_with_size_limit() {
        let (_emulator, driver) = setup(0).await;
        let container = driver
            .resolve_container("db", "c", Default::default())
            .await
            .unwrap();
        for i in 0..7 {
            driver
                .execute_operation(
                    CosmosOperation::create_item(ItemReference::from_name(
                        &container,
                        PartitionKey::from("customer-501"),
                        i.to_string(),
                    ))
                    .with_body(
                        serde_json::to_vec(
                            &serde_json::json!({"id": i.to_string(), "pk": "customer-501"}),
                        )
                        .unwrap(),
                    ),
                    Default::default(),
                )
                .await
                .unwrap();
        }
        let request = FeedRequest::Query(QueryRequest {
            body: br#"{"query":"SELECT * FROM c ORDER BY c.id"}"#.to_vec(),
            partition_key: Some(PartitionKey::from("customer-501")),
            feed_range: None,
            allow_cross_partition: true,
            continuation_limit_kb: Some(1),
            max_buffered_query_window: None,
            full_text_score_scope: FullTextScoreScope::Global,
            max_item_count: None,
            hybrid_search_max_items: None,
            vector_search_max_items: None,
        });
        let mut options = two_item_page_settings();
        options.custom_headers.insert(
            HeaderName::from_static("x-ms-documentdb-responsecontinuationtokenlimitinkb"),
            HeaderValue::from_static("1"),
        );
        let state = Arc::new(Mutex::new(CursorState::default()));
        let (response, token, _) = fetch_next_page(
            driver.clone(),
            state.clone(),
            ("query-test".into(), "dbs/db/colls/c".into()),
            None,
            options,
            request.clone(),
            PlanOptions::default(),
        )
        .await
        .unwrap();
        let response = response.unwrap().unwrap();
        assert_eq!(token, response.headers().continuation);
        let token = token.unwrap();
        assert!(!token.starts_with("c1.") && !token.starts_with("c2."));
        assert!(token.len() <= 1024);
        let first = match response.body().clone() {
            azure_data_cosmos_driver::models::ResponseBody::Bytes(bytes) => {
                let envelope: serde_json::Value = serde_json::from_slice(&bytes).unwrap();
                envelope["Documents"].as_array().unwrap().clone()
            }
            body => body.into_items::<serde_json::Value>().unwrap(),
        };
        let remaining = drain_feed_rows(&driver, &request, Some(token)).await;
        let ids: Vec<_> = first
            .iter()
            .chain(&remaining)
            .map(|row| row["id"].as_str().unwrap())
            .collect();
        assert_eq!(ids, vec!["0", "1", "2", "3", "4", "5", "6"]);
    }
    #[tokio::test]
    async fn bounded_unordered_distinct_enumerates_without_a_resumable_token() {
        let (_emulator, driver) = setup(12).await;
        for limit in [12, 1000] {
            let request = query_request(&format!("SELECT DISTINCT TOP {limit} VALUE c.id FROM c"));
            let state = Arc::new(Mutex::new(CursorState::default()));
            let mut all = Vec::new();
            let mut token = None;
            for _ in 0..100 {
                let (page, next) = fetch_feed_rows(&driver, &state, &request, token).await;
                token = next;
                let Some(page) = page else { break };
                all.extend(page);
            }
            assert_eq!(all.len(), 12);
            let state = state.lock().await;
            assert!(state.continuation_unsupported);
            assert!(!state.has_more);
        }
    }

    #[tokio::test]
    async fn unbounded_unordered_distinct_preserves_driver_planning_error() {
        let (_emulator, driver) = setup(12).await;
        for query in [
            "SELECT DISTINCT VALUE c.id FROM c",
            "SELECT DISTINCT TOP 1001 VALUE c.id FROM c",
            "SELECT DISTINCT VALUE c.id FROM c OFFSET 1000 LIMIT 1",
        ] {
            let cursor = ItemFeedCursor::default();
            let (result, token, _) = fetch_next_page(
                driver.clone(),
                cursor.state.clone(),
                ("test".into(), "dbs/db/colls/c".into()),
                None,
                two_item_page_settings(),
                query_request(query),
                PlanOptions::default().with_query_plan_mode(QueryPlanMode::GatewayOnly),
            )
            .await
            .unwrap();
            assert_eq!(
                result.unwrap_err().status(),
                status_codes::CLIENT_BUFFERED_QUERY_REQUIRES_FINITE_WINDOW,
            );
            assert!(token.is_none());
            assert!(cursor.can_retry_setup());
        }
    }

    #[tokio::test]
    async fn hierarchical_prefix_query_only_returns_matching_logical_partitions() {
        let definition = serde_json::from_value(serde_json::json!({
            "paths": ["/tenant", "/pk"], "kind": "MultiHash", "version": 2
        }))
        .unwrap();
        let (_emulator, driver) = setup_with_definition(18, definition).await;
        let mut request = QueryRequest {
            body: br#"{"query":"SELECT * FROM c"}"#.to_vec(),
            partition_key: Some(partition_key_from_json(r#"["tenant-1"]"#).unwrap()),
            feed_range: None,
            allow_cross_partition: true,
            continuation_limit_kb: None,
            max_buffered_query_window: None,
            full_text_score_scope: FullTextScoreScope::Global,
            max_item_count: None,
            hybrid_search_max_items: None,
            vector_search_max_items: None,
        };
        let rows = drain_feed_rows(&driver, &FeedRequest::Query(request.clone()), None).await;
        assert_eq!(rows.len(), 9);
        assert!(rows.iter().all(|row| row["tenant"] == "tenant-1"));
        request.continuation_limit_kb = Some(1);
        let limited_rows =
            drain_feed_rows(&driver, &FeedRequest::Query(request.clone()), None).await;
        assert_eq!(limited_rows, rows);
        request.partition_key = Some(partition_key_from_json(r#"["tenant-1","key-5"]"#).unwrap());
        request.allow_cross_partition = false;
        let rows = drain_feed_rows(&driver, &FeedRequest::Query(request.clone()), None).await;
        assert_eq!(rows.len(), 1);
        assert_eq!(rows[0]["id"], "5");
        request.partition_key =
            Some(partition_key_from_json(r#"["tenant-1","key-5","extra"]"#).unwrap());
        let container = driver
            .resolve_container("db", "c", Default::default())
            .await
            .unwrap();
        let error = request.partition_key_error(&container).unwrap();
        assert_eq!(
            error.status(),
            status_codes::CLIENT_PARTITION_KEY_TOO_MANY_COMPONENTS
        );
        request.partition_key = Some(partition_key_from_json(r#"["tenant-1"]"#).unwrap());
        assert!(request.partition_key_error(&container).is_none());
    }
    #[tokio::test]
    async fn read_all_covers_three_partitions_without_continuation_tokens() {
        let (_emulator, driver) = setup(23).await;
        let state = Arc::new(Mutex::new(CursorState::default()));
        let mut token = None;
        let mut all = Vec::new();
        let mut pages = 0;
        let mut exhausted = false;
        for _ in 0..100 {
            let (page, next) = fetch_read_all_ids(&driver, &state, token).await;
            token = next;
            assert!(token.is_none());
            if let Some(page) = page {
                assert!(page.len() <= 2);
                all.extend(page);
                pages += 1;
            } else {
                exhausted = true;
                break;
            }
        }
        assert_eq!(all.len(), 23);
        assert_eq!(
            all.iter().cloned().collect::<BTreeSet<_>>(),
            (0..23).map(|i| i.to_string()).collect()
        );
        assert!(exhausted);
        assert!(pages > 3);
        assert!(!state.lock().await.has_more);
        assert!(state.lock().await.continuation_unsupported);
    }

    #[tokio::test]
    async fn customer_processing_time_does_not_expire_retained_plan() {
        let (_emulator, driver) = setup(12).await;
        let state = Arc::new(Mutex::new(CursorState::default()));
        let (first, token) = fetch_read_all_ids(&driver, &state, None).await;
        tokio::time::sleep(Duration::from_millis(1100)).await;
        let rest = drain_read_all_ids(&driver, &state, token).await;
        assert_eq!(first.unwrap().len() + rest.len(), 12);
    }

    #[tokio::test]
    async fn cursor_rejects_concurrent_use_and_cannot_skip_a_failed_page() {
        let (_emulator, driver) = setup(9).await;
        let state = Arc::new(Mutex::new(CursorState::default()));
        let guard = state.lock().await;
        assert!(fetch_next_read_all_page(
            driver.clone(),
            state.clone(),
            ("test".into(), "dbs/db/colls/c".into()),
            None,
            two_item_page_settings(),
        )
        .await
        .is_err());
        drop(guard);
        let (_first, token) = fetch_read_all_ids(&driver, &state, None).await;
        for client in ["other-client", "test"] {
            assert!(fetch_next_read_all_page(
                driver.clone(),
                state.clone(),
                (client.into(), "dbs/db/colls/c".into()),
                token.clone(),
                two_item_page_settings(),
            )
            .await
            .is_err());
        }
        assert!(token.is_none());
        let restarted = Arc::new(Mutex::new(CursorState::default()));
        assert_eq!(drain_read_all_ids(&driver, &restarted, None).await.len(), 9);
    }

    #[tokio::test]
    async fn empty_read_all_finishes_without_a_continuation_token() {
        let (_emulator, driver) = setup(0).await;
        let empty = Arc::new(Mutex::new(CursorState::default()));
        assert!(drain_read_all_ids(&driver, &empty, None).await.is_empty());
        assert!(!empty.lock().await.has_more);
        assert!(empty.lock().await.continuation_unsupported);
    }

    #[tokio::test]
    async fn read_all_partition_split_preserves_remaining_rows() {
        let (emulator, driver) = setup(31).await;
        let state = Arc::new(Mutex::new(CursorState::default()));
        let (first, token) = fetch_read_all_ids(&driver, &state, None).await;
        emulator
            .store()
            .split_partition("db", "c", 0, Duration::ZERO);
        emulator.store().drain_pending_control_plane().await;
        assert_eq!(
            emulator.store().child_partition_ids("db", "c", &[0]).len(),
            2
        );
        assert!(token.is_none());
        let rest = drain_read_all_ids(&driver, &state, token).await;
        let all: Vec<_> = first.unwrap().into_iter().chain(rest).collect();
        assert_eq!(all.len(), 31);
        assert_eq!(
            all.into_iter().collect::<BTreeSet<_>>(),
            (0..31).map(|i| i.to_string()).collect()
        );
    }
}
