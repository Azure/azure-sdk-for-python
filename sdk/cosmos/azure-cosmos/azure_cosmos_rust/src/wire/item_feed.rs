// Copyright (c) Microsoft Corporation. All rights reserved.
// Licensed under the MIT License.

//! Paged reads that keep their plan between pages: item queries and the change feed.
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
        Arc, Weak,
    },
};

use azure_data_cosmos_driver::{
    driver::{CosmosDriver, OperationPlan},
    error::{status_codes, CosmosError},
    models::{
        ChangeFeedStartFrom, ContainerReference, ContinuationToken, CosmosOperation,
        CosmosResponse, FeedRange, MaxItemCountHint, PartitionKey, PartitionKeyDefinition,
        PartitionKeyKind, PartitionKeyVersion,
    },
    options::{FullTextScoreScope, PlanOptions, QueryPlanMode},
};
use base64::{engine::general_purpose::URL_SAFE_NO_PAD, Engine};
use pyo3::{
    exceptions::{PyRuntimeError, PyTypeError, PyValueError},
    prelude::*,
    types::{PyDict, PyTuple},
};
use serde::Deserialize;
use tokio::sync::Mutex;

#[cfg(test)]
use super::partition_key_input::partition_key_from_json;
use super::partition_key_input::BindingPartitionKey;
use super::{
    deadline::{deadline_error, parse_remaining_timeout, with_deadline},
    driver_runner::{run_prepared_driver_operation_async, run_prepared_driver_operation_sync},
    request::{
        extract_item_operation_inputs, parse_container_link, with_request_ids,
        RequestHeadersAndOptions,
    },
    response::tuple_from_item_feed_result,
};

/// What a cursor keeps between pages once its plan is built.
struct FeedProgress {
    /// The plan for the whole read. Each page continues from it.
    plan: OperationPlan,
    /// The container the plan was built for.
    container: ContainerReference,
    driver: Weak<CosmosDriver>,
    container_link: String,
    /// The change-feed bookmark or the service token for a single-key query.
    continuation: Option<String>,
    /// The read the plan was built for. Every later page must describe the
    /// same read.
    request: FeedRequest,
    /// True for a query that targets one partition key. For such a query the
    /// continuation token comes from the service backend's response header,
    /// not from the plan.
    service_continuation: bool,
    /// The requested change-feed range.
    change_scope: Option<Bounds>,
    /// The change-feed token from before the last page.
    previous_continuation: Option<String>,
}

type Bounds = (String, String);

/// Returns the range that the last change-feed page read.
///
/// Ranges are read in order, so the page covers everything from the position
/// saved before it to the position saved after it. The partition ID can't be
/// used here: after a merge, several ranges with their own saved positions can
/// share one partition ID.
///
/// Returns `None` if either position can't be read. Guessing could end
/// iteration before every range is read.
fn polled_change_range(scope: &Bounds, before: &str, after: &str) -> Option<Bounds> {
    if scope.0 == scope.1 {
        return Some(scope.clone());
    }
    let first = without_padding(&scope.0);
    let previous = next_poll_position(before)?;
    let start = if previous == first {
        scope.0.clone()
    } else {
        previous
    };
    // After the last range, reading goes back to the start of the scope.
    let next = next_poll_position(after)?;
    let end = if next == first { scope.1.clone() } else { next };
    Some((start, end))
}

/// Reads the position of the next poll from a change-feed continuation token.
fn next_poll_position(token: &str) -> Option<String> {
    #[derive(Deserialize)]
    struct Checkpoint {
        root: Poll,
    }
    #[derive(Deserialize)]
    struct Poll {
        next_poll_min_epk: Option<String>,
    }

    let bytes = URL_SAFE_NO_PAD.decode(token.strip_prefix("c2.")?).ok()?;
    let position = serde_json::from_slice::<Checkpoint>(&bytes)
        .ok()?
        .root
        .next_poll_min_epk?;
    Some(without_padding(&position).to_owned())
}

/// Removes trailing zero bytes. "80" and "8000" are the same position.
fn without_padding(mut position: &str) -> &str {
    while let Some(shorter) = position.strip_suffix("00") {
        position = shorter;
    }
    position
}

/// The kind of paged read, with the inputs that define it.
#[derive(Clone, PartialEq)]
enum FeedRequest {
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
    query_plan_mode: Option<QueryPlanMode>,
    max_fan_out: Option<u32>,
    max_buffered_query_window: Option<u64>,
    full_text_score_scope: FullTextScoreScope,
    max_item_count: Option<MaxItemCountHint>,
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

/// Builds a feed range from its hex start and end. A bad value becomes
/// `ValueError`.
fn feed_range_from_bounds(min: &str, max: &str) -> PyResult<FeedRange> {
    (|| FeedRange::new(min.try_into()?, max.try_into()?))()
        .map_err(|error: CosmosError| PyValueError::new_err(error.to_string()))
}

fn explicit_feed_range(
    min: &str,
    max: &str,
    definition: &PartitionKeyDefinition,
) -> PyResult<FeedRange> {
    let range = feed_range_from_bounds(min, max)?;
    if range.min_inclusive() != range.max_exclusive() {
        return Ok(range);
    }

    // The driver needs a half-open interval. A V2 hash has 16 bytes per path,
    // even when the point was given without its trailing zeros.
    let raw = range.min_inclusive().to_hex();
    let point = match (definition.version(), definition.kind()) {
        (PartitionKeyVersion::V2, PartitionKeyKind::Hash | PartitionKeyKind::MultiHash) => {
            let width = 32 * definition.paths().len().max(1);
            let key = without_padding(&raw);
            if key.len() > width {
                return Err(PyValueError::new_err(
                    "Feed point exceeds the container's key width.",
                ));
            }
            format!("{key:0<width$}")
        }
        // V1 keys are variable length. A final zero can be part of the key.
        (PartitionKeyVersion::V1, PartitionKeyKind::Hash) if min.len() == max.len() => raw,
        _ => {
            return Err(PyValueError::new_err(
                "Cannot determine the feed point's key width.",
            ))
        }
    };
    let mut prefix = point.trim_end_matches('F').to_owned();
    let digit = prefix
        .pop()
        .and_then(|c| c.to_digit(16))
        .ok_or_else(|| PyValueError::new_err("Feed point has no upper bound."))?;
    let successor = format!("{prefix}{:X}", digit + 1);
    let upper = format!("{successor:0<width$}", width = point.len());
    feed_range_from_bounds(&point, &upper)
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
        (None, Some((min, max))) => {
            explicit_feed_range(min, max, container.partition_key_definition())
        }
        (None, None) => Ok(FeedRange::full()),
        _ => Err(PyValueError::new_err(
            "partition_key and feed_range are exclusive",
        )),
    }
}

/// True for a continuation token made by this SDK's plans.
fn is_sdk_continuation_token(token: &str) -> bool {
    token.starts_with("c1.") || token.starts_with("c2.")
}

impl QueryRequest {
    /// Rejects a partition key with more values than the container has paths.
    /// The driver checks this for point operations (400/20101) but not for
    /// queries, where it fails later with 500/20302, so the same 400/20101 is
    /// returned here.
    fn partition_key_error(&self, container: &ContainerReference) -> Option<CosmosError> {
        // TODO: Remove this check only when the driver refreshes stale paths for queries
        // and still returns 400/20101 if the key is too long for the current container.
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
    requested_range: Option<Bounds>,
    range_id: Option<String>,
    #[serde(skip)]
    max_fan_out: Option<u32>,
}

impl ChangeFeedRequest {
    /// When the call gave a partition key range ID, replaces it with that
    /// range's start and end. If the ID is not found, the partition list is
    /// refreshed once and checked again. The outer `Err` is a Python error;
    /// the inner `Err` is an error from the service.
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
                        "Could not read the container's partition ranges for the change feed",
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

