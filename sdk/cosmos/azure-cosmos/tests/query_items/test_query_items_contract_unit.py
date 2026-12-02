# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for
# license information.
# -------------------------------------------------------------------------
"""Query contract: continuation tokens, scope, and per-page budgets, with no service calls.

``query_items`` returns a lazy pager. Nothing is sent until it is iterated,
and each page is fetched through the compiled driver behind a fake binding.

The recurring themes:

* **Laziness and per-iterator state.** Building a pager snapshots its query
  but does not acquire a driver or native cursor. Two page iterators from the same
  pager are independent and each gets its own cursor, released when it runs
  out.
* **Continuation tokens pass through unchanged.** The service and driver own
  resumable progress; Python does not add a query-identity envelope.
* **Not every query can be resumed.** ``DISTINCT`` and similar queries
  enumerate fine but cannot produce a token, and asking for one says so
  instead of handing back something unusable.
* **One budget per public page**, including driver start-up and any empty
  pages consumed along the way.
* **Execution failures do not replay.** After execution may have started, an
  error leaves the pager failed with its last delivered token. Initial setup
  service errors can be retried when the binding confirms execution never began.

Results are not always objects: ``SELECT VALUE`` can yield numbers, nulls,
lists and strings, so the tests check scalars survive the trip.
"""
from common.typed_requests import wire_headers, settings_options, settings_from_options

import asyncio
import inspect
import json
from copy import deepcopy
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from common.typed_requests import partition_key_header_text

from azure.cosmos import _operation_deadline
from azure.cosmos._backend import binding_adapter as sync_rust
from azure.cosmos._backend.errors import UnsupportedQueryError
from azure.cosmos.aio._backend import binding_adapter as async_rust
from azure.cosmos.container import ContainerProxy
from azure.cosmos.aio._container import ContainerProxy as AsyncContainerProxy
from azure.cosmos._helpers import _feed_paging
from azure.cosmos._constants import _Constants as Constants
from azure.cosmos._helpers._client_context import CosmosClientContext, ClientOperationDefaults
from azure.cosmos.exceptions import CosmosClientTimeoutError, CosmosHttpResponseError
from azure.cosmos.partition_key import NonePartitionKeyValue, NullPartitionKeyValue
from azure.cosmos._change_feed.feed_range_internal import FeedRangeInternalEpk
from azure.cosmos._routing.routing_range import Range


@pytest.mark.parametrize("source", ["driver", "Aggregate", "NonValueAggregate"])
def test_unsupported_aggregate_wording_preserves_error_details_rust(query, monkeypatch, source):
    summary = "This aggregate query is not supported by this SDK for the requested query scope."
    method = (
        query.compiled_module.fetch_page_with_cursor_async
        if query.async_mode else query.compiled_module.fetch_page_with_cursor
    )
    hook = MagicMock()
    if source == "driver":
        class NativeUnsupportedQueryError(RuntimeError):
            """Represent the binding's typed query-feature error."""

        native_error = NativeUnsupportedQueryError(
            "400/20113: unsupported query feature: aggregates in cross-partition queries"
        )
        monkeypatch.setattr(
            async_rust if query.async_mode else sync_rust, "_UNSUPPORTED_QUERY_ERROR", NativeUnsupportedQueryError
        )
        query.failure = native_error
        expected = UnsupportedQueryError
    else:
        body = json.dumps({
            "code": "BadRequest",
            "message": (
                "Query contains 1 or more unsupported features. "
                "Upgrade your SDK to a version that does support the requested features:\r\n"
                f"Query contained {source}, which the calling client does not support."
            ),
        }).encode()
        headers = {"x-ms-activity-id": "aggregate-activity", "x-ms-request-charge": "2"}
        method.side_effect = lambda *_args, **_kwargs: (400, 1004, headers, body, None)
        expected = CosmosHttpResponseError
    with pytest.raises(expected) as caught:
        query.collect(query.proxy.query_items("SELECT VALUE COUNT(1) FROM c", response_hook=hook))
    error = caught.value
    assert summary in str(error)
    assert "Upgrade your SDK" not in str(error)
    if source == "driver":
        assert error.__cause__ is native_error
        assert "400/20113" in str(error)
        assert "aggregates in cross-partition queries" in str(error)
    else:
        assert error.status_code == 400 and error.sub_status == 1004
        assert error.headers["x-ms-activity-id"] == "aggregate-activity"
        assert error.headers["x-ms-request-charge"] == "2"
        assert error.response.body() == body
        assert error.http_error_message == body.decode()
        assert "Upgrade your SDK" in error.response.text()
        assert f"Query contained {source}" in str(error)
    method.assert_called_once()
    hook.assert_not_called()
    assert not query.connection.mock_calls


@pytest.mark.parametrize(
    "message",
    [
        "400/20113: unsupported query feature: GROUP BY in cross-partition queries",
        "400/20113: internal error: streaming ORDER BY path selected with no queryInfo present",
    ],
)
def test_other_driver_query_errors_keep_their_wording_rust(query, monkeypatch, message):
    class NativeUnsupportedQueryError(RuntimeError):
        """Represent a non-aggregate driver error."""

    error = NativeUnsupportedQueryError(message)
    monkeypatch.setattr(
        async_rust if query.async_mode else sync_rust, "_UNSUPPORTED_QUERY_ERROR", NativeUnsupportedQueryError
    )
    query.failure = error
    with pytest.raises(UnsupportedQueryError) as caught:
        query.collect(query.proxy.query_items("SELECT * FROM c"))
    assert str(caught.value) == message
    assert caught.value.__cause__ is error
    assert len(query.calls) == 1


@pytest.mark.parametrize("value,expected", [(None, None), (0, None), (1000, 1000)])
@pytest.mark.parametrize("source", ["keyword", "request_options", "feed_options"])
def test_query_retains_cache_staleness_rust(query, value, expected, source):
    kwargs = (
        {"max_integrated_cache_staleness_in_ms": value}
        if source == "keyword" else {source: {"maxIntegratedCacheStaleness": value}}
    )
    query.collect(query.proxy.query_items("SELECT * FROM c", **kwargs))
    assert query.calls
    assert all(prepared.settings.item.max_staleness_ms == expected for prepared, _, _ in query.calls)


@pytest.mark.parametrize("value", [None, "1", "50000", "0"])
def test_vector_buffer_allowance_is_snapshotted_per_query_not_page_size_rust(query, monkeypatch, value):
    if value is None:
        monkeypatch.delenv(Constants.MAX_ITEM_BUFFER_VS_CONFIG, raising=False)
    else:
        monkeypatch.setenv(Constants.MAX_ITEM_BUFFER_VS_CONFIG, value)
    pager = query.proxy.query_items("SELECT TOP 10 * FROM c", max_item_count=2)
    monkeypatch.setenv(Constants.MAX_ITEM_BUFFER_VS_CONFIG, "17")
    query.collect(pager)
    assert query.calls
    for prepared, _, _ in query.calls:
        assert prepared.settings.query.vector_search_max_items == value
        assert prepared.settings.query.max_buffered_query_window is None
        assert prepared.settings.query.max_item_count == 2
        assert not any("buffer" in key.lower() for key in wire_headers(prepared))

    query.calls.clear()
    query.collect(query.proxy.query_items("SELECT TOP 10 * FROM c"))
    assert all(prepared.settings.query.vector_search_max_items == "17" for prepared, _, _ in query.calls)


@pytest.mark.parametrize("value", ["", "abc", "1.5", "-1", str(2**64)])
def test_invalid_vector_buffer_allowance_is_deferred_to_query_planning_rust(query, monkeypatch, value):
    monkeypatch.setenv(Constants.MAX_ITEM_BUFFER_VS_CONFIG, value)
    pager = query.proxy.query_items("SELECT TOP 10 * FROM c")
    assert not query.calls
    monkeypatch.setenv(Constants.MAX_ITEM_BUFFER_VS_CONFIG, "17")
    query.collect(pager)
    assert query.calls
    assert all(prepared.settings.query.vector_search_max_items == value for prepared, _, _ in query.calls)
    assert not query.connection.mock_calls


@pytest.mark.parametrize(
    "value", [None, "", "0", "12", "-1", "invalid", "50_000", str(2**100)]
)
def test_hybrid_limit_is_snapshotted_separately_from_vector_limit_rust(
    query, monkeypatch, value
):
    if value is None:
        monkeypatch.delenv(Constants.HS_MAX_ITEMS_CONFIG, raising=False)
    else:
        monkeypatch.setenv(Constants.HS_MAX_ITEMS_CONFIG, value)
    monkeypatch.setenv(Constants.MAX_ITEM_BUFFER_VS_CONFIG, "17")
    pager = query.proxy.query_items(
        "SELECT TOP 10 c.id FROM c ORDER BY RANK FullTextScore(c.text, 'late')",
        max_item_count=2,
    )
    monkeypatch.setenv(Constants.HS_MAX_ITEMS_CONFIG, "99")
    query.collect(pager)
    assert query.calls
    for prepared, _, _ in query.calls:
        expected = (
            str(Constants.HS_MAX_ITEMS_CONFIG_DEFAULT) if value is None else value
        )
        assert prepared.settings.query.hybrid_search_max_items == expected
        assert prepared.settings.query.vector_search_max_items == "17"
        assert prepared.settings.query.max_buffered_query_window is None
        assert prepared.settings.query.max_item_count == 2
        assert not any("hybrid" in key.lower() for key in wire_headers(prepared))
    query.calls.clear()
    query.collect(query.proxy.query_items("SELECT * FROM c"))
    assert all(
        prepared.settings.query.hybrid_search_max_items == "99"
        for prepared, _, _ in query.calls
    )


