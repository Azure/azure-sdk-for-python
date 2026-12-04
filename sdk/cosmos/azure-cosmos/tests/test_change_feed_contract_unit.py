# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for
# license information.
# -------------------------------------------------------------------------
"""Public change-feed paging contracts without account access."""

import asyncio
import base64
import json
from copy import deepcopy
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from common.typed_requests import partition_key_header_text
from common.change_feed_samples import load_change_feed_sample

from azure.cosmos._helpers._client_context import CosmosClientContext
from azure.cosmos.exceptions import CosmosClientTimeoutError, CosmosHttpResponseError
from azure.cosmos.partition_key import NonePartitionKeyValue
from read_all_items.test_read_all_items_contract_unit import feed as base_feed
from azure.cosmos._change_feed.feed_range_internal import FeedRangeInternalEpk
from azure.cosmos._routing.routing_range import Range


@pytest.fixture
def feed(base_feed):
    base_feed.etag_name = "etag"
    base_feed.pages = [
        (
            [
                {
                    "current": {"id": "a", "nested": [1]},
                    "metadata": {"operationType": "create"},
                }
            ],
            "c1.a",
        ),
        ([], "c1.b"),
        ([{"current": {"id": "b"}}], "c1.c"),
        ([], "c1.d"),
    ]
    def page(handle, prepared, cursor, *, timeout_seconds=None):
        base_feed.calls.append((prepared, cursor, timeout_seconds))
        if base_feed.setup_status:
            return base_feed.setup_status, 0, {}, b'{"message":"setup failed"}', None
        cursor.can_retry_setup = False
        if timeout_seconds is not None and base_feed.delay > timeout_seconds:
            raise TimeoutError("native page budget exhausted")
        base_feed.clock.now += base_feed.delay
        token = prepared.settings.query.continuation
        index = 0 if token is None else next(
            i + 1 for i, (_, value) in enumerate(base_feed.pages) if value == token
        )
        rows, following = base_feed.pages[index]
        headers = {"x-ms-request-charge": "2", "x-ms-session-token": "session"}
        if base_feed.etag_name is not None:
            headers[base_feed.etag_name] = f'"service-{index}"'
        if following is not None:
            headers["x-ms-continuation"] = following
        base_feed.prepared = prepared
        return base_feed.status, 0, headers, json.dumps({"Documents": rows}).encode(), None

    base_feed.compiled_module.fetch_page_with_cursor.side_effect = page
    base_feed.compiled_module.fetch_page_with_cursor_async.side_effect = page
    return base_feed


@pytest.mark.parametrize("mode", ["LatestVersion", "AllVersionsAndDeletes"])
@pytest.mark.parametrize("epk", ["11622DAA78F835834610ABE56EFF5CB5", "00FF", "01" * 48, "00" * 16])
@pytest.mark.parametrize("resume_with_range", [False, True])
def test_change_feed_accepts_sdk_point_range_and_preserves_resume_scope_rust(feed, mode, epk, resume_with_range):
    expected_range = FeedRangeInternalEpk(Range(epk, epk, True, True)).get_normalized_range()
    payload = {"Range": {"min": epk, "max": epk, "isMinInclusive": True, "isMaxInclusive": True}}
    result = (200, 0, {}, json.dumps(payload).encode(), None)
    name = "feed_range_from_partition_key" + ("_async" if feed.async_mode else "")
    producer = AsyncMock(return_value=result) if feed.async_mode else MagicMock(return_value=result)
    setattr(feed.compiled_module, name, producer)
    point = feed.proxy.feed_range_from_partition_key("customer-501")
    if feed.async_mode:
        point = asyncio.run(point)
    original = deepcopy(point)
    pages = feed.proxy.query_items_change_feed(feed_range=point, mode=mode).by_page()
    feed.next_page(pages)
    token = pages.continuation_token
    resumed = feed.proxy.query_items_change_feed(
        continuation=token, **({"feed_range": point} if resume_with_range else {})
    ).by_page()
    feed.next_page(resumed)
    assert len(feed.calls) == 2
    for prepared, _, _ in feed.calls:
        assert json.loads(prepared.body_bytes)["feed_range"] == [expected_range.min, expected_range.max]
    assert point == original == payload
    producer.assert_called_once()


@pytest.mark.parametrize("status", [429, 503])
def test_initial_setup_service_error_can_retry_same_page_iterator(feed, status):
    hooks = []
    pages = feed.proxy.query_items_change_feed(
        response_hook=lambda headers, body: hooks.append(body)
    ).by_page()
    feed.setup_status = status
    with pytest.raises(CosmosHttpResponseError) as caught:
        feed.next_page(pages)
    assert caught.value.status_code == status
    cursor = pages.state.cursor
    assert cursor is not None and not pages.state.failed
    assert pages.continuation_token is None
    assert hooks == []
    feed.setup_status = 0
    assert feed.next_page(pages) == [{"id": "a", "nested": [1]}]
    assert feed.calls[0][1] is feed.calls[1][1] is cursor
    assert len(hooks) == 1


def test_first_execution_service_error_still_invalidates(feed):
    feed.status = 503
    pages = feed.proxy.query_items_change_feed().by_page()
    with pytest.raises(CosmosHttpResponseError):
        feed.next_page(pages)
    assert pages.state.cursor is None
    with pytest.raises(RuntimeError, match="pager failed"):
        feed.next_page(pages)
    assert len(feed.calls) == 1


