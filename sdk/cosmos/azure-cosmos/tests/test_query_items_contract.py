# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Offline query_items paging and request contracts."""

import asyncio
from copy import deepcopy
import json
from unittest.mock import MagicMock

import pytest
from azure.core.exceptions import ServiceResponseError
from azure.cosmos.exceptions import CosmosClientTimeoutError, CosmosHttpResponseError
from azure.cosmos._backend.errors import UnsupportedQueryError
from azure.cosmos._constants import _Constants as Constants
from azure.cosmos.partition_key import NonePartitionKeyValue, NullPartitionKeyValue

from _item_feed_fixture import scripted_feed

pytestmark = pytest.mark.cosmosEmulator


def partition_key_header_text(prepared):
    return json.dumps([{} if v is Ellipsis else v for v in prepared.partition_key.values], separators=(",", ":"))


@pytest.fixture(params=[False, True], ids=["sync", "async"])
def query(request, monkeypatch):
    return scripted_feed("query_items", request.param, monkeypatch)


@pytest.mark.parametrize("value,expected", [(None, None), (0, None), (1000, 1000)])
@pytest.mark.parametrize("source", ["keyword", "request_options", "feed_options"])
def test_query_retains_cache_staleness(query, value, expected, source):
    kwargs = (
        {"max_integrated_cache_staleness_in_ms": value}
        if source == "keyword" else {source: {"maxIntegratedCacheStaleness": value}}
    )
    query.collect(query.proxy.query_items("SELECT * FROM c", **kwargs))
    assert query.calls
    assert all(prepared.settings.item.max_staleness_ms == expected for prepared, _, _ in query.calls)


def test_query_strategy_is_scoped_to_its_own_pager(query):
    pager = query.proxy.query_items("SELECT * FROM c", read_consistency_strategy="LatestCommitted")
    query.collect(pager)
    assert len(query.calls) > 1
    assert all(p.settings.read_consistency_strategy == "LatestCommitted" for p, _, _ in query.calls)
    query.calls.clear()
    query.collect(query.proxy.query_items("SELECT * FROM c"))
    assert all(p.settings.read_consistency_strategy is None for p, _, _ in query.calls)


@pytest.mark.parametrize("value", [None, "1", "50000", "0"])
def test_vector_buffer_allowance_is_snapshotted_per_query_not_page_size(query, monkeypatch, value):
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
        assert not any("buffer" in key.lower() for key in prepared.headers)

    query.calls.clear()
    query.collect(query.proxy.query_items("SELECT TOP 10 * FROM c"))
    assert all(prepared.settings.query.vector_search_max_items == "17" for prepared, _, _ in query.calls)


@pytest.mark.parametrize("value", ["", "abc", "1.5", "-1", str(2**64)])
def test_invalid_vector_buffer_allowance_is_deferred_to_query_planning(query, monkeypatch, value):
    monkeypatch.setenv(Constants.MAX_ITEM_BUFFER_VS_CONFIG, value)
    pager = query.proxy.query_items("SELECT TOP 10 * FROM c")
    assert not query.calls
    monkeypatch.setenv(Constants.MAX_ITEM_BUFFER_VS_CONFIG, "17")
    query.collect(pager)
    assert query.calls
    assert all(prepared.settings.query.vector_search_max_items == value for prepared, _, _ in query.calls)