@pytest.mark.parametrize("source", ["request_options", "feed_options"])
@pytest.mark.parametrize("override", [False, True])
def test_query_option_precedence_rust(query, source, override):
    nested = {
        "populateQueryMetrics": True, "populateIndexMetrics": True, "populateQueryAdvice": True,
        "enableScanInQuery": True, "responseContinuationTokenLimitInKb": 2, "fullTextScoreScope": "Global",
    }
    flag = False if override else None
    pager = query.proxy.query_items(
        "SELECT * FROM c", **{source: nested}, populate_query_metrics=flag, populate_index_metrics=flag,
        populate_query_advice=flag, enable_scan_in_query=flag, continuation_token_limit=0 if override else None,
        full_text_score_scope="Local" if override else None,
    )
    query.collect(pager)
    assert query.calls
    for prepared, _, _ in query.calls:
        settings = prepared.settings.query
        assert (settings.populate_query_metrics, settings.populate_index_metrics,
                settings.populate_query_advice, settings.enable_scan) == ((None if override else True),) * 4
        assert settings.continuation_limit_kb == (None if override else 2)
        assert settings.full_text_score_scope == ("Local" if override else "Global")


def test_query_rejects_async_response_hook_before_iteration_rust(query):
    async def hook(headers, rows):
        pass

    with pytest.raises(TypeError, match="query_items response_hook must be synchronous"):
        query.proxy.query_items("SELECT * FROM c", response_hook=hook)
    assert not query.calls


@pytest.mark.parametrize("scope", [None, "Local", "Global"])
@pytest.mark.parametrize("nested", [False, True])
def test_full_text_scope_reaches_retained_query_settings_rust(query, scope, nested):
    options = {"request_options": {"fullTextScoreScope": scope}} if nested else {"full_text_score_scope": scope}
    pager = query.proxy.query_items(
        "SELECT TOP 10 c.id FROM c ORDER BY RANK FullTextScore(c.text, 'late')",
        **options,
    )
    assert not query.calls
    query.collect(pager)
    assert query.calls
    for prepared, _, _ in query.calls:
        assert prepared.settings.query.full_text_score_scope == scope
        assert not any("fulltext" in name.lower() for name in wire_headers(prepared))
    assert not query.connection.mock_calls


@pytest.mark.parametrize("sql,parameters,rows", [
    ("SELECT * FROM c", None, [{"id": "selected-order"}]),
    (
        'SELECT VALUE AVG(c["value"]) FROM c WHERE IS_DEFINED(c["value"]) '
        'AND c["_run_marker"] = @run_marker',
        [{"name": "@run_marker", "value": "point-range-regression"}],
        [100],
    ),
])
@pytest.mark.parametrize("key,epk,expected_max", [
    ("customer-501", "11622DAA78F835834610ABE56EFF5CB5", "11622DAA78F835834610ABE56EFF5CB6"),
    ("customer-501", "000000000000000000000000000000FF", "00000000000000000000000000000100"),
    (["tenant-1", "West US", "customer-501"], "01" * 48, "01" * 47 + "02"),
    ("customer-501", "00" * 16, "00" * 15 + "01"),
])
def test_query_accepts_sdk_point_range_without_mutating_it_rust(query, key, epk, expected_max, sql, parameters, rows):
    """Prove Python composition and binding inputs, not native query execution."""
    expected_range = FeedRangeInternalEpk(Range(epk, epk, True, True)).get_normalized_range()
    assert (expected_range.min, expected_range.max) == (epk, expected_max)
    payload = {"Range": {"min": epk, "max": epk, "isMinInclusive": True, "isMaxInclusive": True}}
    result = (200, 0, {}, json.dumps(payload).encode(), None)
    name = "feed_range_from_partition_key" + ("_async" if query.async_mode else "")
    producer = AsyncMock(return_value=result) if query.async_mode else MagicMock(return_value=result)
    setattr(query.compiled_module, name, producer)
    point = query.proxy.feed_range_from_partition_key(key)
    if query.async_mode:
        point = asyncio.run(point)
    original = deepcopy(point)
    query.pages = [rows, None]
    pager = query.proxy.query_items(sql, parameters=parameters, feed_range=point)
    assert not query.calls
    query.compiled_module._ItemFeedCursor.assert_not_called()
    assert query.collect(pager) == rows
    assert point == original == payload
    assert query.calls
    assert all(
        prepared.query_scope.feed_range == (expected_range.min, expected_range.max)
        for prepared, _, _ in query.calls
    )
    expected_body = {"query": sql}
    if parameters:
        expected_body["parameters"] = parameters
    assert all(json.loads(prepared.body_bytes) == expected_body for prepared, _, _ in query.calls)
    producer.assert_called_once()
    assert not query.connection.mock_calls


@pytest.mark.parametrize("interval", [
    None,
    [],
    {},
    {"min": None, "max": "AA"},
    {"min": "AA", "max": 1},
    {"min": "BB", "max": "AA"},
    {"min": "AA", "max": "AA"},
    {"min": "AA", "max": "AA", "isMinInclusive": False, "isMaxInclusive": True},
    {"min": "AA", "max": "AA", "isMinInclusive": 1, "isMaxInclusive": True},
    {"min": "AA", "max": "AA", "isMaxInclusive": 1},
    {"min": "AA", "max": "BB", "isMaxInclusive": True},
    {"min": "", "max": "", "isMaxInclusive": True},
    {"min": "FF", "max": "FF", "isMaxInclusive": True},
    {"min": "FFFF", "max": "FFFF", "isMaxInclusive": True},
    {"min": "A", "max": "A", "isMaxInclusive": True},
    {"min": "GG", "max": "GG", "isMaxInclusive": True},
    {"min": "AA  ", "max": "AA  ", "isMaxInclusive": True},
])
def test_invalid_feed_ranges_fail_consistently_without_dispatch_rust(query, interval):
    """Point support must not accept empty, overflowing, or unsupported ranges."""
    feed_range = {"Range": interval}
    original = deepcopy(feed_range)
    with pytest.raises(ValueError) as query_error:
        query.proxy.query_items("SELECT * FROM c", feed_range=feed_range)
    with pytest.raises(ValueError) as change_feed_error:
        query.proxy.query_items_change_feed(feed_range=feed_range)
    assert str(change_feed_error.value) == str(query_error.value)
    assert feed_range == original
    assert not query.calls
    query.compiled_module._ItemFeedCursor.assert_not_called()
    query.backend._ensure_driver_handle.assert_not_called()
    assert not query.connection.mock_calls


def test_deployed_udf_call_remains_an_ordinary_item_query_rust(query):
    sql = "SELECT c.id, udf.reviewBand(c.total) AS reviewBand FROM c"
    query.pages = [[{"id": "order-42", "reviewBand": "standard"}], None]
    assert query.collect(query.proxy.query_items(sql, partition_key="customer-17")) == [
        {"id": "order-42", "reviewBand": "standard"},
    ]
    assert json.loads(query.calls[0][0].body_bytes)["query"] == sql
    assert not query.connection.mock_calls