@pytest.mark.parametrize("prefix", ["c1.", "c2."])
@pytest.mark.parametrize("etag_name", ["etag", "ETag", None])
def test_caught_up_page_publishes_bookmark_and_new_pager_polls_again(feed, prefix, etag_name):
    feed.pages = [(rows, token.replace("c1.", prefix)) for rows, token in feed.pages]
    feed.pages[0][0][0]["current"]["_etag"] = '"item-version"'
    calls = []
    pager = feed.proxy.query_items_change_feed(
        response_hook=lambda h, b: calls.append((h, b))
    )
    pages = pager.by_page()
    assert feed.calls == []
    assert feed.next_page(pages) == [{"id": "a", "nested": [1], "_etag": '"item-version"'}]
    first_token = pages.continuation_token
    assert calls[-1][0]["etag"] == pager.get_response_headers()["etag"] == '"service-0"'
    assert calls[-1][1].get_response_headers()["etag"] == '"service-0"'
    assert calls[-1][1]["Documents"][0]["_etag"] == '"item-version"'
    assert first_token != calls[-1][0]["etag"]
    feed.etag_name = etag_name
    feed.status = 304
    assert feed.next_page(pages) == []
    caught_up = pages.continuation_token
    assert caught_up != first_token and caught_up.startswith("cf1.")
    with pytest.raises((StopIteration, StopAsyncIteration)):
        feed.next_page(pages)
    assert len(feed.calls) == len(calls) == 2
    for headers in (calls[-1][0], calls[-1][1].get_response_headers(), pager.get_response_headers()):
        if etag_name is None:
            assert "etag" not in headers
        else:
            assert headers["etag"] == '"service-1"'
            assert headers["etag"] != caught_up
        assert headers["x-ms-continuation"] == caught_up
    assert calls[0][0]["etag"] == '"service-0"'
    assert pager.get_response_headers()["x-ms-continuation"] == caught_up
    feed.status = 200
    resumed = feed.proxy.query_items_change_feed(continuation=caught_up).by_page()
    assert feed.next_page(resumed) == [{"id": "b"}]
    assert feed.calls[-1][0].settings.query.continuation == prefix + "b"
    assert feed.calls[0][1] is feed.calls[1][1]
    assert feed.calls[0][1] is not feed.calls[2][1]


def test_change_feed_preserves_processed_diagnostics_on_data_and_empty_pages(feed):
    fetch = (
        feed.compiled_module.fetch_page_with_cursor_async if feed.async_mode
        else feed.compiled_module.fetch_page_with_cursor
    )
    original = fetch.side_effect

    def with_diagnostics(*args, **kwargs):
        status, sub_status, headers, body, _ = original(*args, **kwargs)
        return status, sub_status, headers, body, f"page-{len(feed.calls)}"

    fetch.side_effect = with_diagnostics
    hooks = []
    pager = feed.proxy.query_items_change_feed(response_hook=lambda h, b: hooks.append((h, b)))
    pages = pager.by_page()
    for index, expected in enumerate(([{"id": "a", "nested": [1]}], []), start=1):
        feed.status = 200 if expected else 304
        assert feed.next_page(pages) == expected
        assert len(hooks) == index
        for headers in (
            hooks[-1][0], hooks[-1][1].get_response_headers(), pager.get_response_headers(),
        ):
            assert headers["x-ms-cosmos-sdk-diagnostics"] == f"page-{index}"
            assert headers["x-ms-continuation"] == pages.continuation_token
        assert float(pager.get_response_headers()["x-ms-request-charge"]) == 2
    assert hooks[0][0]["x-ms-cosmos-sdk-diagnostics"] == "page-1"


def test_existing_change_feed_bookmark_restores_a_typed_key(feed):
    payload = {
        "backend": "rust", "container": feed.proxy.container_link, "token": "c1.a",
        "settings": {
            "mode": "LatestVersion", "start": "Now",
            "partition_key": "[false]", "feed_range": None,
        },
    }
    old_token = "cf1." + base64.urlsafe_b64encode(
        json.dumps(payload, separators=(",", ":")).encode()
    ).decode().rstrip("=")
    pages = feed.proxy.query_items_change_feed(continuation=old_token).by_page()
    feed.next_page(pages)
    assert feed.calls[-1][0].partition_key.values == (False,)
    assert "partition_key" not in json.loads(feed.calls[-1][0].body_bytes)


@pytest.mark.parametrize("mode", ["LatestVersion", "AllVersionsAndDeletes"])
@pytest.mark.parametrize("key", [None, False, 0, ""])
def test_both_modes_and_authoritative_resume(feed, mode, key):
    pager = feed.proxy.query_items_change_feed(mode=mode, partition_key=key)
    feed.backend._ensure_driver_handle.assert_not_called()
    feed.compiled_module._ItemFeedCursor.assert_not_called()
    assert not feed.calls
    assert not feed.connection.mock_calls
    pages = pager.by_page()
    rows = feed.next_page(pages)
    assert rows == (
        [{"id": "a", "nested": [1]}] if mode == "LatestVersion" else feed.pages[0][0]
    )
    resumed = feed.proxy.query_items_change_feed(
        continuation=pages.continuation_token,
        mode="invalid",
        start_time=42,
        partition_key={"invalid": True},
        feed_range={"invalid": True},
    ).by_page()
    assert feed.next_page(resumed) == []
    request = json.loads(feed.calls[-1][0].body_bytes)
    assert request == {
        "mode": mode,
        "start": "Now",
        "feed_range": None,
    }
    assert partition_key_header_text(feed.calls[-1][0]) == json.dumps([key], separators=(",", ":"))


@pytest.mark.parametrize(
    "key,wire",
    [
        (None, "[null]"),
        (False, "[false]"),
        (0, "[0]"),
        ("", '[""]'),
        (["a", 0, None], '["a",0,null]'),
        (NonePartitionKeyValue, "[{}]"),
    ],
)
def test_partition_scope_roundtrips(feed, key, wire):
    pages = feed.proxy.query_items_change_feed(partition_key=key).by_page()
    feed.next_page(pages)
    assert partition_key_header_text(feed.calls[-1][0]) == wire
    assert "partition_key" not in json.loads(feed.calls[-1][0].body_bytes)
    resumed = feed.proxy.query_items_change_feed(
        continuation=pages.continuation_token
    ).by_page()
    feed.next_page(resumed)
    assert partition_key_header_text(feed.calls[-1][0]) == wire


@pytest.mark.parametrize("channel,other", [
    ("request_options", {}), ("feed_options", {}), ("feed_options", {"request_options": {}}),
])
def test_nested_partition_key_scopes_initial_and_resumed_pages_rust(feed, channel, other):
    options = {"partitionKey": ["customer-17", 0]}
    pages = feed.proxy.query_items_change_feed(**{channel: options}, **other).by_page()
    feed.next_page(pages)
    resumed = feed.proxy.query_items_change_feed(continuation=pages.continuation_token).by_page()
    feed.next_page(resumed)
    assert [partition_key_header_text(call[0]) for call in feed.calls] == ['["customer-17",0]'] * 2
    assert options == {"partitionKey": ["customer-17", 0]}