    /// Builds the change-feed operation for `container`.
    fn operation(&self, container: ContainerReference) -> PyResult<CosmosOperation> {
        let range = scope_feed_range(&self.partition_key, &self.feed_range, &container)?;
        if let Some((min, max)) = &self.requested_range {
            let requested = explicit_feed_range(min, max, container.partition_key_definition())?;
            if requested != range {
                return Err(PyValueError::new_err(
                    "Change-feed continuation does not match the requested scope.",
                ));
            }
        }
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
    continuation_unsupported: bool,
    /// `has_more` and `continuation_unsupported` as bits, so the cursor's
    /// properties can be read without waiting for a running fetch.
    published_status: Arc<AtomicU8>,
}

impl CursorState {
    fn query_continuation(&mut self) -> PyResult<Option<String>> {
        let Some(progress) = &self.progress else {
            return Ok(None);
        };
        match progress.plan.to_continuation_token() {
            Ok(_) if progress.service_continuation => Ok(progress.continuation.clone()),
            Ok(token) => Ok(Some(token.as_str().to_owned())),
            Err(error)
                if error.status()
                    == status_codes::CLIENT_BUFFERED_QUERY_CONTINUATION_UNSUPPORTED =>
            {
                self.continuation_unsupported = true;
                self.published_status
                    .fetch_or(CONTINUATION_UNSUPPORTED_BIT, Ordering::Release);
                Err(PyValueError::new_err(
                    "This query cannot be resumed from a continuation token; continue using this iterator.",
                ))
            }
            Err(error) => Err(PyValueError::new_err(error.to_string())),
        }
    }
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

    fn change_feed_ranges(&self) -> PyResult<(Bounds, Option<Bounds>)> {
        let state = self.state.try_lock().map_err(|_| {
            PyRuntimeError::new_err("Cannot read change-feed ranges during a page fetch")
        })?;
        let (scope, before, after) = state
            .progress
            .as_ref()
            .and_then(|p| {
                Some((
                    p.change_scope.as_ref()?,
                    p.previous_continuation.as_deref()?,
                    p.continuation.as_deref()?,
                ))
            })
            .ok_or_else(|| PyRuntimeError::new_err("No completed change-feed page"))?;
        Ok((scope.clone(), polled_change_range(scope, before, after)))
    }

    fn query_continuation(&self) -> PyResult<Option<String>> {
        self.state
            .try_lock()
            .map_err(|_| PyRuntimeError::new_err("Cannot save a continuation during a page fetch"))?
            .query_continuation()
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
/// more pages) and the continuation token to return.
type PageResult = (Result<Option<CosmosResponse>, CosmosError>, Option<String>);

/// Fetches the next page for a cursor. The steps are:
///
/// 1. Reject a change-feed token not made by this SDK.
/// 2. Take the cursor's state. A second fetch running at the same time fails.
/// 3. On the first page, find the container and build the plan. On later
///    pages, check that the call matches the kept plan.
/// 4. Run the next part of the plan.
/// 5. Keep the plan for the next fetch. Only change feeds need a token to advance.
///
/// Python errors (bad input, failed cursor) are returned as `Err`. Errors from
/// the service are returned inside the `PageResult`.
async fn fetch_next_page(
    driver: Arc<CosmosDriver>,
    state: Arc<Mutex<CursorState>>,
    container_link: String,
    continuation: Option<String>,
    mut request_settings: RequestHeadersAndOptions,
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
    if state.started && progress.is_none() {
        return Err(PyRuntimeError::new_err(if state.continuation_unsupported {
            "Feed cursor failed; start a new operation from the beginning"
        } else {
            "Feed cursor failed; resume using the last delivered continuation token"
        }));
    }
    if !matches!(&request, FeedRequest::ChangeFeed(_)) {
        request_settings
            .custom_headers
            .retain(|name, _| name.as_str() != "x-ms-continuation");
    }
    let container = if let Some(progress) = &progress {
        if !progress.driver.ptr_eq(&Arc::downgrade(&driver))
            || progress.container_link != container_link
            || (matches!(progress.request, FeedRequest::ChangeFeed(_))
                && progress.continuation != continuation)
        {
            return Err(PyValueError::new_err(
                "Feed cursor does not match the client, container, query, scope, or continuation",
            ));
        }
        progress.container.clone()
    } else {
        let (database, name) = parse_container_link(&container_link)?;
        let resolution = request_settings.lookup_options(None);
        match driver
            .resolve_container(&database, &name, resolution.clone())
            .await
        {
            Ok(container) => {
                let scoped = match &request {
                    FeedRequest::Query(query) => query.partition_key.is_some(),
                    FeedRequest::ChangeFeed(feed) => feed.partition_key.is_some(),
                };
                let container = if scoped {
                    // A continuation belongs to the original container.
                    super::items::checked_partitioned_container(
                        &driver,
                        container,
                        resolution,
                        continuation.is_none(),
                    )
                    .await?
                } else {
                    container
                };
                super::container_metadata::remember_used_container(
                    &driver, &database, &name, &container,
                );
                container
            }
            Err(error) => return Ok((Err(error), None)),
        }
    };
    let activity_id = request_settings.activity_id.take();
    let session_token = request_settings.session_token.take();
    let options = request_settings.into_operation_options(None);
    if let FeedRequest::ChangeFeed(request) = &mut request {
        if let Some(FeedRequest::ChangeFeed(previous)) = progress.as_ref().map(|p| &p.request) {
            if request.range_id.is_some()
                && request.range_id == previous.range_id
                && request.feed_range.is_none()
            {
                request.feed_range.clone_from(&previous.feed_range);
            }
        } else if let Err(error) = request.resolve_range_id(&driver, &container).await? {
            return Ok((Err(error), None));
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
        let mut operation = match &request {
            FeedRequest::ChangeFeed(request) => request.operation(container.clone())?,
            FeedRequest::Query(request) => {
                if let Some(error) = request.partition_key_error(&container) {
                    return Ok((Err(error), None));
                }
                request.operation(container.clone())?
            }
        };
        operation = with_request_ids(operation, activity_id, session_token);
        let service_continuation =
            matches!(request, FeedRequest::Query(_)) && operation.is_trivial();
        let plan_options = match &request {
            FeedRequest::Query(query) => {
                let mut options =
                    plan_options.with_full_text_score_scope(query.full_text_score_scope);
                if let Some(limit) = query.max_fan_out {
                    options = options.with_max_fan_out(limit);
                }
                if let Some(mode) = query.query_plan_mode {
                    options = options.with_query_plan_mode(mode);
                }
                if let Some(window) = query.max_buffered_query_window {
                    options = options.with_max_buffered_query_window(window);
                }
                options
            }
            FeedRequest::ChangeFeed(feed) => match feed.max_fan_out {
                Some(limit) => plan_options.with_max_fan_out(limit),
                None => plan_options,
            },
        };
        let change_scope = if matches!(request, FeedRequest::ChangeFeed(_)) {
            operation.target().map(|scope| {
                (
                    scope.min_inclusive().to_hex(),
                    scope.max_exclusive().to_hex(),
                )
            })
        } else {
            None
        };
        let token = continuation.map(ContinuationToken::from_string);
        let plan = match driver
            .plan_operation(operation, &options, token.as_ref(), &plan_options)
            .await
        {
            Ok(plan) => plan,
            Err(error)
                if change_scope.is_some()
                    && token.is_some()
                    && [
                        status_codes::CLIENT_CONTINUATION_TOKEN_SHAPE_MISMATCH,
                        status_codes::CLIENT_CONTINUATION_TOKEN_UNEXPECTED_NESTED_SHAPE,
                        status_codes::CLIENT_CONTINUATION_TOKEN_INVALID_EPK_RANGE,
                    ]
                    .contains(&error.status()) =>
            {
                return Err(PyValueError::new_err(
                    "Invalid change-feed continuation for this scope.",
                ));
            }
            Err(error) => return Ok((Err(error), None)),
        };
        // Take the token from the plan, not from the customer app. The driver
        // also accepts older tokens and converts them to its current format.
        let starting_token = if change_scope.is_some() {
            match plan.to_continuation_token() {
                Ok(token) => Some(token.as_str().to_owned()),
                Err(error) => return Ok((Err(error), None)),
            }
        } else {
            None
        };
        FeedProgress {
            plan,
            driver: Arc::downgrade(&driver),
            container,
            container_link,
            continuation: starting_token,
            request,
            service_continuation,
            change_scope,
            previous_continuation: None,
        }
    };
    // Until a page starts running, a later fetch can repeat setup. Running a
    // page can move the plan forward even if it fails or is cancelled, so that
    // plan is never put back for another fetch.
    state.started = true;
    let response = match driver
        .execute_plan(
            &mut progress.plan,
            Some(progress.container.clone()),
            options,
        )
        .await
    {
        Ok(response) => response,
        Err(error) => return Ok((Err(error), None)),
    };
    let token = match (&progress.request, &response) {
        (FeedRequest::ChangeFeed(_), Some(_)) => match progress.plan.to_continuation_token() {
            Ok(token) => Some(token.as_str().to_owned()),
            Err(error) => return Ok((Err(error), None)),
        },
        (FeedRequest::Query(_), Some(page)) if progress.service_continuation => {
            page.headers().continuation.clone()
        }
        _ => None,
    };
    let previous = std::mem::replace(&mut progress.continuation, token.clone());
    if progress.change_scope.is_some() {
        progress.previous_continuation = previous;
    }
    // Ranked queries can have more buffered rows even without a service token.
    state.has_more = response.is_some();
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
    Ok((Ok(response), token))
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
            max_fan_out: prepared.getattr("max_fan_out")?.extract()?,
            body,
            partition_key: key,
            feed_range: scope.getattr("feed_range")?.extract()?,
            query_plan_mode: match query_settings
                .getattr("query_plan_mode")?
                .extract::<Option<String>>()?
                .as_deref()
            {
                None => None,
                Some("LocalPreferred") => Some(QueryPlanMode::LocalPreferred),
                Some("GatewayOnly") => Some(QueryPlanMode::GatewayOnly),
                _ => {
                    return Err(PyValueError::new_err(
                        "query_plan_mode must be LocalPreferred or GatewayOnly",
                    ))
                }
            },
            max_buffered_query_window: query_settings
                .getattr("max_buffered_query_window")?
                .extract()?,
            full_text_score_scope,
            max_item_count: query_page_size(query_settings.getattr("max_item_count")?.extract()?)?,
        }));
    }
    if op == "query_items_change_feed" {
        let mut request = serde_json::from_slice::<ChangeFeedRequest>(&body).map_err(|error| {
            PyValueError::new_err(format!("Invalid change-feed request: {error}"))
        })?;
        request.partition_key = key;
        request.max_fan_out = prepared.getattr("max_fan_out")?.extract()?;
        return Ok(FeedRequest::ChangeFeed(request));
    }
    Err(PyValueError::new_err("Unsupported item feed operation"))
}

/// Turns a page result into the response tuple returned to Python. The
/// `x-ms-continuation` header is set to the cursor's token, or removed when
/// there is none.
fn finish_page<'py>(
    py: Python<'py>,
    result: PyResult<PageResult>,
) -> PyResult<Bound<'py, PyTuple>> {
    let (result, continuation) = result?;
    let tuple = tuple_from_item_feed_result(py, result)?;
    let headers = tuple.get_item(2)?;
    let headers = headers.cast::<PyDict>()?;
    if let Some(token) = continuation {
        headers.set_item("x-ms-continuation", token)?;
    } else if headers.contains("x-ms-continuation")? {
        headers.del_item("x-ms-continuation")?;
    }
    Ok(tuple)
}