@pytest.fixture(params=[False, True], ids=["sync", "async"])
def query(request, monkeypatch):
    """Drive the Rust query path against a fake driver, once sync and once async.

    Serves pages from ``context.pages``: one object row, an empty page, a page
    of bare scalars, then ``None`` to signal the end. Each real page reports a
    charge of 2 plus a custom header, so tests can check charges add up and
    unknown headers survive.

    Paging is driven by the continuation header, so resuming really does jump
    the fake feed to the recorded position rather than just replaying.

    Settings a test can set: ``delay`` (time per page), ``status`` (to force a
    service error), ``failure`` (to raise from the fetch), and ``resumable``
    (to model a query that cannot produce continuation tokens).

    Everything above the binding is real -- proxy, backend, pager -- and the
    clock is faked so budgets can be spent without waiting. ``collect`` drains
    a pager and ``next_page`` takes one page, both hiding the sync/async
    difference.
    """
    async_mode = request.param
    clock = SimpleNamespace(now=100.0)
    clock.monotonic = lambda: clock.now
    monkeypatch.setattr(_feed_paging, "time", clock)
    monkeypatch.setattr(_operation_deadline, "time", clock)
    context = SimpleNamespace(
        calls=[],
        async_mode=async_mode,
        clock=clock,
        status=200,
        delay=0,
        resumable=True,
        failure=None,
        token_prefix="c1.",
        setup_status=0,
        pages=[[{"id": "a", "nested": [1]}], [], [7, None, ["value"], "text"], None],
    )

    def cursor():
        return SimpleNamespace(
            index=0, has_more=False, continuation_supported=True, can_retry_setup=True
        )

    def page(handle, prepared, state, *, timeout_seconds=None):
        context.calls.append((prepared, state, timeout_seconds))
        if context.setup_status:
            return context.setup_status, 0, {}, b'{"message":"setup failed"}', None
        state.can_retry_setup = False
        if context.failure:
            raise context.failure
        if timeout_seconds is not None and context.delay > timeout_seconds:
            raise TimeoutError("query page timed out")
        clock.now += context.delay
        token = wire_headers(prepared).get("x-ms-continuation")
        if token is not None:
            state.index = int(token.removeprefix(context.token_prefix))
        rows = context.pages[state.index]
        state.index += 1
        state.has_more = rows is not None
        state.continuation_supported = context.resumable
        headers = {}
        if rows is not None:
            headers = {
                "x-ms-request-charge": "2",
                "x-ms-session-token": "session",
                "x-custom": "preserved",
            }
            if context.resumable:
                headers["x-ms-continuation"] = context.token_prefix + str(state.index)
        return (
            context.status,
            0,
            headers,
            json.dumps({"Documents": rows or []}).encode(),
            None,
        )

    module = async_rust if async_mode else sync_rust
    compiled_module = SimpleNamespace(
        _ItemFeedCursor=MagicMock(side_effect=cursor),
        query_items=MagicMock(),
        query_items_async=AsyncMock(),
        fetch_page_with_cursor=MagicMock(side_effect=page),
        fetch_page_with_cursor_async=AsyncMock(side_effect=page),
    )
    monkeypatch.setattr(module, "_rust_module", compiled_module)
    cls = async_rust.AsyncBindingAdapter if async_mode else sync_rust.BindingAdapter
    backend = cls("https://queries.invalid", master_key="ZmFrZQ==")
    monkeypatch.setattr(
        backend,
        "_ensure_driver_handle",
        (
            AsyncMock(return_value="handle")
            if async_mode
            else MagicMock(return_value="handle")
        ),
    )
    connection = MagicMock()
    connection._backend = backend
    context.proxy = (AsyncContainerProxy if async_mode else ContainerProxy)(
        connection,
        "dbs/db",
        "c",
        _client_context=CosmosClientContext(
            backend, ClientOperationDefaults(priority="Low", throughput_bucket=3)
        ),
    )
    context.connection, context.compiled_module, context.backend = connection, compiled_module, backend

    def collect(pager):
        async def run():
            return [row async for row in pager]

        return asyncio.run(run()) if async_mode else list(pager)

    def next_page(pages):
        async def run():
            return [row async for row in await pages.__anext__()]

        return asyncio.run(run()) if async_mode else list(next(pages))

    context.collect, context.next_page = collect, next_page
    yield context
    closed = backend.close()
    if inspect.isawaitable(closed):
        asyncio.run(closed)


@pytest.mark.parametrize("status", [429, 503])
def test_initial_setup_service_error_can_retry_same_page_iterator_rust(query, status):
    hooks = []
    pages = query.proxy.query_items(
        "SELECT * FROM c", response_hook=lambda headers, body: hooks.append(body)
    ).by_page()
    query.setup_status = status
    with pytest.raises(CosmosHttpResponseError) as caught:
        query.next_page(pages)
    assert caught.value.status_code == status
    cursor = pages.state.cursor
    assert cursor is not None and not pages.state.failed
    assert pages.continuation_token is None
    assert hooks == []
    query.setup_status = 0
    assert query.next_page(pages) == [{"id": "a", "nested": [1]}]
    assert query.calls[0][1] is query.calls[1][1] is cursor
    assert len(hooks) == 1


def test_first_execution_service_error_still_invalidates_rust(query):
    query.status = 503
    pages = query.proxy.query_items("SELECT * FROM c").by_page()
    with pytest.raises(CosmosHttpResponseError):
        query.next_page(pages)
    assert pages.state.cursor is None
    with pytest.raises(RuntimeError, match="failed"):
        query.next_page(pages)
    assert len(query.calls) == 1


def test_setup_failure_preserves_input_query_bookmark_rust(query):
    pager = query.proxy.query_items("SELECT * FROM c")
    original = pager.by_page()
    query.next_page(original)
    bookmark = original.continuation_token
    pages = pager.by_page(continuation_token=bookmark)
    query.setup_status = 503
    with pytest.raises(CosmosHttpResponseError) as caught:
        query.next_page(pages)
    assert caught.value.continuation_token == bookmark
    assert pages.continuation_token == bookmark
    cursor = pages.state.cursor
    assert cursor is not None and not pages.state.failed
    query.setup_status = 0
    assert query.next_page(pages) == [7, None, ["value"], "text"]
    assert query.calls[-1][1] is cursor
    assert pages.continuation_token != bookmark


def test_cursor_is_lazy_per_iterator_and_released_at_completion_rust(query):
    """Each page iterator allocates its own cursor on first use and frees it at the end.

    Two page iterators are taken from one pager. Before anything is iterated
    neither has a cursor, and neither the driver handle nor a cursor has been
    created -- building a pager only prepares its Python-side query state.

    Taking a page from each creates exactly two cursors, one per iterator. If
    they shared one, two loops over the same pager would consume each other's
    pages. Each iterator then keeps its own cursor across later pages.

    When the first iterator is exhausted its cursor is released while the
    second's is untouched, and no third cursor is ever created. Releasing at
    the end is what stops long-lived applications from accumulating driver
    state for every query they run.
    """
    pager = query.proxy.query_items("SELECT * FROM c")
    first, second = pager.by_page(), pager.by_page()
    assert first.state.cursor is second.state.cursor is None
    query.compiled_module._ItemFeedCursor.assert_not_called()
    query.backend._ensure_driver_handle.assert_not_called()

    query.next_page(first)
    cursor = first.state.cursor
    query.next_page(second)
    assert second.state.cursor is not cursor
    assert cursor is not None
    assert query.compiled_module._ItemFeedCursor.call_count == 2
    query.next_page(first)
    assert first.state.cursor is cursor
    assert query.calls[-1][1] is cursor
    with pytest.raises((StopIteration, StopAsyncIteration)):
        query.next_page(first)
    assert first.state.cursor is None
    assert second.state.cursor is not None
    assert query.compiled_module._ItemFeedCursor.call_count == 2


@pytest.mark.parametrize("interval", [None, ("00", "FF")])
def test_typed_scope_is_prepared_without_creating_a_cursor_rust(query, interval):
    """Scope preparation stays lazy and does not add a token envelope."""
    kwargs = (
        {}
        if interval is None
        else {"feed_range": {"Range": {"min": interval[0], "max": interval[1]}}}
    )
    pager = query.proxy.query_items("SELECT * FROM c", **kwargs)
    config = pager.by_page().state.config
    assert config.scope.feed_range == interval
    query.compiled_module._ItemFeedCursor.assert_not_called()


def test_complete_iteration_scalar_results_and_no_core_python_metadata_rust(query):
    """A full enumeration returns scalars untouched and never touches the legacy path.

    Nothing is fetched until iteration starts. Draining the pager then returns
    an object followed by bare scalars -- ``7``, ``None``, a list and a string
    -- because ``SELECT VALUE`` can project any JSON value. A ``None`` row in
    particular must survive rather than being read as "no more rows".

    All four fetches share one cursor. Neither the legacy query method, the
    container metadata read, nor the driver's one-shot query entry points are
    used: a plain query pages through the cursor and nothing else.
    """
    pager = query.proxy.query_items("SELECT VALUE c.value FROM c", max_item_count=1)
    assert query.calls == []
    query.compiled_module._ItemFeedCursor.assert_not_called()
    assert query.collect(pager) == [
        {"id": "a", "nested": [1]},
        7,
        None,
        ["value"],
        "text",
    ]
    assert len(query.calls) == 4
    assert len({id(cursor) for _, cursor, _ in query.calls}) == 1
    query.connection.QueryItems.assert_not_called()
    query.connection.ReadContainer.assert_not_called()
    query.compiled_module.query_items.assert_not_called()
    query.compiled_module.query_items_async.assert_not_called()


@pytest.mark.parametrize("token_prefix", ["c1.", "service-"])
def test_continuations_pass_through_and_resume_independently_rust(query, token_prefix):
    """Service and driver tokens resume independently without Python wrapping."""
    query.token_prefix = token_prefix
    pages = query.proxy.query_items("SELECT * FROM c").by_page()
    assert query.next_page(pages)[0]["id"] == "a"
    bookmark = pages.continuation_token
    assert bookmark == token_prefix + "1"
    query.connection.last_response_headers = {"x-ms-continuation": "unrelated"}
    resumed = query.proxy.query_items("SELECT * FROM c", max_item_count=50).by_page(
        continuation_token=bookmark
    )
    assert query.next_page(resumed) == [7, None, ["value"], "text"]
    assert query.next_page(pages) == [7, None, ["value"], "text"]
    assert query.calls[0][1] is not query.calls[1][1]
    assert query.calls[0][1] is query.calls[-1][1]
    assert wire_headers(query.calls[1][0])["x-ms-continuation"] == bookmark