@pytest.mark.parametrize(
    "start", ["Now", "now", "Beginning", datetime(2025, 1, 2, tzinfo=timezone.utc)]
)
def test_start_and_feed_range_roundtrip(feed, start):
    scope = {
        "Range": {
            "min": "",
            "max": "FF",
            "isMinInclusive": True,
            "isMaxInclusive": False,
        }
    }
    pages = feed.proxy.query_items_change_feed(
        start_time=start, feed_range=scope
    ).by_page()
    feed.next_page(pages)
    prepared = json.loads(feed.calls[-1][0].body_bytes)
    assert prepared["feed_range"] == ["", "FF"]
    resumed = feed.proxy.query_items_change_feed(
        continuation=pages.continuation_token
    ).by_page()
    feed.next_page(resumed)
    assert json.loads(feed.calls[-1][0].body_bytes) == prepared


@pytest.mark.parametrize(
    "kwargs,error",
    [
        ({"max_item_count": 0}, ValueError),
        ({"max_item_count": True}, TypeError),
        ({"max_item_count": -2}, ValueError),
        ({"timeout": False}, TypeError),
        ({"start_time": 42}, TypeError),
        ({"mode": ""}, ValueError),
        ({"is_start_from_beginning": "yes"}, TypeError),
        ({"is_start_from_beginning": True, "start_time": "Now"}, ValueError),
        ({"mode": "AllVersionsAndDeletes", "start_time": "Beginning"}, ValueError),
        ({"partition_key": {}, "feed_range": {}}, ValueError),
        ({"partition_key": []}, ValueError),
        ({"partition_key": float("nan")}, ValueError),
        ({"feed_range": {"Range": {"min": "FF", "max": ""}}}, ValueError),
        ({"request_options": {}, "feed_options": {"stream": True}}, TypeError),
        ({"request_options": None, "feed_options": {"populateQueryMetrics": False}}, TypeError),
        ({"partition_key": None, "feed_options": {"partitionKey": "A"}}, TypeError),
        ({"request_options": {"partitionKey": "A"}, "feed_options": {"partitionKey": "B"}}, TypeError),
        ({"response_hook": AsyncMock()}, TypeError),
        ({"continuation": "c1.query"}, ValueError),
        ({"continuation": "42"}, ValueError),
        ({"continuation": "cf1.invalid"}, ValueError),
    ],
)
def test_invalid_inputs_never_dispatch(feed, kwargs, error):
    with pytest.raises(error):
        feed.proxy.query_items_change_feed(**kwargs)
    feed.backend._ensure_driver_handle.assert_not_called()
    feed.compiled_module._ItemFeedCursor.assert_not_called()
    assert feed.calls == []
    assert not feed.connection.mock_calls

@pytest.mark.parametrize(
    "kwargs",
    [
        {"availability_strategy": None},
        {"availability_strategy": False},
        {"request_options": {"availabilityStrategy": None}},
        {"feed_options": {"availabilityStrategy": False}},
        {"request_options": {}, "feed_options": {"availabilityStrategy": False}},
        {"request_options": {}, "feed_options": {"retry_write": None}},
        {"retry_write": None},
        {"request_options": {"retry_write": None}},
        {"etag": None},
        {"match_condition": None},
        {"if_match": None},
        {"if_none_match": None},
        {"access_condition": None},
    ],
)
def test_unset_values_for_unsupported_options_are_accepted(feed, kwargs):
    # None (and False for availability_strategy) means "not set", so the feed is read normally.
    feed.next_page(feed.proxy.query_items_change_feed(**kwargs).by_page())
    assert len(feed.calls) == 1


@pytest.mark.parametrize("channel", ["keyword", "request_options", "feed_options"])
def test_custom_headers_reach_binding_without_becoming_resume_settings(feed, channel):
    headers = {
        "If-Modified-Since": "Wed, 01 Jan 2025 00:00:00 GMT",
        "A-IM": "customer-mode",
        "X-MS-CONTINUATION": "customer-header",
        "X-MS-DOCUMENTDB-PARTITIONKEY": '["other"]',
        "X-MS-DOCUMENTDB-PARTITIONKEYRANGEID": "99",
        "X-MS-MAX-ITEM-COUNT": "99",
        "X-MS-COSMOS-CHANGEFEED-WIRE-FORMAT-VERSION": "1",
        "X-MS-START-EPK": "00",
        "X-MS-END-EPK": "FF",
        "X-MS-DOCUMENTDB-READFEED-KEY-TYPE": "EffectivePartitionKeyRange",
        "Authorization": "customer-auth",
        "Content-Type": "application/custom",
        "User-Agent": "customer-agent",
        "X-App-Check": "before",
    }
    kwargs = {"initial_headers": headers} if channel == "keyword" else {channel: {"initialHeaders": headers}}
    pages = feed.proxy.query_items_change_feed(
        partition_key="customer", max_item_count=1, read_consistency_strategy="LatestCommitted", **kwargs
    ).by_page()
    headers["X-App-Check"] = "after"
    feed.next_page(pages)
    feed.next_page(pages)
    for prepared, _, _ in feed.calls:
        expected = {key.lower(): value for key, value in headers.items()}
        expected.pop("x-ms-max-item-count")
        expected["x-app-check"] = "before"
        assert prepared.headers == expected
        assert prepared.settings.read_consistency_strategy == "LatestCommitted"
        assert prepared.settings.query.max_item_count == 1
        assert prepared.partition_key.values == ("customer",)
    assert feed.calls[0][0].settings.query.continuation is None
    assert feed.calls[1][0].settings.query.continuation == "c1.a"
    assert headers["X-MS-MAX-ITEM-COUNT"] == "99"


@pytest.mark.parametrize("channel", ["keyword", "request_options", "feed_options"])
@pytest.mark.parametrize("name, kind", [
    ("If-None-Match", "If-None-Match"),
    ("if-match", "If-Match"),
])
def test_condition_headers_are_rejected_before_io_rust(feed, channel, name, kind):
    """The change feed does not support conditions, so an If-Match or If-None-Match
    custom header fails before any request is sent."""
    headers = {name: '"customer-position"', "X-App-Check": "value"}
    kwargs = {"initial_headers": headers} if channel == "keyword" else {channel: {"initialHeaders": headers}}
    original = deepcopy(kwargs)
    with pytest.raises(
        TypeError,
        match=rf"query_items_change_feed\(\) does not support {kind} conditions.*"
        r"To resume a change feed, use continuation with a token returned by query_items_change_feed",
    ):
        feed.proxy.query_items_change_feed(**kwargs)
    assert kwargs == original
    feed.backend._ensure_driver_handle.assert_not_called()
    feed.compiled_module._ItemFeedCursor.assert_not_called()
    assert feed.calls == []
    assert not feed.connection.mock_calls


