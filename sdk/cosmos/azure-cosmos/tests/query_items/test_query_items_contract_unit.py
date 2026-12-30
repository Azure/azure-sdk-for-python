# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Offline query_items paging and request contracts."""

import asyncio
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
import json
from threading import Event
from unittest.mock import Mock

import pytest
from azure.core.exceptions import DecodeError, ServiceResponseError
from azure.cosmos.exceptions import CosmosClientTimeoutError, CosmosHttpResponseError
from azure.cosmos._backend.errors import UnsupportedQueryError
from azure.cosmos._constants import _Constants as Constants
from azure.cosmos.partition_key import NonePartitionKeyValue, NullPartitionKeyValue

import _item_feed_fixture
from _item_feed_fixture import scripted_feed

recording = _item_feed_fixture.recording


def partition_key_header_text(prepared):
    return json.dumps([{} if v is Ellipsis else v for v in prepared.partition_key.values], separators=(",", ":"))


@pytest.fixture(params=[False, True], ids=["sync", "async"])
def query(request, monkeypatch):
    return scripted_feed(request.param, monkeypatch)


def test_malformed_query_page_keeps_last_delivered_token(query):
    pages = query.proxy.query_items("SELECT * FROM c").by_page()
    assert query.next_page(pages)
    token = pages.continuation_token
    assert token
    extension = query.compiled_module
    fetch = extension.fetch_page_with_cursor_async if query.async_mode else extension.fetch_page_with_cursor
    fetch.side_effect = [(200, 0, {}, b'{"Documents":', None)]
    with pytest.raises(DecodeError) as caught:
        query.next_page(pages)
    assert caught.value.continuation_token == token
    assert caught.value.response.body() == b'{"Documents":'


def test_query_max_fan_out_contract(query):
    for value, error in [(True, TypeError), ("2", TypeError), (-1, ValueError), (2**32, ValueError)]:
        with pytest.raises(error, match="max_fan_out"):
            query.proxy.query_items("SELECT * FROM c", max_fan_out=value)
    with pytest.raises(TypeError, match="feed_options.*request_options"):
        query.proxy.query_items("SELECT * FROM c", request_options={}, feed_options={"maxFanOut": 1})
    assert not query.calls
    for kwargs, expected in [({}, None), ({"max_fan_out": None}, None), ({"max_fan_out": 0}, None),
                             ({"max_fan_out": 101}, 101)]:
        query.calls.clear()
        query.collect(query.proxy.query_items("SELECT * FROM c", **kwargs))
        assert query.calls
        assert all(prepared.max_fan_out == expected for prepared, _, _ in query.calls)


@pytest.mark.parametrize("value, error, message", [
    (float("nan"), ValueError, "^query_items partition key numbers must be finite"),
    (["a", float("inf")], ValueError, "^query_items partition key numbers must be finite"),
    (object(), TypeError, "^query_items partition key components must be scalar values"),
])
def test_invalid_partition_key_error_names_query_items(query, value, error, message):
    with pytest.raises(error, match=message):
        query.proxy.query_items("SELECT * FROM c", partition_key=value)
    assert not query.calls


@pytest.mark.parametrize("value,expected", [(None, None), (0, None), (1000, 1000)])
def test_query_retains_cache_staleness(query, value, expected):
    kwargs = {"max_integrated_cache_staleness_in_ms": value}
    query.collect(query.proxy.query_items("SELECT * FROM c", **kwargs))
    assert query.calls
    assert all(prepared.settings.item.max_staleness_ms == expected for prepared, _, _ in query.calls)


def test_query_strategy_is_scoped_to_its_own_pager(query):
    pager = query.proxy.query_items("SELECT * FROM c", read_consistency_strategy="LatestCommitted",
                                    session_capturing_disabled=True)
    query.collect(pager)
    assert len(query.calls) > 1
    assert all(p.settings.read_consistency_strategy == "LatestCommitted" for p, _, _ in query.calls)
    assert all(p.settings.session_capturing_disabled is True for p, _, _ in query.calls)
    query.calls.clear()
    query.collect(query.proxy.query_items("SELECT * FROM c"))
    assert all(p.settings.read_consistency_strategy is None for p, _, _ in query.calls)
    assert all(p.settings.session_capturing_disabled is None for p, _, _ in query.calls)