def test_nonresumable_queries_enumerate_but_bookmark_access_raises_rust(query):
    """A query that cannot be resumed still enumerates fully; only the token is refused.

    Queries like ``DISTINCT`` hold state the service cannot hand back in a
    token. Paging works normally all the way to the end, but asking for the
    continuation token raises ``ValueError``.

    Refusing is the honest answer: returning a token that silently produced
    wrong or duplicate rows on resume would be far worse than an error at the
    point the customer asks for it.
    """
    query.resumable = False
    pages = query.proxy.query_items("SELECT DISTINCT VALUE c.value FROM c").by_page()
    assert query.next_page(pages)[0]["id"] == "a"
    with pytest.raises(ValueError, match="cannot be resumed"):
        _ = pages.continuation_token
    assert query.next_page(pages) == [7, None, ["value"], "text"]
    with pytest.raises((StopIteration, StopAsyncIteration)):
        query.next_page(pages)
    assert len(query.calls) == 4


@pytest.mark.parametrize(
    "key,expected",
    [
        (None, None),
        ("tenant", '["tenant"]'),
        (False, "[false]"),
        (0, "[0]"),
        (NullPartitionKeyValue, "[null]"),
        (NonePartitionKeyValue, "[{}]"),
        (["tenant"], '["tenant"]'),
        (["tenant", None], '["tenant",null]'),
        (["tenant", NonePartitionKeyValue], '["tenant",{}]'),
    ],
)
def test_partition_scope_normalization_rust(query, key, expected):
    """Partition keys retain their typed meaning separately from the query body.

    Covers no key at all, a plain string, ``False`` and ``0`` (which must not
    be mistaken for "unset"), explicit null, the "no partition key" marker,
    and hierarchical keys including ones with null or missing components.

    The test helper renders the typed key as JSON: ``false`` and ``0`` stay themselves,
    null becomes ``[null]``, and the absent-key marker becomes ``[{}]`` --
    two distinct encodings that must not collapse into one.

    The scope key stays in the prepared request's typed partition-key field,
    not in the query body. This fake-binding test does not inspect network headers.
    """
    query.collect(query.proxy.query_items("SELECT * FROM c", partition_key=key))
    prepared = query.calls[0][0]
    actual = partition_key_header_text(prepared) if prepared.partition_key.kind == "components" else None
    assert actual == expected
    assert "partition_key" not in json.loads(prepared.body_bytes)


@pytest.mark.parametrize("limit", [None, 0, 1, 2])
# NOTE: Legacy query/QueryItems execution was retired; retained for reference.
# @pytest.mark.parametrize(
#     "scope,unscoped",
#     [
#         pytest.param({}, True, id="omitted-scope"),
#         pytest.param({"partition_key": None}, True, id="none-key"),
#         pytest.param({"feed_range": None}, True, id="none-range"),
#         pytest.param({"partition_key": "customer-501"}, False, id="complete-key"),
#         pytest.param({"partition_key": False}, False, id="false-key"),
#         pytest.param({"partition_key": 0}, False, id="zero-key"),
#         pytest.param({"partition_key": NullPartitionKeyValue}, False, id="null-key"),
#         pytest.param({"partition_key": NonePartitionKeyValue}, False, id="undefined-key"),
#         pytest.param(
#             {"feed_range": {"Range": {"min": "", "max": "FF"}}},
#             False,
#             id="feed-range",
#         ),
#     ],
# )
# @pytest.mark.parametrize(
#     "query_options",
#     [
#         pytest.param({}, id="omitted-flag"),
#         pytest.param({"enable_cross_partition_query": None}, id="none-flag"),
#         pytest.param({"enable_cross_partition_query": True}, id="true-flag"),
#         pytest.param({"enable_cross_partition_query": False}, id="false-flag"),
#     ],
# )
# def test_core_python_query_cross_partition_defaults_rust(legacy_query, scope, unscoped, query_options):
#     """Both public clients default only unscoped queries and retain explicit flags."""
#     result = legacy_query.proxy.query_items("SELECT * FROM c", **scope, **query_options)
#     assert result is legacy_query.connection.QueryItems.return_value
#     options = legacy_query.connection.QueryItems.call_args.kwargs["options"]
#     if inspect.isawaitable(options.get("partitionKey")):
#         asyncio.run(options["partitionKey"])
#     explicit = query_options.get("enable_cross_partition_query")
#     expected = explicit if explicit is not None else (True if unscoped else None)
#     if expected is None:
#         assert "enableCrossPartitionQuery" not in options
#     else:
#         assert options["enableCrossPartitionQuery"] is expected
#     assert not legacy_query.calls


@pytest.mark.parametrize(
    "scope",
    [
        {},
        {"partition_key": "customer-501"},
        {"partition_key": ["CA"]},
        {
            "feed_range": {
                "Range": {
                    "min": "",
                    "max": "FF",
                    "isMinInclusive": True,
                    "isMaxInclusive": False,
                }
            }
        },
    ],
    ids=["unscoped", "complete-key", "prefix", "feed-range"],
)
@pytest.mark.parametrize(
    "token_prefix", ["service-", "service-" + "x" * 2048], ids=["short", "oversized"]
)
def test_continuation_size_limit_is_forwarded_without_changing_the_token_rust(
    query, limit, scope, token_prefix
):
    query.token_prefix = token_prefix
    pages = query.proxy.query_items(
        "SELECT * FROM c", continuation_token_limit=limit, **scope
    ).by_page()
    query.next_page(pages)
    token = pages.continuation_token
    assert token == token_prefix + "1"
    assert query.calls[0][0].settings.query.continuation_limit_kb == (limit or None)
    assert wire_headers(query.calls[0][0]).get(
        "x-ms-documentdb-responsecontinuationtokenlimitinkb"
    ) == (str(limit) if limit else None)
    resumed = query.proxy.query_items(
        "SELECT * FROM c", continuation_token_limit=limit, **scope
    ).by_page(continuation_token=token)
    assert query.next_page(resumed) == [7, None, ["value"], "text"]
    assert wire_headers(query.calls[1][0])["x-ms-continuation"] == token


@pytest.mark.parametrize(
    "parameters",
    [
        None,
        [],
        [
            {"name": "@p", "value": {
                "nested": [None, True, False, -2, 0.125, 9007199254740993, "\u4e2d\U0001f600"],
            }},
            {"name": "@second", "value": "parameter order is preserved"},
        ],
    ],
    ids=["omitted", "empty", "nested-values"],
)
def test_query_body_is_serialized_once_and_reused_without_freezing_page_settings_rust(
    query, monkeypatch, parameters
):
    """Cache only the immutable SQL body; continuation and timeout remain per-page."""
    from copy import deepcopy

    from azure.cosmos._backend import _binding_conversions
    from azure.cosmos._helpers import _query_items

    parameters = deepcopy(parameters)
    serialize = MagicMock(wraps=_query_items.serialize_body_to_bytes)
    monkeypatch.setattr(_query_items, "serialize_body_to_bytes", serialize)
    page_serialize = MagicMock(side_effect=AssertionError("Query body was serialized again"))
    monkeypatch.setattr(_binding_conversions, "json", SimpleNamespace(dumps=page_serialize))
    sql = "SELECT VALUE @p"
    expected: dict[str, object] = {"query": sql}
    if parameters:
        expected["parameters"] = deepcopy(parameters)
    query.delay = 0.25
    pager = query.proxy.query_items(
        sql, parameters=parameters, max_item_count=2, timeout=10,
        feed_range={"Range": {"min": "", "max": "AA"}},
    )
    serialize.assert_called_once_with(expected, allow_nan=False)
    if parameters:
        parameters[0]["value"]["nested"].append("changed after pager construction")
    if parameters is not None:
        parameters.append({"name": "@later", "value": "not part of this query"})
    query.collect(pager)

    assert len(query.calls) == 4
    body = query.calls[0][0].body_bytes
    assert json.loads(body) == expected
    assert all(prepared.body_bytes is body for prepared, _, _ in query.calls)
    assert all(prepared.query_scope.feed_range == ("", "AA") for prepared, _, _ in query.calls)
    assert [
        wire_headers(prepared).get("x-ms-continuation")
        for prepared, _, _ in query.calls
    ] == [None, "c1.1", "c1.2", "c1.3"]
    assert all(prepared.settings.query.max_item_count == 2 for prepared, _, _ in query.calls)
    # Fetching past an empty response shares one page budget; delivered pages reset it.
    assert [timeout for _, _, timeout in query.calls] == [10, 10, 9.75, 10]
    serialize.assert_called_once()
    page_serialize.assert_not_called()