@pytest.mark.parametrize("headers", [[], "invalid", {1: "value"}])
def test_custom_header_input_validation_still_fails_before_dispatch(feed, headers):
    with pytest.raises(TypeError):
        feed.proxy.query_items_change_feed(initial_headers=headers)
    assert not feed.calls


@pytest.mark.parametrize("source", ["keyword", "request_options", "feed_options"])
@pytest.mark.parametrize("value", [None, 0, 1000, -1, True])
def test_cache_staleness_is_rejected_at_pager_construction_rust(feed, source, value):
    kwargs = (
        {"max_integrated_cache_staleness_in_ms": value}
        if source == "keyword"
        else {source: {"maxIntegratedCacheStaleness": value}}
    )
    original = deepcopy(kwargs)
    with pytest.raises(TypeError, match="does not accept max_integrated_cache_staleness_in_ms"):
        feed.proxy.query_items_change_feed(**kwargs)
    assert kwargs == original
    feed.backend._ensure_driver_handle.assert_not_called()
    feed.compiled_module._ItemFeedCursor.assert_not_called()
    assert feed.calls == []
    assert not feed.connection.mock_calls


@pytest.mark.parametrize("source", ["keyword", "request_options", "feed_options"])
@pytest.mark.parametrize("value", [True, False, None])
def test_stream_is_rejected_before_io_rust(feed, source, value):
    kwargs = {"stream": value} if source == "keyword" else {source: {"stream": value}}
    original = deepcopy(kwargs)
    with pytest.raises(TypeError, match=r"does not accept stream.*always buffered.*Omit this option"):
        feed.proxy.query_items_change_feed(**kwargs)
    assert kwargs == original
    feed.backend._ensure_driver_handle.assert_not_called()
    feed.compiled_module._ItemFeedCursor.assert_not_called()
    assert feed.calls == []
    assert not feed.connection.mock_calls


@pytest.mark.parametrize("source", ["keyword", "request_options", "feed_options"])
@pytest.mark.parametrize(
    "option", ["retry_total", "retry_connect", "retry_read", "retry_status", "retry_backoff_factor", "retry_backoff_max"]
)
@pytest.mark.parametrize("value", [None, 0, 3])
def test_per_call_retry_options_are_rejected_before_io_rust(feed, source, option, value):
    kwargs = {option: value} if source == "keyword" else {source: {option: value}}
    original = deepcopy(kwargs)
    with pytest.raises(TypeError, match=rf"per-call {option}.*omit this option; the SDK retries reads itself"):
        feed.proxy.query_items_change_feed(**kwargs)
    assert kwargs == original
    feed.backend._ensure_driver_handle.assert_not_called()
    feed.compiled_module._ItemFeedCursor.assert_not_called()
    assert feed.calls == []
    assert not feed.connection.mock_calls


@pytest.mark.parametrize("source", ["keyword", "request_options", "feed_options"])
@pytest.mark.parametrize("value", [None, [], ["GET"], ["POST"]])
def test_retry_on_methods_is_rejected_before_io_rust(feed, source, value):
    kwargs = {"retry_on_methods": value} if source == "keyword" else {source: {"retry_on_methods": value}}
    original = deepcopy(kwargs)
    with pytest.raises(TypeError, match=r"per-call retry_on_methods.*omit this option; the SDK retries reads itself"):
        feed.proxy.query_items_change_feed(**kwargs)
    assert kwargs == original
    feed.backend._ensure_driver_handle.assert_not_called()
    feed.compiled_module._ItemFeedCursor.assert_not_called()
    assert feed.calls == []
    assert not feed.connection.mock_calls


@pytest.mark.parametrize("source", ["keyword", "request_options", "feed_options"])
@pytest.mark.parametrize("value", [True, False, None])
def test_disable_ru_per_minute_rejected_before_io_rust(feed, source, value):  # pylint: disable=redefined-outer-name
    kwargs = (
        {"disable_ru_per_minute_usage": value}
        if source == "keyword"
        else {source: {"disableRUPerMinuteUsage": value}}
    )
    original = deepcopy(kwargs)
    with pytest.raises(
        TypeError,
        match=r"does not accept disable_ru_per_minute_usage.*omit this option",
    ):
        feed.proxy.query_items_change_feed(**kwargs)
    assert kwargs == original
    feed.backend._ensure_driver_handle.assert_not_called()
    feed.compiled_module._ItemFeedCursor.assert_not_called()
    assert feed.calls == []
    assert not feed.connection.mock_calls


@pytest.mark.parametrize("source", ["keyword", "request_options", "feed_options"])
@pytest.mark.parametrize("value", [True, False, None])
def test_offer_ru_per_minute_rejected_before_io_rust(feed, source, value):  # pylint: disable=redefined-outer-name
    kwargs = (
        {"offer_enable_ru_per_minute_throughput": value}
        if source == "keyword"
        else {source: {"offerEnableRUPerMinuteThroughput": value}}
    )
    original = deepcopy(kwargs)
    with pytest.raises(
        TypeError,
        match=r"does not accept offer_enable_ru_per_minute_throughput.*omit this option",
    ):
        feed.proxy.query_items_change_feed(**kwargs)
    assert kwargs == original
    feed.backend._ensure_driver_handle.assert_not_called()
    feed.compiled_module._ItemFeedCursor.assert_not_called()
    assert feed.calls == []
    assert not feed.connection.mock_calls


@pytest.mark.parametrize("source", ["keyword", "request_options", "feed_options"])
@pytest.mark.parametrize("value", [False, 0, 2])
def test_retry_write_rejected_before_io_rust(feed, source, value):  # pylint: disable=redefined-outer-name
    kwargs = {"retry_write": value} if source == "keyword" else {source: {"retry_write": value}}
    original = deepcopy(kwargs)
    with pytest.raises(
        TypeError,
        match=r"does not accept retry_write.*omit this option.*writes, not change-feed reads",
    ):
        feed.proxy.query_items_change_feed(**kwargs)
    assert kwargs == original
    feed.backend._ensure_driver_handle.assert_not_called()
    feed.compiled_module._ItemFeedCursor.assert_not_called()
    assert feed.calls == []
    assert not feed.connection.mock_calls