/// Reads the container link, request settings, continuation token and
/// partition key scope from the prepared request.
fn extract_cursor_inputs(
    prepared: &Bound<'_, PyAny>,
) -> PyResult<(
    String,
    RequestHeadersAndOptions,
    Option<String>,
    BindingPartitionKey,
)> {
    let (link, scope, mut request_settings) = extract_item_operation_inputs(prepared)?;
    let continuation: Option<String> = prepared
        .getattr("settings")?
        .getattr("query")?
        .getattr("continuation")?
        .extract()?;
    let op: String = prepared.getattr("op")?.extract()?;
    if op == "query_items_change_feed" {
        // The change-feed position is kept in the plan, not in the continuation
        // setting. Drop the header built from that setting and keep only an
        // `x-ms-continuation` header the customer app set itself.
        let name = azure_core::http::headers::HeaderName::from_static("x-ms-continuation");
        request_settings.custom_headers.remove(&name);
        for pair in prepared
            .getattr("headers")?
            .call_method0("items")?
            .try_iter()?
        {
            let (key, value) = pair?.extract::<(String, String)>()?;
            if key.eq_ignore_ascii_case("x-ms-continuation") {
                request_settings.custom_headers.insert(
                    name.clone(),
                    azure_core::http::headers::HeaderValue::from(value),
                );
            }
        }
    }
    Ok((link, request_settings, continuation, scope))
}

/// Checks the inputs and builds the future that fetches the cursor's next
/// page within the time limit.
fn prepare_page(
    driver: Arc<CosmosDriver>,
    prepared: &Bound<'_, PyAny>,
    cursor: &ItemFeedCursor,
    timeout_seconds: Option<f64>,
) -> PyResult<impl Future<Output = PyResult<PageResult>> + Send + 'static> {
    let deadline =
        parse_remaining_timeout(timeout_seconds)?.map(|t| tokio::time::Instant::now() + t);
    let (link, request_settings, token, scope) = extract_cursor_inputs(prepared)?;
    let request = extract_feed_request(prepared, scope)?;
    let page = fetch_next_page(
        driver,
        cursor.state.clone(),
        link,
        token,
        request_settings,
        request,
        PlanOptions::default(),
    );
    Ok(async move {
        Box::pin(with_deadline(deadline, page))
            .await
            .map_err(deadline_error)?
    })
}

/// Fetches one page with the GIL released, retaining the plan for the next fetch.
#[pyfunction]
#[pyo3(signature = (driver_handle, prepared, cursor, *, timeout_seconds=None))]
pub(crate) fn fetch_page_with_cursor<'py>(
    py: Python<'py>,
    driver_handle: &crate::runtime::DriverHandle,
    prepared: &Bound<'py, PyAny>,
    cursor: PyRef<'py, ItemFeedCursor>,
    timeout_seconds: Option<f64>,
) -> PyResult<Bound<'py, PyTuple>> {
    run_prepared_driver_operation_sync(
        py,
        driver_handle,
        "fetch_page_with_cursor",
        |driver| prepare_page(driver, prepared, &cursor, timeout_seconds),
        finish_page,
    )
}

/// Async version of `fetch_page_with_cursor`. Checks the inputs right away
/// and returns an awaitable for the next page. Cancelling the awaitable asks
/// the fetch to stop. It does not undo work already done, such as requests
/// already sent. Dropping the awaitable without cancelling it does not stop the
/// fetch, so it can still finish and move the cursor forward.
#[pyfunction]
#[pyo3(signature = (driver_handle, prepared, cursor, *, timeout_seconds=None))]
pub(crate) fn fetch_page_with_cursor_async<'py>(
    py: Python<'py>,
    driver_handle: &crate::runtime::DriverHandle,
    prepared: &Bound<'py, PyAny>,
    cursor: PyRef<'py, ItemFeedCursor>,
    timeout_seconds: Option<f64>,
) -> PyResult<Bound<'py, PyAny>> {
    run_prepared_driver_operation_async(
        py,
        driver_handle,
        "fetch_page_with_cursor_async",
        |driver| prepare_page(driver, prepared, &cursor, timeout_seconds),
        finish_page,
    )
}