@pytest.mark.parametrize("async_mode", [False, True], ids=["sync", "async"])
def test_binding_query_preserves_service_body_scope_and_requires_typed_handle_rust(async_mode):
    """Exercise the installed binding without acquiring a driver or sending a request."""
    from dataclasses import replace

    from azure.cosmos._backend.contracts import PreparedPageRequest, QueryScope

    native = pytest.importorskip("azure.cosmos._rust", reason="environment-gap: Query ENV-6 - the native Cosmos extension is not installed.")
    cursor = native._ItemFeedCursor()
    body = b'{"query":"SELECT VALUE @p","parameters":[{"name":"@p","value":1}]}'
    prepared = PreparedPageRequest(
        op="query_items", container_link="dbs/db/colls/c",
        query="SELECT VALUE @p", parameters=({"name": "@p", "value": 1},),
        query_body=body, cursor=cursor, query_scope=QueryScope(("", "AA")),
    )
    module = async_rust if async_mode else sync_rust
    request = module.build_binding_request_from_page(prepared)
    dispatch = native.fetch_page_with_cursor_async if async_mode else native.fetch_page_with_cursor
    assert request.body_bytes is body
    assert request.query_scope is prepared.query_scope
    with pytest.raises(TypeError, match="_DriverHandle"):
        dispatch("query-body-contract-unregistered", request, cursor)
    # Missing scope is checked by the binding's query_inputs_preserve_body_bytes_and_read_scope_separately test.
    with pytest.raises(TypeError, match="typed QueryScope"):
        replace(request, query_scope={"feed_range": ["", "AA"]})
    with pytest.raises(TypeError, match="immutable bytes"):
        replace(prepared, query_body=bytearray(body))


def test_query_body_scope_options_and_client_defaults_are_preserved_rust(query):
    """A fully loaded query is snapshotted at the call and every option lands in the right place.

    The parameters list, feed range and headers are all mutated *after* the
    pager is built but before it is iterated. The request still carries the
    original values, so they were copied at the call rather than read later --
    otherwise a caller reusing a parameters list across queries would corrupt
    requests already in flight.

    Each option then has to land in its own place: metrics and advice as their
    own headers, index metrics omitted entirely when false rather than sent as
    "False", the client's priority and throughput defaults applied since the
    call did not override them, and availability strategy and excluded
    locations as request settings rather than headers.
    """
    params = [{"name": "@v", "value": [1, 2]}]
    feed = {"Range": {"min": "", "max": "AA"}}
    headers = {"x-custom-request": "before"}
    pager = query.proxy.query_items(
        "SELECT TOP 2 * FROM c ORDER BY VectorDistance(c.v, @v)",
        parameters=params,
        feed_range=feed,
        initial_headers=headers,
        populate_query_metrics=True,
        populate_index_metrics=False,
        populate_query_advice=True,
        enable_scan_in_query=True,
        availability_strategy=False,
        excluded_locations=["East US"],
        max_item_count=2,
        session_token="session",
        max_integrated_cache_staleness_in_ms=0,
    )
    params[0]["value"].append(3)
    feed["Range"]["max"] = "BB"
    headers["x-custom-request"] = "after"
    query.collect(pager)
    prepared = query.calls[0][0]
    body = json.loads(prepared.body_bytes)
    assert body["parameters"] == [{"name": "@v", "value": [1, 2]}]
    assert "feed_range" not in body
    assert prepared.query_scope.feed_range == ("", "AA")
    assert wire_headers(prepared)["x-custom-request"] == "before"
    assert wire_headers(prepared)["x-ms-documentdb-populatequerymetrics"] == "True"
    assert "x-ms-cosmos-populateindexmetrics" not in wire_headers(prepared)
    assert wire_headers(prepared)["x-ms-cosmos-populatequeryadvice"] == "True"
    assert wire_headers(prepared)["x-ms-cosmos-priority-level"] == "Low"
    assert wire_headers(prepared)["x-ms-cosmos-throughput-bucket"] == "3"
    assert settings_options(prepared)["availabilityStrategy"] == "disabled"
    assert settings_options(prepared)["excludedLocations"] == ["East US"]


@pytest.mark.parametrize(
    "kwargs,error",
    [
        ({"query": None}, ValueError),
        ({"query": ""}, ValueError),
        ({"parameters": [{"name": "bad", "value": 1}]}, ValueError),
        ({"parameters": [{"name": "@p", "value": float("nan")}]}, ValueError),
        ({"partition_key": float("inf")}, ValueError),
        (
            {"partition_key": "a", "feed_range": {"Range": {"min": "", "max": "FF"}}},
            ValueError,
        ),
        ({"feed_range": {}}, ValueError),
        ({"enable_cross_partition_query": "false"}, TypeError),
        ({"timeout": 0.5}, ValueError),
        ({"max_item_count": 0}, ValueError),
        ({"max_item_count": True}, ValueError),
        ({"populate_query_metrics": 1}, TypeError),
        ({"full_text_score_scope": "Invalid"}, ValueError),
        ({"continuation_token_limit": -1}, ValueError),
        ({"continuation_token_limit": True}, ValueError),
        ({"continuation_token_limit": 0.5}, ValueError),
        ({"availability_strategy": "True"}, TypeError),
        ({"initial_headers": {"X-MS-Start-EPK": "00"}}, TypeError),
        ({"initial_headers": {"Authorization": "override"}}, TypeError),
        ({"request_options": {"partitionKeyRangeId": "0"}}, TypeError),
        ({"unknown_option": 1}, TypeError),
        ({"continuation": 1}, ValueError),
        ({"continuation": "q1.invalid"}, ValueError),
        ({"continuation": "cf1.feed"}, ValueError),
    ],
)
def test_invalid_or_unsupported_arguments_fail_without_dispatch_rust(
    query, kwargs, error
):
    """Bad or unsupported arguments fail at the call, before anything is sent.

    ``ValueError`` covers right-typed but unusable values: an empty or missing
    query, a parameter name without ``@``, values that are not representable
    in JSON, a partition key and feed range given
    together (they are two ways to say the same thing), a sub-second timeout,
    and a page size of zero or a bool.

    ``TypeError`` covers unknown keywords and wrong types, such as a string
    where a bool is expected.

    Pinned partition key ranges and overrides of authorization or EPK headers
    also raise ``TypeError``.
    Accepting and ignoring these would let a
    customer believe a setting took effect.

    Retired Python-wrapped and change-feed tokens are rejected.
    Service and driver tokens pass through to native validation.
    """
    values = {"query": "SELECT * FROM c", **kwargs}
    with pytest.raises(error):
        query.proxy.query_items(**values)
    assert not query.calls
    query.connection.QueryItems.assert_not_called()


@pytest.mark.parametrize("kwargs,error,names", [
    ({"max_itm_count": 10}, TypeError, ["max_itm_count"]),
    ({"unknown_option": None, "max_itm_count": 10}, TypeError, ["unknown_option", "max_itm_count"]),
    ({"connection_timeout": None}, TypeError, ["connection_timeout"]),
    ({"retry_total": 0}, TypeError, ["retry_total"]),
    ({"feed_options": {"retry_total": 0}}, TypeError, ["retry_total"]),
    (
        {
            "connection_timeout": 2,
            "request_options": {"partitionKeyRangeId": "private-value"},
            "initial_headers": {"Authorization": "private-value", "User-Agent": "private-value"},
        },
        TypeError,
        ["connection_timeout", "partitionKeyRangeId", "Authorization", "User-Agent"],
    ),
    (
        {"max_itm_count": 10, "connection_timeout": 2},
        TypeError,
        ["max_itm_count"],
    ),
])
def test_rejected_query_keywords_name_options_without_dispatch_rust(query, kwargs, error, names):
    """Distinguish a typo from an unavailable feature without exposing option values."""
    with pytest.raises(error) as caught:
        query.proxy.query_items("SELECT * FROM c", **kwargs)
    message = str(caught.value)
    assert "query_items" in message
    assert all(name in message for name in names)
    assert "private-value" not in message
    assert not query.calls
    assert not query.connection.mock_calls


@pytest.mark.parametrize(
    "kwargs,expected",
    [
        ({"initial_headers": {"X-MS-MAX-ITEM-COUNT": "1"}}, 1),
        ({"initial_headers": {"x-ms-max-item-count": "-1"}}, -1),
        ({"initial_headers": {"x-ms-max-item-count": "1"}, "max_item_count": 3}, 3),
    ],
)
def test_raw_page_size_header_becomes_typed_page_size_rust(query, kwargs, expected):
    """A raw ``x-ms-max-item-count`` header sets the page size, as on legacy.

    The page size travels as the typed setting, so the driver sees one value.
    When ``max_item_count`` is also given, it wins, matching legacy.
    """
    headers = dict(kwargs["initial_headers"])
    query.collect(query.proxy.query_items("SELECT * FROM c", **kwargs))
    prepared = query.calls[0][0]
    assert prepared.settings.query.max_item_count == expected
    wire = {name.lower(): value for name, value in wire_headers(prepared).items()}
    assert wire["x-ms-max-item-count"] == str(expected)
    assert kwargs["initial_headers"] == headers