@pytest.mark.parametrize("source", ["keyword", "request_options", "feed_options"])
@pytest.mark.parametrize("value", [True, False, None])
def test_no_response_rejected_before_io_rust(feed, source, value):  # pylint: disable=redefined-outer-name
    kwargs = (
        {"no_response": value}
        if source == "keyword"
        else {source: {"responsePayloadOnWriteDisabled": value}}
    )
    original = deepcopy(kwargs)
    with pytest.raises(
        TypeError,
        match=r"does not accept no_response.*omit this option.*write responses, not change-feed reads",
    ):
        feed.proxy.query_items_change_feed(**kwargs)
    assert kwargs == original
    feed.backend._ensure_driver_handle.assert_not_called()
    feed.compiled_module._ItemFeedCursor.assert_not_called()
    assert feed.calls == []
    assert not feed.connection.mock_calls


@pytest.mark.parametrize("source", ["keyword", "request_options", "feed_options"])
@pytest.mark.parametrize("value", [None, "", "1.0"])
def test_query_version_rejected_before_io_rust(feed, source, value):  # pylint: disable=redefined-outer-name
    kwargs = (
        {"query_version": value}
        if source == "keyword"
        else {source: {"queryVersion": value}}
    )
    original = deepcopy(kwargs)
    with pytest.raises(
        TypeError,
        match=r"does not accept query_version.*omit this option.*does not use a SQL query version",
    ):
        feed.proxy.query_items_change_feed(**kwargs)
    assert kwargs == original
    feed.backend._ensure_driver_handle.assert_not_called()
    feed.compiled_module._ItemFeedCursor.assert_not_called()
    assert feed.calls == []
    assert not feed.connection.mock_calls


@pytest.mark.parametrize("source", ["keyword", "request_options", "feed_options"])
@pytest.mark.parametrize("value", [None, "", "OrderBy,Top"])
def test_query_features_rejected_before_io_rust(feed, source, value):  # pylint: disable=redefined-outer-name
    kwargs = (
        {"supported_query_features": value}
        if source == "keyword"
        else {source: {"supportedQueryFeatures": value}}
    )
    original = deepcopy(kwargs)
    with pytest.raises(
        TypeError,
        match=r"does not accept supported_query_features.*omit this option.*does not use a SQL query plan",
    ):
        feed.proxy.query_items_change_feed(**kwargs)
    assert kwargs == original
    feed.backend._ensure_driver_handle.assert_not_called()
    feed.compiled_module._ItemFeedCursor.assert_not_called()
    assert feed.calls == []
    assert not feed.connection.mock_calls


@pytest.mark.parametrize("source", ["keyword", "request_options", "feed_options"])
@pytest.mark.parametrize("value", [True, False, None])
def test_query_plan_flag_rejected_before_io_rust(feed, source, value):  # pylint: disable=redefined-outer-name
    kwargs = (
        {"is_query_plan_request": value}
        if source == "keyword"
        else {source: {"isQueryPlanRequest": value}}
    )
    original = deepcopy(kwargs)
    with pytest.raises(
        TypeError,
        match=r"does not accept is_query_plan_request.*omit this option.*does not use a SQL query plan",
    ):
        feed.proxy.query_items_change_feed(**kwargs)
    assert kwargs == original
    feed.backend._ensure_driver_handle.assert_not_called()
    feed.compiled_module._ItemFeedCursor.assert_not_called()
    assert feed.calls == []
    assert not feed.connection.mock_calls


@pytest.mark.parametrize("source", ["keyword", "request_options", "feed_options"])
@pytest.mark.parametrize("value", [None, "", "application/json", "text/plain"])
def test_content_type_is_rejected_before_io_rust(feed, source, value):  # pylint: disable=redefined-outer-name
    kwargs = (
        {"content_type": value}
        if source == "keyword"
        else {source: {"contentType": value}}
    )
    original = deepcopy(kwargs)
    with pytest.raises(
        TypeError,
        match=r"does not accept content_type.*omit this option.*The SDK sets Content-Type itself",
    ):
        feed.proxy.query_items_change_feed(**kwargs)
    assert kwargs == original
    feed.backend._ensure_driver_handle.assert_not_called()
    feed.compiled_module._ItemFeedCursor.assert_not_called()
    assert feed.calls == []
    assert not feed.connection.mock_calls


_ACCESS_CONDITION_CASES = [
    (None, r"does not accept access_condition.*use continuation instead.*token returned by query_items_change_feed"),
    ({}, r"does not accept access_condition.*use continuation instead.*token returned by query_items_change_feed"),
    (
        {"type": "IfMatch", "condition": '"42"'},
        r"query_items_change_feed\(\) does not support If-Match conditions.*"
        r"To resume a change feed, use continuation with a token returned by query_items_change_feed",
    ),
    (
        {"type": "IfNoneMatch", "condition": '"42"'},
        r"query_items_change_feed\(\) does not support If-None-Match conditions.*"
        r"To resume a change feed, use continuation with a token returned by query_items_change_feed",
    ),
]


# The access_condition keyword set to None counts as not set; see
# test_unset_values_for_unsupported_options_are_accepted.
@pytest.mark.parametrize("source, value, message", [
    (source, value, message)
    for source in ("keyword", "request_options", "feed_options")
    for value, message in _ACCESS_CONDITION_CASES
    if not (source == "keyword" and value is None)
])
def test_access_condition_is_rejected_before_io_rust(feed, source, value, message):  # pylint: disable=redefined-outer-name
    kwargs = (
        {"access_condition": value}
        if source == "keyword"
        else {source: {"accessCondition": value}}
    )
    original = deepcopy(kwargs)
    with pytest.raises(TypeError, match=message):
        feed.proxy.query_items_change_feed(**kwargs)
    assert kwargs == original
    feed.backend._ensure_driver_handle.assert_not_called()
    feed.compiled_module._ItemFeedCursor.assert_not_called()
    assert feed.calls == []
    assert not feed.connection.mock_calls


@pytest.mark.parametrize("feed_range,error", [
    ({}, ValueError),
    ({"Range": "not a dictionary"}, TypeError),
    ({"Range": None}, TypeError),
    ({"Range": {"min": 1, "max": "FF"}}, TypeError),
    ({"Range": {"min": "FF", "max": "00"}}, ValueError),
])
def test_invalid_feed_range_is_rejected_before_io_rust(feed, feed_range, error):  # pylint: disable=redefined-outer-name
    """A feed range whose ``Range`` entry, or a bound, has the wrong type raises
    TypeError. A missing ``Range`` or an empty range raises ValueError. Nothing is sent.
    """
    with pytest.raises(error, match="feed_range"):
        feed.proxy.query_items_change_feed(feed_range=feed_range)
    feed.compiled_module._ItemFeedCursor.assert_not_called()
    assert feed.calls == []