@pytest.mark.parametrize("name", [Constants.HS_MAX_ITEMS_CONFIG, Constants.MAX_ITEM_BUFFER_VS_CONFIG])
def test_query_rejects_unenforceable_search_limits(query, monkeypatch, name):
    monkeypatch.setenv(name, "10")
    with pytest.raises(ValueError, match=name):
        query.proxy.query_items("SELECT * FROM c")
    assert not query.calls


@pytest.mark.parametrize("mode", [None, "LocalPreferred", "GatewayOnly"])
def test_query_plan_mode_reaches_each_page(query, mode):
    query.collect(query.proxy.query_items("SELECT * FROM c", query_plan_mode=mode))
    assert query.calls
    assert all(p.settings.query.query_plan_mode == mode for p, _, _ in query.calls)


@pytest.mark.parametrize("kwargs,expected", [
    ({}, None), ({"max_buffered_query_window": None}, None), ({"max_buffered_query_window": 0}, 0),
    ({"max_buffered_query_window": 1100}, 1100),
    ({"max_buffered_query_window": 2**64 - 1}, 2**64 - 1),
])
def test_query_window_is_a_plan_setting_not_a_page_size(query, kwargs, expected):
    query.collect(query.proxy.query_items("SELECT * FROM c", max_item_count=3, **kwargs))
    assert query.calls
    for prepared, _, _ in query.calls:
        assert prepared.settings.query.max_buffered_query_window == expected
        assert prepared.settings.query.max_item_count == 3


@pytest.mark.parametrize("value,error", [(False, TypeError), (1.5, TypeError), (-1, ValueError), (2**64, ValueError)])
def test_query_rejects_invalid_buffer_window_before_dispatch(query, value, error):
    with pytest.raises(error, match="max_buffered_query_window"):
        query.proxy.query_items("SELECT * FROM c", max_buffered_query_window=value)
    assert not query.calls


@pytest.mark.parametrize("value,error", [("LocalOnly", ValueError), (False, TypeError)])
def test_query_rejects_unknown_plan_mode(query, value, error):
    with pytest.raises(error, match="query_plan_mode"):
        query.proxy.query_items("SELECT * FROM c", query_plan_mode=value)
    assert not query.calls


def test_removed_sync_positional_flag_cannot_be_mistaken_for_page_size(monkeypatch):
    query = scripted_feed(False, monkeypatch)
    with pytest.raises(TypeError, match="fourth positional argument"):
        query.proxy.query_items("SELECT * FROM c", None, None, False)
    assert not query.calls


@pytest.mark.parametrize("flag", [False, True])
def test_query_options_reach_each_page(query, flag):
    pager = query.proxy.query_items(
        "SELECT * FROM c", populate_query_metrics=flag, populate_index_metrics=flag,
        populate_query_advice=flag, enable_scan_in_query=flag, continuation_token_limit=2 if flag else 0,
        full_text_score_scope="Global" if flag else "Local",
    )
    query.collect(pager)
    assert query.calls
    for prepared, _, _ in query.calls:
        settings = prepared.settings.query
        assert (settings.populate_query_metrics, settings.populate_index_metrics,
                settings.populate_query_advice, settings.enable_scan) == ((True if flag else None),) * 4
        assert settings.continuation_limit_kb == (2 if flag else None)
        assert settings.full_text_score_scope == ("Global" if flag else "Local")


@pytest.mark.parametrize("scope", [None, "Local", "Global"])
def test_full_text_scope_reaches_retained_query_settings(query, scope):
    options = {"full_text_score_scope": scope}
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


@pytest.mark.parametrize("low,high", [("292800", "2928"), ("2928", "292800")])
@pytest.mark.parametrize("inclusive", [False, True])
def test_query_preserves_wider_point_bound(query, low, high, inclusive):
    point = {"Range": {"min": low, "max": high, "isMinInclusive": True, "isMaxInclusive": inclusive}}
    original = deepcopy(point)
    pager = query.proxy.query_items("SELECT * FROM c", feed_range=point)
    query.next_page(pager.by_page())
    assert query.calls[0][0].query_scope.feed_range == ("292800", "292801")
    assert point == original