@pytest.mark.parametrize("count", ["", "two", "2.5", "0", "-2"])
def test_invalid_raw_page_size_header_fails_without_dispatch_rust(query, count):
    with pytest.raises(ValueError, match="x-ms-max-item-count"):
        query.proxy.query_items("SELECT * FROM c", initial_headers={"x-ms-max-item-count": count})
    assert not query.calls


@pytest.mark.parametrize("key", [[], ()])
@pytest.mark.parametrize("cross", [None, False, True])
@pytest.mark.parametrize("nested", [False, True])
def test_empty_partition_key_error_contract_rust(query, key, cross, nested):
    from azure.cosmos.exceptions import CosmosHttpResponseError

    options = (
        {"request_options": {"partitionKey": key, "enableCrossPartitionQuery": cross}}
        if nested
        else {"partition_key": key, "enable_cross_partition_query": cross}
    )
    if cross is True:
        query.collect(query.proxy.query_items("SELECT * FROM c", **options))
        assert query.calls
        assert all(
            prepared.partition_key.kind == "cross_partition"
            for prepared, _, _ in query.calls
        )
    else:
        with pytest.raises(CosmosHttpResponseError) as caught:
            query.proxy.query_items("SELECT * FROM c", **options)
        assert caught.value.status_code == 400
        assert caught.value.message == (
            "Status code: 400\n"
            "Cross partition query is required but disabled. Please set "
            "x-ms-documentdb-query-enablecrosspartition to true, specify "
            "x-ms-documentdb-partitionkey, or revise your query to avoid this exception."
        )
        assert not query.calls
    query.connection.QueryItems.assert_not_called()


@pytest.mark.parametrize("key", ["customer-501", [], [None]])
def test_exclusive_scope_error_contract_rust(query, key):
    with pytest.raises(ValueError) as caught:
        query.proxy.query_items(
            "SELECT * FROM c",
            partition_key=key,
            feed_range={"Range": {"min": "", "max": "FF"}},
        )
    assert str(caught.value) == (
        "'feed_range' and 'partition_key' are exclusive parameters, please only set one of them."
    )
    assert not query.calls
    query.connection.QueryItems.assert_not_called()


def test_empty_pages_share_deadline_and_preserve_hook_accounting_rust(query):
    """An empty page consumes budget and charge, and the hook cannot corrupt what follows.

    The first page is empty, so it is skipped internally -- but it still cost
    time and money. The second fetch gets the remaining 0.7 seconds rather
    than a fresh second. Each response notifies the hook with its own charge;
    the public page headers still report the combined charge.

    The hook is falsey and must still be called for both responses. Its
    attempts to rewrite the continuation header and
    clear the rows have no effect: the item is returned and the token is a
    unchanged driver token. An unrecognised header survives untouched.
    """
    query.pages = [[], [{"id": "a"}], None]
    query.delay = 0.3
    calls = []

    class Hook:
        def __bool__(self):
            return False

        def __call__(self, headers, body):
            calls.append((deepcopy(dict(headers)), deepcopy(dict(body))))
            headers["x-ms-continuation"] = "corrupt"
            body["Documents"].clear()

    pager = query.proxy.query_items("SELECT * FROM c", timeout=1, response_hook=Hook())
    assert query.collect(pager) == [{"id": "a"}]
    assert len(calls) == 2
    assert [float(headers["x-ms-request-charge"]) for headers, _ in calls] == [2, 2]
    assert all(headers["x-custom"] == "preserved" for headers, _ in calls)
    assert [headers["x-ms-continuation"] for headers, _ in calls] == ["c1.1", "c1.2"]
    assert [body["Documents"] for _, body in calls] == [[], [{"id": "a"}]]
    assert float(pager.get_response_headers()["x-ms-request-charge"]) == 4
    assert "x-ms-continuation" not in pager.get_response_headers()
    assert query.calls[1][2] == pytest.approx(0.7)


@pytest.mark.parametrize("resumable", [False, True])
@pytest.mark.parametrize("rows", [[[], [], None], [[], [7, None, ["value"]], [], None]])
def test_each_exposed_query_response_notifies_hook_without_terminal_callback_rust(query, resumable, rows):
    query.pages = rows
    query.resumable = resumable
    calls = []
    pager = query.proxy.query_items(
        "SELECT VALUE c.result FROM c",
        response_hook=lambda headers, body: calls.append((dict(headers), deepcopy(dict(body)))),
    )
    assert query.collect(pager) == [item for page in rows if page is not None for item in page]
    assert [body["Documents"] for _, body in calls] == rows[:-1]
    assert [float(headers["x-ms-request-charge"]) for headers, _ in calls] == [2] * (len(rows) - 1)
    assert len(query.calls) == len(rows)
    query.connection.QueryItems.assert_not_called()


@pytest.mark.parametrize("failure_call", [2, 3])
@pytest.mark.parametrize("error_type", [ValueError, StopIteration, StopAsyncIteration])
def test_empty_response_hook_failure_preserves_delivered_bookmark_rust(query, failure_call, error_type):
    query.pages = [[{"id": "previous"}], [], [{"id": "next"}], None]
    calls = []

    def hook(headers, body):
        calls.append(deepcopy(body["Documents"]))
        if len(calls) == failure_call:
            raise error_type("hook failed")

    pages = query.proxy.query_items("SELECT * FROM c", response_hook=hook).by_page()
    assert query.next_page(pages) == [{"id": "previous"}]
    bookmark = pages.continuation_token
    expected_error = ValueError if error_type is ValueError else RuntimeError
    with pytest.raises(expected_error, match="hook"):
        query.next_page(pages)
    assert pages.continuation_token == bookmark == "c1.1"
    assert calls[1] == []
    assert len(query.calls) == failure_call
    with pytest.raises(RuntimeError, match="failed"):
        query.next_page(pages)
    assert len(query.calls) == failure_call
    query.connection.QueryItems.assert_not_called()


def test_errors_do_not_replay_and_keep_last_delivered_bookmark_rust(query):
    """After a failed page the token still points at the last page actually delivered.

    One page succeeds, then the next fetch raises. The token is unchanged from
    before the failure, so a customer saving it resumes from the last page
    they really received -- advancing it would skip the failed page's rows for
    good.

    The pager then refuses further use instead of retrying, the fetch count
    confirms no replay, and the failure never falls back to the legacy path.
    """
    pages = query.proxy.query_items("SELECT * FROM c").by_page()
    query.next_page(pages)
    previous = pages.continuation_token
    query.failure = RuntimeError("unsupported query feature")
    with pytest.raises(RuntimeError, match="unsupported query feature"):
        query.next_page(pages)
    assert pages.continuation_token == previous
    with pytest.raises(RuntimeError, match="failed"):
        query.next_page(pages)
    assert len(query.calls) == 2
    query.connection.QueryItems.assert_not_called()


def test_timeout_and_service_error_surface_rust(query):
    """Timeouts and service errors reach the caller as themselves.

    A page slower than the timeout raises ``CosmosClientTimeoutError``. A page
    the service rejects with 429 raises ``CosmosHttpResponseError`` carrying
    that status.

    Keeping them distinct matters: 429 means throttled and is worth retrying
    with backoff, while a timeout means the caller's own budget ran out. A
    customer cannot choose the right response if both arrive as the same type.
    """
    query.delay = 2
    with pytest.raises(CosmosClientTimeoutError):
        query.collect(query.proxy.query_items("SELECT * FROM c", timeout=1))
    query.delay, query.status = 0, 429
    with pytest.raises(CosmosHttpResponseError) as error:
        query.collect(query.proxy.query_items("SELECT * FROM c"))
    assert error.value.status_code == 429


def test_hook_failure_does_not_advance_public_bookmark_rust(query):
    """A hook that raises on the first page leaves the pager with no token at all.

    The hook fails before any page has been delivered, so there is nothing to
    resume from and the token stays unset rather than pointing at a page the
    caller never received.

    The pager then refuses further use. Together with the error test above,
    this fixes the rule in both directions: the token always names the last
    page that genuinely reached the caller.
    """
    def hook(headers, body):
        raise ValueError("hook failed")

    pages = query.proxy.query_items("SELECT * FROM c", response_hook=hook).by_page()
    with pytest.raises(ValueError, match="hook failed"):
        query.next_page(pages)
    assert pages.continuation_token is None
    with pytest.raises(RuntimeError, match="failed"):
        query.next_page(pages)


# NOTE: Legacy query/QueryItems execution was retired; original code is retained for recovery only.

# @pytest.fixture(name="legacy_query")
# def _legacy_query(query):
#     query.proxy._client_context = None
#     query.connection._backend = SimpleNamespace(name="core-python")
#     query.proxy._get_properties_with_options = MagicMock(
#         return_value={
#             "_rid": "rid",
#             "partitionKey": {"paths": ["/pk"], "kind": "Hash", "version": 2},
#         }
#     )
#     properties = query.proxy._get_properties_with_options.return_value
#     query.proxy._get_properties = (
#         AsyncMock(return_value=properties) if query.async_mode else MagicMock(return_value=properties)
#     )
#     return query