@pytest.mark.parametrize("source", ["keyword", "request_options", "feed_options"])
@pytest.mark.parametrize("value", [None, "", "http://proxy.example:8080"])
def test_per_call_proxy_is_rejected_before_io_rust(feed, source, value):
    kwargs = {"proxy": value} if source == "keyword" else {source: {"proxy": value}}
    original = deepcopy(kwargs)
    with pytest.raises(TypeError, match=r"per-call proxy.*environment variables.*ConnectionPoolOptions\.proxy_allowed"):
        feed.proxy.query_items_change_feed(**kwargs)
    assert kwargs == original
    feed.backend._ensure_driver_handle.assert_not_called()
    feed.compiled_module._ItemFeedCursor.assert_not_called()
    assert feed.calls == []
    assert not feed.connection.mock_calls


@pytest.mark.parametrize("source", ["keyword", "request_options", "feed_options"])
@pytest.mark.parametrize("value", [None, 2])
def test_per_call_connection_timeout_is_rejected_before_io_rust(feed, source, value):
    kwargs = (
        {"connection_timeout": value}
        if source == "keyword"
        else {source: {"connection_timeout": value}}
    )
    original = deepcopy(kwargs)
    with pytest.raises(TypeError, match=r"per-call connection_timeout.*ConnectionPoolOptions\.connection_timeout"):
        feed.proxy.query_items_change_feed(**kwargs)
    assert kwargs == original
    feed.backend._ensure_driver_handle.assert_not_called()
    feed.compiled_module._ItemFeedCursor.assert_not_called()
    assert feed.calls == []
    assert not feed.connection.mock_calls


def test_keyword_only_and_deprecated_keywords(feed):
    with pytest.raises(TypeError):
        feed.proxy.query_items_change_feed("0")
    with pytest.warns(DeprecationWarning):
        pages = feed.proxy.query_items_change_feed(
            is_start_from_beginning=True
        ).by_page()
    feed.next_page(pages)
    assert json.loads(feed.calls[-1][0].body_bytes)["start"] == "Beginning"
    with pytest.warns(DeprecationWarning):
        pages = feed.proxy.query_items_change_feed(partition_key_range_id="0").by_page()
    feed.next_page(pages)
    assert json.loads(feed.calls[-1][0].body_bytes)["range_id"] == "0"
    resumed = feed.proxy.query_items_change_feed(
        continuation=pages.continuation_token, partition_key="ignored"
    ).by_page()
    feed.next_page(resumed)
    assert json.loads(feed.calls[-1][0].body_bytes)["range_id"] == "0"
    assert feed.calls[-1][0].partition_key.kind == "cross_partition"


@pytest.mark.parametrize("kwargs,error", [
    ({"partition_key_range_id": ""}, ValueError),
    ({"partition_key_range_id": 0}, TypeError),
    ({"partition_key_range_id": "0", "partition_key": "customer"}, ValueError),
    ({"partition_key_range_id": "0", "feed_range": {"Range": {"min": "", "max": "FF"}}}, ValueError),
    ({"partition_key_range_id": "0", "mode": "AllVersionsAndDeletes"}, ValueError),
])
def test_invalid_partition_range_id_never_dispatches(feed, kwargs, error):
    with pytest.warns(DeprecationWarning), pytest.raises(error):
        feed.proxy.query_items_change_feed(**kwargs)
    assert not feed.calls
    feed.backend._ensure_driver_handle.assert_not_called()


def test_no_hook_skips_notification_and_preserves_page_checkpoint(feed, monkeypatch):
    pager = feed.proxy.query_items_change_feed()
    pages = pager.by_page()
    notify = MagicMock(side_effect=AssertionError("No response hook was registered."))
    monkeypatch.setattr(pages.state, "notify_response", notify)

    assert feed.next_page(pages) == [{"id": "a", "nested": [1]}]
    token = pages.continuation_token
    assert token
    assert feed.next_page(pages) == []
    assert pages.continuation_token
    assert pages.continuation_token != token
    assert pager.get_response_headers()["x-ms-continuation"] == pages.continuation_token
    notify.assert_not_called()


def test_hook_and_options_are_isolated_and_false_hook_is_called(feed):
    options = {"maxItemCount": 1, "initialHeaders": {"x-test": "before"}}
    calls = []

    class Hook:
        def __bool__(self):
            return False

        def clear(self):
            raise AssertionError("must not clear customer state")

        def __call__(self, headers, body):
            calls.append(dict(headers))
            headers.clear()
            body["Documents"][0]["nested"].append(99)

    pager = feed.proxy.query_items_change_feed(
        request_options=options, response_hook=Hook()
    )
    assert options == {"maxItemCount": 1, "initialHeaders": {"x-test": "before"}}
    options["initialHeaders"]["x-test"] = "after"
    assert feed.next_page(pager.by_page()) == [{"id": "a", "nested": [1]}]
    assert len(calls) == 1
    assert feed.calls[0][0].headers["x-test"] == "before"


def test_hook_failure_does_not_advance_public_bookmark_or_replay(feed):
    def hook(_headers, body):
        if not body["Documents"]:
            raise ValueError("customer callback")

    pages = feed.proxy.query_items_change_feed(response_hook=hook).by_page()
    feed.next_page(pages)
    token = pages.continuation_token
    with pytest.raises(ValueError, match="customer callback"):
        feed.next_page(pages)
    assert pages.continuation_token == token
    with pytest.raises(RuntimeError, match="pager failed"):
        feed.next_page(pages)
    assert len(feed.calls) == 2


def test_change_feed_uses_each_calls_remaining_timeout_rust(feed):
    feed.init_delay = 2
    for timeout in (19, 7):
        pages = feed.proxy.query_items_change_feed(timeout=timeout).by_page()
        feed.next_page(pages)
    assert [timeout_seconds for _, _, timeout_seconds in feed.calls] == [17, 5]