#[cfg(test)]
pub(super) mod tests {
    use super::*;
    use crate::test_support::{account, connect, emulator_with_database, single_region_emulator};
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
        models::{ItemReference, PartitionKey, PartitionKeyDefinition, ResponseBody},
        options::{EndToEndOperationLatencyPolicy, Region},
    };
    use std::{
        borrow::Cow,
        collections::{BTreeSet, HashMap},
        time::Duration,
    };

    #[test]
    fn polled_range_is_unknown_when_either_position_is_unreadable() {
        let token = |position: &str| {
            let state = format!(r#"{{"root":{{"next_poll_min_epk":"{position}"}}}}"#);
            format!("c2.{}", URL_SAFE_NO_PAD.encode(state))
        };
        let missing = format!("c2.{}", URL_SAFE_NO_PAD.encode(r#"{"root":{}}"#));
        let scope = (String::new(), "FF".to_owned());

        assert_eq!(
            polled_change_range(&scope, &token("80"), &token("")),
            Some(("80".to_owned(), "FF".to_owned()))
        );
        for unreadable in [missing.as_str(), "c3.new-format"] {
            assert_eq!(polled_change_range(&scope, unreadable, &token("80")), None);
            assert_eq!(polled_change_range(&scope, &token("80"), unreadable), None);
        }
    }

    #[test]
    fn point_successor_uses_the_container_encoding() {
        let hash = PartitionKeyDefinition::from("/pk").with_version(PartitionKeyVersion::V2);
        for (point, upper) in [
            ("00".repeat(16), "00".repeat(15) + "01"),
            ("00".repeat(15) + "FF", "00".repeat(14) + "0100"),
            ("01".repeat(15) + "09", "01".repeat(15) + "0A"),
        ] {
            let range = explicit_feed_range(&point, &point, &hash).unwrap();
            assert_eq!(range.min_inclusive().to_hex(), point);
            assert_eq!(range.max_exclusive().to_hex(), upper);
        }
        let too_long = "01".repeat(17);
        assert!(explicit_feed_range(&too_long, &too_long, &hash).is_err());
        let v1 = hash.with_version(PartitionKeyVersion::V1);
        let range = explicit_feed_range("1000", "1000", &v1).unwrap();
        assert_eq!(range.max_exclusive().to_hex(), "1001");
        assert!(explicit_feed_range("10", "1000", &v1).is_err());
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
        pyo3::Python::initialize();
        let (emulator, url) = single_region_emulator("item-feed.emulator.local", "db", None);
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

        let driver = connect(
            emulator.runtime_builder(),
            account(url)
                .with_partition_failover_options(
                    crate::runtime::partition_failover_options().unwrap(),
                )
                .with_fault_injection_rules(rules)
                .unwrap(),
        )
        .await;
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
            configured_timeout_policy: Some(EndToEndOperationLatencyPolicy::new(
                Duration::from_secs(1),
            )),
            custom_headers: HashMap::from([(
                HeaderName::from_static("x-ms-max-item-count"),
                HeaderValue::from_static("2"),
            )]),
            ..RequestHeadersAndOptions::for_tests()
        }
    }

    fn page_settings_with_token_limit() -> RequestHeadersAndOptions {
        let mut settings = two_item_page_settings();
        settings.custom_headers.insert(
            HeaderName::from_static("x-ms-documentdb-responsecontinuationtokenlimitinkb"),
            HeaderValue::from_static("1"),
        );
        settings
    }

    #[tokio::test]
    async fn query_pages_do_not_generate_continuations_during_iteration() {
        let (_emulator, driver) = setup(7).await;
        let cursor = ItemFeedCursor::default();
        let mut fetches = 0;
        loop {
            let result = fetch_next_query_page(
                driver.clone(),
                cursor.state.clone(),
                "dbs/db/colls/c".into(),
                None,
                two_item_page_settings(),
            )
            .await
            .unwrap();
            let exhausted = result.0.as_ref().unwrap().is_none();
            assert!(result.1.is_none());
            Python::attach(|py| {
                let ordinary = finish_page(py, Ok(result)).unwrap();
                assert_eq!(ordinary.len(), 5);
                let headers = ordinary.get_item(2).unwrap();
                let header: Option<String> = headers
                    .call_method1("get", ("x-ms-continuation",))
                    .unwrap()
                    .extract()
                    .unwrap();
                assert!(header.is_none());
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
        let (rows, _) = fetch_query_ids(&driver, &cursor.state, None).await;
        assert!(rows.is_some());
        assert!(!cursor.can_retry_setup());
        let _in_flight = cursor.state.lock().await;
        assert!(cursor.has_more());
        assert!(cursor.continuation_supported());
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

    async fn fetch_next_query_page(
        driver: Arc<CosmosDriver>,
        state: Arc<Mutex<CursorState>>,
        container_link: String,
        continuation: Option<String>,
        request_settings: RequestHeadersAndOptions,
    ) -> PyResult<PageResult> {
        fetch_next_page(
            driver,
            state,
            container_link,
            continuation,
            request_settings,
            query_request("SELECT * FROM c"),
            PlanOptions::default().with_query_plan_mode(QueryPlanMode::GatewayOnly),
        )
        .await
    }

    async fn fetch_query_ids(
        driver: &Arc<CosmosDriver>,
        state: &Arc<Mutex<CursorState>>,
        token: Option<String>,
    ) -> (Option<Vec<String>>, Option<String>) {
        let (rows, token) =
            fetch_feed_rows(driver, state, &query_request("SELECT * FROM c"), token).await;
        (
            rows.map(|rows| {
                rows.iter()
                    .map(|row| row["id"].as_str().unwrap().to_owned())
                    .collect()
            }),
            token,
        )
    }

    /// Reads every remaining query page and returns all item IDs.
    async fn drain_query_ids(
        driver: &Arc<CosmosDriver>,
        state: &Arc<Mutex<CursorState>>,
        mut token: Option<String>,
    ) -> Vec<String> {
        let mut rows = Vec::new();
        for _ in 0..100 {
            let (page, next) = fetch_query_ids(driver, state, token).await;
            token = next;
            match page {
                Some(page) => rows.extend(page),
                None => return rows,
            }
        }
        panic!("query did not drain");
    }

    /// A cross-partition query request for `sql` with default settings.
    fn query_request(sql: &str) -> FeedRequest {
        FeedRequest::Query(QueryRequest {
            body: serde_json::to_vec(&serde_json::json!({"query": sql})).unwrap(),
            partition_key: None,
            feed_range: None,
            query_plan_mode: None,
            max_fan_out: None,
            max_buffered_query_window: None,
            full_text_score_scope: FullTextScoreScope::Global,
            max_item_count: None,
        })
    }

    #[test]
    fn query_page_size_preserves_server_choice_and_checks_typed_limit() {
        pyo3::Python::initialize();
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
            "query_plan_mode",
            "partition_key",
            "full_text_score_scope",
            "max_item_count",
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
                "query_plan_mode" => query.query_plan_mode = Some(QueryPlanMode::LocalPreferred),
                "partition_key" => query.partition_key = Some(PartitionKey::from("key-5")),
                "full_text_score_scope" => query.full_text_score_scope = FullTextScoreScope::Local,
                "max_item_count" => query.max_item_count = Some(MaxItemCountHint::ServerDecides),
                _ => unreachable!(),
            }
            let error = fetch_next_page(
                driver.clone(),
                state.clone(),
                "dbs/db/colls/c".into(),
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
                "dbs/db/colls/c".into(),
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
        fetch_feed_rows_with_settings(driver, state, request, token, two_item_page_settings()).await
    }

    async fn fetch_feed_rows_with_settings(
        driver: &Arc<CosmosDriver>,
        state: &Arc<Mutex<CursorState>>,
        request: &FeedRequest,
        token: Option<String>,
        options: RequestHeadersAndOptions,
    ) -> (Option<Vec<serde_json::Value>>, Option<String>) {
        let (response, token) = fetch_next_page(
            driver.clone(),
            state.clone(),
            "dbs/db/colls/c".into(),
            token,
            options,
            request.clone(),
            PlanOptions::default().with_query_plan_mode(QueryPlanMode::GatewayOnly),
        )
        .await
        .unwrap();
        let rows = response.unwrap().map(query_rows);
        (rows, token)
    }

    fn query_rows(response: CosmosResponse) -> Vec<serde_json::Value> {
        match response.body().clone() {
            azure_data_cosmos_driver::models::ResponseBody::Bytes(bytes) => {
                let envelope: serde_json::Value = serde_json::from_slice(&bytes).unwrap();
                envelope["Documents"].as_array().unwrap().clone()
            }
            body => body.into_items::<serde_json::Value>().unwrap(),
        }
    }

    /// Reads every remaining page of `request` on a new cursor and returns all
    /// rows.
    async fn drain_feed_rows(
        driver: &Arc<CosmosDriver>,
        request: &FeedRequest,
        token: Option<String>,
    ) -> Vec<serde_json::Value> {
        drain_feed_rows_with_settings(driver, request, token, two_item_page_settings).await
    }

    async fn drain_query_with_token_limit(
        driver: &Arc<CosmosDriver>,
        request: &QueryRequest,
    ) -> Vec<serde_json::Value> {
        drain_feed_rows_with_settings(
            driver,
            &FeedRequest::Query(request.clone()),
            None,
            page_settings_with_token_limit,
        )
        .await
    }

    async fn drain_feed_rows_with_settings(
        driver: &Arc<CosmosDriver>,
        request: &FeedRequest,
        mut token: Option<String>,
        page_settings: fn() -> RequestHeadersAndOptions,
    ) -> Vec<serde_json::Value> {
        let state = Arc::new(Mutex::new(CursorState::default()));
        let mut all = Vec::new();
        for _ in 0..100 {
            let (rows, next) =
                fetch_feed_rows_with_settings(driver, &state, request, token, page_settings())
                    .await;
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
            for _ in 0..100 {
                let (page, _) = fetch_feed_rows(&driver, &state, &request, None).await;
                let Some(page) = page else { break };
                all.extend(page);
                let token = state.lock().await.query_continuation().unwrap();
                assert_eq!(
                    drain_feed_rows(&driver, &request, token).await,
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
            query_plan_mode: None,
            max_fan_out: None,
            max_buffered_query_window: None,
            full_text_score_scope: FullTextScoreScope::Global,
            max_item_count: None,
        });
        let state = Arc::new(Mutex::new(CursorState::default()));
        let (response, token) = fetch_next_page(
            driver.clone(),
            state.clone(),
            "dbs/db/colls/c".into(),
            None,
            page_settings_with_token_limit(),
            request.clone(),
            PlanOptions::default(),
        )
        .await
        .unwrap();
        let response = response.unwrap().unwrap();
        assert_eq!(token, response.headers().continuation);
        assert_eq!(state.lock().await.query_continuation().unwrap(), token);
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
        let remaining = drain_feed_rows_with_settings(
            &driver,
            &request,
            Some(token),
            page_settings_with_token_limit,
        )
        .await;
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
                if all.is_empty() {
                    let mut cursor = state.lock().await;
                    assert!(!cursor.continuation_unsupported);
                    assert!(cursor.query_continuation().is_err());
                }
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
            let (result, token) = fetch_next_page(
                driver.clone(),
                cursor.state.clone(),
                "dbs/db/colls/c".into(),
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
            query_plan_mode: None,
            max_fan_out: None,
            max_buffered_query_window: None,
            full_text_score_scope: FullTextScoreScope::Global,
            max_item_count: None,
        };
        let rows = drain_feed_rows(&driver, &FeedRequest::Query(request.clone()), None).await;
        assert_eq!(rows.len(), 9);
        assert!(rows.iter().all(|row| row["tenant"] == "tenant-1"));
        let limited_rows = drain_query_with_token_limit(&driver, &request).await;
        assert_eq!(limited_rows, rows);
        request.partition_key = Some(partition_key_from_json(r#"["tenant-1","key-5"]"#).unwrap());
        let rows = drain_query_with_token_limit(&driver, &request).await;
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
    async fn customer_processing_time_does_not_expire_retained_plan() {
        let (_emulator, driver) = setup(12).await;
        let state = Arc::new(Mutex::new(CursorState::default()));
        let (first, token) = fetch_query_ids(&driver, &state, None).await;
        tokio::time::sleep(Duration::from_millis(1100)).await;
        let rest = drain_query_ids(&driver, &state, token).await;
        assert_eq!(first.unwrap().len() + rest.len(), 12);
    }

    #[tokio::test]
    async fn cursor_rejects_concurrent_use_and_cannot_skip_a_failed_page() {
        let (_emulator, driver) = setup(9).await;
        let state = Arc::new(Mutex::new(CursorState::default()));
        let guard = state.lock().await;
        assert!(fetch_next_query_page(
            driver.clone(),
            state.clone(),
            "dbs/db/colls/c".into(),
            None,
            two_item_page_settings(),
        )
        .await
        .is_err());
        drop(guard);
        let (_first, token) = fetch_query_ids(&driver, &state, None).await;
        let (_other_emulator, other_driver) = setup(0).await;
        for client in [other_driver, driver.clone()] {
            assert!(fetch_next_query_page(
                client,
                state.clone(),
                "dbs/db/colls/c".into(),
                token.clone(),
                two_item_page_settings(),
            )
            .await
            .is_err());
        }
        let restarted = Arc::new(Mutex::new(CursorState::default()));
        assert_eq!(drain_query_ids(&driver, &restarted, None).await.len(), 9);
    }

    #[tokio::test]
    async fn empty_query_exhausts_the_cursor() {
        let (_emulator, driver) = setup(0).await;
        let empty = Arc::new(Mutex::new(CursorState::default()));
        assert!(drain_query_ids(&driver, &empty, None).await.is_empty());
        assert!(!empty.lock().await.has_more);
    }

    #[tokio::test]
    async fn query_partition_split_preserves_remaining_rows() {
        let (emulator, driver) = setup(31).await;
        let state = Arc::new(Mutex::new(CursorState::default()));
        let (first, token) = fetch_query_ids(&driver, &state, None).await;
        emulator
            .store()
            .split_partition("db", "c", 0, Duration::ZERO);
        emulator.store().drain_pending_control_plane().await;
        assert_eq!(
            emulator.store().child_partition_ids("db", "c", &[0]).len(),
            2
        );
        let rest = drain_query_ids(&driver, &state, token).await;
        let all: Vec<_> = first.unwrap().into_iter().chain(rest).collect();
        assert_eq!(all.len(), 31);
        assert_eq!(
            all.into_iter().collect::<BTreeSet<_>>(),
            (0..31).map(|i| i.to_string()).collect()
        );
    }

    pub(in crate::wire) async fn setup_fault(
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
            let identity = String::from("dbs/db/colls/other");
            let (result, token) = fetch_next_query_page(
                driver.clone(),
                cursor.state.clone(),
                identity.clone(),
                None,
                two_item_page_settings(),
            )
            .await
            .unwrap();
            assert!(result.is_err(), "{operation}");

            assert!(token.is_none(), "{operation}");
            assert!(rule.hit_count() > 0, "{operation}");
            let setup_failed = operation != "QueryItem";
            if !setup_failed {
                let service = result.unwrap_err();
                let attached = CosmosError::builder()
                    .with_status(status_codes::CLIENT_BUFFERED_QUERY_REQUIRES_FINITE_WINDOW)
                    .with_response(service.response().unwrap().clone())
                    .build();
                Python::attach(|py| {
                    let expected = tuple_from_item_feed_result(py, Err(service)).unwrap();
                    let actual = tuple_from_item_feed_result(py, Err(attached)).unwrap();
                    super::super::response::assert_same_response(&expected, &actual);
                });
            }
            assert_eq!(cursor.can_retry_setup(), setup_failed, "{operation}");
            {
                let state = cursor.state.lock().await;
                assert_eq!(state.started, !setup_failed, "{operation}");
                assert!(state.progress.is_none(), "{operation}");
            }
            rule.disable();
            let retry = fetch_next_query_page(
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
                assert!(error.to_string().contains(
                    "Feed cursor failed; resume using the last delivered continuation token"
                ));
            }
        }
    }

    #[tokio::test]
    async fn cancellation_before_execution_does_not_start_cursor() {
        for operation in ["MetadataReadContainer", "QueryItem"] {
            let (driver, rule) = setup_fault(operation, Duration::from_secs(60)).await;
            let cursor = ItemFeedCursor::default();
            let mut options = two_item_page_settings();
            options.configured_timeout_policy = None;
            let fetch = tokio::spawn(fetch_next_query_page(
                driver.clone(),
                cursor.state.clone(),
                String::from("dbs/db/colls/other"),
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
            let retry = fetch_next_query_page(
                driver,
                cursor.state.clone(),
                String::from("dbs/db/colls/other"),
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

    #[tokio::test]
    async fn queries_inherit_the_driver_limit_unless_overridden() {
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
            let mut ranged = query_request("SELECT * FROM c");
            if let FeedRequest::Query(ref mut query) = ranged {
                query.feed_range = Some(("".into(), "FF".into()));
            }
            for mut request in [query_request("SELECT * FROM c"), ranged] {
                let explicit_range =
                    matches!(&request, FeedRequest::Query(q) if q.feed_range.is_some());
                if partition_count > 100 {
                    let (result, _) = fetch_next_page(
                        driver.clone(),
                        Arc::new(Mutex::new(CursorState::default())),
                        "dbs/db/colls/c".into(),
                        None,
                        two_item_page_settings(),
                        request.clone(),
                        PlanOptions::default().with_query_plan_mode(QueryPlanMode::GatewayOnly),
                    )
                    .await
                    .unwrap();
                    assert_eq!(
                        result.unwrap_err().status(),
                        status_codes::CLIENT_CROSS_PARTITION_FAN_OUT_EXCEEDED
                    );
                    if let FeedRequest::Query(q) = &mut request {
                        q.max_fan_out = Some(partition_count);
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
                        token = state.lock().await.query_continuation().unwrap();
                        assert!(token.is_some(), "resuming must not restart the query");
                        state = Arc::new(Mutex::new(CursorState::default()));
                        if let FeedRequest::Query(q) = &mut request {
                            q.max_fan_out = Some(1);
                        }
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

    #[tokio::test]
    async fn gateway_only_range_query_requests_exactly_one_plan() {
        let rule = Arc::new(
            FaultInjectionRuleBuilder::new(
                "count-query-plans",
                FaultInjectionResultBuilder::new()
                    .with_delay(Duration::from_millis(1))
                    .build(),
            )
            .with_condition(
                FaultInjectionConditionBuilder::new()
                    .with_operation_type("MetadataQueryPlan".parse().unwrap())
                    .build(),
            )
            .build(),
        );
        let (_emulator, driver) =
            setup_with_fault_rules(3, PartitionKeyDefinition::from("/pk"), vec![rule.clone()])
                .await;
        let mut request = query_request("SELECT * FROM c ORDER BY c.id");
        if let FeedRequest::Query(ref mut query) = request {
            query.query_plan_mode = Some(QueryPlanMode::GatewayOnly);
            query.feed_range = Some(("".into(), "FF".into()));
        }
        let (result, _) = fetch_next_page(
            driver,
            Arc::new(Mutex::new(CursorState::default())),
            String::from("dbs/db/colls/c"),
            None,
            two_item_page_settings(),
            request,
            PlanOptions::default(),
        )
        .await
        .unwrap();
        assert!(result.unwrap().is_some());
        assert_eq!(rule.hit_count(), 1);
    }

    #[tokio::test]
    async fn complete_key_query_sends_no_gateway_plan_request() {
        let (driver, rule) = setup_fault("MetadataQueryPlan", Duration::ZERO).await;
        let mut request = query_request("SELECT * FROM c");
        if let FeedRequest::Query(ref mut query) = request {
            query.partition_key = Some(PartitionKey::from("customer-501"));
        }
        let (result, _) = fetch_next_page(
            driver,
            Arc::new(Mutex::new(CursorState::default())),
            String::from("dbs/db/colls/c"),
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

    #[test]
    fn query_inputs_preserve_body_bytes_and_read_scope_separately() {
        pyo3::Python::initialize();
        Python::attach(|py| {
            let namespace = py
                .import("types")
                .unwrap()
                .getattr("SimpleNamespace")
                .unwrap();
            let prepared = super::super::settings::tests::prepared(py, "query_items");
            let scope = namespace.call0().unwrap();
            let body = br#"{ "parameters": [{"name":"@p","value":[null,true,9007199254740993,1e+02,"\u0041"]}], "query": "SELECT VALUE @p" }"#;
            prepared
                .setattr("body_bytes", pyo3::types::PyBytes::new(py, body))
                .unwrap();
            prepared.setattr("query_scope", &scope).unwrap();
            prepared.setattr("max_fan_out", 101).unwrap();
            let settings = prepared.getattr("settings").unwrap();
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
                .setattr("query_plan_mode", "GatewayOnly")
                .unwrap();
            settings
                .getattr("query")
                .unwrap()
                .setattr("max_item_count", 5)
                .unwrap();
            scope.setattr("feed_range", ("00", "AA")).unwrap();
            let FeedRequest::Query(query) =
                extract_feed_request(&prepared, BindingPartitionKey::CrossPartition).unwrap()
            else {
                panic!("expected retained query");
            };
            assert_eq!(query.body, body);
            assert_eq!(query.feed_range, Some(("00".into(), "AA".into())));
            assert_eq!(query.max_fan_out, Some(101));
            assert!(query.partition_key.is_none());
            assert_eq!(query.max_buffered_query_window, Some(1));
            assert_eq!(query.full_text_score_scope, FullTextScoreScope::Local);
            assert_eq!(query.query_plan_mode, Some(QueryPlanMode::GatewayOnly));
            assert_eq!(
                query.max_item_count,
                Some(MaxItemCountHint::Limit(NonZeroU32::new(5).unwrap()))
            );

            prepared.setattr("query_scope", py.None()).unwrap();
            prepared
                .setattr(
                    "body_bytes",
                    pyo3::types::PyBytes::new(
                        py,
                        br#"{"query":"SELECT * FROM c","partition_key":"[\"tenant\"]"}"#,
                    ),
                )
                .unwrap();
            let error = match extract_feed_request(&prepared, BindingPartitionKey::CrossPartition) {
                Err(error) => error,
                Ok(_) => panic!("query without typed scope was accepted"),
            };
            assert!(error.is_instance_of::<PyTypeError>(py));
            assert!(error.to_string().contains("query_scope"));
        });
    }

    #[test]
    fn retained_query_rejects_untyped_components_before_execution() {
        pyo3::Python::initialize();
        Python::attach(|py| {
            let namespace = py
                .import("types")
                .unwrap()
                .getattr("SimpleNamespace")
                .unwrap();
            let key = namespace.call0().unwrap();
            key.setattr("kind", "components").unwrap();
            key.setattr("values", PyTuple::new(py, [PyDict::new(py)]).unwrap())
                .unwrap();
            let prepared = super::super::settings::tests::prepared(py, "query_items");
            prepared.setattr("container_link", "dbs/d/colls/c").unwrap();
            prepared.setattr("partition_key", key).unwrap();
            let error = match extract_cursor_inputs(&prepared) {
                Err(error) => error,
                Ok(_) => panic!("query accepted an untyped partition-key component"),
            };
            assert!(error.is_instance_of::<PyTypeError>(py));
            assert!(error
                .to_string()
                .contains("Unsupported partition-key component"));
        });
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
        }
        let (rows, token) = fetch_feed_rows_with_settings(
            &driver,
            &Arc::new(Mutex::new(CursorState::default())),
            &request,
            None,
            page_settings_with_token_limit(),
        )
        .await;
        assert!(expected_token.len() > 1024);
        assert_eq!(token.as_deref(), Some(expected_token.as_str()));
        assert_eq!(rows.unwrap(), vec![serde_json::json!({"id":"order-1"})]);
        assert_eq!(rule.hit_count(), 1);
    }

    #[tokio::test]
    async fn query_scopes_are_not_ignored() {
        let (_emulator, driver) = setup(12).await;
        let container = driver
            .resolve_container("db", "c", Default::default())
            .await
            .unwrap();
        let mut request = QueryRequest {
            body: br#"{"query":"SELECT * FROM c"}"#.to_vec(),
            partition_key: Some(partition_key_from_json(r#"["key-5"]"#).unwrap()),
            feed_range: None,
            query_plan_mode: None,
            max_fan_out: None,
            max_buffered_query_window: None,
            full_text_score_scope: FullTextScoreScope::Global,
            max_item_count: Some(MaxItemCountHint::Limit(NonZeroU32::new(5).unwrap())),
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

        let rows = drain_query_with_token_limit(&driver, &request).await;
        assert_eq!(rows.len(), 12);
        request.feed_range = Some(("".into(), "FF".into()));
        let ranged_rows = drain_query_with_token_limit(&driver, &request).await;
        assert_eq!(ranged_rows, rows);
        let ranges = driver
            .resolve_all_partition_key_ranges(&container, false)
            .await
            .unwrap()
            .unwrap();
        let mut all = Vec::new();
        for range in ranges {
            request.feed_range = Some((range.min_inclusive.to_hex(), range.max_exclusive.to_hex()));
            all.extend(drain_query_with_token_limit(&driver, &request).await);
        }
        assert_eq!(all.len(), 12);
        let ids: BTreeSet<_> = all.iter().map(|row| row["id"].as_str().unwrap()).collect();
        assert_eq!(ids.len(), 12);
    }

    #[tokio::test]
    async fn retained_reads_preserve_consistency_choices_across_pages() {
        use azure_data_cosmos_driver::{
            in_memory_emulator::ConsistencyLevel,
            options::{OperationOptionsBuilder, ReadConsistencyStrategy},
        };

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

        pyo3::Python::initialize();
        for client_strategy in [None, Some(ReadConsistencyStrategy::Session)] {
            let url = Url::parse("https://feed-consistency.emulator.local").unwrap();
            let observed = Arc::new(Requests::default());
            let emulator = emulator_with_database(
                VirtualAccountConfig::new(vec![VirtualRegion::new("East US", url.clone())])
                    .unwrap()
                    .with_consistency(ConsistencyLevel::Session),
                "db",
                Some(observed.clone()),
            );
            emulator.store().create_container_with_config(
                "db",
                "c",
                PartitionKeyDefinition::from("/pk"),
                ContainerConfig::new()
                    .with_partition_count(1)
                    .build()
                    .unwrap(),
            );

            let mut defaults = OperationOptionsBuilder::new().build();
            defaults.read_consistency_strategy = client_strategy;
            let driver = connect(
                emulator.runtime_builder(),
                account(url).with_operation_options(defaults),
            )
            .await;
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
            for strategy in [None, Some("Default"), Some("Eventual"), Some("Session")] {
                observed.0.lock().unwrap().clear();
                let request = query_request("SELECT * FROM c");
                let state = Arc::new(Mutex::new(CursorState::default()));
                let mut continuation = None;
                let mut finished = false;
                for _ in 0..10 {
                    let settings = Python::attach(|py| {
                        let prepared = super::super::settings::tests::prepared(py, "query_items");
                        let settings = prepared.getattr("settings").unwrap();
                        settings
                            .setattr("read_consistency_strategy", strategy)
                            .unwrap();
                        settings
                            .getattr("query")
                            .unwrap()
                            .setattr("max_item_count", 1)
                            .unwrap();
                        super::super::settings::extract_settings(&prepared).unwrap()
                    });
                    let result = fetch_next_page(
                        driver.clone(),
                        state.clone(),
                        String::from("dbs/db/colls/c"),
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
                        Some(_) => {}
                    }
                }
                assert!(finished, "{strategy:?}");
                let requests = observed.0.lock().unwrap();
                assert!(!requests.is_empty());
                let expected = strategy
                    .or(client_strategy.map(|s| s.as_str()))
                    .filter(|s| *s != "Default");
                for (observed_strategy, has_token) in requests.iter() {
                    assert_eq!(observed_strategy.as_deref(), expected, "{strategy:?}");
                    if strategy == Some("Eventual") {
                        assert!(
                            !has_token,
                            "Eventual must not select a cached session token"
                        );
                    }
                }
            }
        }
    }

    #[tokio::test]
    async fn query_sends_throughput_bucket_and_honors_excluded_regions() {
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

        pyo3::Python::initialize();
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
            let emulator = emulator_with_database(
                VirtualAccountConfig::new(vec![
                    VirtualRegion::new(w, url.clone()),
                    VirtualRegion::new(r, Url::parse("https://eastus.emulator.local").unwrap()),
                ])
                .unwrap(),
                "db",
                Some(observed.clone()),
            );
            emulator.store().create_container_with_config(
                "db",
                "c",
                PartitionKeyDefinition::from("/pk"),
                ContainerConfig::new()
                    .with_partition_count(3)
                    .build()
                    .unwrap(),
            );

            let driver = connect(
                emulator.runtime_builder(),
                account(url).with_preferred_regions(vec![Region::WEST_US, Region::EAST_US]),
            )
            .await;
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
            let mut continuation = None;
            let mut rows = Vec::new();
            let mut exhausted = false;
            for _ in 0..30 {
                let options = Python::attach(|py| {
                    let prepared = super::super::settings::tests::prepared(py, "query_items");
                    prepared
                        .getattr("headers")
                        .unwrap()
                        .set_item("x-ms-cosmos-throughput-bucket", "2")
                        .unwrap();
                    let settings = prepared.getattr("settings").unwrap();
                    settings.setattr("throughput_bucket", 3).unwrap();
                    settings.setattr("excluded_locations", &exclusions).unwrap();
                    settings
                        .getattr("query")
                        .unwrap()
                        .setattr("max_item_count", 2)
                        .unwrap();
                    super::super::settings::extract_settings(&prepared).unwrap()
                });
                let (response, token) = fetch_next_query_page(
                    driver.clone(),
                    state.clone(),
                    String::from("dbs/db/colls/c"),
                    continuation,
                    options,
                )
                .await
                .unwrap();
                continuation = token;
                let Some(response) = response.unwrap() else {
                    exhausted = true;
                    break;
                };
                rows.extend(query_rows(response));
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

    /// A change-feed request over the whole container.
    fn change_request(mode: &str, start: &str) -> ChangeFeedRequest {
        ChangeFeedRequest {
            mode: mode.into(),
            start: start.into(),
            partition_key: None,
            feed_range: None,
            requested_range: None,
            range_id: None,
            max_fan_out: None,
        }
    }

    /// Fetches one change-feed page on a new cursor.
    async fn fetch_change_page(
        driver: &Arc<CosmosDriver>,
        request: &ChangeFeedRequest,
        token: Option<String>,
    ) -> PyResult<PageResult> {
        fetch_next_page(
            driver.clone(),
            Arc::new(Mutex::new(CursorState::default())),
            "dbs/db/colls/c".into(),
            token,
            two_item_page_settings(),
            FeedRequest::ChangeFeed(request.clone()),
            PlanOptions::default().with_query_plan_mode(QueryPlanMode::GatewayOnly),
        )
        .await
    }

    #[tokio::test]
    async fn change_feed_token_resumes_after_new_writes() {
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
            let token = fetch_change_page(&driver, &request, None)
                .await
                .unwrap()
                .1
                .unwrap();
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
            let result = fetch_change_page(&driver, &request, Some(token))
                .await
                .unwrap();
            let response = result.0.unwrap().unwrap();
            let ResponseBody::Bytes(body) = response.body() else {
                panic!("expected a change-feed body")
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
    async fn change_feed_cursor_reads_two_pages_in_both_modes() {
        let (_emulator, driver) = setup(7).await;
        for mode in ["LatestVersion", "AllVersionsAndDeletes"] {
            let mut request = change_request(mode, "Now");
            request.partition_key = Some(PartitionKey::from("key-5"));
            let state = Arc::new(Mutex::new(CursorState::default()));
            let mut token = None;
            for page in 0..2 {
                let result = fetch_next_page(
                    driver.clone(),
                    state.clone(),
                    "dbs/db/colls/c".into(),
                    token,
                    two_item_page_settings(),
                    FeedRequest::ChangeFeed(request.clone()),
                    PlanOptions::default().with_query_plan_mode(QueryPlanMode::GatewayOnly),
                )
                .await
                .unwrap();
                assert!(result.0.unwrap().is_some(), "{mode} page {page}");
                token = result.1;
                assert!(token.is_some(), "{mode} page {page}");
                assert!(state.lock().await.progress.is_some(), "{mode} page {page}");
            }
        }
    }

    #[tokio::test]
    async fn change_feed_tokens_not_from_this_sdk_are_rejected_before_setup() {
        let (_emulator, driver) = setup(0).await;
        let other_format_token = azure_core::base64::encode(
            br#"{"v":"v2","mode":"LatestVersion","continuation":{"v":"v2"}}"#,
        );
        for mode in ["LatestVersion", "AllVersionsAndDeletes"] {
            for token in ["42", "\"42\"", other_format_token.as_str(), "cf1.other"] {
                let state = Arc::new(Mutex::new(CursorState::default()));
                let error = fetch_next_page(
                    driver.clone(),
                    state.clone(),
                    "dbs/missing/colls/missing".into(),
                    Some(token.to_owned()),
                    two_item_page_settings(),
                    FeedRequest::ChangeFeed(change_request(mode, "Now")),
                    PlanOptions::default(),
                )
                .await
                .unwrap_err();
                Python::attach(|py| {
                    assert!(error.is_instance_of::<PyValueError>(py), "{token}");
                });
                assert!(error
                    .to_string()
                    .contains("Use a token returned by the change feed"));
                assert!(!state.lock().await.started);
            }
        }
    }

    #[test]
    fn change_feed_inputs_keep_a_customer_header_apart_from_the_sdk_token() {
        pyo3::Python::initialize();
        Python::attach(|py| {
            for name in [None, Some("x-ms-continuation"), Some("X-MS-CONTINUATION")] {
                let namespace = py
                    .import("types")
                    .unwrap()
                    .getattr("SimpleNamespace")
                    .unwrap();
                let key = PyDict::new(py);
                key.set_item("kind", "cross_partition").unwrap();
                key.set_item("values", PyTuple::empty(py)).unwrap();
                let kwargs = PyDict::new(py);
                kwargs.set_item("protocol_version", 4).unwrap();
                kwargs.set_item("op", "query_items_change_feed").unwrap();
                kwargs.set_item("container_link", "dbs/db/colls/c").unwrap();
                kwargs
                    .set_item("partition_key", namespace.call((), Some(&key)).unwrap())
                    .unwrap();
                let headers = PyDict::new(py);
                if let Some(name) = name {
                    headers.set_item(name, "customer-header").unwrap();
                }
                kwargs.set_item("headers", headers).unwrap();
                let settings = super::super::settings::test_settings(py);
                settings
                    .getattr("query")
                    .unwrap()
                    .setattr("continuation", "c2.sdk-token")
                    .unwrap();
                kwargs.set_item("settings", settings).unwrap();
                let prepared = namespace.call((), Some(&kwargs)).unwrap();
                let (_, request_settings, token, _) = extract_cursor_inputs(&prepared).unwrap();
                assert_eq!(token.as_deref(), Some("c2.sdk-token"));
                assert_eq!(
                    request_settings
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
        use azure_core::http::Request;
        use azure_data_cosmos_driver::in_memory_emulator::RequestObserver;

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

        pyo3::Python::initialize();
        let observed = Arc::new(Requests::default());
        let (emulator, url) =
            single_region_emulator("headers.emulator.local", "db", Some(observed.clone()));
        emulator.store().create_container_with_config(
            "db",
            "c",
            PartitionKeyDefinition::from("/pk"),
            ContainerConfig::new()
                .with_partition_count(1)
                .build()
                .unwrap(),
        );

        let driver = connect(emulator.runtime_builder(), account(url)).await;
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
        // First send the change feed with only the SDK's own headers, then
        // through a cursor with the customer's headers. Both must match.
        let driver_options = RequestHeadersAndOptions {
            custom_headers: options.custom_headers.clone(),
            ..Default::default()
        }
        .into_operation_options(None);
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
        let (_, token) = fetch_next_page(
            driver.clone(),
            Arc::new(Mutex::new(CursorState::default())),
            "dbs/db/colls/c".into(),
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

    #[derive(Debug, Default)]
    struct ChangeFeedHosts(std::sync::Mutex<Vec<String>>);

    impl RequestObserver for ChangeFeedHosts {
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
                self.0
                    .lock()
                    .unwrap()
                    .push(request.url().host_str().unwrap().to_owned());
            }
        }
    }

    async fn regional_change_feed(
        excluded: &[&str],
        rules: Vec<Arc<FaultInjectionRule>>,
    ) -> (Arc<CosmosDriver>, Arc<ChangeFeedHosts>) {
        use azure_data_cosmos_driver::in_memory_emulator::ReplicationConfig;

        pyo3::Python::initialize();
        let west = Url::parse("https://westus.emulator.local").unwrap();
        let east = Url::parse("https://eastus.emulator.local").unwrap();
        let hosts = Arc::new(ChangeFeedHosts::default());
        let emulator = emulator_with_database(
            VirtualAccountConfig::new(vec![
                VirtualRegion::new("West US", west.clone()),
                VirtualRegion::new("East US", east),
            ])
            .unwrap()
            .with_replication_config(ReplicationConfig::immediate()),
            "db",
            Some(hosts.clone()),
        );
        emulator.store().create_container_with_config(
            "db",
            "c",
            PartitionKeyDefinition::from("/pk"),
            ContainerConfig::new()
                .with_partition_count(1)
                .build()
                .unwrap(),
        );

        let driver = connect(
            emulator.runtime_builder(),
            account(west)
                .with_preferred_regions(vec![Region::WEST_US, Region::EAST_US])
                .with_partition_failover_options(
                    crate::runtime::partition_failover_options().unwrap(),
                )
                .with_fault_injection_rules(rules)
                .unwrap()
                .with_operation_options(
                    azure_data_cosmos_driver::options::OperationOptionsBuilder::new()
                        .with_excluded_regions(excluded.iter().map(|r| r.to_string()).collect())
                        .build(),
                ),
        )
        .await;
        (driver, hosts)
    }

    #[tokio::test]
    async fn change_feed_honors_client_and_per_call_excluded_regions() {
        let (driver, hosts) = regional_change_feed(&["West US"], vec![]).await;
        for (excluded, expected) in [
            (None, "eastus.emulator.local"),
            (Some("East US"), "westus.emulator.local"),
        ] {
            let mut options = two_item_page_settings();
            options.excluded_regions = excluded.map(|r| [r.to_owned()].into_iter().collect());
            let (page, _) = fetch_next_page(
                driver.clone(),
                Arc::new(Mutex::new(CursorState::default())),
                "dbs/db/colls/c".into(),
                None,
                options,
                FeedRequest::ChangeFeed(change_request("LatestVersion", "Now")),
                PlanOptions::default(),
            )
            .await
            .unwrap();
            assert!(page.unwrap().is_some());
            let requests = std::mem::take(&mut *hosts.0.lock().unwrap());
            assert!(!requests.is_empty());
            assert!(requests.iter().all(|host| host == expected), "{requests:?}");
        }
    }

    #[tokio::test]
    async fn change_feed_resumes_in_another_region_after_connection_failure() {
        use azure_data_cosmos_driver::fault_injection::{
            FaultInjectionErrorType, FaultOperationType,
        };

        let outage = Arc::new(
            FaultInjectionRuleBuilder::new(
                "west-change-feed-down",
                FaultInjectionResultBuilder::new()
                    .with_error(FaultInjectionErrorType::ConnectionError)
                    .build(),
            )
            .with_condition(
                FaultInjectionConditionBuilder::new()
                    .with_operation_type(FaultOperationType::ChangeFeedItem)
                    .with_region(Region::WEST_US)
                    .build(),
            )
            .build(),
        );
        outage.disable();
        let (driver, hosts) = regional_change_feed(&[], vec![outage.clone()]).await;
        let container = driver
            .resolve_container("db", "c", Default::default())
            .await
            .unwrap();
        let request = change_request("LatestVersion", "Beginning");
        let mut checkpoint = None;
        for (id, expected_host) in [
            ("before", "westus.emulator.local"),
            ("after", "eastus.emulator.local"),
        ] {
            driver
                .execute_operation(
                    CosmosOperation::create_item(ItemReference::from_name(
                        &container,
                        PartitionKey::from("key"),
                        id,
                    ))
                    .with_body(
                        serde_json::to_vec(&serde_json::json!({"id": id, "pk": "key"})).unwrap(),
                    ),
                    Default::default(),
                )
                .await
                .unwrap();
            if checkpoint.is_some() {
                outage.enable();
            }
            let (page, next) = fetch_change_page(&driver, &request, checkpoint)
                .await
                .unwrap();
            let rows = query_rows(page.unwrap().unwrap());
            assert_eq!(rows.len(), 1);
            assert_eq!(rows[0]["current"]["id"], id);
            let requests = std::mem::take(&mut *hosts.0.lock().unwrap());
            assert_eq!(requests, [expected_host]);
            assert!(next.as_ref().is_some_and(|token| !token.is_empty()));
            checkpoint = next;
        }
        assert!(outage.hit_count() > 0);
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
            // Resume on a new cursor, then keep it for the remaining pages.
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
            Python::attach(|py| assert!(error.is_instance_of::<PyValueError>(py), "{case}"));
        }
    }

    #[tokio::test]
    async fn change_feed_over_more_than_one_partition_keeps_the_plan_in_both_modes() {
        let (_emulator, driver) = setup(0).await;
        for mode in ["LatestVersion", "AllVersionsAndDeletes"] {
            let state = Arc::new(Mutex::new(CursorState::default()));
            let result = fetch_next_page(
                driver.clone(),
                state.clone(),
                "dbs/db/colls/c".into(),
                None,
                two_item_page_settings(),
                FeedRequest::ChangeFeed(change_request(mode, "Now")),
                PlanOptions::default().with_query_plan_mode(QueryPlanMode::GatewayOnly),
            )
            .await
            .unwrap();
            assert!(result.0.unwrap().is_some());
            assert!(result.1.is_some());
            let state = state.lock().await;
            assert!(state.progress.is_some());
            drop(state);
            let mut limited = change_request(mode, "Now");
            limited.max_fan_out = Some(1);
            let (page, _) = fetch_change_page(&driver, &limited, None).await.unwrap();
            assert_eq!(
                page.err().unwrap().status(),
                status_codes::CLIENT_CROSS_PARTITION_FAN_OUT_EXCEEDED
            );
        }
    }

    #[tokio::test]
    async fn change_feed_operation_keeps_scope_mode_and_start() {
        let (_emulator, driver) = setup(0).await;
        let container = driver
            .resolve_container("db", "c", Default::default())
            .await
            .unwrap();
        for mode in ["LatestVersion", "AllVersionsAndDeletes"] {
            for start in ["Now", "Beginning", "2020-01-01T00:00:00+00:00"] {
                let mut request = change_request(mode, start);
                request.partition_key = Some(partition_key_from_json(r#"["key-5"]"#).unwrap());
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
    async fn change_feed_survives_split_on_live_cursor_and_resume() {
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
        let original = FeedRequest::ChangeFeed(request.clone());
        let cursor = Arc::new(Mutex::new(CursorState::default()));
        let (page, checkpoint) = fetch_feed_rows(&driver, &cursor, &original, None).await;
        assert!(page.unwrap().is_empty());
        assert!(checkpoint.is_some());
        request
            .resolve_range_id(&driver, &container)
            .await
            .unwrap()
            .unwrap();
        assert_eq!(
            request.feed_range,
            Some((parent.min_inclusive.to_hex(), parent.max_exclusive.to_hex()))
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
        let (page, next) = fetch_feed_rows(&driver, &cursor, &original, checkpoint.clone()).await;
        assert!(page.unwrap().is_empty());
        assert!(next.is_some());
        request.range_id = None;
        let resumed = fetch_change_page(&driver, &request, checkpoint)
            .await
            .unwrap();
        assert!(resumed.0.unwrap().is_some());
        assert!(resumed.1.is_some());
        request.feed_range = None;
        request.partition_key = Some(partition_key_from_json(r#"["key-5"]"#).unwrap());
        request.max_fan_out = Some(1);
        let (page, _) = fetch_change_page(&driver, &request, None).await.unwrap();
        assert!(page.unwrap().is_some());
    }
}