# NOTE: Legacy query/QueryItems execution was retired; original code is retained for recovery only.

# @pytest.mark.parametrize("source", ["keyword", "request_options", "feed_options"])
# def test_core_python_query_rejects_negative_cache_staleness_rust(legacy_query, source):
#     kwargs = (
#         {"max_integrated_cache_staleness_in_ms": -1}
#         if source == "keyword" else {source: {"maxIntegratedCacheStaleness": -1}}
#     )
#     with pytest.raises(ValueError, match="max_integrated_cache_staleness_in_ms"):
#         legacy_query.proxy.query_items("SELECT * FROM c", **kwargs)
#     legacy_query.proxy._get_properties_with_options.assert_not_called()
#     legacy_query.connection.QueryItems.assert_not_called()
#     assert not legacy_query.calls

@pytest.mark.parametrize("source", ["keyword", "request_options", "feed_options"])
def test_query_rejects_negative_cache_staleness_rust(query, source):
    kwargs = (
        {"max_integrated_cache_staleness_in_ms": -1}
        if source == "keyword" else {source: {"maxIntegratedCacheStaleness": -1}}
    )
    with pytest.raises(ValueError, match="query_items cache staleness"):
        query.proxy.query_items("SELECT * FROM c", **kwargs)
    assert not query.connection.mock_calls
    assert not query.calls


# NOTE: Legacy query/QueryItems execution was retired; original code is retained for recovery only.

# @pytest.mark.parametrize("source", ["keyword", "request_options", "feed_options"])
# @pytest.mark.parametrize("value", [None, 0, 1000])
# def test_core_python_query_preserves_valid_cache_staleness_rust(legacy_query, source, value):
#     kwargs = (
#         {"max_integrated_cache_staleness_in_ms": value}
#         if source == "keyword" else {source: {"maxIntegratedCacheStaleness": value}}
#     )
#     result = legacy_query.proxy.query_items("SELECT * FROM c", **kwargs)
#     assert result is legacy_query.connection.QueryItems.return_value
#     options = legacy_query.connection.QueryItems.call_args.kwargs["options"]
#     assert options["maxIntegratedCacheStaleness"] == value
#     assert not legacy_query.calls

# NOTE: Legacy query/QueryItems execution was retired; original code is retained for recovery only.

# @pytest.mark.parametrize("source", ["request_options", "feed_options"])
# def test_core_python_query_validates_effective_cache_staleness_rust(legacy_query, source):
#     legacy_query.proxy.query_items(
#         "SELECT * FROM c",
#         max_integrated_cache_staleness_in_ms=1000,
#         **{source: {"maxIntegratedCacheStaleness": -1}},
#     )
#     options = legacy_query.connection.QueryItems.call_args.kwargs["options"]
#     assert options["maxIntegratedCacheStaleness"] == 1000

@pytest.mark.parametrize("source", ["request_options", "feed_options"])
def test_query_validates_effective_cache_staleness_rust(query, source):
    query.collect(query.proxy.query_items(
        "SELECT * FROM c",
        max_integrated_cache_staleness_in_ms=1000,
        **{source: {"maxIntegratedCacheStaleness": -1}},
    ))
    assert query.calls
    assert all(prepared.settings.item.max_staleness_ms == 1000 for prepared, _, _ in query.calls)


@pytest.mark.parametrize(
    "scope",
    [
        pytest.param({}, id="omitted-scope"),
        pytest.param({"partition_key": None}, id="none-key"),
        pytest.param({"feed_range": None}, id="none-range"),
        pytest.param({"partition_key": "customer-501"}, id="complete-key"),
        pytest.param({"partition_key": False}, id="false-key"),
        pytest.param({"partition_key": 0}, id="zero-key"),
        pytest.param({"partition_key": NullPartitionKeyValue}, id="null-key"),
        pytest.param({"partition_key": NonePartitionKeyValue}, id="undefined-key"),
        pytest.param(
            {"feed_range": {"Range": {"min": "", "max": "FF"}}},
            id="feed-range",
        ),
    ],
)
@pytest.mark.parametrize(
    "query_options,expected",
    [
        pytest.param({}, True, id="omitted"),
        pytest.param({"enable_cross_partition_query": None}, True, id="none"),
        pytest.param({"enable_cross_partition_query": True}, True, id="true"),
        pytest.param({"enable_cross_partition_query": False}, False, id="false"),
    ],
)
def test_rust_query_cross_partition_defaults_rust(query, scope, query_options, expected):
    query.collect(query.proxy.query_items("SELECT * FROM c", **scope, **query_options))
    assert query.calls
    assert all(prepared.query_scope.allow_cross_partition is expected for prepared, _, _ in query.calls)
    assert not query.connection.mock_calls


@pytest.mark.parametrize("mapping", ["request_options", "feed_options"])
@pytest.mark.parametrize("key,cross,expected_key,expected_cross", [
    (None, None, "a", False),
    ("b", True, "b", True),
])
def test_query_scope_option_precedence_rust(query, mapping, key, cross, expected_key, expected_cross):
    pager = query.proxy.query_items(
        "SELECT * FROM c",
        partition_key=key,
        enable_cross_partition_query=cross,
        **{mapping: {"partitionKey": "a", "enableCrossPartitionQuery": False}},
    )
    query.collect(pager)
    prepared = query.calls[0][0]
    assert json.loads(partition_key_header_text(prepared)) == [expected_key]
    assert prepared.query_scope.allow_cross_partition is expected_cross


def test_reused_query_hook_is_cleared_before_iteration_rust(query):
    class Collector(list):
        def __call__(self, headers, body):
            self.extend(body["Documents"])

    hook = Collector()
    query.pages = [["first"], None]
    query.collect(query.proxy.query_items("SELECT VALUE c.id FROM c", response_hook=hook))
    assert hook == ["first"]

    query.pages = [["second"], None]
    pager = query.proxy.query_items("SELECT VALUE c.id FROM c", response_hook=hook)
    assert hook == []
    assert query.collect(pager) == ["second"]
    assert hook == ["second"]


@pytest.mark.parametrize("client_context", ["legacy", "missing"])
def test_query_requires_rust_without_legacy_execution_rust(query, client_context, monkeypatch):
    backend = SimpleNamespace(name="core-python")
    query.connection._backend = backend
    query.proxy._client_context = (
        CosmosClientContext(backend) if client_context == "legacy" else None
    )
    metadata = MagicMock(side_effect=AssertionError("query_items must not load legacy metadata"))
    monkeypatch.setattr(query.proxy, "_get_properties_with_options", metadata)
    with pytest.raises(RuntimeError if client_context == "missing" else ValueError,
                       match="query_items requires a container client"):
        query.proxy.query_items("SELECT * FROM c")
    metadata.assert_not_called()
    assert not query.connection.mock_calls
    assert not query.calls
    query.compiled_module._ItemFeedCursor.assert_not_called()


# NOTE: Legacy query/QueryItems execution was retired; original code is retained for recovery only.

# @pytest.mark.parametrize("token", ["q1.saved", "c1.saved", "c2.saved", "cf1.saved"])
# def test_core_python_public_query_stays_on_core_python_and_rejects_rust_tokens_rust(legacy_query, token):
#     """On the core-python backend queries run the legacy path and refuse Rust tokens.
#
#     With the legacy backend selected, the query returns the legacy iterable
#     and the driver is never used.
#
#     A ``q1.`` token issued by the Rust path is refused as incompatible -- both
#     through the public call and through the query iterable directly, since
#     customers can construct one themselves. The two backends encode position
#     differently, so reading the wrong kind could restart the query or skip
#     rows.
#     """
#     query = legacy_query
#     result = query.proxy.query_items("SELECT * FROM c")
#     assert result is query.connection.QueryItems.return_value
#     assert not query.calls
#     with pytest.raises(ValueError, match="incompatible"):
#         query.proxy.query_items("SELECT * FROM c", continuation=token)
#     iterable = (
#         __import__(
#             "azure.cosmos.aio._query_iterable_async", fromlist=["QueryIterable"]
#         ).QueryIterable
#         if query.async_mode
#         else __import__(
#             "azure.cosmos._query_iterable", fromlist=["QueryIterable"]
#         ).QueryIterable
#     )
#     with pytest.raises(ValueError, match="incompatible"):
#         iterable(query.connection, "SELECT * FROM c", {}, continuation_token=token)

@pytest.mark.parametrize("token", ["q1.saved", "c1.saved", "c2.saved", "cf1.saved"])
def test_shared_legacy_query_iterable_rejects_rust_tokens_rust(query, token):
    iterable = (
        __import__(
            "azure.cosmos.aio._query_iterable_async", fromlist=["QueryIterable"]
        ).QueryIterable
        if query.async_mode
        else __import__(
            "azure.cosmos._query_iterable", fromlist=["QueryIterable"]
        ).QueryIterable
    )
    with pytest.raises(ValueError, match="incompatible"):
        iterable(query.connection, "SELECT * FROM c", {}, continuation_token=token)