def test_deadline_is_page_local_and_failure_safe(feed):
    pages = feed.proxy.query_items_change_feed(timeout=2).by_page()
    feed.init_delay = 0.25
    feed.next_page(pages)
    assert feed.calls[-1][2] == 1.75
    token = pages.continuation_token
    feed.clock.now += 100
    feed.delay = 3
    with pytest.raises(CosmosClientTimeoutError):
        feed.next_page(pages)
    assert pages.continuation_token == token
    with pytest.raises(RuntimeError, match="pager failed"):
        feed.next_page(pages)


@pytest.mark.parametrize("source", ["keyword", "request_options", "feed_options"])
def test_continuation_settings_are_validated_at_call_rust(feed, source):
    token = "cf1." + base64.urlsafe_b64encode(json.dumps({
        "backend": "rust",
        "container": feed.proxy.container_link,
        "settings": {"mode": "invalid", "start": "Now", "partition_key": None, "feed_range": None},
        "token": "c1.a",
    }).encode()).decode().rstrip("=")
    kwargs = {"continuation": token} if source == "keyword" else {source: {"continuation": token}}
    with pytest.raises(ValueError, match="Invalid change-feed continuation settings"):
        feed.proxy.query_items_change_feed(**kwargs)
    feed.backend._ensure_driver_handle.assert_not_called()
    assert not feed.calls


def test_change_feed_requires_client_context(feed, monkeypatch):
    feed.proxy._client_context = None
    read_properties = MagicMock(side_effect=AssertionError("change feed must not read container properties"))
    monkeypatch.setattr(feed.proxy, "_get_properties_with_options", read_properties)
    with pytest.raises(RuntimeError, match="requires a container client"):
        feed.proxy.query_items_change_feed()
    read_properties.assert_not_called()
    assert not feed.connection.mock_calls
    assert not feed.calls
    feed.compiled_module._ItemFeedCursor.assert_not_called()


def _v4_checkpoint(mode, key):
    # A continuation token in the format written by earlier 4.x versions of the SDK.
    return {
        "v": "v2",
        "containerRid": "rid",
        "mode": mode,
        "startFrom": {"Type": "Now"},
        "continuation": {
            "v": "v2",
            "rid": "rid",
            "PK": key,
            "continuation": [{
                "token": '"1"',
                "range": {"min": "", "max": "FF", "isMinInclusive": True, "isMaxInclusive": False},
            }],
        },
    }


@pytest.mark.parametrize("channel", ["keyword", "request_options", "feed_options", "by_page"])
@pytest.mark.parametrize("mode", ["LatestVersion", "AllVersionsAndDeletes"])
@pytest.mark.parametrize("key", [None, False, 0, ""])
def test_v4_key_checkpoint_rejected_before_io_rust(
    feed, channel, mode, key
):  # pylint: disable=redefined-outer-name
    token = base64.b64encode(json.dumps(_v4_checkpoint(mode, key)).encode()).decode()
    kwargs = {"continuation": token} if channel == "keyword" else {channel: {"continuation": token}}
    original = deepcopy(kwargs)
    with pytest.raises(ValueError, match="Use a token returned by query_items_change_feed"):
        if channel == "by_page":
            feed.proxy.query_items_change_feed(partition_key=key).by_page(continuation_token=token)
        else:
            feed.proxy.query_items_change_feed(partition_key=key, **kwargs)
    assert kwargs == original
    feed.backend._ensure_driver_handle.assert_not_called()
    feed.compiled_module._ItemFeedCursor.assert_not_called()
    assert not feed.connection.mock_calls
    assert not feed.calls


@pytest.mark.parametrize("wrapped", [False, True])
@pytest.mark.parametrize("channel", ["keyword", "request_options", "feed_options", "by_page"])
def test_v4_etag_rejected_even_with_complete_key_rust(
    feed, wrapped, channel
):  # pylint: disable=redefined-outer-name
    token = '"42"'
    if wrapped:
        token = "cf1." + base64.urlsafe_b64encode(json.dumps({
            "backend": "core-python", "container": feed.proxy.container_link, "token": token,
            "settings": {
                "mode": "LatestVersion", "start": "Now",
                "partition_key": "[null]", "feed_range": None,
            },
        }).encode()).decode().rstrip("=")
    kwargs = {"continuation": token} if channel == "keyword" else {channel: {"continuation": token}}
    with pytest.raises(ValueError, match="Use a token returned by query_items_change_feed"):
        if channel == "by_page":
            feed.proxy.query_items_change_feed(partition_key=None).by_page(continuation_token=token)
        else:
            feed.proxy.query_items_change_feed(partition_key=None, **kwargs)
    feed.backend._ensure_driver_handle.assert_not_called()
    feed.compiled_module._ItemFeedCursor.assert_not_called()
    assert not feed.connection.mock_calls
    assert not feed.calls


def test_multiple_v4_positions_remain_unsupported_rust(feed):
    saved = _v4_checkpoint("LatestVersion", "customer")
    saved["continuation"]["continuation"] *= 2
    token = base64.b64encode(json.dumps(saved).encode()).decode()
    with pytest.raises(ValueError, match="Use a token returned by query_items_change_feed"):
        feed.proxy.query_items_change_feed(continuation=token)
    assert feed.calls == []


def test_avad_delete_record_is_not_unwrapped(feed):
    record = {"previous": {"id": "deleted"}, "metadata": {"operationType": "delete"}}
    feed.pages[0] = ([record], "c1.a")
    pages = feed.proxy.query_items_change_feed(mode="AllVersionsAndDeletes").by_page()
    assert feed.next_page(pages) == [record]


@pytest.mark.parametrize("record", [{"id": "unstructured"}, {"current": []}], ids=["missing", "malformed"])
def test_invalid_latest_envelope_poisoned_without_checkpoint(feed, record):
    feed.pages[0] = ([record], "c1.a")
    pages = feed.proxy.query_items_change_feed().by_page()
    with pytest.raises(ValueError) as failure:
        feed.next_page(pages)
    assert str(failure.value) == "The change feed response did not contain a valid latest version of an item."
    assert pages.continuation_token is None
    with pytest.raises(RuntimeError, match="pager failed"):
        feed.next_page(pages)


def test_iteration_stop_hook_is_not_silent_exhaustion(feed):
    def hook(_headers, _body):
        raise StopIteration("callback")

    pages = feed.proxy.query_items_change_feed(response_hook=hook).by_page()
    with pytest.raises(RuntimeError, match="iteration-stop"):
        feed.next_page(pages)
    assert pages.continuation_token is None