@pytest.mark.parametrize(
    "value", [None, "", "0", "12", "-1", "invalid", "50_000", str(2**100)]
)
def test_hybrid_limit_is_snapshotted_separately_from_vector_limit(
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
        assert not any("hybrid" in key.lower() for key in prepared.headers)
    query.calls.clear()
    query.collect(query.proxy.query_items("SELECT * FROM c"))
    assert all(
        prepared.settings.query.hybrid_search_max_items == "99"
        for prepared, _, _ in query.calls
    )


@pytest.mark.parametrize("source", ["request_options", "feed_options"])
@pytest.mark.parametrize("override", [False, True])
def test_query_option_precedence(query, source, override):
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


def test_query_rejects_async_response_hook_before_iteration(query):
    async def hook(headers, rows):
        pass

    with pytest.raises(TypeError, match="query_items response_hook must be .*synchronous"):
        query.proxy.query_items("SELECT * FROM c", response_hook=hook)
    assert not query.calls


@pytest.mark.parametrize("scope", [None, "Local", "Global"])
@pytest.mark.parametrize("nested", [False, True])
def test_full_text_scope_reaches_retained_query_settings(query, scope, nested):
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
        assert not any("fulltext" in name.lower() for name in prepared.headers)


@pytest.mark.parametrize("sql,parameters,rows", [
    ("SELECT * FROM c", None, [{"id": "selected-order"}]),
    (
        'SELECT VALUE AVG(c["value"]) FROM c WHERE IS_DEFINED(c["value"]) '
        'AND c["_run_marker"] = @run_marker',
        [{"name": "@run_marker", "value": "point-range-regression"}],
        [100],
    ),
])
@pytest.mark.parametrize("epk,expected_max", [
    ("11622DAA78F835834610ABE56EFF5CB5", "11622DAA78F835834610ABE56EFF5CB6"),
    ("000000000000000000000000000000FF", "00000000000000000000000000000100"),
    ("01" * 48, "01" * 47 + "02"),
    ("00" * 16, "00" * 15 + "01"),
])
def test_query_accepts_sdk_point_range_without_mutating_it(query, epk, expected_max, sql, parameters, rows):
    point = {"Range": {"min": epk, "max": epk, "isMinInclusive": True, "isMaxInclusive": True}}
    original = deepcopy(point)
    query.pages = [rows, None]
    pager = query.proxy.query_items(sql, parameters=parameters, feed_range=point)
    assert not query.calls
    query.compiled_module._ItemFeedCursor.assert_not_called()
    assert query.collect(pager) == rows
    assert point == original
    assert query.calls
    assert all(
        prepared.query_scope.feed_range == (epk, expected_max)
        for prepared, _, _ in query.calls
    )
    expected_body = {"query": sql}
    if parameters:
        expected_body["parameters"] = parameters
    assert all(json.loads(prepared.body_bytes) == expected_body for prepared, _, _ in query.calls)


@pytest.mark.parametrize("interval,error", [
    (None, TypeError),
    ([], TypeError),
    ({}, ValueError),
    ({"min": None, "max": "AA"}, TypeError),
    ({"min": "AA", "max": 1}, TypeError),
    ({"min": "BB", "max": "AA"}, ValueError),
    ({"min": "AA", "max": "AA"}, ValueError),
    ({"min": "AA", "max": "AA", "isMinInclusive": False, "isMaxInclusive": True}, ValueError),
    ({"min": "AA", "max": "AA", "isMinInclusive": 1, "isMaxInclusive": True}, TypeError),
    ({"min": "AA", "max": "AA", "isMaxInclusive": 1}, TypeError),
    ({"min": "AA", "max": "BB", "isMaxInclusive": True}, ValueError),
    ({"min": "", "max": "", "isMaxInclusive": True}, ValueError),
    ({"min": "FF", "max": "FF", "isMaxInclusive": True}, ValueError),
    ({"min": "FFFF", "max": "FFFF", "isMaxInclusive": True}, ValueError),
    ({"min": "A", "max": "A", "isMaxInclusive": True}, ValueError),
    ({"min": "GG", "max": "GG", "isMaxInclusive": True}, ValueError),
    ({"min": "AA  ", "max": "AA  ", "isMaxInclusive": True}, ValueError),
])
def test_invalid_feed_ranges_fail_consistently_without_dispatch(query, interval, error):
    feed_range = {"Range": interval}
    original = deepcopy(feed_range)
    with pytest.raises(error):
        query.proxy.query_items("SELECT * FROM c", feed_range=feed_range)

    assert feed_range == original
    assert not query.calls
    query.compiled_module._ItemFeedCursor.assert_not_called()
    query.backend._acquire.assert_not_called()


def test_deployed_udf_call_remains_an_ordinary_item_query(query):
    sql = "SELECT c.id, udf.reviewBand(c.total) AS reviewBand FROM c"
    query.pages = [[{"id": "order-42", "reviewBand": "standard"}], None]
    assert query.collect(query.proxy.query_items(sql, partition_key="customer-17")) == [
        {"id": "order-42", "reviewBand": "standard"},
    ]
    assert json.loads(query.calls[0][0].body_bytes)["query"] == sql


@pytest.mark.parametrize("status", [429, 503])
def test_initial_setup_service_error_can_retry_same_page_iterator(query, status):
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


def test_first_execution_service_error_still_invalidates(query):
    query.status = 503
    pages = query.proxy.query_items("SELECT * FROM c").by_page()
    with pytest.raises(CosmosHttpResponseError):
        query.next_page(pages)
    assert pages.state.cursor is None
    with pytest.raises(RuntimeError, match="If you saved a continuation token.*restart from the beginning"):
        query.next_page(pages)
    assert len(query.calls) == 1


def test_setup_failure_preserves_input_query_bookmark(query):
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


def test_cursor_is_lazy_per_iterator_and_released_at_completion(query):
    pager = query.proxy.query_items("SELECT * FROM c")
    first, second = pager.by_page(), pager.by_page()
    assert first.state.cursor is second.state.cursor is None
    query.compiled_module._ItemFeedCursor.assert_not_called()
    query.backend._acquire.assert_not_called()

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
def test_typed_scope_is_prepared_without_creating_a_cursor(query, interval):
    kwargs = (
        {}
        if interval is None
        else {"feed_range": {"Range": {"min": interval[0], "max": interval[1]}}}
    )
    pager = query.proxy.query_items("SELECT * FROM c", **kwargs)
    query.compiled_module._ItemFeedCursor.assert_not_called()
    query.next_page(pager.by_page())
    assert query.calls[0][0].query_scope.feed_range == interval


def test_complete_iteration_returns_scalars_through_one_cursor(query):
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


@pytest.mark.parametrize("token_prefix", ["c1.", "service-"])
def test_continuations_pass_through_and_resume_independently(query, token_prefix):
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
    assert query.calls[1][0].settings.query.continuation == bookmark


def test_nonresumable_queries_enumerate_but_bookmark_access_raises(query):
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
def test_partition_scope_normalization(query, key, expected):
    query.collect(query.proxy.query_items("SELECT * FROM c", partition_key=key))
    prepared = query.calls[0][0]
    actual = partition_key_header_text(prepared) if prepared.partition_key.kind == "components" else None
    assert actual == expected
    assert "partition_key" not in json.loads(prepared.body_bytes)


@pytest.mark.parametrize("limit", [None, 0, 1, 2])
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
def test_continuation_size_limit_is_forwarded_without_changing_the_token(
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
    resumed = query.proxy.query_items(
        "SELECT * FROM c", continuation_token_limit=limit, **scope
    ).by_page(continuation_token=token)
    assert query.next_page(resumed) == [7, None, ["value"], "text"]
    assert query.calls[1][0].settings.query.continuation == token


def test_query_body_scope_options_and_client_defaults_are_preserved(query):
    query.connection.default_headers = {"x-ms-cosmos-priority-level": "Low", "x-ms-cosmos-throughput-bucket": "3"}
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
    assert prepared.headers["x-custom-request"] == "before"
    assert prepared.settings.query.populate_query_metrics is True
    assert not prepared.settings.query.populate_index_metrics
    assert prepared.settings.query.populate_query_advice is True
    assert prepared.settings.priority == "Low"
    assert prepared.settings.throughput_bucket == 3
    assert prepared.settings.hedging.enabled is False
    assert prepared.settings.excluded_locations == ("East US",)
    assert prepared.settings.session_token == "session"


@pytest.mark.parametrize(
    "kwargs,error",
    [
        ({"query": None}, TypeError),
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
        ({"max_item_count": True}, TypeError),
        ({"populate_query_metrics": 1}, TypeError),
        ({"full_text_score_scope": "Invalid"}, ValueError),
        ({"continuation_token_limit": -1}, ValueError),
        ({"continuation_token_limit": True}, TypeError),
        ({"continuation_token_limit": 0.5}, TypeError),
        ({"availability_strategy": "True"}, TypeError),
        ({"initial_headers": {"X-MS-Start-EPK": "00"}}, TypeError),
            ({"request_options": {"partitionKeyRangeId": "0"}}, TypeError),
        ({"unknown_option": 1}, TypeError),
        ({"continuation": 1}, TypeError),
        ({"continuation": "cf1.feed"}, ValueError),
    ],
)
def test_invalid_or_unsupported_arguments_fail_without_dispatch(
    query, kwargs, error
):
    values = {"query": "SELECT * FROM c", **kwargs}
    with pytest.raises(error):
        query.proxy.query_items(**values)
    assert not query.calls


@pytest.mark.parametrize("kwargs,error,names", [
    ({"max_itm_count": 10}, TypeError, ["max_itm_count"]),
    ({"unknown_option": None, "max_itm_count": 10}, TypeError, ["unknown_option", "max_itm_count"]),
    ({"connection_timeout": None}, TypeError, ["connection_timeout"]),
    ({"raw_request_hook": lambda request: request}, TypeError, ["raw_request_hook"]),
    ({"feed_options": {"connection_timeout": 2}}, TypeError, ["'connection_timeout'"]),
    ({"request_options": {"populateQueryMetrics": "yes"}}, TypeError, ["request_options['populateQueryMetrics']"]),
    ({"feed_options": {"populateQueryMetrics": "yes"}}, TypeError, ["feed_options['populateQueryMetrics']"]),
    ({"populate_query_metrics": "yes", "request_options": {"populateQueryMetrics": True}},
     TypeError, ["populate_query_metrics"]),
    ({"retry_total": 0}, TypeError, ["retry_total"]),
    ({"feed_options": {"retry_total": 0}}, TypeError, ["retry_total"]),
    (
        {
            "connection_timeout": 2,
            "request_options": {"partitionKeyRangeId": "private-value"},
        },
        TypeError,
        ["connection_timeout", "partition_key_range_id"],
    ),
    (
        {"max_itm_count": 10, "connection_timeout": 2},
        TypeError,
        ["max_itm_count"],
    ),
])
def test_rejected_query_keywords_name_options_without_dispatch(query, kwargs, error, names):
    with pytest.raises(error) as caught:
        query.proxy.query_items("SELECT * FROM c", **kwargs)
    message = str(caught.value)
    assert "query_items" in message
    assert all(name in message for name in names)
    assert "private-value" not in message
    assert not query.calls


@pytest.mark.parametrize("header", ["Accept", "Cache-Control", "User-Agent", "x-ms-version"])
def test_standard_initial_headers_are_passed_on(query, header):
    query.collect(query.proxy.query_items("SELECT * FROM c", initial_headers={header: "custom"}))
    assert query.calls
    assert {key.lower(): value for key, value in query.calls[0][0].headers.items()}[header.lower()] == "custom"


@pytest.mark.parametrize(
    "kwargs,expected",
    [
        ({"initial_headers": {"X-MS-MAX-ITEM-COUNT": "1"}}, 1),
        ({"initial_headers": {"x-ms-max-item-count": "-1"}}, -1),
        ({"initial_headers": {"x-ms-max-item-count": "1"}, "max_item_count": 3}, 3),
    ],
)
def test_raw_page_size_header_becomes_typed_page_size(query, kwargs, expected):
    headers = dict(kwargs["initial_headers"])
    query.collect(query.proxy.query_items("SELECT * FROM c", **kwargs))
    prepared = query.calls[0][0]
    assert prepared.settings.query.max_item_count == expected
    assert kwargs["initial_headers"] == headers


@pytest.mark.parametrize("count", ["", "two", "2.5", "0", "-2", "4294967296"])
def test_invalid_raw_page_size_header_fails_without_dispatch(query, count):
    with pytest.raises(ValueError, match="x-ms-max-item-count"):
        query.proxy.query_items("SELECT * FROM c", initial_headers={"x-ms-max-item-count": count})
    assert not query.calls


@pytest.mark.parametrize("key", [[], ()])
@pytest.mark.parametrize("cross", [None, False, True])
@pytest.mark.parametrize("nested", [False, True])
def test_empty_partition_key_error_contract(query, key, cross, nested):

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


@pytest.mark.parametrize("key", ["customer-501", [], [None]])
def test_exclusive_scope_error_contract(query, key):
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


def test_empty_pages_share_deadline_and_preserve_hook_accounting(query):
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
def test_each_exposed_query_response_notifies_hook_without_terminal_callback(query, resumable, rows):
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


@pytest.mark.parametrize("failure_call", [2, 3])
@pytest.mark.parametrize("error_type", [ValueError, StopIteration, StopAsyncIteration])
def test_empty_response_hook_failure_preserves_delivered_bookmark(query, failure_call, error_type):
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


def test_errors_do_not_replay_and_keep_last_delivered_bookmark(query):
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


def test_timeout_and_service_error_surface(query):
    query.delay = 2
    with pytest.raises(CosmosClientTimeoutError):
        query.collect(query.proxy.query_items("SELECT * FROM c", timeout=1))
    query.delay, query.status = 0, 429
    with pytest.raises(CosmosHttpResponseError) as error:
        query.collect(query.proxy.query_items("SELECT * FROM c"))
    assert error.value.status_code == 429


def test_hook_failure_does_not_advance_public_bookmark(query):
    def hook(headers, body):
        raise ValueError("hook failed")

    pages = query.proxy.query_items("SELECT * FROM c", response_hook=hook).by_page()
    with pytest.raises(ValueError, match="hook failed"):
        query.next_page(pages)
    assert pages.continuation_token is None
    with pytest.raises(RuntimeError, match="failed"):
        query.next_page(pages)


@pytest.mark.parametrize("source", ["keyword", "request_options", "feed_options"])
def test_query_rejects_negative_cache_staleness(query, source):
    kwargs = (
        {"max_integrated_cache_staleness_in_ms": -1}
        if source == "keyword" else {source: {"maxIntegratedCacheStaleness": -1}}
    )
    with pytest.raises(ValueError, match="query_items cache staleness"):
        query.proxy.query_items("SELECT * FROM c", **kwargs)
    assert not query.calls


@pytest.mark.parametrize("source", ["request_options", "feed_options"])
def test_query_validates_effective_cache_staleness(query, source):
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
def test_query_cross_partition_defaults(query, scope, query_options, expected):
    query.collect(query.proxy.query_items("SELECT * FROM c", **scope, **query_options))
    assert query.calls
    assert all(prepared.query_scope.allow_cross_partition is expected for prepared, _, _ in query.calls)


@pytest.mark.parametrize("mapping", ["request_options", "feed_options"])
@pytest.mark.parametrize("key,cross,expected_key,expected_cross", [
    (None, None, "a", False),
    ("b", True, "b", True),
])
def test_query_scope_option_precedence(query, mapping, key, cross, expected_key, expected_cross):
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


def test_reused_query_hook_is_cleared_before_iteration(query):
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


def test_query_page_headers_survive_another_operation(query):
    state = query.connection

    pager = query.proxy.query_items("SELECT * FROM c")
    assert query.next_page(pager.by_page()) == [{"id": "a", "nested": [1]}]
    state.last_response_headers["x-custom"] = "later-operation"
    assert pager.get_response_headers()["x-custom"] == "preserved"


@pytest.mark.parametrize("query", [True], ids=["async"], indirect=True)
def test_async_query_cancellation_invalidates_cursor_without_replay(query):

    async def run():
        entered = asyncio.Event()
        blocker = asyncio.Event()

        async def blocked(*args, **kwargs):
            entered.set()
            await blocker.wait()

        query.compiled_module.fetch_page_with_cursor_async.side_effect = blocked
        pages = query.proxy.query_items("SELECT * FROM c").by_page()
        task = asyncio.create_task(pages.__anext__())
        await asyncio.wait_for(entered.wait(), 2)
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


@pytest.mark.parametrize("query", [True], ids=["async"], indirect=True)
@pytest.mark.parametrize("after_empty_page", [False, True])
def test_cancelled_second_query_page_preserves_resume_boundary(query, after_empty_page):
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


def test_service_error_carries_last_delivered_public_bookmark(query):
    pages = query.proxy.query_items("SELECT * FROM c").by_page()
    query.next_page(pages)
    bookmark = pages.continuation_token
    query.status = 429
    with pytest.raises(CosmosHttpResponseError) as error:
        query.next_page(pages)
    assert error.value.continuation_token == bookmark
    assert pages.continuation_token == bookmark


def test_query_initialization_counts_against_page_timeout(query):
    query.init_delay = 2
    with pytest.raises(CosmosClientTimeoutError):
        query.collect(query.proxy.query_items("SELECT * FROM c", timeout=1))
    assert not query.calls


def test_parameterized_body_is_reused_while_page_settings_advance(query):
    params = [{"name": "@p", "value": {"nested": [1]}}]
    query.delay = 0.25
    pager = query.proxy.query_items("SELECT VALUE @p", parameters=params, timeout=10)
    params[0]["value"]["nested"].append(2)
    query.collect(pager)
    body = query.calls[0][0].body_bytes
    assert json.loads(body) == {"query": "SELECT VALUE @p", "parameters": [{"name": "@p", "value": {"nested": [1]}}]}
    assert all(prepared.body_bytes is body for prepared, _, _ in query.calls)
    assert [prepared.settings.query.continuation for prepared, _, _ in query.calls] == [None, "c1.1", "c1.2", "c1.3"]
    assert [timeout for _, _, timeout in query.calls] == [10, 10, 9.75, 10]


def test_enabled_hedging_uses_client_threshold(query):
    from azure.cosmos._availability_strategy_config import CrossRegionHedgingStrategy

    query.connection.availability_strategy = CrossRegionHedgingStrategy({"threshold_ms": 250})
    query.collect(query.proxy.query_items("SELECT * FROM c", availability_strategy=True))
    assert query.calls[0][0].settings.hedging.threshold_ms == 250


def test_invalid_header_name_and_non_document_envelope_fail_explicitly(query):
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


@pytest.mark.parametrize("source", ["driver", "Aggregate", "NonValueAggregate"])
def test_unsupported_aggregate_wording_preserves_error_details(query, source):
    summary = "This aggregate query is not supported by this SDK for the requested query scope."
    method = (
        query.compiled_module.fetch_page_with_cursor_async
        if query.async_mode else query.compiled_module.fetch_page_with_cursor
    )
    hook = MagicMock()
    if source == "driver":
        NativeUnsupportedQueryError = query.compiled_module._UnsupportedQueryFeatureError
        native_error = NativeUnsupportedQueryError(
            "400/20113: unsupported query feature: aggregates in cross-partition queries"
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


@pytest.mark.parametrize(
    "message",
    [
        "400/20113: unsupported query feature: GROUP BY in cross-partition queries",
        "400/20113: internal error: streaming ORDER BY path selected with no queryInfo present",
    ],
)
def test_other_driver_query_errors_keep_their_wording(query, message):
    NativeUnsupportedQueryError = query.compiled_module._UnsupportedQueryFeatureError
    error = NativeUnsupportedQueryError(message)
    query.failure = error
    with pytest.raises(UnsupportedQueryError) as caught:
        query.collect(query.proxy.query_items("SELECT * FROM c"))
    assert str(caught.value) == message
    assert caught.value.__cause__ is error
    assert len(query.calls) == 1


def test_query_advice_and_index_headers_are_decoded_before_hooks(query, monkeypatch):
    """Index and query advice headers are decoded before anyone sees them.

    Both arrive from the service in an encoded form. By the time the response
    hook runs they have been decoded, so a customer reading them gets usable
    text rather than a raw blob they would have to decode themselves.

    The decoded values are also what gets recorded as the last response
    headers on the client, so the two views agree.
    """
    from azure.cosmos._helpers import _feed_paging

    monkeypatch.setattr(
        _feed_paging._utils, "get_index_metrics_info", lambda value: "index:" + value
    )
    monkeypatch.setattr(
        _feed_paging, "get_query_advice_info", lambda value: "advice:" + value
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
        query.connection.last_response_headers[
            "x-ms-cosmos-query-advice"
        ]
        == "advice:raw"
    )


def test_non_ascii_query_parameters_stay_escaped_with_compact_writes(query):
    query.connection._enable_compact_utf8_item_writes = True
    spec = {"query": "SELECT * FROM c WHERE c.name = @name", "parameters": [{"name": "@name", "value": "\u65e5\u672c"}]}
    query.collect(query.proxy.query_items(spec))
    expected = json.dumps(spec, ensure_ascii=True, separators=(",", ":")).encode("ascii")
    assert query.calls[0][0].body_bytes == expected


@pytest.mark.parametrize("query", [False], ids=["sync"], indirect=True)
def test_next_method_advances_the_same_page_iterator(query):
    pages = query.proxy.query_items("SELECT * FROM c").by_page()
    assert list(pages.next()) == query.pages[0]
    assert list(next(pages)) == query.pages[2]


@pytest.mark.parametrize("operation", ["query_items", "read_all_items"])
@pytest.mark.parametrize("async_mode", [False, True], ids=["sync", "async"])
def test_page_diagnostics_report_each_fetch_without_logging_rows(monkeypatch, async_mode, operation, caplog):
    import logging

    logger = logging.getLogger("test.query.diagnostics")
    caplog.set_level(logging.DEBUG, logger=logger.name)
    feed = scripted_feed(operation, async_mode, monkeypatch)
    feed.diagnostics = "service diagnostics"
    args = ["SELECT * FROM c"] if operation == "query_items" else []
    pages = getattr(feed.proxy, operation)(*args, logger=logger, logging_enable=True).by_page()
    assert not feed.calls
    feed.next_page(pages)
    feed.next_page(pages)
    events = [r for r in caplog.records if getattr(r, "operation_type", None) == operation]
    assert [r.diagnostics for r in events] == ["service diagnostics"] * 3
    assert all("nested" not in r.getMessage() and r.status_code == 200 for r in events)


def test_cursor_dispatch_rejects_an_unregistered_handle(query):
    native = pytest.importorskip("azure.cosmos._rust", reason="The compiled Cosmos extension is not installed.")
    query.next_page(query.proxy.query_items("SELECT * FROM c").by_page())
    request = query.calls[0][0]
    dispatch = native.fetch_page_with_cursor_async if query.async_mode else native.fetch_page_with_cursor
    with pytest.raises(TypeError, match="_DriverHandle"):
        dispatch(object(), request, native._ItemFeedCursor())


@pytest.mark.parametrize("operation", ["query_items", "read_all_items"])
@pytest.mark.parametrize("nested,error", [
    ({"initialHeaders": {"If-Match": "a"}}, TypeError),
    ({"initialHeaders": {"If-None-Match": "b"}}, TypeError),
    ({"read_consistency_strategy": "stronger"}, ValueError),
])
def test_invalid_shadowed_options_fail_before_fetch(query, operation, nested, error):
    fetch = getattr(query.proxy, operation)
    with pytest.raises(error):
        fetch(*(["SELECT * FROM c"] if operation == "query_items" else []), request_options={}, feed_options=nested)
    query.backend._acquire.assert_not_called()


@pytest.mark.parametrize("async_mode", [False, True], ids=["sync", "async"])
@pytest.mark.parametrize("operation", ["query_items", "read_all_items"])
def test_none_condition_does_not_limit_feed_reads(monkeypatch, async_mode, operation):
    feed = scripted_feed(operation, async_mode, monkeypatch)
    args = ["SELECT * FROM c"] if operation == "query_items" else []
    assert feed.collect(getattr(feed.proxy, operation)(*args, if_match=None))
    assert all("if-match" not in request.headers for request, _, _ in feed.calls)


@pytest.mark.parametrize("operation", ["query_items", "read_all_items"])
def test_missing_item_client_is_rejected_before_fetch(query, operation):
    query.connection.item_client = None
    with pytest.raises(RuntimeError, match="requires a container client"):
        getattr(query.proxy, operation)(*(["SELECT * FROM c"] if operation == "query_items" else []))
    assert not query.calls


@pytest.mark.parametrize("status,substatus", [(404, 1002), (403, 3), (408, 0), (429, 0)])
def test_query_reports_final_transport_status_without_replay(query, status, substatus):
    fetch = query.compiled_module.fetch_page_with_cursor_async if query.async_mode else query.compiled_module.fetch_page_with_cursor

    def failed_page(_handle, _request, cursor, **_kwargs):
        cursor.can_retry_setup = False
        return status, substatus, {}, b'{"message":"retries exhausted"}', None

    fetch.side_effect = failed_page
    pages = query.proxy.query_items("SELECT * FROM c").by_page()
    with pytest.raises(CosmosHttpResponseError) as error:
        query.next_page(pages)
    assert (error.value.status_code, error.value.sub_status or 0) == (status, substatus)
    with pytest.raises(RuntimeError, match="pager failed"):
        query.next_page(pages)
    fetch.assert_called_once()


def test_reading_from_a_closed_query_client_does_not_dispatch(query):
    pages = query.proxy.query_items("SELECT * FROM c").by_page()
    query.backend.close()
    del query.backend._acquire
    with pytest.raises(RuntimeError, match="closed"):
        query.next_page(pages)
    assert not query.calls


@pytest.fixture
def recording(monkeypatch, request):
    trace = pytest.importorskip("opentelemetry.trace", reason="Tracing is not installed.")
    sdk = pytest.importorskip("opentelemetry.sdk.trace", reason="The tracing SDK is not installed.")
    instrumentation = pytest.importorskip("azure.core.instrumentation")
    from opentelemetry.sdk.trace.export import SimpleSpanProcessor
    from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

    provider = sdk.TracerProvider()
    exporter = InMemorySpanExporter()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    monkeypatch.setattr(trace, "get_tracer_provider", lambda: provider)
    instrumentation._get_tracer_cached.cache_clear()
    request.addfinalizer(instrumentation._get_tracer_cached.cache_clear)
    request.addfinalizer(provider.shutdown)
    return trace, provider, exporter


@pytest.mark.parametrize("operation", ["query_items", "read_all_items"])
@pytest.mark.parametrize("async_mode", [False, True], ids=["sync", "async"])
def test_fetch_spans_follow_consumption_and_do_not_leak_into_the_caller(monkeypatch, async_mode, operation, recording):
    trace, _, exporter = recording
    feed = scripted_feed(operation, async_mode, monkeypatch)
    fetch = feed.compiled_module.fetch_page_with_cursor_async if async_mode else feed.compiled_module.fetch_page_with_cursor
    original = fetch.side_effect

    def page(*args, **kwargs):
        response = original(*args, **kwargs)
        if not kwargs.get("include_attempts"):
            return response
        return response, {
            "schema_version": 2, "request_count": 1, "retained_request_count": 1, "complete": True,
            "incomplete_reasons": [], "status_code": 200,
            "attempts": [{"start_ns": 10, "end_ns": 20, "failed": False, "driver_status_code": 200,
                          "request_charge": 2, "execution_context": "normal", "region": "westus"}],
        }

    fetch.side_effect = page
    args = ["SELECT * FROM c"] if operation == "query_items" else []
    method = getattr(feed.proxy, operation)
    options = {"enabled": True, "attributes": {"page.tag": "initial"}}
    attrs = {"caller.tag": "initial"}
    pager = method(*args, tracing_options=options, tracing_attributes=attrs)
    options["enabled"] = False
    options["attributes"]["page.tag"] = attrs["caller.tag"] = "changed"
    assert not feed.calls
    exporter.clear()
    with trace.get_tracer("test").start_as_current_span("consumer") as consumer:
        pages = pager.by_page()
        feed.next_page(pages)
        feed.next_page(pages)
    spans = exporter.get_finished_spans()
    calls = [s for s in spans if s.name == f"ContainerProxy.{operation}.fetch"]
    attempts = [s for s in spans if s.name == "cosmosdb.request"]
    assert len(calls) == len(attempts) == 3
    assert [s.parent for s in attempts] == [s.context for s in calls]
    assert all(s.parent == consumer.context for s in calls)
    assert all(s.attributes["page.tag"] == s.attributes["caller.tag"] == "initial" for s in attempts)
    exporter.clear()
    feed.next_page(method(*args, tracing_options={"enabled": False}).by_page())
    assert not exporter.get_finished_spans()


@pytest.mark.parametrize("sampled", [False, True], ids=["sampled-out", "recorded"])
def test_sampling_does_not_change_hooks_or_delivery_on_empty_pages(query, recording, sampled):
    from opentelemetry.sdk.trace.sampling import ALWAYS_OFF, ALWAYS_ON

    _, provider, exporter = recording
    provider.sampler = ALWAYS_ON if sampled else ALWAYS_OFF
    hooks = []

    def hook(headers, _body):
        hooks.append((pages.continuation_token, headers.get("x-ms-continuation")))

    pages = query.proxy.query_items("SELECT * FROM c", response_hook=hook, tracing_options={"enabled": True}).by_page()
    exporter.clear()
    assert query.next_page(pages) == query.pages[0]
    assert query.next_page(pages) == query.pages[2]
    assert pages.continuation_token == "c1.3"
    with pytest.raises(StopAsyncIteration if query.async_mode else StopIteration):
        query.next_page(pages)
    with pytest.raises(StopAsyncIteration if query.async_mode else StopIteration):
        query.next_page(pages)
    assert hooks == [(None, "c1.1"), ("c1.1", "c1.2"), ("c1.1", "c1.3")]
    fetch = query.compiled_module.fetch_page_with_cursor_async if query.async_mode else query.compiled_module.fetch_page_with_cursor
    assert [c.kwargs.get("include_attempts", False) for c in fetch.call_args_list] == [sampled] * 4
    spans = exporter.get_finished_spans()
    assert [s.name for s in spans] == ["ContainerProxy.query_items.fetch"] * (4 if sampled else 0)


@pytest.mark.parametrize("query", [False], ids=["sync"], indirect=True)
def test_nested_query_hook_restores_outer_span_and_bookmark(query, recording):
    trace, _, exporter = recording
    bookmarks = []

    def hook(_headers, _body):
        outer = trace.get_current_span()
        assert outer.is_recording()
        nested = query.proxy.query_items("SELECT VALUE c.id FROM c", tracing_options={"enabled": True}).by_page("c1.2")
        bookmarks.append(pages.continuation_token)
        assert query.next_page(nested) == query.pages[2]
        assert nested.continuation_token == "c1.3"
        assert trace.get_current_span() is outer
        assert pages.continuation_token is None

    pages = query.proxy.query_items("SELECT * FROM c", tracing_options={"enabled": True}, response_hook=hook).by_page()
    exporter.clear()
    with trace.get_tracer("test").start_as_current_span("consumer") as consumer:
        assert query.next_page(pages) == query.pages[0]
        assert trace.get_current_span() is consumer
    assert bookmarks == [None] and pages.continuation_token == "c1.1"
    assert query.calls[0][1] is not query.calls[1][1]
    outer = [s for s in exporter.get_finished_spans() if s.name == "ContainerProxy.query_items.fetch" and s.parent == consumer.context]
    assert len(outer) == 1


@pytest.mark.parametrize("detail", ["missing", "malformed", "partial", "logger-failure"])
def test_diagnostics_faults_do_not_change_query_rows_or_bookmarks(query, recording, detail):
    import logging

    _, _, exporter = recording
    logger = MagicMock(spec=logging.Logger)
    logger.isEnabledFor.return_value = True
    if detail == "logger-failure":
        logger.log.side_effect = ValueError("unavailable logger")
    query.diagnostics = "service diagnostics"
    fetch = query.compiled_module.fetch_page_with_cursor_async if query.async_mode else query.compiled_module.fetch_page_with_cursor
    original = fetch.side_effect
    payload = {"schema_version": 2, "request_count": 1, "retained_request_count": 0, "complete": False,
               "incomplete_reasons": ["feed_preparation_diagnostics_unavailable"], "attempts": []}
    if detail == "missing":
        payload = None
    elif detail == "malformed":
        payload = {"schema_version": 99}

    def page(*args, **kwargs):
        assert kwargs["include_attempts"]
        return original(*args, **kwargs), payload

    fetch.side_effect = page
    hooks = []
    pager = query.proxy.query_items(
        "SELECT * FROM c", tracing_options={"enabled": True}, logger=logger, logging_enable=True,
        response_hook=lambda headers, _: hooks.append(headers["x-ms-continuation"]),
    )
    pages = pager.by_page()
    exporter.clear()
    assert query.next_page(pages) == query.pages[0]
    assert pages.continuation_token == "c1.1"
    assert query.next_page(pages) == query.pages[2]
    assert hooks == ["c1.1", "c1.2", pages.continuation_token] == ["c1.1", "c1.2", "c1.3"]
    assert logger.log.call_count == 3
    spans = exporter.get_finished_spans()
    assert len(spans) == 3
    assert all("azure.cosmosdb.operation.request_count" not in span.attributes for span in spans)
    if detail in ("partial", "logger-failure"):
        assert all(span.attributes["azure.cosmosdb.operation.diagnostics_complete"] is False for span in spans)


@pytest.mark.parametrize("failure", ["service", "transport", "bad-envelope", "hook"])
def test_failed_fetch_ends_its_span_without_changing_the_last_bookmark(query, recording, failure):
    trace, _, exporter = recording
    hook = MagicMock()
    pages = query.proxy.query_items("SELECT * FROM c", response_hook=hook, tracing_options={"enabled": True}).by_page()
    assert query.next_page(pages) == query.pages[0]
    exporter.clear()
    if failure == "service":
        query.status = 503
        expected = CosmosHttpResponseError
    elif failure == "transport":
        query.failure = ConnectionError("unavailable")
        expected = ServiceResponseError
    elif failure == "hook":
        hook.side_effect = ValueError("hook failed")
        expected = ValueError
    else:
        fetch = query.compiled_module.fetch_page_with_cursor_async if query.async_mode else query.compiled_module.fetch_page_with_cursor
        fetch.side_effect = lambda *a, **kw: ("invalid",)
        expected = RuntimeError
    with trace.get_tracer("test").start_as_current_span("consumer") as consumer:
        with pytest.raises(expected) as raised:
            query.next_page(pages)
        assert trace.get_current_span() is consumer
        with pytest.raises(RuntimeError, match="pager failed"):
            query.next_page(pages)
    if failure in ("service", "transport"):
        assert raised.value.continuation_token == "c1.1"
    if failure == "transport":
        assert raised.value.__cause__ is query.failure
    elif failure == "hook":
        assert raised.value is hook.side_effect
    assert pages.continuation_token == "c1.1"
    spans = [s for s in exporter.get_finished_spans() if s.name == "ContainerProxy.query_items.fetch"]
    assert len(spans) == 1 and spans[0].parent == consumer.context
    assert spans[0].status.status_code == trace.StatusCode.ERROR


@pytest.mark.parametrize("operation", ["query_items", "read_all_items"])
@pytest.mark.parametrize("async_mode", [False, True], ids=["sync", "async"])
def test_diagnostic_handler_gets_success_and_failure_without_changing_delivery(monkeypatch, async_mode, operation):
    import logging

    feed = scripted_feed(operation, async_mode, monkeypatch)
    feed.diagnostics = "gateway diagnostics"
    records = []

    class RaisingHandler(logging.Handler):
        def emit(self, record):
            records.append((record.operation_type, record.status_code, record.diagnostics))
            raise RuntimeError("customer handler failed")

    logger = logging.Logger("test.cosmos.page", level=logging.DEBUG)
    logger.addHandler(RaisingHandler())
    hooks = []
    args = ["SELECT * FROM c"] if operation == "query_items" else []
    pages = getattr(feed.proxy, operation)(
        *args, logger=logger, logging_enable=True, response_hook=lambda _h, rows: hooks.append(rows),
    ).by_page()
    assert not records
    assert feed.next_page(pages) == feed.pages[0]
    feed.status = 503
    with pytest.raises(CosmosHttpResponseError) as error:
        feed.next_page(pages)
    assert error.value.status_code == 503
    if operation == "query_items":
        assert pages.continuation_token == error.value.continuation_token == "c1.1"
    assert records == [(operation, 200, feed.diagnostics), (operation, 503, feed.diagnostics)]
    assert len(hooks) == 1