def test_query_advice_and_index_headers_are_decoded_before_hooks_rust(query, monkeypatch):
    """Index and query advice headers are decoded before anyone sees them.

    Both arrive from the service in an encoded form. By the time the response
    hook runs they have been decoded, so a customer reading them gets usable
    text rather than a raw blob they would have to decode themselves.

    The decoded values are also what gets recorded as the last response
    headers on the client, so the two views agree.
    """
    from azure.cosmos._helpers import _query_items

    monkeypatch.setattr(
        _query_items._utils, "get_index_metrics_info", lambda value: "index:" + value
    )
    monkeypatch.setattr(
        _query_items, "get_query_advice_info", lambda value: "advice:" + value
    )
    method = (
        query.compiled_module.fetch_page_with_cursor_async
        if query.async_mode
        else query.compiled_module.fetch_page_with_cursor
    )
    original = method.side_effect

    def page(*args, **kwargs):
        result = original(*args, **kwargs)
        if result[2]:
            result[2]["x-ms-cosmos-index-utilization"] = "raw"
            result[2]["x-ms-cosmos-query-advice"] = "raw"
        return result

    method.side_effect = page
    calls = []
    pager = query.proxy.query_items(
        "SELECT * FROM c",
        response_hook=lambda headers, body: calls.append(dict(headers)),
    )
    query.collect(pager)
    assert calls[0]["x-ms-cosmos-index-utilization"] == "index:raw"
    assert calls[0]["x-ms-cosmos-query-advice"] == "advice:raw"
    assert (
        query.proxy._client_context.response_state.last_response_headers[
            "x-ms-cosmos-query-advice"
        ]
        == "advice:raw"
    )


def test_driver_initialization_consumes_public_page_budget_rust(query, monkeypatch):
    """Starting the driver counts against the first page's timeout.

    Start-up takes 2 seconds against a 1 second budget, so the call times out
    before a page is fetched. Start-up is one-off work that lands on the first
    page, and leaving it outside the budget would let that page overrun its
    timeout by however long the driver took to come up.
    """
    def ensure(*, deadline=None):
        if not query.async_mode:
            assert deadline == query.clock.now + 1
        query.clock.now += 2
        return "handle"

    monkeypatch.setattr(
        query.backend,
        "_ensure_driver_handle",
        (
            AsyncMock(side_effect=ensure)
            if query.async_mode
            else MagicMock(side_effect=ensure)
        ),
    )
    with pytest.raises(CosmosClientTimeoutError):
        query.collect(query.proxy.query_items("SELECT * FROM c", timeout=1))
    assert not query.calls


def test_async_query_cancellation_invalidates_cursor_without_replay_rust(query):
    """Concurrent use is refused, and cancelling a page leaves the pager unusable.

    While one page fetch is in flight, asking the same iterator for another
    page raises about concurrent use rather than corrupting the shared cursor.
    A page iterator is not safe to drive from two places at once, and saying
    so is better than interleaving two fetches on one cursor.

    Cancelling the in-flight page then propagates ``CancelledError``, and
    afterwards the pager refuses further use, reports no token, and has
    released its cursor. A cancelled page was never delivered, so resuming
    would be resuming from an unknown position.

    Sync mode returns early: there is no cancellation to test there.
    """
    if not query.async_mode:
        return

    async def run():
        entered = asyncio.Event()
        blocker = asyncio.Event()

        async def blocked(*args, **kwargs):
            entered.set()
            await blocker.wait()

        query.compiled_module.fetch_page_with_cursor_async.side_effect = blocked
        pages = query.proxy.query_items("SELECT * FROM c").by_page()
        task = asyncio.create_task(pages.__anext__())
        await entered.wait()
        with pytest.raises(RuntimeError, match="Concurrent"):
            await pages.__anext__()
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        with pytest.raises(RuntimeError, match="failed"):
            await pages.__anext__()
        assert pages.continuation_token is None
        assert pages.state.cursor is None

    asyncio.run(run())
    query.connection.QueryItems.assert_not_called()


@pytest.mark.parametrize("query", [True], ids=["async"], indirect=True)
@pytest.mark.parametrize("after_empty_page", [False, True])
def test_cancelled_second_query_page_preserves_resume_boundary_rust(query, after_empty_page):
    """Keep delivered progress even when an empty response advances the pending fetch."""
    query.pages = [[{"id": "alpha-bank-item"}], [], [{"id": "alpha-bank-item-2"}], None]

    async def run():
        pager = query.proxy.query_items("SELECT * FROM c")
        pages = pager.by_page()
        assert [row async for row in await pages.__anext__()] == query.pages[0]
        bookmark = pages.continuation_token
        cursor = pages.state.cursor
        fetch = query.compiled_module.fetch_page_with_cursor_async.side_effect
        entered = asyncio.Event()
        blocker = asyncio.Event()

        async def blocked(handle, prepared, state, **kwargs):
            if after_empty_page and state.index == 1:
                return fetch(handle, prepared, state, **kwargs)
            entered.set()
            await blocker.wait()

        query.compiled_module.fetch_page_with_cursor_async.side_effect = blocked
        pending = asyncio.create_task(pages.__anext__())
        try:
            await asyncio.wait_for(entered.wait(), 2)
            assert pages.continuation_token == bookmark == "c1.1"
            assert pages.state.token == ("c1.2" if after_empty_page else bookmark)
            pending.cancel()
            with pytest.raises(asyncio.CancelledError):
                await pending
        finally:
            pending.cancel()
            await asyncio.gather(pending, return_exceptions=True)
            query.compiled_module.fetch_page_with_cursor_async.side_effect = fetch

        assert pages.continuation_token == bookmark
        assert pages.state.cursor is None
        assert not pages.state.lock.locked()
        fetch_count = query.compiled_module.fetch_page_with_cursor_async.call_count
        with pytest.raises(RuntimeError, match="failed"):
            await pages.__anext__()
        assert query.compiled_module.fetch_page_with_cursor_async.call_count == fetch_count

        resumed = pager.by_page(continuation_token=bookmark)
        assert [row async for row in await resumed.__anext__()] == query.pages[2]
        assert resumed.state.cursor is not cursor
        with pytest.raises(StopAsyncIteration):
            await resumed.__anext__()
        assert resumed.state.cursor is None

    asyncio.run(run())
    query.connection.QueryItems.assert_not_called()


def test_service_error_carries_last_delivered_public_bookmark_rust(query):
    """A service error carries the token for the last page that was delivered.

    After one good page the service returns 429. The raised error carries the
    token from that first page, and the pager still reports it.

    Putting the token on the error is what lets a customer catch a throttling
    failure and resume from exactly where they left off, instead of starting
    the query again and paying for the pages they already read.
    """
    pages = query.proxy.query_items("SELECT * FROM c").by_page()
    query.next_page(pages)
    bookmark = pages.continuation_token
    query.status = 429
    with pytest.raises(CosmosHttpResponseError) as error:
        query.next_page(pages)
    assert error.value.continuation_token == bookmark
    assert pages.continuation_token == bookmark


def test_enabled_request_hedging_uses_client_threshold_rust(query, monkeypatch):
    """Turning on the availability strategy picks up the client's hedging threshold.

    ``availability_strategy=True`` is a request to hedge, not a full
    configuration. The threshold comes from the client, so the request settings
    read ``enabled:250`` rather than just "enabled" -- the driver needs to know
    how long to wait before sending the second copy of the request.
    """
    from azure.cosmos._backend.contracts import PreparedClientConfig

    with monkeypatch.context() as patch:
        patch.setattr(
            query.backend,
            "_client_config",
            PreparedClientConfig(hedging_threshold_ms=250),
        )
        query.collect(
            query.proxy.query_items("SELECT * FROM c", availability_strategy=True)
        )
    assert settings_options(query.calls[0][0])["availabilityStrategy"] == "enabled:250"


def test_invalid_header_name_and_non_document_envelope_fail_explicitly_rust(query):
    """A non-string header name and a malformed response envelope both fail with a clear message.

    A header name that is not a string is rejected at the call. Header names
    have to be strings to be written to the wire, and catching it here beats a
    confusing failure deeper in the driver.

    A response whose ``Documents`` field is an object rather than an array
    raises an error naming both the operation and the field. Rows are iterated
    from that field, so an unexpected shape would otherwise fail somewhere far
    from the cause -- or worse, iterate an object's keys as if they were rows.
    """
    with pytest.raises(TypeError, match="names must be strings"):
        query.proxy.query_items("SELECT * FROM c", initial_headers={1: "value"})
    method = (
        query.compiled_module.fetch_page_with_cursor_async
        if query.async_mode
        else query.compiled_module.fetch_page_with_cursor
    )
    method.side_effect = lambda *args, **kwargs: (200, 0, {}, b'{"Documents":{}}', None)
    with pytest.raises(ValueError, match="query_items.*invalid Documents"):
        query.collect(query.proxy.query_items("SELECT * FROM c"))