@pytest.mark.parametrize("base_feed", [True], ids=["async"], indirect=True)
def test_async_cancellation_and_concurrent_fetch_are_failure_safe_rust(feed):
    async def run():
        pages = feed.proxy.query_items_change_feed().by_page()
        await pages.__anext__()
        token = pages.continuation_token
        started, cancelled = asyncio.Event(), asyncio.Event()

        async def blocked(*args, **kwargs):
            started.set()
            try:
                await asyncio.Event().wait()
            finally:
                cancelled.set()

        feed.compiled_module.fetch_page_with_cursor_async = AsyncMock(side_effect=blocked)
        pending = asyncio.create_task(pages.__anext__())
        await asyncio.wait_for(started.wait(), timeout=5)
        with pytest.raises(RuntimeError, match="Concurrent"):
            await pages.__anext__()
        pending.cancel()
        with pytest.raises(asyncio.CancelledError):
            await pending
        assert cancelled.is_set()
        assert pages.continuation_token == token
        with pytest.raises(RuntimeError, match="pager failed"):
            await pages.__anext__()

    asyncio.run(run())


@pytest.mark.parametrize("scenario", [
    "read_change_feed_with_continuation",
    "read_change_feed_with_all_versions_and_delete_mode",
    "read_change_feed_with_all_versions_and_delete_mode_with_partition_key",
])
def test_change_feed_samples_resume_from_pager(feed, scenario, monkeypatch):
    context = feed
    sample = load_change_feed_sample(context.async_mode, monkeypatch)
    full_fidelity = scenario != "read_change_feed_with_continuation"
    created = {"current": {"id": "created"}, "metadata": {"operationType": "create"}}
    deleted = {"current": {"id": "deleted"}, "metadata": {"operationType": "delete"}}
    rows = [[], [created], [], [deleted], []] if full_fidelity else [
        [{"current": {"id": "old"}}], [], [created], [],
    ]
    context.pages = [(page, f"c1.{index}") for index, page in enumerate(rows)]
    context.connection.last_response_headers = {"etag": '"stale-connection-token"'}
    mock = AsyncMock if context.async_mode else MagicMock
    monkeypatch.setattr(sample, "create_items", mock())
    monkeypatch.setattr(sample, "clean_up", mock())
    printed = []
    monkeypatch.setattr(sample, "print", lambda value: printed.append(value), raising=False)
    query = context.proxy.query_items_change_feed
    requests, pagers = [], []

    def observe(**kwargs):
        requests.append(kwargs)
        pager = query(**kwargs)
        pagers.append(pager)
        return pager

    monkeypatch.setattr(context.proxy, "query_items_change_feed", observe)
    result = getattr(sample, scenario)(context.proxy)
    if context.async_mode:
        asyncio.run(result)
    for index in range(1, len(requests)):
        assert requests[index]["continuation"] == pagers[index - 1].get_response_headers()["x-ms-continuation"]
    documents = [value for value in printed if isinstance(value, dict)]
    assert documents == ([created, deleted] if full_fidelity else [{"id": "old"}, {"id": "created"}])
    assert len(context.calls) == len(rows)
    if full_fidelity:
        assert requests[1]["continuation"] != requests[2]["continuation"]
        sample.clean_up.assert_called_once_with(context.proxy)


def test_v4_range_id_checkpoint_is_not_restarted_rust(feed):
    token = "cf1." + base64.urlsafe_b64encode(json.dumps({
        "backend": "core-python", "container": feed.proxy.container_link, "token": '"1"',
        "settings": {
            "mode": "LatestVersion", "start": "Now",
            "partition_key": None, "feed_range": None, "range_id": "0",
        },
    }).encode()).decode().rstrip("=")
    with pytest.raises(ValueError, match="Use a token returned by query_items_change_feed for this container"):
        feed.proxy.query_items_change_feed(continuation=token)
    with pytest.warns(DeprecationWarning), pytest.raises(
        ValueError, match="Use a token returned by query_items_change_feed"
    ):
        feed.proxy.query_items_change_feed(partition_key_range_id="0", continuation='"42"')
    assert not feed.calls


@pytest.mark.parametrize("final_etag_name", [None, "ETag"])
@pytest.mark.parametrize("final_rows", [[], [{"current": {"id": "after-start"}}]])
def test_time_start_initial_empty_is_polled_within_same_public_page(feed, final_etag_name, final_rows):
    feed.pages = [
        ([], "c1.a"),
        (final_rows, "c1.b"),
        ([], "c1.c"),
    ]
    fetch = (
        feed.compiled_module.fetch_page_with_cursor_async if feed.async_mode
        else feed.compiled_module.fetch_page_with_cursor
    )
    original = fetch.side_effect

    def with_final_headers(*args, **kwargs):
        if feed.calls:
            feed.etag_name = final_etag_name
            feed.status = 200 if final_rows else 304
        status, sub_status, headers, body, _ = original(*args, **kwargs)
        return status, sub_status, headers, body, f"fetch-{len(feed.calls)}"

    fetch.side_effect = with_final_headers
    hooks = []
    pager = feed.proxy.query_items_change_feed(
        start_time=datetime(2025, 1, 1, tzinfo=timezone.utc),
        response_hook=lambda h, b: hooks.append((h, b)),
        timeout=3,
    )
    pages = pager.by_page()
    assert feed.next_page(pages) == [row["current"] for row in final_rows]
    assert len(feed.calls) == 2 and len(hooks) == 1
    for headers in (hooks[0][0], hooks[0][1].get_response_headers(), pager.get_response_headers()):
        if final_etag_name is None:
            assert "etag" not in headers
        else:
            assert headers["etag"] == '"service-1"'
        assert headers["x-ms-cosmos-sdk-diagnostics"] == "fetch-1; fetch-2"
        assert float(headers["x-ms-request-charge"]) == 4
        assert headers["x-ms-continuation"] == pages.continuation_token
    assert feed.calls[0][1] is feed.calls[1][1]
    if final_rows:
        assert feed.next_page(pages) == []
        assert pager.get_response_headers()["x-ms-cosmos-sdk-diagnostics"] == "fetch-3"
        assert float(pager.get_response_headers()["x-ms-request-charge"]) == 2
    else:
        with pytest.raises((StopIteration, StopAsyncIteration)):
            feed.next_page(pages)
        assert len(feed.calls) == 2