@pytest.mark.parametrize("maximum,inclusive", [("B0", False), ("AF", True), ("AF", False)])
def test_mixed_case_feed_range_is_normalized_without_mutation(query, maximum, inclusive):
    feed_range = {"Range": {"min": "af", "max": maximum, "isMaxInclusive": inclusive}}
    original = deepcopy(feed_range)
    pager = query.proxy.query_items("SELECT * FROM c", feed_range=feed_range)
    query.next_page(pager.by_page())
    assert query.calls[0][0].query_scope.feed_range == ("AF", "B0")
    assert feed_range == original


@pytest.mark.parametrize("interval,error", [
    (None, TypeError),
    ([], TypeError),
    ({}, ValueError),
    ({"min": None, "max": "AA"}, TypeError),
    ({"min": "AA", "max": 1}, TypeError),
    ({"min": "BB", "max": "AA"}, ValueError),
    ({"min": "B0", "max": "af"}, ValueError),
    ({"min": "AA", "max": "AA", "isMinInclusive": False, "isMaxInclusive": False}, ValueError),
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
    pager = query.proxy.query_items("SELECT * FROM c")
    pages = pager.by_page()
    query.setup_status = status
    with pytest.raises(CosmosHttpResponseError) as caught:
        query.next_page(pages)
    assert caught.value.status_code == status
    cursor = pages.state.cursor
    assert cursor is not None and not pages.state.failed
    assert pages.continuation_token is None
    query.setup_status = 0
    assert query.next_page(pages) == [{"id": "a", "nested": [1]}]
    assert query.calls[0][1] is query.calls[1][1] is cursor
    assert float(pager.get_response_headers()["x-ms-request-charge"]) == 2


@pytest.mark.parametrize("query", [False], ids=["sync"], indirect=True)
def test_direct_query_retries_setup_on_the_same_cursor(query):
    pager = query.proxy.query_items("SELECT * FROM c")
    query.setup_status = 503
    with pytest.raises(CosmosHttpResponseError):
        next(pager)
    query.setup_status = 0
    assert next(pager) == query.pages[0][0]
    assert query.calls[0][1] is query.calls[1][1]


@pytest.mark.parametrize("query", [False], ids=["sync"], indirect=True)
def test_direct_query_does_not_hide_a_failed_second_page(query):
    query.pages[0] = [{"id": "a"}, {"id": "b"}]
    pager = query.proxy.query_items("SELECT * FROM c")
    assert next(pager) == {"id": "a"}
    assert pager.next() == {"id": "b"}
    query.status = 503
    with pytest.raises(CosmosHttpResponseError):
        next(pager)
    with pytest.raises(RuntimeError, match="Query pager failed"):
        next(pager)
    assert len(query.calls) == 2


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


@pytest.mark.parametrize("scope", [{}, {"partition_key": "A"}], ids=["all-orders", "customer-a"])
@pytest.mark.parametrize("token", ["", " \t "], ids=["empty", "whitespace"])
def test_blank_query_continuation_fails_before_fetch(query, scope, token):
    message = "The continuation token is empty. Pass the token you saved, or omit it to start from the beginning."
    with pytest.raises(ValueError) as error:
        query.proxy.query_items("SELECT * FROM c", continuation=token, **scope)
    assert str(error.value) == message

    pager = query.proxy.query_items("SELECT * FROM c", **scope)
    with pytest.raises(ValueError) as error:
        pager.by_page(token)
    assert str(error.value) == message
    query.compiled_module._ItemFeedCursor.assert_not_called()
    assert not query.calls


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


def test_bookmark_failure_does_not_interrupt_paging(query):
    pager = query.proxy.query_items("SELECT * FROM c")
    pages = pager.by_page()
    first = query.next_page(pages)
    bookmark = query.calls[0][1].query_continuation
    assert "x-ms-continuation" not in pager.get_response_headers()
    bookmark.assert_not_called()
    bookmark.side_effect = ValueError("cannot encode token")
    with pytest.raises(ValueError, match="cannot encode"):
        _ = pages.continuation_token
    assert first == query.pages[0]
    assert query.next_page(pages) == query.pages[2]
    bookmark.assert_called_once()


def test_saving_an_older_iterators_bookmark_keeps_latest_page_headers(query):
    pager = query.proxy.query_items("SELECT * FROM c")
    first, second = pager.by_page(), pager.by_page()
    query.next_page(first)
    query.next_page(second)
    query.next_page(second)
    assert second.continuation_token == "c1.3"
    assert first.continuation_token == "c1.1"
    assert pager.get_response_headers()["x-ms-continuation"] == "c1.3"


@pytest.mark.parametrize("save_before_finish", [True, False])
def test_finishing_an_iterator_preserves_another_iterators_bookmark(query, save_before_finish):
    pager = query.proxy.query_items("SELECT * FROM c")
    first, second = pager.by_page(), pager.by_page()
    query.next_page(first)
    query.next_page(first)
    assert first.continuation_token == "c1.3"
    query.next_page(second)
    if save_before_finish:
        assert second.continuation_token == "c1.1"
    with pytest.raises(StopAsyncIteration if query.async_mode else StopIteration):
        query.next_page(first)
    assert first.continuation_token is None
    assert second.continuation_token == "c1.1"
    assert pager.get_response_headers()["x-ms-continuation"] == "c1.1"
    assert query.next_page(second) == query.pages[2]
    assert second.continuation_token == "c1.3"
    with pytest.raises(StopAsyncIteration if query.async_mode else StopIteration):
        query.next_page(second)
    assert "x-ms-continuation" not in pager.get_response_headers()


def test_failed_fetch_does_not_generate_an_unsaved_bookmark(query):
    pages = query.proxy.query_items("SELECT * FROM c").by_page()
    query.next_page(pages)
    query.status = 503
    with pytest.raises(CosmosHttpResponseError) as error:
        query.next_page(pages)
    assert error.value.continuation_token is None
    assert pages.continuation_token is None
    query.calls[0][1].query_continuation.assert_not_called()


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
    assert query.connection.default_headers["x-ms-cosmos-throughput-bucket"] == "3"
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
        ({"max_item_count": 0}, ValueError),
        ({"max_item_count": True}, TypeError),
        ({"populate_query_metrics": 1}, TypeError),
        ({"full_text_score_scope": "Invalid"}, ValueError),
        ({"continuation_token_limit": -1}, ValueError),
        ({"continuation_token_limit": True}, TypeError),
        ({"continuation_token_limit": 0.5}, TypeError),
        ({"availability_strategy": "True"}, TypeError),
        ({"availability_strategy": {"threshold_ms": 100, "threshold_steps_ms": 50}}, TypeError),
        ({"initial_headers": {"X-MS-Start-EPK": "00"}}, TypeError),
        ({"initial_headers": {"X-Ms-Cosmos-Intended-Collection-Rid": "AQAAAAIAAAA="}}, TypeError),
        ({"request_options": {"partitionKeyRangeId": "0"}}, TypeError),
        ({"unknown_option": 1}, TypeError),
        ({"continuation": 1}, TypeError),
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
    ({"parameters": {"name": "@p", "value": 1}}, TypeError, ["parameters", "list or tuple"]),
    ({"max_itm_count": 10}, TypeError, ["max_itm_count"]),
    ({"unknown_option": None, "max_itm_count": 10}, TypeError, ["unknown_option", "max_itm_count"]),
    ({"connection_timeout": None}, TypeError, ["connection_timeout"]),
    ({"raw_request_hook": lambda request: request}, TypeError, ["raw_request_hook"]),
    ({"feed_options": {"connection_timeout": 2}}, TypeError, ["feed_options"]),
    ({"request_options": {"populateQueryMetrics": "yes"}}, TypeError, ["request_options"]),
    ({"populate_query_metrics": "yes"}, TypeError, ["populate_query_metrics"]),
    ({"retry_total": 0}, TypeError, ["retry_total"]),
    (
        {
            "connection_timeout": 2,
            "request_options": {"partitionKeyRangeId": "private-value"},
        },
        TypeError,
        ["connection_timeout"],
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
def test_empty_partition_key_error_contract(query, key):
    with pytest.raises(ValueError, match="at least one component"):
        query.proxy.query_items("SELECT * FROM c", partition_key=key)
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


def test_empty_pages_share_deadline_and_add_their_charge_to_the_next_page(query):
    query.pages = [[], [{"id": "a"}], None]
    query.delay = 0.3
    pager = query.proxy.query_items("SELECT * FROM c", timeout=1)
    pages = pager.by_page()
    assert query.next_page(pages) == [{"id": "a"}]
    assert pages.continuation_token == "c1.2"
    headers = pager.get_response_headers()
    # The skipped empty response (2) and the response with the item (2) are both counted.
    assert float(headers["x-ms-request-charge"]) == 4
    assert headers["x-custom"] == "preserved"
    assert headers["x-ms-continuation"] == pages.continuation_token == "c1.2"
    query.calls[0][1].query_continuation.assert_called_once()
    assert query.calls[1][2] == pytest.approx(0.7)


@pytest.mark.parametrize("missing", [0, 1], ids=["empty-response", "response-with-results"])
def test_query_omits_incomplete_page_charge(query, missing):
    query.pages = [[], [{"id": "a"}], [{"id": "b"}], None]
    extension = query.compiled_module
    fetch = extension.fetch_page_with_cursor_async if query.async_mode else extension.fetch_page_with_cursor
    original = fetch.side_effect

    def fetch_page(*args, **kwargs):
        response = original(*args, **kwargs)
        if len(query.calls) == missing + 1:
            response[2].clear()
        return response

    fetch.side_effect = fetch_page
    pager = query.proxy.query_items("SELECT * FROM c")
    pages = pager.by_page()
    assert query.next_page(pages) == [{"id": "a"}]
    assert "x-ms-request-charge" not in pager.get_response_headers()
    assert pager.diagnostics.request_charge is None
    assert query.next_page(pages) == [{"id": "b"}]
    assert float(pager.get_response_headers()["x-ms-request-charge"]) == pager.diagnostics.request_charge == 2


def _page_charges(query, pager):
    """Read every page and return the charge seen after each page and after the end."""
    pages = pager.by_page()
    charges = []
    while True:
        try:
            query.next_page(pages)
        except (StopIteration, StopAsyncIteration):
            break
        charges.append(float(pager.get_response_headers()["x-ms-request-charge"]))
    return charges, float(pager.get_response_headers()["x-ms-request-charge"])


@pytest.mark.parametrize("resumable", [False, True])
@pytest.mark.parametrize("rows,page_charges,final_charge", [
    ([[], [], None], [], 4),
    ([[], [7, None, ["value"]], [], None], [4], 2),
    ([[{"id": "a"}], [], None], [2], 2),
    ([[{"id": "a"}], None], [2], 2),
], ids=["all-empty", "skipped-and-trailing-empty", "trailing-empty", "final-step-without-charge"])
def test_page_charge_counts_every_response_once(query, resumable, rows, page_charges, final_charge):
    query.pages = rows
    query.resumable = resumable
    pager = query.proxy.query_items("SELECT VALUE c.result FROM c")
    assert _page_charges(query, pager) == (page_charges, final_charge)
    assert len(query.calls) == len(rows)
    assert "x-ms-continuation" not in pager.get_response_headers()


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


def test_query_rejects_negative_cache_staleness(query):
    kwargs = {"max_integrated_cache_staleness_in_ms": -1}
    with pytest.raises(ValueError, match="query_items cache staleness"):
        query.proxy.query_items("SELECT * FROM c", **kwargs)
    assert not query.calls


@pytest.mark.parametrize("value", [None, True, False])
def test_query_rejects_removed_cross_partition_flag(query, value):
    with pytest.raises(TypeError, match="pass partition_key or feed_range"):
        query.proxy.query_items("SELECT * FROM c", enable_cross_partition_query=value)
    assert not query.calls


@pytest.mark.parametrize("mapping", ["request_options", "feed_options"])
@pytest.mark.parametrize("nested", [{"partitionKey": "a"}, {"enableCrossPartitionQuery": True},
                                    {"maxIntegratedCacheStaleness": -1}, {"maxBufferedQueryWindow": 5}])
def test_query_rejects_nested_options(query, mapping, nested):
    with pytest.raises(TypeError, match=mapping):
        query.proxy.query_items("SELECT * FROM c", **{mapping: nested})
    assert not query.calls


def test_query_scope_options(query):
    expected_key = "b"
    pager = query.proxy.query_items("SELECT * FROM c", partition_key=expected_key)
    query.collect(pager)
    assert json.loads(partition_key_header_text(query.calls[0][0])) == [expected_key]


def test_query_page_headers_survive_another_operation(query):
    state = query.connection

    pager = query.proxy.query_items("SELECT * FROM c")
    assert query.next_page(pager.by_page()) == [{"id": "a", "nested": [1]}]
    state.last_response_headers["x-custom"] = "later-operation"
    assert pager.get_response_headers()["x-custom"] == "preserved"


@pytest.mark.parametrize("query", [False], ids=["sync"], indirect=True)
@pytest.mark.parametrize("failed", [False, True], ids=["exhausted", "failed"])
@pytest.mark.parametrize("save_token", [False, True], ids=["next-page", "continuation"])
def test_delayed_consumer_cannot_restart_query(query, failed, save_token):
    pages = query.proxy.query_items("SELECT * FROM c").by_page()
    if save_token:
        assert list(next(pages)) == query.pages[0]
    lock = pages.state.lock
    paused, resume = Event(), Event()

    def acquire(*args, **kwargs):
        if not paused.is_set():
            paused.set()
            assert resume.wait(5)
        return lock.acquire(*args, **kwargs)

    pages.state.lock = Mock(wraps=lock)
    pages.state.lock.acquire.side_effect = acquire
    with ThreadPoolExecutor(max_workers=1) as worker:
        delayed = (worker.submit(getattr, pages, "continuation_token") if save_token
                   else worker.submit(next, pages, None))
        try:
            assert paused.wait(5)
            if failed:
                query.failure = ValueError("failed fetch")
                with pytest.raises(ValueError, match="failed fetch"):
                    next(pages)
                query.failure = None
            else:
                expected = [query.pages[2]] if save_token else [query.pages[0], query.pages[2]]
                assert [list(page) for page in pages] == expected
            calls = len(query.calls)
        finally:
            resume.set()
        if failed and not save_token:
            with pytest.raises(RuntimeError, match="pager failed"):
                delayed.result(timeout=5)
        else:
            assert delayed.result(timeout=5) is None
        assert len(query.calls) == calls
        query.compiled_module._ItemFeedCursor.assert_called_once()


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
            assert pages.state.token is None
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


@pytest.mark.parametrize("collection", [list, tuple])
def test_parameterized_body_is_reused_while_page_settings_advance(query, collection):
    params = collection([{"name": "@p", "value": {"nested": [1]}}])
    query.delay = 0.25
    pager = query.proxy.query_items("SELECT VALUE @p", parameters=params, timeout=10)
    params[0]["value"]["nested"].append(2)
    query.collect(pager)
    body = query.calls[0][0].body_bytes
    assert json.loads(body) == {"query": "SELECT VALUE @p", "parameters": [{"name": "@p", "value": {"nested": [1]}}]}
    assert all(prepared.body_bytes is body for prepared, _, _ in query.calls)
    assert all(prepared.settings.query.continuation is None for prepared, _, _ in query.calls)
    query.calls[0][1].query_continuation.assert_not_called()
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
    if source == "driver":
        DriverUnsupportedQueryError = query.compiled_module._UnsupportedQueryFeatureError
        driver_error = DriverUnsupportedQueryError(
            "400/20113: unsupported query feature: aggregates in cross-partition queries"
        )
        query.failure = driver_error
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
        query.collect(query.proxy.query_items("SELECT VALUE COUNT(1) FROM c"))
    error = caught.value
    assert summary in str(error)
    assert "Upgrade your SDK" not in str(error)
    if source == "driver":
        assert error.__cause__ is driver_error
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


@pytest.mark.parametrize(
    "message",
    [
        "400/20113: unsupported query feature: GROUP BY in cross-partition queries",
        "400/20113: internal error: streaming ORDER BY path selected with no queryInfo present",
    ],
)
def test_other_driver_query_errors_keep_their_wording(query, message):
    DriverUnsupportedQueryError = query.compiled_module._UnsupportedQueryFeatureError
    error = DriverUnsupportedQueryError(message)
    query.failure = error
    with pytest.raises(UnsupportedQueryError) as caught:
        query.collect(query.proxy.query_items("SELECT * FROM c"))
    assert str(caught.value) == message
    assert caught.value.__cause__ is error
    assert len(query.calls) == 1


def test_query_advice_and_index_headers_are_decoded_in_page_headers(query, monkeypatch):
    """Index and query advice headers are decoded before anyone sees them.

    Both arrive from the service in an encoded form. The page headers hold the
    decoded text, so a customer reading them does not have to decode a raw blob.

    The decoded values are also what gets recorded as the last response
    headers on the client, so the two views agree.
    """
    from azure.cosmos._helpers import _feed_paging

    monkeypatch.setattr(
        _feed_paging._utils, "get_index_metrics_info", lambda value: {"indexes": [value]}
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
    pager = query.proxy.query_items("SELECT * FROM c")
    query.next_page(pager.by_page())
    headers = pager.get_response_headers()
    metrics = headers["x-ms-cosmos-index-utilization"]
    assert metrics == {"indexes": ["raw"]}
    metrics["indexes"].clear()
    assert query.connection.last_response_headers["x-ms-cosmos-index-utilization"] == {"indexes": ["raw"]}
    assert headers["x-ms-cosmos-query-advice"] == "advice:raw"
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


def test_cursor_dispatch_rejects_an_unregistered_handle(query):
    driver = pytest.importorskip("azure.cosmos._rust", reason="The compiled Cosmos extension is not installed.")
    query.next_page(query.proxy.query_items("SELECT * FROM c").by_page())
    request = query.calls[0][0]
    dispatch = driver.fetch_page_with_cursor_async if query.async_mode else driver.fetch_page_with_cursor
    with pytest.raises(TypeError, match="_DriverHandle"):
        dispatch(object(), request, driver._ItemFeedCursor())


@pytest.mark.parametrize("nested,error", [
    ({"initial_headers": {"If-Match": "a"}}, TypeError),
    ({"initial_headers": {"If-None-Match": "b"}}, TypeError),
    ({"read_consistency_strategy": "stronger"}, ValueError),
])
def test_invalid_feed_options_fail_before_fetch(query, nested, error):
    with pytest.raises(error):
        query.proxy.query_items("SELECT * FROM c", **nested)
    query.backend._acquire.assert_not_called()


@pytest.mark.parametrize("async_mode", [False, True], ids=["sync", "async"])
def test_undeclared_condition_is_rejected_even_when_none(monkeypatch, async_mode):
    feed = scripted_feed(async_mode, monkeypatch)
    with pytest.raises(TypeError, match="if_match"):
        feed.proxy.query_items("SELECT * FROM c", if_match=None)
    assert not feed.calls


def test_missing_item_client_is_rejected_before_fetch(query):
    query.connection.item_client = None
    with pytest.raises(RuntimeError, match="requires a container client"):
        query.proxy.query_items("SELECT * FROM c")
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


@pytest.mark.parametrize("async_mode", [False, True], ids=["sync", "async"])
@pytest.mark.parametrize("options,expected", [
    ({"timeout": 3}, 3),
    ({"timeout": None}, 10),
    ({"timeout": 0.5}, 0.5),
    ({"timeout": 0}, 1),
])
def test_feed_dispatch_timeout(monkeypatch, async_mode, options, expected):
    feed = scripted_feed(async_mode, monkeypatch, timeout=10)
    assert feed.collect(feed.proxy.query_items("SELECT * FROM c", **options))
    assert all(timeout == expected for _, _, timeout in feed.calls)


@pytest.mark.parametrize("async_mode", [False, True], ids=["sync", "async"])
def test_fetch_spans_follow_consumption_and_do_not_leak_into_the_caller(monkeypatch, async_mode, recording):
    trace, _, exporter = recording
    feed = scripted_feed(async_mode, monkeypatch)
    options = {"enabled": True, "attributes": {"page.tag": "initial"}}
    attrs = {"caller.tag": "initial"}
    pager = feed.proxy.query_items("SELECT * FROM c", tracing_options=options, tracing_attributes=attrs)
    options["enabled"] = False
    options["attributes"]["page.tag"] = attrs["caller.tag"] = "changed"
    assert not feed.calls
    exporter.clear()
    with trace.get_tracer("test").start_as_current_span("consumer") as consumer:
        pages = pager.by_page()
        assert feed.next_page(pages) == feed.pages[0]
        assert trace.get_current_span() is consumer
        assert feed.next_page(pages) == feed.pages[2]
        assert trace.get_current_span() is consumer
    spans = exporter.get_finished_spans()
    *calls, consumer_span = spans
    assert consumer_span.context == consumer.context
    assert [s.name for s in calls] == ["ContainerProxy.query_items.fetch"] * 3
    assert all(s.parent == consumer.context for s in calls)
    assert all(s.attributes["page.tag"] == s.attributes["caller.tag"] == "initial" for s in calls)
    exporter.clear()
    feed.next_page(feed.proxy.query_items("SELECT * FROM c", tracing_options={"enabled": False}).by_page())
    assert not exporter.get_finished_spans()


@pytest.mark.parametrize("sampled", [False, True], ids=["sampled-out", "recorded"])
def test_sampling_does_not_change_delivery_on_empty_pages(query, recording, sampled):
    from opentelemetry.sdk.trace.sampling import ALWAYS_OFF, ALWAYS_ON

    _, provider, exporter = recording
    provider.sampler = ALWAYS_ON if sampled else ALWAYS_OFF
    pager = query.proxy.query_items("SELECT * FROM c", tracing_options={"enabled": True})
    pages = pager.by_page()
    exporter.clear()
    assert query.next_page(pages) == query.pages[0]
    assert pages.continuation_token == pager.get_response_headers()["x-ms-continuation"] == "c1.1"
    assert query.next_page(pages) == query.pages[2]
    assert pages.continuation_token == pager.get_response_headers()["x-ms-continuation"] == "c1.3"
    assert float(pager.get_response_headers()["x-ms-request-charge"]) == 4
    with pytest.raises(StopAsyncIteration if query.async_mode else StopIteration):
        query.next_page(pages)
    with pytest.raises(StopAsyncIteration if query.async_mode else StopIteration):
        query.next_page(pages)
    assert len(query.calls) == 4
    spans = exporter.get_finished_spans()
    assert [s.name for s in spans] == ["ContainerProxy.query_items.fetch"] * (4 if sampled else 0)


@pytest.mark.parametrize("failure", ["service", "transport", "bad-envelope"])
def test_failed_fetch_ends_its_span_without_changing_the_last_bookmark(query, recording, failure):
    trace, _, exporter = recording
    pages = query.proxy.query_items("SELECT * FROM c", tracing_options={"enabled": True}).by_page()
    assert query.next_page(pages) == query.pages[0]
    assert pages.continuation_token == "c1.1"
    exporter.clear()
    if failure == "service":
        query.status = 503
        expected = CosmosHttpResponseError
    elif failure == "transport":
        query.failure = ConnectionError("unavailable")
        expected = ServiceResponseError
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
    assert pages.continuation_token == "c1.1"
    spans = [s for s in exporter.get_finished_spans() if s.name == "ContainerProxy.query_items.fetch"]
    assert len(spans) == 1 and spans[0].parent == consumer.context
    assert spans[0].status.status_code == trace.StatusCode.ERROR
