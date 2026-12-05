// Copyright (c) Microsoft Corporation. All rights reserved.
// Licensed under the MIT License.

//! Paged reads that keep their plan between pages: item queries,
//! `read_items`, `read_all_items` and change feed.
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
        ChangeFeedStartFrom, ContainerReference, ContinuationToken, CosmosOperation,
        CosmosResponse, FeedRange, MaxItemCountHint, PartitionKey, ResponseBody,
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

#[cfg(any(test, feature = "test-probes"))]
use super::diagnostics::OPERATION_COUNT;
#[cfg(test)]
use super::partition_key_input::partition_key_from_json;
use super::partition_key_input::{BindingPartitionKey, QueryTarget};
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
    /// `read_items`: the listed `(partition key, item ID)` pairs.
    ReadMany(Vec<(PartitionKey, String)>),
    /// `query_items_change_feed`.
    ChangeFeed(ChangeFeedRequest),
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

/// True for a continuation token produced by this SDK's plans.
fn is_sdk_continuation_token(token: &str) -> bool {
    token.starts_with("c1.") || token.starts_with("c2.")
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

/// The inputs of a change-feed call. The Python part of the SDK sends them as
/// JSON in the request body.
#[derive(Clone, Deserialize, PartialEq)]
#[serde(deny_unknown_fields)]
struct ChangeFeedRequest {
    mode: String,
    start: String,
    #[serde(skip)]
    partition_key: Option<PartitionKey>,
    feed_range: Option<(String, String)>,
    range_id: Option<String>,
}

impl ChangeFeedRequest {
    /// When the call gave a partition key range ID, replaces it with that
    /// range's start and end. If the ID is not found, the partition list is
    /// refreshed once and checked again. The outer `Err` is a Python error;
    /// the inner `Err` is an error from the service backend.
    async fn resolve_range_id(
        &mut self,
        driver: &CosmosDriver,
        container: &ContainerReference,
    ) -> PyResult<Result<(), CosmosError>> {
        let Some(id) = &self.range_id else {
            return Ok(Ok(()));
        };
        if id.is_empty()
            || self.mode != "LatestVersion"
            || self.partition_key.is_some()
            || self.feed_range.is_some()
        {
            return Err(PyValueError::new_err(
                "partition_key_range_id requires LatestVersion and cannot be combined with another scope.",
            ));
        }
        for refresh in [false, true] {
            let ranges = match driver
                .resolve_all_partition_key_ranges(container, refresh)
                .await
            {
                Ok(Some(ranges)) => ranges,
                Ok(None) => {
                    return Err(PyRuntimeError::new_err(
                        "Could not resolve the change-feed partition map",
                    ))
                }
                Err(error) => return Ok(Err(error)),
            };
            if let Some(range) = ranges.iter().find(|range| &range.id == id) {
                self.feed_range =
                    Some((range.min_inclusive.to_hex(), range.max_exclusive.to_hex()));
                return Ok(Ok(()));
            }
        }
        Err(PyValueError::new_err(
            "partition_key_range_id does not match any current partition range.",
        ))
    }

    /// Finds how many partitions this change feed covers. The outer `Err` is a
    /// Python error; the inner `Err` is an error from the service backend.
    async fn scope_width(
        &self,
        driver: &CosmosDriver,
        container: &ContainerReference,
    ) -> PyResult<Result<Option<usize>, CosmosError>> {
        if let Some(key) = &self.partition_key {
            return Ok(driver
                .resolve_partition_key_ranges_for_key(container, key, false)
                .await
                .map(|ranges| ranges.map(|ranges| ranges.len())));
        }
        let scope = match &self.feed_range {
            Some((min, max)) => feed_range_from_bounds(min, max)?,
            None => FeedRange::full(),
        };
        Ok(count_overlapping_ranges(driver, container, &scope).await)
    }

    /// Accepts a change feed that covers exactly one partition.
    fn validate_width(width: Option<usize>) -> PyResult<()> {
        match width {
            Some(1) => Ok(()),
            None | Some(0) => Err(PyRuntimeError::new_err(
                "Could not resolve the change-feed scope",
            )),
            Some(_) => Err(PyValueError::new_err(
                "The SDK does not support multi-partition change-feed scopes yet. \
                 Use a single-partition scope.",
            )),
        }
    }

    /// Builds the change-feed operation for `container`.
    fn operation(&self, container: ContainerReference) -> PyResult<CosmosOperation> {
        let range = scope_feed_range(&self.partition_key, &self.feed_range, &container)?;
        let operation = match self.mode.as_str() {
            "LatestVersion" => CosmosOperation::change_feed(container, Some(range)),
            "AllVersionsAndDeletes" => {
                CosmosOperation::change_feed_all_versions_and_deletes(container, Some(range))
            }
            _ => return Err(PyValueError::new_err("Invalid change-feed mode")),
        };
        let start = match self.start.as_str() {
            "Now" => ChangeFeedStartFrom::Now,
            "Beginning" => ChangeFeedStartFrom::Beginning,
            timestamp => serde_json::from_value(
                serde_json::json!({"kind":"point_in_time","value":timestamp}),
            )
            .map_err(|error| {
                PyValueError::new_err(format!("Invalid change-feed start time: {error}"))
            })?,
        };
        Ok(operation.with_change_feed_start(start))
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

/// Fetches the next page for a cursor. The steps are:
///
/// 1. Reject a change-feed token not produced by this SDK.
/// 2. Take the cursor's state. A second fetch running at the same time fails.
/// 3. On the first page, find the container and build the plan. For queries
///    this includes the cross-partition, vector search and hybrid search
///    checks. On later pages, check that the call matches the kept plan.
/// 4. Run the next part of the plan.
/// 5. Work out the continuation token and whether more pages follow, and save
///    them in the cursor.
///
/// Python errors (bad input, failed cursor) are returned as `Err`. Errors from
/// the service backend are returned inside the `PageResult`.
async fn fetch_next_page(
    driver: Arc<CosmosDriver>,
    state: Arc<Mutex<CursorState>>,
    identity: (String, String),
    continuation: Option<String>,
    mut modifiers: RequestHeadersAndOptions,
    mut request: FeedRequest,
    plan_options: PlanOptions,
) -> PyResult<PageResult> {
    if matches!(&request, FeedRequest::ChangeFeed(_))
        && continuation
            .as_ref()
            .is_some_and(|token| !is_sdk_continuation_token(token))
    {
        return Err(PyValueError::new_err(
            "This continuation token is not supported. Use a token returned by the change feed.",
        ));
    }
    let mut state = state
        .try_lock()
        .map_err(|_| PyRuntimeError::new_err("Concurrent use of a retained feed cursor"))?;
    // Take ownership before awaiting. A cancelled/failed fetch must not leave a
    // partly advanced plan available for another fetch to skip undelivered rows.
    let progress = state.progress.take();
    // Successful resolution and planning do not return diagnostics through this
    // path, so the first execution cannot describe the complete fetch.
    // Change-feed scope checks also omit diagnostics on later fetches.
    let diagnostics_complete =
        progress.is_some() && !matches!(&request, FeedRequest::ChangeFeed(_));
    if state.started && progress.is_none() {
        return Err(PyRuntimeError::new_err(if state.continuation_unsupported {
            "Feed cursor failed; start a new operation from the beginning"
        } else {
            "Feed cursor failed; resume using the last delivered continuation token"
        }));
    }
    if !matches!(&request, FeedRequest::ChangeFeed(_)) {
        modifiers
            .custom_headers
            .retain(|name, _| name.as_str() != "x-ms-continuation");
    }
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
            Ok(container) => container,
            Err(error) => return Ok((Err(error), None, false)),
        }
    };
    if let FeedRequest::ChangeFeed(request) = &mut request {
        if let Err(error) = request.resolve_range_id(&driver, &container).await? {
            return Ok((Err(error), None, false));
        }
    }
    let mut progress = if let Some(progress) = progress {
        if progress.request != request {
            return Err(PyValueError::new_err(
                "Feed cursor does not match the client, container, query, scope, or continuation",
            ));
        }
        progress
    } else {
        if let FeedRequest::ChangeFeed(request) = &request {
            let width = match request.scope_width(&driver, &container).await? {
                Ok(width) => width,
                Err(error) => return Ok((Err(error), None, false)),
            };
            ChangeFeedRequest::validate_width(width)?;
        }
        let mut operation = match &request {
            FeedRequest::ChangeFeed(request) => request.operation(container.clone())?,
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
            FeedRequest::ReadMany(items) => {
                let width = container.partition_key_definition().paths().len();
                if items.iter().any(|(key, _)| key.len() != width) {
                    return Err(PyValueError::new_err(
                        "read_items requires every component of the container's partition key",
                    ));
                }
                CosmosOperation::read_many(
                    container.clone(),
                    azure_data_cosmos_driver::read_many::ItemScope::Items(items.clone()),
                )
            }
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
        let plan_options = match &request {
            // The SDK does not limit how many partitions one read may cover.
            FeedRequest::ReadAll | FeedRequest::ReadMany(_) => {
                plan_options.with_max_fan_out(u32::MAX)
            }
            FeedRequest::Query(query) => {
                // The SDK does not limit how many partitions one query may cover.
                plan_options
                    .with_max_fan_out(u32::MAX)
                    .with_full_text_score_scope(query.full_text_score_scope)
            }
            _ => plan_options,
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
    if matches!(
        progress.request,
        FeedRequest::ReadAll | FeedRequest::ReadMany(_)
    ) {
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
    // Split recovery may expand a previously safe scope. Do not publish a
    // continuation token or an empty poll covering only one of its children.
    if let FeedRequest::ChangeFeed(request) = &progress.request {
        let width = match request.scope_width(&driver, &progress.container).await? {
            Ok(width) => width,
            Err(error) => return Ok((Err(error), None, false)),
        };
        ChangeFeedRequest::validate_width(width)?;
    }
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
    let key = match scope.into_query_target()? {
        QueryTarget::CrossPartition => None,
        QueryTarget::Partition(key) => Some(key),
    };
    if op == "read_all_items" {
        if key.is_some() {
            return Err(PyValueError::new_err(
                "read_all_items cursor requires whole-container scope",
            ));
        }
        return Ok(FeedRequest::ReadAll);
    }
    if op == "read_items" {
        if key.is_some() {
            return Err(PyValueError::new_err(
                "read_items requires explicit item selections, not a query partition scope",
            ));
        }
        let inputs = prepared.getattr("read_many_items")?;
        let inputs = inputs.downcast::<PyTuple>()?;
        let mut items = Vec::with_capacity(inputs.len());
        for input in inputs.iter() {
            let key = super::partition_key_input::extract_partition_key(&input)?
                .into_item_key()?
                .ok_or_else(|| {
                    PyValueError::new_err("read_items requires an explicit partition key")
                })?;
            let id: String = input.getattr("item_id")?.extract()?;
            if id.is_empty() {
                return Err(PyValueError::new_err(
                    "read_items requires a nonempty item ID",
                ));
            }
            items.push((key, id));
        }
        return Ok(FeedRequest::ReadMany(items));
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
    match op.as_str() {
        "query_items_change_feed" => {
            serde_json::from_slice::<ChangeFeedRequest>(&body).map(|mut request| {
                request.partition_key = key;
                FeedRequest::ChangeFeed(request)
            })
        }
        _ => return Err(PyValueError::new_err("Unsupported retained feed operation")),
    }
    .map_err(|error| PyValueError::new_err(format!("Invalid retained feed request: {error}")))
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
    let (link, scope, mut modifiers) = extract_item_operation_inputs(prepared)?;
    let continuation: Option<String> = prepared
        .getattr("settings")?
        .getattr("query")?
        .getattr("continuation")?
        .extract()?;
    let op: String = prepared.getattr("op")?.extract()?;
    if op == "query_items_change_feed" {
        // The change-feed position is kept in the plan, not in the continuation
        // setting. Drop the header built from that setting and keep only an
        // `x-ms-continuation` header the customer app set by hand.
        let name = azure_core::http::headers::HeaderName::from_static("x-ms-continuation");
        modifiers.custom_headers.remove(&name);
        for pair in prepared.getattr("headers")?.call_method0("items")?.iter()? {
            let (key, value) = pair?.extract::<(String, String)>()?;
            if key.eq_ignore_ascii_case("x-ms-continuation") {
                modifiers.custom_headers.insert(
                    name.clone(),
                    azure_core::http::headers::HeaderValue::from(value),
                );
            }
        }
    }
    if matches!(op.as_str(), "read_items" | "read_all_items") && continuation.is_some() {
        return Err(PyValueError::new_err(format!(
            "{op} does not support continuation tokens; continue the live iterator",
        )));
    }
    if !matches!(op.as_str(), "query_items" | "query_items_change_feed")
        && continuation
            .as_ref()
            .is_some_and(|token| !is_sdk_continuation_token(token))
    {
        return Err(PyValueError::new_err(format!(
            "{op} only accepts continuation tokens returned by this SDK",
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
    #[cfg(any(test, feature = "test-probes"))]
    OPERATION_COUNT.fetch_add(1, std::sync::atomic::Ordering::Relaxed);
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
        Method, Request, Url,
    };
    use azure_data_cosmos_driver::{
        fault_injection::{
            CustomResponseBuilder, FaultInjectionConditionBuilder, FaultInjectionResultBuilder,
            FaultInjectionRule, FaultInjectionRuleBuilder,
        },
        in_memory_emulator::{
            ContainerConfig, InMemoryEmulatorHttpClient, RequestObserver, VirtualAccountConfig,
            VirtualRegion,
        },
        models::{AccountReference, ItemReference, PartitionKey, PartitionKeyDefinition},
        options::{DriverOptions, EndToEndOperationLatencyPolicy, QueryPlanMode, Region},
    };
    use std::{
        borrow::Cow,
        collections::{BTreeSet, HashMap},
        time::Duration,
    };

    #[test]
    fn cross_partition_disabled_error_preserves_python_contract() {
        crate::test_support::prepare_python();
        let error = cross_partition_disabled_error();
        Python::with_gil(|py| {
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
        setup_with_fault_rules(count, definition, Vec::new()).await
    }

    /// Like `setup_with_definition`, with fault injection rules.
    async fn setup_with_fault_rules(
        count: usize,
        definition: PartitionKeyDefinition,
        rules: Vec<Arc<FaultInjectionRule>>,
    ) -> (Arc<InMemoryEmulatorHttpClient>, Arc<CosmosDriver>) {
        setup_with_partition_count(count, definition, rules, 3).await
    }

    /// Builds the emulator with containers `c` and `other`, adds `count` items
    /// to `c`, and returns the emulator and driver. For a two-part partition
    /// key, items are spread over two tenants.
    async fn setup_with_partition_count(
        count: usize,
        definition: PartitionKeyDefinition,
        rules: Vec<Arc<FaultInjectionRule>>,
        partition_count: u32,
    ) -> (Arc<InMemoryEmulatorHttpClient>, Arc<CosmosDriver>) {
        crate::test_support::prepare_python();
        let url = Url::parse("https://read-all.emulator.local").unwrap();
        let config =
            VirtualAccountConfig::new(vec![VirtualRegion::new("East US", url.clone())]).unwrap();
        let emulator = Arc::new(InMemoryEmulatorHttpClient::new(config));
        emulator.store().create_database("db");
        for name in ["c", "other"] {
            emulator.store().create_container_with_config(
                "db",
                name,
                definition.clone(),
                ContainerConfig::new()
                    .with_partition_count(partition_count)
                    .build()
                    .unwrap(),
            );
        }
        let runtime = emulator.runtime_builder().build().await.unwrap();
        let account = AccountReference::with_account_key(url, "ZW11bGF0b3Ita2V5");
        let driver = runtime
            .create_driver(
                DriverOptions::builder(account)
                    .with_partition_failover_options(
                        crate::runtime::partition_failover_options().unwrap(),
                    )
                    .with_fault_injection_rules(rules)
                    .unwrap()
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
    async fn retained_reads_preserve_consistency_choices_across_pages() {
        use azure_data_cosmos_driver::{
            in_memory_emulator::ConsistencyLevel,
            options::{OperationOptionsBuilder, ReadConsistencyStrategy},
        };
        use pyo3::types::PyDict;

        #[derive(Debug, Default)]
        struct Requests(std::sync::Mutex<Vec<(Option<String>, bool)>>);
        impl RequestObserver for Requests {
            fn on_request(&self, request: &Request) {
                if request
                    .url()
                    .path()
                    .trim_end_matches('/')
                    .ends_with("/docs")
                    && request
                        .headers()
                        .get_optional_str(&HeaderName::from_static(
                            "x-ms-cosmos-is-query-plan-request",
                        ))
                        .is_none()
                {
                    assert!(request
                        .headers()
                        .get_optional_str(&HeaderName::from_static("x-ms-consistency-level"),)
                        .is_none());
                    self.0.lock().unwrap().push((
                        request
                            .headers()
                            .get_optional_str(&HeaderName::from_static(
                                "x-ms-cosmos-read-consistency-strategy",
                            ))
                            .map(str::to_owned),
                        request
                            .headers()
                            .get_optional_str(&HeaderName::from_static("x-ms-session-token"))
                            .is_some(),
                    ));
                }
            }
        }

        crate::test_support::prepare_python();
        for client_strategy in [None, Some(ReadConsistencyStrategy::Session)] {
            let url = Url::parse("https://feed-consistency.emulator.local").unwrap();
            let observed = Arc::new(Requests::default());
            let emulator = Arc::new(
                InMemoryEmulatorHttpClient::new(
                    VirtualAccountConfig::new(vec![VirtualRegion::new("East US", url.clone())])
                        .unwrap()
                        .with_consistency(ConsistencyLevel::Session),
                )
                .with_request_observer(observed.clone()),
            );
            emulator.store().create_database("db");
            emulator.store().create_container_with_config(
                "db",
                "c",
                PartitionKeyDefinition::from("/pk"),
                ContainerConfig::new()
                    .with_partition_count(1)
                    .build()
                    .unwrap(),
            );
            let runtime = emulator.runtime_builder().build().await.unwrap();
            let mut defaults = OperationOptionsBuilder::new().build();
            defaults.read_consistency_strategy = client_strategy;
            let driver = runtime
                .create_driver(
                    DriverOptions::builder(AccountReference::with_account_key(
                        url,
                        "ZW11bGF0b3Ita2V5",
                    ))
                    .with_operation_options(defaults)
                    .build(),
                )
                .await
                .unwrap();
            let container = driver
                .resolve_container("db", "c", Default::default())
                .await
                .unwrap();
            for id in ["0", "1", "2"] {
                driver
                    .execute_singleton_operation(
                        CosmosOperation::create_item(ItemReference::from_name(
                            &container,
                            PartitionKey::from("A"),
                            id,
                        ))
                        .with_body(
                            serde_json::to_vec(&serde_json::json!({"id": id, "pk": "A"})).unwrap(),
                        ),
                        Default::default(),
                    )
                    .await
                    .unwrap();
            }
            for operation in [
                "query_items",
                "read_items",
                "read_all_items",
                "query_items_change_feed",
            ] {
                for strategy in [None, Some("Default"), Some("Eventual"), Some("Session")] {
                    observed.0.lock().unwrap().clear();
                    let request = match operation {
                        "query_items" => query_request("SELECT * FROM c"),
                        "read_items" => FeedRequest::ReadMany(
                            ["0", "1", "2"]
                                .into_iter()
                                .map(|id| (PartitionKey::from("A"), id.to_owned()))
                                .collect(),
                        ),
                        "read_all_items" => FeedRequest::ReadAll,
                        _ => {
                            let mut change = change_request("LatestVersion", "Beginning");
                            change.partition_key = Some(PartitionKey::from("A"));
                            FeedRequest::ChangeFeed(change)
                        }
                    };
                    let state = Arc::new(Mutex::new(CursorState::default()));
                    let mut continuation = None;
                    let mut finished = false;
                    for _ in 0..10 {
                        let settings = Python::with_gil(|py| {
                            let fields = PyDict::new_bound(py);
                            fields.set_item("protocol_version", 4).unwrap();
                            fields.set_item("op", operation).unwrap();
                            fields.set_item("headers", PyDict::new_bound(py)).unwrap();
                            let settings = super::super::settings::test_settings(py);
                            settings
                                .setattr("read_consistency_strategy", strategy)
                                .unwrap();
                            settings
                                .getattr("query")
                                .unwrap()
                                .setattr("max_item_count", 1)
                                .unwrap();
                            fields.set_item("settings", settings).unwrap();
                            let prepared = py
                                .import_bound("types")
                                .unwrap()
                                .getattr("SimpleNamespace")
                                .unwrap()
                                .call((), Some(&fields))
                                .unwrap();
                            super::super::settings::extract_settings(&prepared).unwrap()
                        });
                        let result = fetch_next_page(
                            driver.clone(),
                            state.clone(),
                            ("test".into(), "dbs/db/colls/c".into()),
                            continuation,
                            settings,
                            request.clone(),
                            PlanOptions::default().with_query_plan_mode(QueryPlanMode::GatewayOnly),
                        )
                        .await
                        .unwrap();
                        continuation = result.1;
                        match result.0.unwrap() {
                            None => {
                                finished = true;
                                break;
                            }
                            Some(response)
                                if response.status().status_code()
                                    == azure_core::http::StatusCode::NotModified =>
                            {
                                finished = true;
                                break;
                            }
                            Some(_) => {}
                        }
                    }
                    assert!(finished, "{operation}: {strategy:?}");
                    let requests = observed.0.lock().unwrap();
                    assert!(!requests.is_empty(), "{operation}");
                    let expected = strategy
                        .or(client_strategy.map(|s| s.as_str()))
                        .filter(|s| *s != "Default");
                    for (observed_strategy, has_token) in requests.iter() {
                        assert_eq!(
                            observed_strategy.as_deref(),
                            expected,
                            "{operation}: {strategy:?}"
                        );
                        if strategy == Some("Eventual") {
                            assert!(
                                !has_token,
                                "{operation}: Eventual must not select a cached session token"
                            );
                        }
                    }
                }
            }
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
    async fn retained_fetch_attempt_envelope_preserves_errors() {
        let (_emulator, driver) = setup(1).await;
        let first = fetch_next_read_all_page(
            driver,
            ItemFeedCursor::default().state,
            ("test".into(), "dbs/db/colls/c".into()),
            None,
            two_item_page_settings(),
        )
        .await
        .unwrap();
        let diagnostics = first.0.unwrap().unwrap().diagnostics();
        Python::with_gil(|py| {
            for status in [
                status_codes::CLIENT_UNSUPPORTED_QUERY_FEATURE,
                azure_data_cosmos_driver::error::CosmosStatus::new(
                    azure_core::http::StatusCode::RequestTimeout,
                ),
                azure_data_cosmos_driver::error::CosmosStatus::new(
                    azure_core::http::StatusCode::RequestTimeout,
                )
                .with_sub_status(status_codes::substatus::CLIENT_OPERATION_TIMEOUT.value()),
            ] {
                for complete in [false, true] {
                    for include_diagnostics in [false, true] {
                        let mut builder = CosmosError::builder().with_status(status);
                        if include_diagnostics {
                            builder = builder.with_diagnostics(diagnostics.clone());
                        }
                        let error = builder.build();
                        let ordinary = finish_page(py, (Err(error.clone()), None, complete), false)
                            .unwrap_err();
                        let recorded =
                            finish_page(py, (Err(error), None, complete), true).unwrap_err();
                        assert!(ordinary.get_type_bound(py).is(&recorded.get_type_bound(py)));
                        assert_eq!(ordinary.to_string(), recorded.to_string());
                        let payload = recorded.value_bound(py).getattr("_cosmos_attempt_payload");
                        if include_diagnostics {
                            let payload = payload.unwrap();
                            assert_eq!(
                                payload
                                    .get_item("request_count")
                                    .unwrap()
                                    .extract::<usize>()
                                    .unwrap(),
                                diagnostics.request_count()
                            );
                            if !complete {
                                assert!(!payload
                                    .get_item("complete")
                                    .unwrap()
                                    .extract::<bool>()
                                    .unwrap());
                            }
                        } else {
                            assert!(payload.is_err());
                        }
                    }
                }
            }
        });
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

    /// Builds an empty emulator with one fault rule: requests of `operation`
    /// type fail with status 400 after `delay`. The rule is turned on only
    /// after setup finishes.
    async fn setup_fault(
        operation: &str,
        delay: Duration,
    ) -> (Arc<CosmosDriver>, Arc<FaultInjectionRule>) {
        let rule = Arc::new(
            FaultInjectionRuleBuilder::new(
                "cursor-phase",
                FaultInjectionResultBuilder::new()
                    .with_custom_response(
                        CustomResponseBuilder::new(azure_core::http::StatusCode::BadRequest)
                            .build(),
                    )
                    .with_delay(delay)
                    .build(),
            )
            .with_condition(
                FaultInjectionConditionBuilder::new()
                    .with_operation_type(operation.parse().unwrap())
                    .build(),
            )
            .build(),
        );
        rule.disable();
        let (_emulator, driver) = setup_with_fault_rules(
            0,
            PartitionKeyDefinition::new(vec![Cow::Borrowed("/pk")]),
            vec![rule.clone()],
        )
        .await;
        rule.enable();
        (driver, rule)
    }

    #[tokio::test]
    async fn setup_errors_can_retry_but_execution_errors_invalidate() {
        for operation in ["MetadataReadContainer", "QueryItem"] {
            let (driver, rule) = setup_fault(operation, Duration::ZERO).await;
            let cursor = ItemFeedCursor::default();
            let identity = ("test".into(), "dbs/db/colls/other".into());
            let (result, token, complete) = fetch_next_read_all_page(
                driver.clone(),
                cursor.state.clone(),
                identity.clone(),
                None,
                two_item_page_settings(),
            )
            .await
            .unwrap();
            assert!(result.is_err(), "{operation}");
            assert!(!complete, "{operation}");
            assert!(token.is_none(), "{operation}");
            assert!(rule.hit_count() > 0, "{operation}");
            let setup_failed = operation != "QueryItem";
            assert_eq!(cursor.can_retry_setup(), setup_failed, "{operation}");
            {
                let state = cursor.state.lock().await;
                assert_eq!(state.started, !setup_failed, "{operation}");
                assert!(state.progress.is_none(), "{operation}");
            }
            rule.disable();
            let retry = fetch_next_read_all_page(
                driver,
                cursor.state.clone(),
                identity,
                None,
                two_item_page_settings(),
            )
            .await;
            if setup_failed {
                assert!(retry.unwrap().0.is_ok(), "{operation}");
                assert!(!cursor.can_retry_setup(), "{operation}");
            } else {
                let error = retry.err().expect("execution failure must remain terminal");
                assert!(error
                    .to_string()
                    .contains("Feed cursor failed; start a new operation from the beginning"));
            }
        }
    }

    #[tokio::test]
    async fn cancellation_before_execution_does_not_start_cursor() {
        for operation in ["MetadataReadContainer", "QueryItem"] {
            let (driver, rule) = setup_fault(operation, Duration::from_secs(60)).await;
            let cursor = ItemFeedCursor::default();
            let mut options = two_item_page_settings();
            options.configured_driver_timeout_policy = None;
            let fetch = tokio::spawn(fetch_next_read_all_page(
                driver.clone(),
                cursor.state.clone(),
                ("test".into(), "dbs/db/colls/other".into()),
                None,
                options,
            ));
            tokio::time::timeout(Duration::from_secs(5), async {
                while rule.hit_count() == 0 {
                    tokio::task::yield_now().await;
                }
            })
            .await
            .expect("fetch did not reach the injected delay");
            assert!(!cursor.can_retry_setup());
            fetch.abort();
            assert!(fetch.await.unwrap_err().is_cancelled());
            let setup_cancelled = operation != "QueryItem";
            assert_eq!(cursor.can_retry_setup(), setup_cancelled, "{operation}");
            assert_eq!(cursor.state.lock().await.started, !setup_cancelled);
            rule.disable();
            let retry = fetch_next_read_all_page(
                driver,
                cursor.state.clone(),
                ("test".into(), "dbs/db/colls/other".into()),
                None,
                two_item_page_settings(),
            )
            .await;
            if setup_cancelled {
                assert!(retry.unwrap().0.is_ok(), "{operation}");
            } else {
                assert!(retry
                    .err()
                    .unwrap()
                    .to_string()
                    .contains("Feed cursor failed"));
            }
        }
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

    /// A change-feed request over the whole container.
    fn change_request(mode: &str, start: &str) -> ChangeFeedRequest {
        ChangeFeedRequest {
            mode: mode.into(),
            start: start.into(),
            partition_key: None,
            feed_range: None,
            range_id: None,
        }
    }

    #[tokio::test]
    async fn change_feed_token_resumes_after_new_writes() {
        let options = PlanOptions::default().with_query_plan_mode(QueryPlanMode::GatewayOnly);
        for (index, (mode, start)) in [
            ("LatestVersion", "Beginning"),
            ("LatestVersion", "Now"),
            ("LatestVersion", "2020-01-01T00:00:00.123+00:00"),
            ("AllVersionsAndDeletes", "Now"),
        ]
        .into_iter()
        .enumerate()
        {
            let (_emulator, driver) = setup(0).await;
            let container = driver
                .resolve_container("db", "c", Default::default())
                .await
                .unwrap();
            let mut request = change_request(mode, start);
            request.partition_key = Some(PartitionKey::from("key-0"));
            let first = fetch_next_page(
                driver.clone(),
                Arc::new(Mutex::new(CursorState::default())),
                ("test".into(), "dbs/db/colls/c".into()),
                None,
                two_item_page_settings(),
                FeedRequest::ChangeFeed(request.clone()),
                options.clone(),
            )
            .await
            .unwrap();
            let token = first.1.unwrap();
            let id = format!("new-{index}");
            driver
                .execute_operation(
                    CosmosOperation::create_item(ItemReference::from_name(
                        &container,
                        PartitionKey::from("key-0"),
                        id.clone(),
                    ))
                    .with_body(
                        serde_json::to_vec(&serde_json::json!({"id": id, "pk": "key-0"})).unwrap(),
                    ),
                    Default::default(),
                )
                .await
                .unwrap();
            let result = fetch_next_page(
                driver.clone(),
                Arc::new(Mutex::new(CursorState::default())),
                ("test".into(), "dbs/db/colls/c".into()),
                Some(token),
                two_item_page_settings(),
                FeedRequest::ChangeFeed(request),
                options.clone(),
            )
            .await
            .unwrap();
            let response = result.0.unwrap().unwrap();
            let ResponseBody::Bytes(body) = response.body() else {
                panic!("expected change-feed body")
            };
            let documents =
                serde_json::from_slice::<serde_json::Value>(body).unwrap()["Documents"].clone();
            let documents = documents.as_array().unwrap();
            assert_eq!(documents.len(), 1, "{mode} {start}");
            assert_eq!(documents[0]["current"]["id"], id);
            assert!(result.1.as_ref().unwrap().starts_with("c2."));
        }
    }

    #[tokio::test]
    async fn change_feed_tokens_not_from_this_sdk_are_rejected_before_setup() {
        crate::test_support::prepare_python();
        let (_emulator, driver) = setup(0).await;
        let old_format_token = azure_core::base64::encode(
            br#"{"v":"v2","mode":"LatestVersion","continuation":{"v":"v2"}}"#,
        );
        for mode in ["LatestVersion", "AllVersionsAndDeletes"] {
            for token in ["42", "\"42\"", old_format_token.as_str(), "cf1.legacy"] {
                let state = Arc::new(Mutex::new(CursorState::default()));
                let error = fetch_next_page(
                    driver.clone(),
                    state.clone(),
                    ("test".into(), "dbs/missing/colls/missing".into()),
                    Some(token.to_owned()),
                    two_item_page_settings(),
                    FeedRequest::ChangeFeed(change_request(mode, "Now")),
                    PlanOptions::default(),
                )
                .await
                .unwrap_err();
                Python::with_gil(|py| {
                    assert!(error.is_instance_of::<PyValueError>(py), "{token}");
                });
                assert!(error
                    .to_string()
                    .contains("Use a token returned by the change feed"));
                assert!(!state.lock().await.started);
            }
        }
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

    #[tokio::test]
    async fn queries_and_read_all_cover_more_than_one_hundred_partitions() {
        let expected: BTreeSet<_> = (0..150).map(|i| i.to_string()).collect();
        for partition_count in [100, 101, 150] {
            let (_emulator, driver) = setup_with_partition_count(
                expected.len(),
                PartitionKeyDefinition::new(vec![Cow::Borrowed("/pk")]),
                Vec::new(),
                partition_count,
            )
            .await;
            let container = driver
                .resolve_container("db", "c", Default::default())
                .await
                .unwrap();
            let ranges = driver
                .resolve_all_partition_key_ranges(&container, false)
                .await
                .unwrap()
                .unwrap();
            assert_eq!(ranges.len(), partition_count as usize);
            let plan_options =
                PlanOptions::default().with_query_plan_mode(QueryPlanMode::GatewayOnly);
            let direct = driver
                .plan_operation(
                    CosmosOperation::query_items(container, Some(FeedRange::full()))
                        .with_body(br#"{"query":"SELECT * FROM c"}"#.to_vec()),
                    &Default::default(),
                    None,
                    &plan_options,
                )
                .await;
            if partition_count == 100 {
                assert!(direct.is_ok());
            } else {
                assert_eq!(
                    direct
                        .err()
                        .expect("driver default must retain its cap")
                        .status(),
                    status_codes::CLIENT_CROSS_PARTITION_FAN_OUT_EXCEEDED,
                );
            }

            let state = Arc::new(Mutex::new(CursorState::default()));
            let mut ids = Vec::new();
            let mut exhausted = false;
            for _ in 0..partition_count as usize + expected.len() + 1 {
                let (rows, token) = fetch_read_all_ids(&driver, &state, None).await;
                assert!(token.is_none());
                let Some(rows) = rows else {
                    exhausted = true;
                    break;
                };
                ids.extend(rows);
            }
            assert!(
                exhausted,
                "read-all did not finish across {partition_count} partitions"
            );
            assert_eq!(ids.len(), expected.len());
            assert_eq!(ids.into_iter().collect::<BTreeSet<_>>(), expected);

            for explicit_range in [false, true] {
                let mut request = query_request("SELECT * FROM c");
                if let FeedRequest::Query(ref mut query) = request {
                    if explicit_range {
                        query.feed_range = Some(("".into(), "FF".into()));
                    }
                }
                let mut state = Arc::new(Mutex::new(CursorState::default()));
                let mut token = None;
                let mut ids = Vec::new();
                let mut responses = 0;
                let mut exhausted = false;
                for _ in 0..partition_count as usize + expected.len() + 1 {
                    let (rows, next) = fetch_feed_rows(&driver, &state, &request, token).await;
                    token = next;
                    let Some(rows) = rows else {
                        exhausted = true;
                        assert!(!state.lock().await.has_more);
                        break;
                    };
                    responses += 1;
                    ids.extend(
                        rows.iter()
                            .map(|row| row["id"].as_str().unwrap().to_owned()),
                    );
                    if explicit_range && responses == 10 {
                        assert!(token.is_some(), "resuming must not restart the query");
                        state = Arc::new(Mutex::new(CursorState::default()));
                    }
                }
                assert!(
                    exhausted,
                    "{partition_count}, explicit_range={explicit_range}"
                );
                assert!(responses >= partition_count as usize);
                assert_eq!(ids.len(), expected.len(), "no missing or duplicate items");
                assert_eq!(ids.into_iter().collect::<BTreeSet<_>>(), expected);
            }
        }
    }

    #[test]
    fn configured_buffer_guard_maps_only_its_typed_planning_error() {
        crate::test_support::prepare_python();
        for maximum in [None, Some(0), Some(1), Some(50_000)] {
            for status in [
                status_codes::CLIENT_BUFFERED_QUERY_REQUIRES_FINITE_WINDOW,
                status_codes::CLIENT_BUFFERED_QUERY_CONTINUATION_UNSUPPORTED,
            ] {
                let error = CosmosError::builder()
                    .with_status(status)
                    .with_message("original driver message")
                    .build();
                let result = query_planning_error(error, maximum);
                if maximum.is_some()
                    && status == status_codes::CLIENT_BUFFERED_QUERY_REQUIRES_FINITE_WINDOW
                {
                    let error = result.unwrap_err();
                    Python::with_gil(|py| {
                        assert!(error.is_instance_of::<PyValueError>(py));
                        assert_eq!(
                            error.value_bound(py).getattr("args").unwrap().get_item(0).unwrap().extract::<String>().unwrap(),
                            "Executing a vector search query with more items than the max is not allowed. \
                             Please ensure you are using a limit smaller than the max, or change the max."
                        );
                    });
                } else {
                    assert_eq!(result.unwrap().status(), status);
                }
            }
        }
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

    #[tokio::test]
    async fn aggregate_admission_allows_supported_range_queries() {
        let (_emulator, driver) = setup(12).await;
        for (scope, sql, expected) in [
            (
                Some(("".into(), "FF".into())),
                "SELECT VALUE AVG(1) FROM c",
                1.0,
            ),
            (None, "SELECT VALUE AVG(1) FROM c", 1.0),
            (
                Some(("".into(), "FF".into())),
                "SELECT VALUE SUM(1) FROM c",
                12.0,
            ),
        ] {
            let mut request = query_request(sql);
            if let FeedRequest::Query(ref mut query) = request {
                query.feed_range = scope;
            }
            let rows = drain_feed_rows(&driver, &request, None).await;
            assert_eq!(rows.len(), 1, "{sql}");
            assert_eq!(rows[0].as_f64(), Some(expected), "{sql}");
        }
    }

    #[test]
    fn vector_buffer_limit_is_parsed_only_for_non_streaming_plans() {
        crate::test_support::prepare_python();
        for body in [
            br#"{}"#.as_slice(),
            br#"{"queryInfo":{"top":2}}"#,
            br#"{"queryInfo":{"hasNonStreamingOrderBy":false}}"#,
            br#"{"queryInfo":{"hasNonStreamingOrderBy":0}}"#,
            br#"{"hybridSearchQueryInfo":{"skip":0,"take":2}}"#,
        ] {
            let plan = decode_query_admission_plan(body).unwrap();
            for value in ["invalid", "-1", "18446744073709551616", "0", "1"] {
                assert_eq!(plan.vector_buffer_limit(Some(value)).unwrap(), None);
            }
        }
        for body in [
            br#"{"queryInfo":{"hasNonStreamingOrderBy":true}}"#.as_slice(),
            br#"{"queryInfo":{"hasNonStreamingOrderBy":1}}"#,
        ] {
            let plan = decode_query_admission_plan(body).unwrap();
            assert_eq!(plan.vector_buffer_limit(None).unwrap(), None);
            for (value, expected) in [
                ("0", 0),
                ("  +5 ", 5),
                ("50_000", 50_000),
                ("18446744073709551615", u64::MAX),
            ] {
                assert_eq!(
                    plan.vector_buffer_limit(Some(value)).unwrap(),
                    Some(expected)
                );
            }
            for value in ["", "invalid", "1.5", "-1", "18446744073709551616"] {
                let error = plan.vector_buffer_limit(Some(value)).unwrap_err();
                Python::with_gil(|py| assert!(error.is_instance_of::<PyValueError>(py)));
            }
        }
    }

    #[tokio::test]
    async fn vector_buffer_limit_does_not_restrict_other_query_plans() {
        let (_emulator, driver) = setup(12).await;
        for (sql, expected) in [
            ("SELECT * FROM c", 12),
            ("SELECT TOP 2 c.pk FROM c ORDER BY c.pk", 2),
            ("SELECT DISTINCT TOP 2 c.pk FROM c", 2),
        ] {
            for value in ["invalid", "-1", "18446744073709551616", "0", "1"] {
                let mut request = query_request(sql);
                if let FeedRequest::Query(ref mut query) = request {
                    query.vector_search_max_items = Some(value.into());
                }
                assert_eq!(
                    drain_feed_rows(&driver, &request, None).await.len(),
                    expected
                );
            }
        }
    }

    #[test]
    fn hybrid_limit_checks_take_against_maximum_and_buffers_skip_plus_take() {
        crate::test_support::prepare_python();
        for body in [
            br#"{"queryInfo":{"top":1}}"#.as_slice(),
            br#"{"queryInfo":{"top":1,"hasNonStreamingOrderBy":true}}"#,
            br#"{"hybridSearchQueryInfo":null}"#,
        ] {
            assert!(decode_query_admission_plan(body)
                .unwrap()
                .hybrid_search_query_info
                .is_none());
        }
        let plan =
            decode_query_admission_plan(br#"{"hybridSearchQueryInfo":{"skip":1000,"take":5}}"#)
                .unwrap()
                .hybrid_search_query_info
                .unwrap();
        for maximum in ["5", "  +5 ", "5_000", "1267650600228229401496703205376"] {
            assert_eq!(plan.admitted_window(maximum).unwrap(), 1005);
        }
        for maximum in ["0", "4", "-1"] {
            let error = plan.admitted_window(maximum).unwrap_err();
            Python::with_gil(|py| {
                assert!(error.is_instance_of::<PyValueError>(py));
                assert_eq!(
                    error
                        .value_bound(py)
                        .getattr("args")
                        .unwrap()
                        .get_item(0)
                        .unwrap()
                        .extract::<String>()
                        .unwrap(),
                    "Executing a hybrid search query with more items than the max is not allowed. \
                     Please ensure you are using a limit smaller than the max, or change the max."
                );
            });
        }
        for maximum in ["", "invalid", "1.5"] {
            let error = plan.admitted_window(maximum).unwrap_err();
            Python::with_gil(|py| assert!(error.is_instance_of::<PyValueError>(py)));
        }
        for take in [None, Some(0)] {
            let error = HybridLimitWindow { skip: None, take }
                .admitted_window("10")
                .unwrap_err();
            assert!(error.to_string().contains("without TOP or LIMIT"));
        }
        assert!(HybridLimitWindow {
            skip: Some(u64::MAX),
            take: Some(1)
        }
        .admitted_window("1")
        .unwrap_err()
        .to_string()
        .contains("exceeds u64"));
        for body in [
            b"not json".as_slice(),
            br#"{"hybridSearchQueryInfo":{"take":"5"}}"#,
        ] {
            assert_eq!(
                decode_query_admission_plan(body).err().unwrap().status(),
                status_codes::SERIALIZATION_RESPONSE_BODY_INVALID,
            );
        }
    }

    #[tokio::test]
    async fn hybrid_limit_does_not_restrict_other_queries_or_replace_their_buffer_guard() {
        let (_emulator, driver) = setup(12).await;
        for maximum in ["0", "invalid"] {
            let mut request = query_request("SELECT * FROM c");
            if let FeedRequest::Query(ref mut query) = request {
                query.hybrid_search_max_items = Some(maximum.into());
            }
            assert_eq!(drain_feed_rows(&driver, &request, None).await.len(), 12);
        }
        let mut request = query_request("SELECT TOP 2 c.pk FROM c ORDER BY c.pk");
        if let FeedRequest::Query(ref mut query) = request {
            query.hybrid_search_max_items = Some("0".into());
        }
        assert_eq!(drain_feed_rows(&driver, &request, None).await.len(), 2);

        let mut request = query_request("SELECT DISTINCT TOP 2 c.pk FROM c");
        if let FeedRequest::Query(ref mut query) = request {
            query.hybrid_search_max_items = Some("invalid".into());
            query.max_buffered_query_window = Some(1);
        }
        let error = fetch_next_page(
            driver,
            Arc::new(Mutex::new(CursorState::default())),
            ("test".into(), "dbs/db/colls/c".into()),
            None,
            two_item_page_settings(),
            request,
            PlanOptions::default(),
        )
        .await
        .unwrap_err();
        assert!(error
            .to_string()
            .contains("Executing a vector search query with more items"));
    }

    #[tokio::test]
    async fn complete_key_bypasses_hybrid_limit_metadata_request() {
        let (driver, rule) = setup_fault("MetadataQueryPlan", Duration::ZERO).await;
        let mut request = query_request("SELECT * FROM c");
        if let FeedRequest::Query(ref mut query) = request {
            query.partition_key = Some(PartitionKey::from("customer-501"));
            query.hybrid_search_max_items = Some("0".into());
        }
        let (result, _, _) = fetch_next_page(
            driver,
            Arc::new(Mutex::new(CursorState::default())),
            ("test".into(), "dbs/db/colls/c".into()),
            None,
            two_item_page_settings(),
            request,
            PlanOptions::default(),
        )
        .await
        .unwrap();
        assert!(result.is_ok());
        assert_eq!(rule.hit_count(), 0);
    }

    #[tokio::test]
    async fn hybrid_limit_plan_failure_is_not_ignored_and_can_retry_setup() {
        let (driver, rule) = setup_fault("MetadataQueryPlan", Duration::ZERO).await;
        let cursor = ItemFeedCursor::default();
        let mut request = query_request("SELECT * FROM c");
        if let FeedRequest::Query(ref mut query) = request {
            query.hybrid_search_max_items = Some("0".into());
        }
        let (result, token, complete) = fetch_next_page(
            driver.clone(),
            cursor.state.clone(),
            ("test".into(), "dbs/db/colls/c".into()),
            None,
            two_item_page_settings(),
            request.clone(),
            PlanOptions::default(),
        )
        .await
        .unwrap();
        assert!(result.is_err());
        assert!(token.is_none());
        assert!(!complete);
        assert!(rule.hit_count() > 0);
        assert!(cursor.can_retry_setup());
        rule.disable();
        assert!(fetch_feed_rows(&driver, &cursor.state, &request, None)
            .await
            .0
            .unwrap()
            .is_empty());
    }

    #[test]
    fn query_page_size_preserves_server_choice_and_checks_typed_limit() {
        crate::test_support::prepare_python();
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

    #[test]
    fn query_inputs_preserve_body_bytes_and_read_scope_separately() {
        crate::test_support::prepare_python();
        Python::with_gil(|py| {
            let namespace = py
                .import_bound("types")
                .unwrap()
                .getattr("SimpleNamespace")
                .unwrap();
            let prepared = namespace.call0().unwrap();
            let scope = namespace.call0().unwrap();
            let body = br#"{ "parameters": [{"name":"@p","value":[null,true,9007199254740993,1e+02,"\u0041"]}], "query": "SELECT VALUE @p" }"#;
            prepared.setattr("op", "query_items").unwrap();
            prepared
                .setattr("body_bytes", pyo3::types::PyBytes::new_bound(py, body))
                .unwrap();
            prepared.setattr("query_scope", &scope).unwrap();
            let settings = super::super::settings::test_settings(py);
            settings
                .getattr("query")
                .unwrap()
                .setattr("max_buffered_query_window", 1u64)
                .unwrap();
            settings
                .getattr("query")
                .unwrap()
                .setattr("full_text_score_scope", "Local")
                .unwrap();
            settings
                .getattr("query")
                .unwrap()
                .setattr("hybrid_search_max_items", "0")
                .unwrap();
            settings
                .getattr("query")
                .unwrap()
                .setattr("max_item_count", 5)
                .unwrap();
            prepared.setattr("settings", settings).unwrap();
            scope.setattr("feed_range", ("00", "AA")).unwrap();
            scope.setattr("allow_cross_partition", false).unwrap();
            let FeedRequest::Query(query) =
                extract_feed_request(&prepared, BindingPartitionKey::CrossPartition).unwrap()
            else {
                panic!("expected retained query");
            };
            assert_eq!(query.body, body);
            assert_eq!(query.feed_range, Some(("00".into(), "AA".into())));
            assert!(!query.allow_cross_partition);
            assert!(query.partition_key.is_none());
            assert_eq!(query.max_buffered_query_window, Some(1));
            assert_eq!(query.full_text_score_scope, FullTextScoreScope::Local);
            assert_eq!(query.hybrid_search_max_items.as_deref(), Some("0"));
            assert_eq!(
                query.max_item_count,
                Some(MaxItemCountHint::Limit(NonZeroU32::new(5).unwrap()))
            );

            prepared.setattr("query_scope", py.None()).unwrap();
            let error = match extract_feed_request(&prepared, BindingPartitionKey::CrossPartition) {
                Err(error) => error,
                Ok(_) => panic!("query without typed scope was accepted"),
            };
            assert!(error.is_instance_of::<PyTypeError>(py));
            assert!(error.to_string().contains("query_scope"));
        });
    }

    #[test]
    fn retained_read_all_rejects_untyped_components_before_execution() {
        crate::test_support::prepare_python();
        Python::with_gil(|py| {
            let namespace = py
                .import_bound("types")
                .unwrap()
                .getattr("SimpleNamespace")
                .unwrap();
            let key = namespace.call0().unwrap();
            key.setattr("kind", "components").unwrap();
            key.setattr("values", PyTuple::new_bound(py, [PyDict::new_bound(py)]))
                .unwrap();
            let prepared = namespace.call0().unwrap();
            prepared.setattr("protocol_version", 4).unwrap();
            prepared.setattr("op", "read_all_items").unwrap();
            prepared.setattr("container_link", "dbs/d/colls/c").unwrap();
            prepared.setattr("partition_key", key).unwrap();
            prepared.setattr("headers", PyDict::new_bound(py)).unwrap();
            prepared
                .setattr("settings", super::super::settings::test_settings(py))
                .unwrap();
            let error = match extract_cursor_inputs(&prepared) {
                Err(error) => error,
                Ok(_) => panic!("read-all accepted an untyped partition-key component"),
            };
            assert!(error.is_instance_of::<PyTypeError>(py));
            assert!(error
                .to_string()
                .contains("Unsupported partition-key component"));
        });
    }

    #[test]
    fn cursor_rejects_partition_key_in_request_body() {
        crate::test_support::prepare_python();
        Python::with_gil(|py| {
            let request_type = py
                .import_bound("azure.cosmos._backend.contracts")
                .unwrap()
                .getattr("PreparedRequest")
                .unwrap();
            let key = py
                .import_bound("azure.cosmos._backend.partition_key_input")
                .unwrap()
                .getattr("BindingPartitionKey")
                .unwrap()
                .call1(("cross_partition",))
                .unwrap();
            for (op, body, message) in [
                (
                    "query_items",
                    br#"{"query":{"query":"SELECT * FROM c"},"allow_cross_partition":true,"partition_key":"[\"tenant\"]"}"#.as_slice(),
                    "typed query_scope",
                ),
                (
                    "query_items_change_feed",
                    br#"{"mode":"LatestVersion","start":"Now","partition_key":"[\"tenant\"]"}"#.as_slice(),
                    "Invalid retained feed request",
                ),
            ] {
                let prepared = request_type
                    .call1((
                        op,
                        "dbs/d/colls/c",
                        pyo3::types::PyBytes::new_bound(py, body),
                        &key,
                    ))
                    .unwrap();
                let (_, _, _, scope) = extract_cursor_inputs(&prepared).unwrap();
                let error = match extract_feed_request(&prepared, scope) {
                    Err(error) => error,
                    Ok(_) => panic!("a partition key in the request body was accepted for {op}"),
                };
                if op == "query_items" {
                    assert!(error.is_instance_of::<PyTypeError>(py));
                } else {
                    assert!(error.is_instance_of::<PyValueError>(py));
                }
                assert!(error.to_string().contains(message));
            }
        });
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

    /// Fetches the next page of `request` (a query or change feed) on
    /// container `c` and returns its rows (`None` when there are no more
    /// pages) and the token. A query's `continuation_limit_kb` is sent as a
    /// header.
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
    async fn query_preserves_service_token_larger_than_requested_limit() {
        let expected_token = "opaque-service-token-".repeat(100);
        let rule = Arc::new(
            FaultInjectionRuleBuilder::new(
                "oversized-query-token",
                FaultInjectionResultBuilder::new()
                    .with_custom_response(
                        CustomResponseBuilder::new(azure_core::http::StatusCode::Ok)
                            .with_header("x-ms-continuation", expected_token.clone())
                            .with_header("content-type", "application/json")
                            .with_body(br#"{"Documents":[{"id":"order-1"}],"_count":1}"#.to_vec())
                            .build(),
                    )
                    .build(),
            )
            .with_condition(
                FaultInjectionConditionBuilder::new()
                    .with_operation_type("QueryItem".parse().unwrap())
                    .build(),
            )
            .build(),
        );
        let (_emulator, driver) = setup_with_fault_rules(
            0,
            PartitionKeyDefinition::new(vec![Cow::Borrowed("/pk")]),
            vec![rule.clone()],
        )
        .await;
        let mut request = query_request("SELECT * FROM c");
        if let FeedRequest::Query(ref mut query) = request {
            query.partition_key = Some(PartitionKey::from("customer-501"));
            query.continuation_limit_kb = Some(1);
        }
        let (rows, token) = fetch_feed_rows(
            &driver,
            &Arc::new(Mutex::new(CursorState::default())),
            &request,
            None,
        )
        .await;
        assert!(expected_token.len() > 1024);
        assert_eq!(token.as_deref(), Some(expected_token.as_str()));
        assert_eq!(rows.unwrap(), vec![serde_json::json!({"id":"order-1"})]);
        assert_eq!(rule.hit_count(), 1);
    }

    #[tokio::test]
    async fn query_scopes_and_disabled_cross_partition_are_not_ignored() {
        let (_emulator, driver) = setup(12).await;
        let container = driver
            .resolve_container("db", "c", Default::default())
            .await
            .unwrap();
        let mut request = QueryRequest {
            body: br#"{"query":"SELECT * FROM c"}"#.to_vec(),
            partition_key: Some(partition_key_from_json(r#"["key-5"]"#).unwrap()),
            feed_range: None,
            allow_cross_partition: false,
            continuation_limit_kb: None,
            max_buffered_query_window: None,
            full_text_score_scope: FullTextScoreScope::Global,
            max_item_count: Some(MaxItemCountHint::Limit(NonZeroU32::new(5).unwrap())),
            hybrid_search_max_items: None,
            vector_search_max_items: None,
        };
        let rows = drain_feed_rows(&driver, &FeedRequest::Query(request.clone()), None).await;
        assert_eq!(
            request
                .operation(container.clone())
                .unwrap()
                .request_headers()
                .max_item_count,
            request.max_item_count
        );
        assert_eq!(rows.len(), 1);
        assert_eq!(rows[0]["id"], "5");
        request.partition_key = None;
        assert!(request.needs_cross_partition_admission());
        request.feed_range = Some(("".into(), "FF".into()));
        assert!(!request.needs_cross_partition_admission());
        request.feed_range = None;
        request.allow_cross_partition = true;
        request.continuation_limit_kb = Some(1);
        let rows = drain_feed_rows(&driver, &FeedRequest::Query(request.clone()), None).await;
        assert_eq!(rows.len(), 12);
        request.feed_range = Some(("".into(), "FF".into()));
        let ranged_rows =
            drain_feed_rows(&driver, &FeedRequest::Query(request.clone()), None).await;
        assert_eq!(ranged_rows, rows);
        let ranges = driver
            .resolve_all_partition_key_ranges(&container, false)
            .await
            .unwrap()
            .unwrap();
        let mut all = Vec::new();
        for range in ranges {
            request.feed_range = Some((range.min_inclusive.to_hex(), range.max_exclusive.to_hex()));
            all.extend(drain_feed_rows(&driver, &FeedRequest::Query(request.clone()), None).await);
        }
        assert_eq!(all.len(), 12);
        let ids: BTreeSet<_> = all.iter().map(|row| row["id"].as_str().unwrap()).collect();
        assert_eq!(ids.len(), 12);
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

    #[test]
    fn change_feed_inputs_separate_customer_header_from_sdk_checkpoint() {
        crate::test_support::prepare_python();
        Python::with_gil(|py| {
            for name in [None, Some("x-ms-continuation"), Some("X-MS-CONTINUATION")] {
                let kwargs = PyDict::new_bound(py);
                kwargs.set_item("protocol_version", 4).unwrap();
                kwargs.set_item("op", "query_items_change_feed").unwrap();
                kwargs.set_item("container_link", "dbs/db/colls/c").unwrap();
                kwargs
                    .set_item(
                        "partition_key",
                        super::super::partition_key_input::test_partition_key(py, None),
                    )
                    .unwrap();
                let headers = PyDict::new_bound(py);
                if let Some(name) = name {
                    headers.set_item(name, "customer-header").unwrap();
                }
                kwargs.set_item("headers", headers).unwrap();
                let settings = super::super::settings::test_settings(py);
                settings
                    .getattr("query")
                    .unwrap()
                    .setattr("continuation", "c2.sdk-checkpoint")
                    .unwrap();
                kwargs.set_item("settings", settings).unwrap();
                let prepared = py
                    .import_bound("types")
                    .unwrap()
                    .getattr("SimpleNamespace")
                    .unwrap()
                    .call((), Some(&kwargs))
                    .unwrap();
                let (_, modifiers, token, _) = extract_cursor_inputs(&prepared).unwrap();
                assert_eq!(token.as_deref(), Some("c2.sdk-checkpoint"));
                assert_eq!(
                    modifiers
                        .custom_headers
                        .get(&HeaderName::from_static("x-ms-continuation"))
                        .map(|value| value.as_str()),
                    name.map(|_| "customer-header"),
                );
            }
        });
    }

    #[tokio::test]
    async fn change_feed_custom_headers_cannot_replace_change_feed_headers() {
        #[derive(Debug, Default)]
        struct Requests(std::sync::Mutex<Vec<azure_core::http::headers::Headers>>);
        impl RequestObserver for Requests {
            fn on_request(&self, request: &Request) {
                if request
                    .url()
                    .path()
                    .trim_end_matches('/')
                    .ends_with("/docs")
                    && request
                        .headers()
                        .get_optional_str(&HeaderName::from_static("a-im"))
                        .is_some()
                {
                    self.0.lock().unwrap().push(request.headers().clone());
                }
            }
        }

        crate::test_support::prepare_python();
        let url = Url::parse("https://headers.emulator.local").unwrap();
        let observed = Arc::new(Requests::default());
        let emulator = Arc::new(
            InMemoryEmulatorHttpClient::new(
                VirtualAccountConfig::new(vec![VirtualRegion::new("East US", url.clone())])
                    .unwrap(),
            )
            .with_request_observer(observed.clone()),
        );
        emulator.store().create_database("db");
        emulator.store().create_container_with_config(
            "db",
            "c",
            PartitionKeyDefinition::from("/pk"),
            ContainerConfig::new()
                .with_partition_count(1)
                .build()
                .unwrap(),
        );
        let runtime = emulator.runtime_builder().build().await.unwrap();
        let driver = runtime
            .create_driver(
                DriverOptions::builder(AccountReference::with_account_key(url, "ZW11bGF0b3Ita2V5"))
                    .build(),
            )
            .await
            .unwrap();
        let container = driver
            .resolve_container("db", "c", Default::default())
            .await
            .unwrap();
        let request = change_request("LatestVersion", "Now");
        let mut options = two_item_page_settings();
        for (name, value) in [
            ("x-app-check", "forwarded"),
            ("a-im", "customer-mode"),
            ("if-none-match", "customer-position"),
            ("x-ms-continuation", "customer-header"),
        ] {
            options
                .custom_headers
                .insert(HeaderName::from(name), HeaderValue::from(value));
        }
        let driver_options = build_operation_options(
            None,
            None,
            None,
            None,
            None,
            None,
            None,
            options.custom_headers.clone(),
        );
        let mut plan = driver
            .plan_operation(
                request.operation(container.clone()).unwrap(),
                &driver_options,
                None,
                &PlanOptions::default(),
            )
            .await
            .unwrap();
        driver
            .execute_plan(&mut plan, Some(container), driver_options)
            .await
            .unwrap()
            .unwrap();
        let (_, token, _) = fetch_next_page(
            driver.clone(),
            Arc::new(Mutex::new(CursorState::default())),
            ("header-test".into(), "dbs/db/colls/c".into()),
            None,
            options,
            FeedRequest::ChangeFeed(request),
            PlanOptions::default(),
        )
        .await
        .unwrap();
        assert!(token.is_some());
        let headers = observed.0.lock().unwrap();
        assert_eq!(headers.len(), 2);
        for name in [
            "x-app-check",
            "a-im",
            "if-none-match",
            "x-ms-max-item-count",
            "x-ms-continuation",
        ] {
            let name = HeaderName::from(name);
            assert_eq!(
                headers[0].get_optional_str(&name),
                headers[1].get_optional_str(&name)
            );
        }
        assert_eq!(
            headers[1].get_optional_str(&HeaderName::from_static("x-app-check")),
            Some("forwarded")
        );
        assert_ne!(
            headers[1].get_optional_str(&HeaderName::from_static("a-im")),
            Some("customer-mode")
        );
        assert_ne!(
            headers[1].get_optional_str(&HeaderName::from_static("if-none-match")),
            Some("customer-position")
        );
    }

    #[tokio::test]
    async fn change_feed_range_id_scopes_pages_and_resumes_from_token() {
        let (_emulator, driver) = setup(15).await;
        let container = driver
            .resolve_container("db", "c", Default::default())
            .await
            .unwrap();
        let ranges = driver
            .resolve_all_partition_key_ranges(&container, false)
            .await
            .unwrap()
            .unwrap();
        assert_eq!(ranges.len(), 3);
        for range in ranges {
            let bounds = FeedRange::new(range.min_inclusive, range.max_exclusive).unwrap();
            let expected: BTreeSet<_> = (0..15)
                .filter(|i| {
                    FeedRange::for_partition(
                        PartitionKey::from(format!("key-{i}")),
                        container.partition_key_definition(),
                    )
                    .is_subset_of(&bounds)
                })
                .map(|i| i.to_string())
                .collect();
            let mut request = change_request("LatestVersion", "Beginning");
            request.range_id = Some(range.id);
            let request = FeedRequest::ChangeFeed(request);
            let state = Arc::new(Mutex::new(CursorState::default()));
            let (rows, mut token) = fetch_feed_rows(&driver, &state, &request, None).await;
            let mut rows = rows.unwrap();
            assert!(token.is_some());
            // Resume on a new cursor, then retain it for the remaining pages.
            let resumed = Arc::new(Mutex::new(CursorState::default()));
            let mut caught_up = false;
            for _ in 0..20 {
                let (page, next) = fetch_feed_rows(&driver, &resumed, &request, token).await;
                token = next;
                assert!(token.is_some());
                let page = page.unwrap();
                if page.is_empty() {
                    caught_up = true;
                    break;
                }
                rows.extend(page);
            }
            assert!(caught_up);
            let ids: BTreeSet<_> = rows
                .iter()
                .map(|row| row["current"]["id"].as_str().unwrap().to_owned())
                .collect();
            assert_eq!(rows.len(), ids.len());
            assert_eq!(ids, expected);
        }
    }

    #[tokio::test]
    async fn change_feed_range_id_rejects_unknown_and_conflicting_scopes() {
        let (_emulator, driver) = setup(0).await;
        let container = driver
            .resolve_container("db", "c", Default::default())
            .await
            .unwrap();
        for case in ["missing", "empty", "key", "range", "mode"] {
            let mut request = change_request("LatestVersion", "Now");
            request.range_id = Some("0".into());
            match case {
                "missing" => request.range_id = Some("missing".into()),
                "empty" => request.range_id = Some(String::new()),
                "key" => request.partition_key = Some(PartitionKey::from("key-0")),
                "range" => request.feed_range = Some(("".into(), "FF".into())),
                "mode" => request.mode = "AllVersionsAndDeletes".into(),
                _ => unreachable!(),
            }
            let error = request
                .resolve_range_id(&driver, &container)
                .await
                .unwrap_err();
            Python::with_gil(|py| assert!(error.is_instance_of::<PyValueError>(py)));
        }
    }

    #[tokio::test]
    async fn change_feed_multi_partition_scope_fails_closed_in_both_modes() {
        let (_emulator, driver) = setup(0).await;
        for mode in ["LatestVersion", "AllVersionsAndDeletes"] {
            let request = change_request(mode, "Now");
            let state = Arc::new(Mutex::new(CursorState::default()));
            let error = fetch_next_page(
                driver.clone(),
                state.clone(),
                ("test".into(), "dbs/db/colls/c".into()),
                None,
                two_item_page_settings(),
                FeedRequest::ChangeFeed(request),
                PlanOptions::default().with_query_plan_mode(QueryPlanMode::GatewayOnly),
            )
            .await;
            assert!(
                matches!(error, Err(ref error) if error.to_string().contains("does not support multi-partition change-feed scopes"))
            );
            assert!(state.lock().await.progress.is_none());
        }
    }

    #[tokio::test]
    async fn change_feed_fetches_keep_scope_diagnostics_incomplete() {
        let (_emulator, driver) = setup(7).await;
        for mode in ["LatestVersion", "AllVersionsAndDeletes"] {
            let mut request = change_request(mode, "Now");
            request.partition_key = Some(partition_key_from_json(r#"["key-5"]"#).unwrap());
            let state = Arc::new(Mutex::new(CursorState::default()));
            let mut token = None;
            for _ in 0..2 {
                let result = fetch_next_page(
                    driver.clone(),
                    state.clone(),
                    ("test".into(), "dbs/db/colls/c".into()),
                    token,
                    two_item_page_settings(),
                    FeedRequest::ChangeFeed(request.clone()),
                    PlanOptions::default().with_query_plan_mode(QueryPlanMode::GatewayOnly),
                )
                .await
                .unwrap();
                assert!(!result.2);
                assert!(result.0.as_ref().unwrap().is_some());
                token = result.1.clone();
                assert!(token.is_some());
                assert!(state.lock().await.progress.is_some());
                Python::with_gil(|py| {
                    let ordinary = finish_page(py, result.clone(), false).unwrap();
                    let envelope = finish_page(py, result, true).unwrap();
                    assert!(envelope.get_item(0).unwrap().eq(&ordinary).unwrap());
                    assert!(!envelope
                        .get_item(1)
                        .unwrap()
                        .get_item("complete")
                        .unwrap()
                        .extract::<bool>()
                        .unwrap());
                });
            }
        }
    }

    #[tokio::test]
    async fn change_feed_factories_preserve_scope_mode_and_start() {
        let (_emulator, driver) = setup(0).await;
        let container = driver
            .resolve_container("db", "c", Default::default())
            .await
            .unwrap();
        for mode in ["LatestVersion", "AllVersionsAndDeletes"] {
            for start in ["Now", "Beginning", "2020-01-01T00:00:00+00:00"] {
                let mut request = change_request(mode, start);
                request.partition_key = Some(partition_key_from_json(r#"["key-5"]"#).unwrap());
                assert_eq!(
                    request
                        .scope_width(&driver, &container)
                        .await
                        .unwrap()
                        .unwrap(),
                    Some(1)
                );
                let operation = request.operation(container.clone()).unwrap();
                assert!(operation.is_change_feed());
                assert_eq!(
                    operation.request_headers().full_fidelity_feed,
                    mode == "AllVersionsAndDeletes"
                );
                assert_eq!(
                    operation.request_headers().incremental_feed,
                    mode == "LatestVersion"
                );
                assert!(operation.request_headers().changefeed_wire_format_version);
                assert!(operation.change_feed_start().is_some());
                match start {
                    "Now" => assert!(matches!(
                        operation.change_feed_start(),
                        Some(ChangeFeedStartFrom::Now)
                    )),
                    "Beginning" => assert!(matches!(
                        operation.change_feed_start(),
                        Some(ChangeFeedStartFrom::Beginning)
                    )),
                    _ => assert!(matches!(
                        operation.change_feed_start(),
                        Some(ChangeFeedStartFrom::PointInTime(_))
                    )),
                }
            }
        }
    }

    #[tokio::test]
    async fn change_feed_range_gate_detects_split_and_full_key_stays_single() {
        let (emulator, driver) = setup(0).await;
        let container = driver
            .resolve_container("db", "c", Default::default())
            .await
            .unwrap();
        let ranges = driver
            .resolve_all_partition_key_ranges(&container, false)
            .await
            .unwrap()
            .unwrap();
        let parent = &ranges[0];
        let mut request = change_request("LatestVersion", "Beginning");
        request.range_id = Some(parent.id.clone());
        let mut unresolved = request.clone();
        request
            .resolve_range_id(&driver, &container)
            .await
            .unwrap()
            .unwrap();
        assert_eq!(
            request.feed_range,
            Some((parent.min_inclusive.to_hex(), parent.max_exclusive.to_hex()))
        );
        assert_eq!(
            request
                .scope_width(&driver, &container)
                .await
                .unwrap()
                .unwrap(),
            Some(1)
        );
        emulator
            .store()
            .split_partition("db", "c", parent.id.parse().unwrap(), Duration::ZERO);
        emulator.store().drain_pending_control_plane().await;
        driver
            .resolve_all_partition_key_ranges(&container, true)
            .await
            .unwrap();
        let error = unresolved
            .resolve_range_id(&driver, &container)
            .await
            .unwrap_err();
        assert!(error
            .to_string()
            .contains("does not match any current partition range"));
        let width = request
            .scope_width(&driver, &container)
            .await
            .unwrap()
            .unwrap();
        assert_eq!(width, Some(2));
        assert!(ChangeFeedRequest::validate_width(width).is_err());
        request.feed_range = None;
        request.range_id = None;
        request.partition_key = Some(partition_key_from_json(r#"["key-5"]"#).unwrap());
        assert_eq!(
            request
                .scope_width(&driver, &container)
                .await
                .unwrap()
                .unwrap(),
            Some(1)
        );
    }

    #[tokio::test]
    async fn read_all_sends_throughput_bucket_and_honors_excluded_regions() {
        #[derive(Debug, Default)]
        struct Requests(std::sync::Mutex<Vec<(String, Option<String>)>>);
        impl RequestObserver for Requests {
            fn on_request(&self, request: &Request) {
                if request.method() == Method::Post
                    && request
                        .url()
                        .path()
                        .trim_end_matches('/')
                        .ends_with("/docs")
                {
                    self.0.lock().unwrap().push((
                        request.url().host_str().unwrap().to_owned(),
                        request
                            .headers()
                            .get_optional_str(&HeaderName::from_static(
                                "x-ms-cosmos-throughput-bucket",
                            ))
                            .map(str::to_owned),
                    ));
                }
            }
        }

        crate::test_support::prepare_python();
        let w = "West US";
        let r = "East US";
        let third = "East US 2";
        // Each case: regions excluded on the client, regions excluded on the
        // request (replaces the client list when given), and the region
        // expected to serve every read.
        let cases = [
            (vec![], None, "westus"),
            (vec![w], None, "eastus"),
            (vec![w, r], None, "westus"),
            (vec![third], None, "westus"),
            (vec![], Some(vec![w]), "eastus"),
            (vec![w], Some(vec![w]), "eastus"),
            (vec![w, r], Some(vec![w]), "eastus"),
            (vec![w], Some(vec![w, r]), "westus"),
            (vec![w, r], Some(vec![w, r]), "westus"),
            (vec![w], Some(vec![r]), "westus"),
            (vec![w, r], Some(vec![third]), "westus"),
            (vec![w, r], Some(vec![]), "westus"),
        ];
        for (index, (client, request, expected)) in cases.into_iter().enumerate() {
            let url = Url::parse("https://westus.emulator.local").unwrap();
            let observed = Arc::new(Requests::default());
            let emulator = Arc::new(
                InMemoryEmulatorHttpClient::new(
                    VirtualAccountConfig::new(vec![
                        VirtualRegion::new(w, url.clone()),
                        VirtualRegion::new(r, Url::parse("https://eastus.emulator.local").unwrap()),
                    ])
                    .unwrap(),
                )
                .with_request_observer(observed.clone()),
            );
            emulator.store().create_database("db");
            emulator.store().create_container_with_config(
                "db",
                "c",
                PartitionKeyDefinition::from("/pk"),
                ContainerConfig::new()
                    .with_partition_count(3)
                    .build()
                    .unwrap(),
            );
            let runtime = emulator.runtime_builder().build().await.unwrap();
            let driver = runtime
                .create_driver(
                    DriverOptions::builder(AccountReference::with_account_key(
                        url,
                        "ZW11bGF0b3Ita2V5",
                    ))
                    .with_preferred_regions(vec![Region::WEST_US, Region::EAST_US])
                    .build(),
                )
                .await
                .unwrap();
            let container = driver
                .resolve_container("db", "c", Default::default())
                .await
                .unwrap();
            for i in 0..10 {
                driver
                    .execute_operation(
                        CosmosOperation::create_item(ItemReference::from_name(
                            &container,
                            PartitionKey::from("mypk"),
                            i.to_string(),
                        ))
                        .with_body(
                            serde_json::to_vec(
                                &serde_json::json!({"id": i.to_string(), "pk": "mypk"}),
                            )
                            .unwrap(),
                        ),
                        Default::default(),
                    )
                    .await
                    .unwrap();
            }
            emulator.store().drain_pending_replications().await;
            observed.0.lock().unwrap().clear();
            let exclusions = request.unwrap_or(client);
            let state = Arc::new(Mutex::new(CursorState::default()));
            let mut rows = Vec::new();
            let mut exhausted = false;
            for _ in 0..30 {
                let options = Python::with_gil(|py| {
                    let kwargs = PyDict::new_bound(py);
                    let headers = PyDict::new_bound(py);
                    headers
                        .set_item("x-ms-cosmos-throughput-bucket", "2")
                        .unwrap();
                    kwargs.set_item("headers", headers).unwrap();
                    kwargs.set_item("protocol_version", 4).unwrap();
                    let settings = super::super::settings::test_settings(py);
                    settings.setattr("throughput_bucket", 3).unwrap();
                    settings.setattr("excluded_locations", &exclusions).unwrap();
                    settings
                        .getattr("query")
                        .unwrap()
                        .setattr("max_item_count", 2)
                        .unwrap();
                    kwargs.set_item("settings", settings).unwrap();
                    let prepared = py
                        .import_bound("types")
                        .unwrap()
                        .getattr("SimpleNamespace")
                        .unwrap()
                        .call((), Some(&kwargs))
                        .unwrap();
                    super::super::settings::extract_settings(&prepared).unwrap()
                });
                let (response, token, _) = fetch_next_read_all_page(
                    driver.clone(),
                    state.clone(),
                    ("test".into(), "dbs/db/colls/c".into()),
                    None,
                    options,
                )
                .await
                .unwrap();
                assert!(token.is_none());
                let Some(response) = response.unwrap() else {
                    exhausted = true;
                    break;
                };
                rows.extend(
                    response
                        .body()
                        .clone()
                        .into_items::<serde_json::Value>()
                        .unwrap(),
                );
            }
            assert!(exhausted, "case {index}");
            assert_eq!(rows.len(), 10, "case {index}");
            assert_eq!(
                rows.iter()
                    .map(|row| row["id"].as_str().unwrap().to_owned())
                    .collect::<BTreeSet<_>>(),
                (0..10).map(|i| i.to_string()).collect()
            );
            let calls = observed.0.lock().unwrap();
            assert!(calls.len() > 1, "case {index}");
            for (host, bucket) in calls.iter() {
                assert_eq!(
                    host,
                    &format!("{expected}.emulator.local"),
                    "case {index}; requests: {calls:?}"
                );
                assert_eq!(bucket.as_deref(), Some("3"), "case {index}");
            }
        }
    }

    #[tokio::test]
    async fn read_items_sends_cache_staleness_on_every_data_request() {
        use pyo3::types::PyDict;

        #[derive(Debug, Default)]
        struct Requests(std::sync::Mutex<Vec<(Method, Option<String>)>>);
        impl RequestObserver for Requests {
            fn on_request(&self, request: &Request) {
                let header = |name| {
                    request
                        .headers()
                        .get_optional_str(&HeaderName::from_static(name))
                        .map(str::to_owned)
                };
                let path = request.url().path().trim_end_matches('/');
                if path.contains("/docs") && header("x-ms-cosmos-is-query-plan-request").is_none() {
                    self.0
                        .lock()
                        .unwrap()
                        .push((request.method(), header("x-ms-dedicatedgateway-max-age")));
                } else {
                    assert!(header("x-ms-dedicatedgateway-max-age").is_none());
                }
            }
        }

        crate::test_support::prepare_python();
        // A lone requested item is read as a point read (GET). Several items in
        // one partition are read together with a query (POST), one row per page.
        for (ids, expected_method) in [
            (vec!["0"], Method::Get),
            (vec!["0", "1", "2"], Method::Post),
        ] {
            for staleness in [Some(500_i64), None] {
                let url = Url::parse("https://cache-age.emulator.local").unwrap();
                let observed = Arc::new(Requests::default());
                let emulator = Arc::new(
                    InMemoryEmulatorHttpClient::new(
                        VirtualAccountConfig::new(vec![VirtualRegion::new("East US", url.clone())])
                            .unwrap(),
                    )
                    .with_request_observer(observed.clone()),
                );
                emulator.store().create_database("db");
                emulator.store().create_container_with_config(
                    "db",
                    "c",
                    PartitionKeyDefinition::from("/pk"),
                    ContainerConfig::new()
                        .with_partition_count(1)
                        .build()
                        .unwrap(),
                );
                let runtime = emulator.runtime_builder().build().await.unwrap();
                let driver = runtime
                    .create_driver(
                        DriverOptions::builder(AccountReference::with_account_key(
                            url,
                            "ZW11bGF0b3Ita2V5",
                        ))
                        .build(),
                    )
                    .await
                    .unwrap();
                let container = driver
                    .resolve_container("db", "c", Default::default())
                    .await
                    .unwrap();
                for id in ["0", "1", "2"] {
                    driver
                        .execute_operation(
                            CosmosOperation::create_item(ItemReference::from_name(
                                &container,
                                PartitionKey::from("A"),
                                id,
                            ))
                            .with_body(
                                serde_json::to_vec(&serde_json::json!({"id": id, "pk": "A"}))
                                    .unwrap(),
                            ),
                            Default::default(),
                        )
                        .await
                        .unwrap();
                }
                observed.0.lock().unwrap().clear();
                let request = FeedRequest::ReadMany(
                    ids.iter()
                        .map(|id| (PartitionKey::from("A"), (*id).to_owned()))
                        .collect(),
                );
                let state = Arc::new(Mutex::new(CursorState::default()));
                let mut continuation = None;
                let mut rows = 0;
                let mut finished = false;
                for _ in 0..10 {
                    let settings = Python::with_gil(|py| {
                        let fields = PyDict::new_bound(py);
                        fields.set_item("protocol_version", 4).unwrap();
                        fields.set_item("op", "read_items").unwrap();
                        fields.set_item("headers", PyDict::new_bound(py)).unwrap();
                        let settings = super::super::settings::test_settings(py);
                        settings
                            .getattr("item")
                            .unwrap()
                            .setattr("max_staleness_ms", staleness)
                            .unwrap();
                        settings
                            .getattr("query")
                            .unwrap()
                            .setattr("max_item_count", 1)
                            .unwrap();
                        fields.set_item("settings", settings).unwrap();
                        let prepared = py
                            .import_bound("types")
                            .unwrap()
                            .getattr("SimpleNamespace")
                            .unwrap()
                            .call((), Some(&fields))
                            .unwrap();
                        super::super::settings::extract_settings(&prepared).unwrap()
                    });
                    let result = fetch_next_page(
                        driver.clone(),
                        state.clone(),
                        ("test".into(), "dbs/db/colls/c".into()),
                        continuation,
                        settings,
                        request.clone(),
                        PlanOptions::default().with_query_plan_mode(QueryPlanMode::GatewayOnly),
                    )
                    .await
                    .unwrap();
                    continuation = result.1;
                    match result.0.unwrap() {
                        None => {
                            finished = true;
                            break;
                        }
                        Some(response) => {
                            rows += response
                                .body()
                                .clone()
                                .into_items::<serde_json::Value>()
                                .map(|items| items.len())
                                .unwrap_or(1);
                        }
                    }
                }
                let case = format!("{ids:?}, {staleness:?}");
                assert!(finished, "{case}");
                assert_eq!(rows, ids.len(), "{case}");
                let requests = observed.0.lock().unwrap();
                assert!(requests.len() >= ids.len(), "{case}: {requests:?}");
                let expected = staleness.map(|value| value.to_string());
                for (method, age) in requests.iter() {
                    assert_eq!(method, &expected_method, "{case}: {requests:?}");
                    assert_eq!(age, &expected, "{case}: {requests:?}");
                }
            }
        }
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
            two_item_page_settings()
        )
        .await
        .is_err());
        drop(guard);
        let (_first, token) = fetch_read_all_ids(&driver, &state, None).await;
        assert!(fetch_next_read_all_page(
            driver.clone(),
            state.clone(),
            ("other-client".into(), "dbs/db/colls/c".into()),
            token.clone(),
            two_item_page_settings()
        )
        .await
        .is_err());
        assert!(fetch_next_read_all_page(
            driver.clone(),
            state.clone(),
            ("test".into(), "dbs/db/colls/c".into()),
            token.clone(),
            two_item_page_settings()
        )
        .await
        .is_err());
        assert!(token.is_none());
        let restarted = Arc::new(Mutex::new(CursorState::default()));
        assert_eq!(drain_read_all_ids(&driver, &restarted, None).await.len(), 9);
    }
}
