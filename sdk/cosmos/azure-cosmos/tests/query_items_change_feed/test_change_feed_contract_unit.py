# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Offline tests for query_items_change_feed, with scripted pages and no account."""

import asyncio
import base64
from copy import deepcopy
import importlib.util
from concurrent.futures import Future
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, Mock

import pytest
from azure.core.exceptions import DecodeError, ServiceRequestError

from azure.cosmos import CosmosClient, exceptions
from azure.cosmos.aio import CosmosClient as AsyncCosmosClient
from _failover_test_gateway import failover_gateway
from azure.cosmos._backend.item_client import ItemOperationClient
from azure.cosmos._backend import item_client as item_client_module
from azure.cosmos._backend.partition_key_input import BindingPartitionKey as RequestPartitionKey
from azure.cosmos._diagnostic_logging import DiagnosticLogging
from azure.cosmos._helpers import _feed_paging
from azure.cosmos.aio._container import ContainerProxy as AsyncContainerProxy
from azure.cosmos.container import ContainerProxy
from azure.cosmos.partition_key import NonePartitionKeyValue, NullPartitionKeyValue, _Undefined

CHANGE = {"current": {"id": "a", "pk": "p1"}, "metadata": {"lsn": 42, "crts": 1700000000}}
LOWER_HALF = {"Range": {"min": "", "max": "7F", "isMinInclusive": True, "isMaxInclusive": False}}


@pytest.fixture(params=[False, True], ids=["sync", "async"])
def feed(request):
    """A container whose change-feed requests return the pages in ``feed.pages``.

    Each page is ``(status, rows)``. The fake service returns a continuation token
    "c1.<n>" with every page, where n is the number of pages read so far. Set
    ``feed.prefix`` to use another token prefix, and ``feed.etag_name`` to also return
    an ETag header with that name. Set ``feed.etag_pages`` to the page numbers n that
    should carry the ETag; by default every page does. When ``feed.resume_from_token`` is True, a new
    pager starts at the page its token names.
    """
    async_mode = request.param
    context = SimpleNamespace(calls=[], async_mode=async_mode, pages=[(200, [CHANGE]), (304, [])],
                              resume_from_token=False, prefix="c1.", etag_name=None, etag_pages=None)

    def page(handle, prepared, cursor, **options):
        context.calls.append((prepared, options))
        if context.resume_from_token and cursor.index == 0 and prepared.settings.query.continuation:
            cursor.index = int(prepared.settings.query.continuation.split(".")[1])
        status, rows = context.pages[cursor.index]
        scope = ("", "40") if _body(prepared).get("range_id") else ("", "FF")
        cursor.change_feed_ranges = lambda: (scope, scope)
        if hasattr(context, "ranges"):
            cursor.change_feed_ranges = lambda: (context.scope, context.ranges[cursor.index - 1])
        cursor.index += 1
        cursor.has_more = cursor.index < len(context.pages)
        headers = {"x-ms-continuation": f"{context.prefix}{cursor.index}", "x-ms-request-charge": "1"}
        headers["x-ms-activity-id"] = f"activity-{cursor.index}"
        if context.etag_name and (context.etag_pages is None or cursor.index in context.etag_pages):
            headers[context.etag_name] = f'"service-{cursor.index}"'
        body = b"" if status == 304 else json.dumps({"Documents": rows, "_count": len(rows)}).encode()
        return status, 0, headers, body, None

    driver = SimpleNamespace(
        _ItemFeedCursor=Mock(side_effect=lambda: SimpleNamespace(
            index=0, has_more=True, continuation_supported=True, can_retry_setup=False,
        )),
        _DriverTransportError=ConnectionError,
        _DriverResponseError=type("DriverResponseError", (Exception,), {}),
        fetch_page_with_cursor=Mock(side_effect=page),
        fetch_page_with_cursor_async=AsyncMock(side_effect=page),
    )
    backend = ItemOperationClient({})
    connection = SimpleNamespace(item_client=backend, default_headers={})
    handle = Future()
    handle.set_result(object())
    backend._acquire = Mock(return_value=(driver, handle))
    context.proxy = (AsyncContainerProxy if async_mode else ContainerProxy)(connection, "dbs/db", "orders")
    context.connection = connection
    context.driver = driver

    def pages(pager):
        async def run():
            return [[row async for row in page] async for page in pager.by_page()]
        if async_mode:
            return asyncio.run(run())
        return [list(page) for page in pager.by_page()]

    def page_iterator(pager, token=None):
        """Return the page iterator and a function that reads its next page."""
        iterator = pager.by_page(token)

        async def read_async():
            return [row async for row in await iterator.__anext__()]

        def read():
            return asyncio.run(read_async()) if async_mode else list(next(iterator))
        return iterator, read

    context.read_pages, context.page_iterator = pages, page_iterator
    return context


def test_change_feed_publishes_diagnostics_for_final_304_then_stops(feed):
    seen = []
    feed.connection._diagnostic_logging = DiagnosticLogging(None, seen.append)
    pager = feed.proxy.query_items_change_feed(start_time="Beginning")
    pages, read = feed.page_iterator(pager)
    assert not seen

    assert read() == [CHANGE]
    first, = seen
    assert pager.diagnostics is first
    assert first.status_code == 200
    assert first.activity_id == pager.get_response_headers()["x-ms-activity-id"] == "activity-1"
    first_token = pages.continuation_token
    assert first_token and first_token == pager.get_response_headers()["x-ms-continuation"]

    assert read() == []
    assert len(seen) == 2
    final = pager.diagnostics
    headers = pager.get_response_headers()
    assert final is seen[1] and final is not first
    assert final.status_code == 304
    assert final.activity_id == headers["x-ms-activity-id"] == "activity-2"
    assert pages.continuation_token and pages.continuation_token != first_token
    assert pages.continuation_token == headers["x-ms-continuation"]

    for _ in range(2):
        with pytest.raises(StopAsyncIteration if feed.async_mode else StopIteration):
            read()
    assert len(feed.calls) == len(seen) == 2
    assert pager.diagnostics is final
    assert pager.get_response_headers() == headers
    assert pages.continuation_token == headers["x-ms-continuation"]


def _body(prepared):
    return json.loads(prepared.body_bytes)


def test_pages_are_read_only_when_iterated(feed):
    pager = feed.proxy.query_items_change_feed(start_time="Beginning", session_capturing_disabled=True)
    assert feed.calls == []
    assert feed.read_pages(pager) == [[CHANGE], []]
    assert all(page.settings.session_capturing_disabled is True for page, _ in feed.calls)
    prepared, _ = feed.calls[0]
    assert prepared.op == "query_items_change_feed"
    assert prepared.settings.query.continuation is None
    assert prepared.partition_key == RequestPartitionKey("cross_partition")
    assert _body(prepared) == {"mode": "LatestVersion", "start": "Beginning", "feed_range": None}


def test_each_poll_returns_one_page_and_keeps_the_same_cursor(feed):
    feed.pages = [(304, []), (200, [CHANGE]), (304, []), (304, []), (304, [])]
    iterator, read = feed.page_iterator(feed.proxy.query_items_change_feed())
    assert read() == []
    assert iterator.continuation_token.endswith(".c1.1")
    assert len(feed.calls) == 1
    assert read() == [CHANGE]
    assert iterator.continuation_token.endswith(".c1.2")
    assert read() == []
    assert read() == []
    assert iterator.continuation_token.endswith(".c1.4")
    feed.driver._ItemFeedCursor.assert_called_once()
    assert len(feed.calls) == 4


def _collect(feed, pager):
    async def collect():
        return [row async for row in pager]
    return asyncio.run(collect()) if feed.async_mode else list(pager)


@pytest.mark.parametrize("retryable", [True, False])
def test_direct_iteration_after_setup_failure(feed, retryable):
    fetch = feed.driver.fetch_page_with_cursor_async if feed.async_mode else feed.driver.fetch_page_with_cursor
    original = fetch.side_effect

    def fail_once(handle, prepared, cursor, **options):
        cursor.can_retry_setup = retryable
        fetch.side_effect = original
        raise ServiceRequestError("Setup failed")

    fetch.side_effect = fail_once
    pager = feed.proxy.query_items_change_feed(start_time="Beginning")
    with pytest.raises(ServiceRequestError, match="Setup failed"):
        _collect(feed, pager)
    fetch.assert_called_once()

    if retryable:
        assert _collect(feed, pager) == [CHANGE]
    else:
        with pytest.raises(RuntimeError, match="Change feed pager failed"):
            _collect(feed, pager)
        fetch.assert_called_once()
    feed.driver._ItemFeedCursor.assert_called_once()


def test_direct_iteration_does_not_hide_a_failed_second_page(feed):
    feed.pages = [(200, [CHANGE]), (503, []), (304, [])]
    pager = feed.proxy.query_items_change_feed(start_time="Beginning")
    assert (asyncio.run(pager.__anext__()) if feed.async_mode else next(pager)) == CHANGE
    with pytest.raises(exceptions.CosmosHttpResponseError):
        _collect(feed, pager)
    with pytest.raises(RuntimeError, match="Start a new change feed"):
        _collect(feed, pager)
    assert len(feed.calls) == 2


def test_direct_iteration_stops_after_a_complete_empty_round(feed):
    feed.pages = [(200, [CHANGE]), (304, []), (200, [CHANGE])]
    pager = feed.proxy.query_items_change_feed()

    assert _collect(feed, pager) == [CHANGE]
    assert _collect(feed, pager) == []
    assert len(feed.calls) == 2
    assert pager.get_response_headers()["x-ms-continuation"].endswith(".c1.2")


@pytest.mark.parametrize("start, pages", [
    # The second range has a change, but its first page is empty.
    (datetime(2024, 1, 2, tzinfo=timezone.utc),
     [(304, []), (200, []), (304, []), (200, [CHANGE]), (304, []), (304, [])]),
    # The first range has no changes at first, then an empty page, then a change.
    ("Beginning",
     [(304, []), (200, []), (200, []), (304, []), (200, [CHANGE]), (304, []), (304, [])]),
], ids=["empty_page_first", "empty_page_after_no_changes"])
def test_direct_iteration_continues_after_an_empty_page_with_status_200(feed, start, pages):
    """Only status 304 means a range has no more changes. A 200 page can be empty while changes remain."""
    feed.pages = pages + [(200, [{"current": {"id": "unexpected"}}])]
    feed.scope, feed.ranges = ("", "FF"), [("", "80"), ("80", "FF")] * 4
    assert _collect(feed, feed.proxy.query_items_change_feed(start_time=start)) == [CHANGE]
    assert len(feed.calls) == len(pages)


def test_direct_iteration_fails_when_the_range_it_read_is_unknown(feed):
    """Iteration must raise an error, not end as if every range had been read."""
    feed.pages = [(304, []), (200, [CHANGE])]
    feed.scope, feed.ranges = ("", "FF"), [None, None]
    pager = feed.proxy.query_items_change_feed(start_time="Beginning")

    with pytest.raises(RuntimeError, match="Cannot determine which range"):
        _collect(feed, pager)
    assert len(feed.calls) == 1


@pytest.mark.asyncio
@pytest.mark.parametrize("asynchronous", [False, True], ids=["sync", "async"])
@pytest.mark.parametrize("pages_read, subranges, pending_etag", [
    (2, [("", "80"), ("80", "FF")], '"2"'),
    (3, [("80", "FF"), ("", "80")], '"1"'),
], ids=["resume_at_first", "resume_at_second"])
async def test_direct_iteration_resumes_both_subranges_after_merge(
        asynchronous, pages_read, subranges, pending_etag):
    """The subrange read first has no changes. Iteration must still find the change in the other one."""
    ranges = [{"id": "1", "minInclusive": "", "maxExclusive": "80"},
              {"id": "2", "minInclusive": "80", "maxExclusive": "FF"}]
    polls = []
    range_id = "x-ms-documentdb-partitionkeyrangeid"

    def reply(operation, headers):
        physical = headers[range_id]
        response = {range_id: physical, "ETag": f'"{physical}"'}
        if physical == "3":
            polls.append((headers.get("x-ms-start-epk"), headers.get("x-ms-end-epk")))
            if polls[-1] == subranges[1] and headers.get("If-None-Match") == pending_etag:
                return 200, {"Documents": [{"id": "pending"}], "_count": 1}, response
        return 304, b"", response

    def changes(client, **kwargs):
        return client.get_database_client("db").get_container_client("coll").query_items_change_feed(**kwargs)

    with failover_gateway(200, regions=("East US",), partition_ranges=ranges, data_reply=reply) as (options, _, _):
        with CosmosClient(**options) as client:
            pages = changes(client, start_time="Beginning").by_page()
            for _ in range(pages_read):
                assert list(next(pages)) == []
            token = pages.continuation_token

        ranges[:] = [{"id": "3", "minInclusive": "", "maxExclusive": "FF", "parents": ["1", "2"]}]
        if asynchronous:
            async with AsyncCosmosClient(**options) as client:
                rows = [row async for row in changes(client, continuation=token)]
        else:
            with CosmosClient(**options) as client:
                rows = list(changes(client, continuation=token))

    assert rows == [{"current": {"id": "pending"}}]
    assert polls == subranges * 2


@pytest.mark.asyncio
@pytest.mark.parametrize("asynchronous", [False, True], ids=["sync", "async"])
@pytest.mark.parametrize("other_status", [None, 304, 200], ids=["one_range", "caught_up_range", "same_etag"])
async def test_direct_iteration_stops_at_a_stalled_range_and_can_resume(asynchronous, other_status):
    ranges = [{"id": "1", "minInclusive": "", "maxExclusive": "FF"}]
    if other_status is not None:
        ranges[0]["maxExclusive"] = "80"
        ranges.append({"id": "2", "minInclusive": "80", "maxExclusive": "FF"})
    range_id = "x-ms-documentdb-partitionkeyrangeid"
    polls = []
    resuming = False

    def reply(operation, headers):
        physical = headers[range_id]
        polls.append((physical, headers.get("If-None-Match")))
        response = {range_id: physical, "ETag": '"1"'}
        if len(polls) > 8 or (physical == "2" and (resuming or other_status == 304)):
            return 304, b"", response
        rows = [{"id": "pending"}] if resuming else []
        return 200, {"Documents": rows, "_count": len(rows)}, response

    async def read(pager):
        return await pager.__anext__() if asynchronous else next(pager, None)

    async def exercise(client):
        nonlocal resuming
        container = client.get_database_client("db").get_container_client("coll")
        pager = container.query_items_change_feed(start_time="Beginning")
        with pytest.raises(DecodeError, match="no progress") as caught:
            await read(pager)
        expected = ["1"] * 3 if other_status is None else ["1", "2", "1", "2", "1"]
        assert [physical for physical, _ in polls] == expected
        token = caught.value.continuation_token
        assert token and token == pager.get_response_headers()["x-ms-continuation"]
        with pytest.raises(RuntimeError, match="Start a new change feed"):
            await read(pager)
        resuming = True
        assert await read(container.query_items_change_feed(continuation=token)) == {"current": {"id": "pending"}}
        assert polls[-1] == ("1", '"1"')

    with failover_gateway(200, regions=("East US",), partition_ranges=ranges, data_reply=reply) as (options, _, _):
        if asynchronous:
            async with AsyncCosmosClient(**options) as client:
                await exercise(client)
        else:
            with CosmosClient(**options) as client:
                await exercise(client)


def test_direct_iteration_allows_advancing_empty_pages(feed):
    feed.etag_name = "ETag"
    feed.pages = [(200, [])] * 6 + [(200, [CHANGE]), (304, [])]
    assert _collect(feed, feed.proxy.query_items_change_feed(start_time="Beginning")) == [CHANGE]


def test_each_change_feed_page_reads_only_one_range():
    """A page that combined ranges could hide an empty 200 page behind another range's 304."""
    ranges = [{"id": "1", "minInclusive": "", "maxExclusive": "80"},
              {"id": "2", "minInclusive": "80", "maxExclusive": "FF"}]
    range_id = "x-ms-documentdb-partitionkeyrangeid"
    polls = []

    def reply(operation, headers):
        polls.append(headers[range_id])
        response = {range_id: headers[range_id], "ETag": '"now"'}
        if headers[range_id] == "1":
            return 200, {"Documents": [], "_count": 0}, response
        return 304, b"", response

    with failover_gateway(200, regions=("East US",), partition_ranges=ranges, data_reply=reply) as (options, _, _):
        with CosmosClient(**options) as client:
            container = client.get_database_client("db").get_container_client("coll")
            pages = container.query_items_change_feed(start_time="Beginning").by_page()
            for count in range(1, 7):
                assert list(next(pages)) == []
                assert polls == (["1", "2"] * 3)[:count]


@pytest.mark.asyncio
@pytest.mark.parametrize("asynchronous", [False, True], ids=["sync", "async"])
async def test_direct_iteration_resumes_older_token_from_its_saved_position(asynchronous):
    """An older token keeps the next position in another field. Resuming must still read every range."""
    ranges = [{"id": "1", "minInclusive": "", "maxExclusive": "80"},
              {"id": "2", "minInclusive": "80", "maxExclusive": "FF"}]
    range_id = "x-ms-documentdb-partitionkeyrangeid"
    polls = []

    def reply(operation, headers):
        polls.append(headers[range_id])
        response = {range_id: headers[range_id], "ETag": '"now"'}
        if polls == ["1", "2", "1"]:
            return 200, {"Documents": [{"id": "pending"}], "_count": 1}, response
        return 304, b"", response

    def changes(client, **kwargs):
        return client.get_database_client("db").get_container_client("coll").query_items_change_feed(**kwargs)

    with failover_gateway(200, regions=("East US",), partition_ranges=ranges, data_reply=reply) as (options, _, _):
        with CosmosClient(**options) as client:
            pages = changes(client, start_time="Beginning").by_page()
            assert list(next(pages)) == []
            prefix, saved = pages.continuation_token.split("c2.")
        state = json.loads(base64.urlsafe_b64decode(saved + "=" * (-len(saved) % 4)))
        state["cfn"] = state["root"].pop("next_poll_min_epk")
        assert state["cfn"] == "80"
        token = prefix + "c2." + base64.urlsafe_b64encode(json.dumps(state).encode()).decode().rstrip("=")

        if asynchronous:
            async with AsyncCosmosClient(**options) as client:
                rows = [row async for row in changes(client, continuation=token)]
        else:
            with CosmosClient(**options) as client:
                rows = list(changes(client, continuation=token))

    assert rows == [{"current": {"id": "pending"}}]


@pytest.mark.parametrize("boundary, scope, etag, expected", [
    ("80", None, None, ["1", "2"]),
    ("80", ("8000", "FF"), '"now"', ["2"]),
    ("80", ("", "8000"), '"now"', ["1"]),
    ("8000", ("80", "FF"), '"now"', ["2"]),
], ids=["no_etag", "padded_start", "padded_end", "padded_partition"])
def test_direct_iteration_polls_each_empty_range_once(boundary, scope, etag, expected):
    """Iteration ends when the reply has no ETag or a range boundary has extra trailing zeros."""
    ranges = [{"id": "1", "minInclusive": "", "maxExclusive": boundary},
              {"id": "2", "minInclusive": boundary, "maxExclusive": "FF"}]
    range_id = "x-ms-documentdb-partitionkeyrangeid"
    polls = []

    def reply(operation, headers):
        polls.append(headers[range_id])
        response = {range_id: headers[range_id], **({"ETag": etag} if etag else {})}
        if len(polls) > len(expected):
            return 200, {"Documents": [{"id": "unexpected"}], "_count": 1}, response
        return 304, b"", response

    options = {"start_time": "Beginning"}
    if scope:
        options["feed_range"] = {"Range": {"min": scope[0], "max": scope[1],
                                           "isMinInclusive": True, "isMaxInclusive": False}}
    with failover_gateway(200, regions=("East US",), partition_ranges=ranges, data_reply=reply) as (settings, _, _):
        with CosmosClient(**settings) as client:
            container = client.get_database_client("db").get_container_client("coll")
            assert next(iter(container.query_items_change_feed(**options)), None) is None
    assert polls == expected


def test_direct_iteration_covers_split_ranges_since_last_change(feed):
    feed.scope = ("10", "70")
    feed.ranges = [("", "40"), ("40", "80"), ("", "20"), ("40", "80"), ("40", "80"), ("20", "40")]
    feed.pages = [(304, []), (200, [CHANGE]), (304, []), (304, []), (304, []), (304, []), (200, [CHANGE])]
    pager = feed.proxy.query_items_change_feed(feed_range={"Range": {"min": "10", "max": "70"}})
    assert _collect(feed, pager) == [CHANGE]
    assert len(feed.calls) == 6


@pytest.mark.parametrize("start,expected", [
    ("Now", []), ("Beginning", []), (datetime(2024, 1, 2, tzinfo=timezone.utc), [CHANGE]),
])
def test_only_a_fresh_timestamp_read_retries_the_first_empty_poll(feed, start, expected):
    feed.pages = [(304, []), (200, [CHANGE]), (304, []), (200, [CHANGE])]
    assert _collect(feed, feed.proxy.query_items_change_feed(start_time=start)) == expected
    assert len(feed.calls) == (3 if expected else 1)


@pytest.mark.parametrize("limit, expected", [(None, None), (0, None), (250, 250)])
def test_change_feed_fan_out_is_a_driver_option_not_a_checkpoint_setting(feed, limit, expected):
    iterator, read = feed.page_iterator(feed.proxy.query_items_change_feed(max_fan_out=limit))
    assert read() == [CHANGE]
    assert feed.calls[0][0].max_fan_out == expected
    assert iterator.continuation_token.endswith(".c1.1")


@pytest.mark.parametrize("limit, error", [(True, TypeError), (-1, ValueError), (2**32, ValueError)])
def test_invalid_change_feed_fan_out_is_rejected_before_reading(feed, limit, error):
    with pytest.raises(error, match="max_fan_out"):
        feed.proxy.query_items_change_feed(max_fan_out=limit)
    assert not feed.calls


def test_range_id_checkpoint_resumes_with_explicit_bounds_after_split(feed):
    with pytest.warns(DeprecationWarning):
        iterator, read = feed.page_iterator(feed.proxy.query_items_change_feed(partition_key_range_id="0"))
    assert read() == [CHANGE]
    feed.pages = [(304, []), (200, [CHANGE]), (304, []), (304, [])]
    pager = feed.proxy.query_items_change_feed(continuation=iterator.continuation_token,
                                               feed_range={"Range": {"min": "", "max": "40"}})
    assert feed.read_pages(pager) == [[], [CHANGE], [], []]
    assert _body(feed.calls[1][0])["feed_range"] == ["", "40"]
    assert "range_id" not in _body(feed.calls[1][0])


def test_no_new_changes_returns_an_empty_page_with_checkpoint(feed):
    feed.pages = [(304, [])]
    pager = feed.proxy.query_items_change_feed()
    assert feed.read_pages(pager) == [[]]
    token = pager.get_response_headers()["x-ms-continuation"]
    assert token.endswith(".c1.1")
    assert len(feed.calls) == 1


@pytest.mark.parametrize("source", ["keyword", "by_page"])
def test_scoped_checkpoint_restores_key_and_mode(feed, source):
    first = feed.proxy.query_items_change_feed(partition_key="a", mode="AllVersionsAndDeletes")
    iterator, read = feed.page_iterator(first)
    read()
    token = iterator.continuation_token
    feed.calls.clear()
    kwargs = {"continuation": token} if source == "keyword" else {}
    pager = feed.proxy.query_items_change_feed(**kwargs)
    iterator, read = feed.page_iterator(pager, token if source == "by_page" else None)
    assert iterator.continuation_token == token
    assert read() == [CHANGE]
    prepared = feed.calls[0][0]
    assert prepared.settings.query.continuation == "c1.1"
    assert prepared.partition_key == RequestPartitionKey("components", ("a",))
    assert _body(prepared)["mode"] == "AllVersionsAndDeletes"


@pytest.mark.parametrize("original,conflict", [
    ({"partition_key": "a"}, {"partition_key": "b"}),
    ({"partition_key": False}, {"partition_key": 0}),
    ({"partition_key": ["a", NonePartitionKeyValue]}, {"partition_key": ["a", None]}),
    ({"partition_key": None}, {"feed_range": LOWER_HALF}),
    ({"feed_range": LOWER_HALF}, {"feed_range": {"Range": {"min": "7F", "max": "FF"}}}),
    ({}, {"partition_key": None}),
    ({"mode": "AllVersionsAndDeletes"}, {"mode": "LatestVersion"}),
])
def test_resume_rejects_conflicting_scope_before_dispatch(feed, original, conflict):
    iterator, read = feed.page_iterator(feed.proxy.query_items_change_feed(**original))
    read()
    token = iterator.continuation_token
    with pytest.raises(ValueError, match="scope|mode"):
        feed.proxy.query_items_change_feed(continuation=token, **conflict)
    with pytest.raises(ValueError, match="scope|mode"):
        feed.proxy.query_items_change_feed(**conflict).by_page(token)
    assert len(feed.calls) == 1


def test_continuation_token_uses_explicit_resume_settings(feed):
    pager = feed.proxy.query_items_change_feed(partition_key="p1", start_time="Beginning")
    iterator, read = feed.page_iterator(pager)
    assert read() == [CHANGE]
    token = iterator.continuation_token
    assert token.endswith(".c1.1")
    feed.calls.clear()
    feed.pages = [(304, [])]
    resumed = feed.proxy.query_items_change_feed(continuation=token, partition_key="p1")
    feed.read_pages(resumed)
    prepared, _ = feed.calls[0]
    assert prepared.settings.query.continuation == "c1.1"
    assert prepared.partition_key == RequestPartitionKey("components", ("p1",))
    assert _body(prepared)["start"] == "Now"


@pytest.mark.parametrize("token,error", [
    ("", ValueError), (42, TypeError), ("c2.raw", ValueError), ("cf2.!.c1.1", ValueError),
    ("cf2.e30=.c1.1", ValueError),
])
def test_invalid_continuation_tokens_fail_before_any_request(feed, token, error):
    with pytest.raises(error, match="continuation"):
        feed.proxy.query_items_change_feed(continuation=token)
    with pytest.raises(error, match="continuation"):
        feed.proxy.query_items_change_feed().by_page(continuation_token=token)
    assert feed.calls == []


def test_resume_does_not_ignore_invalid_settings(feed):
    with pytest.raises(ValueError, match="mode"):
        feed.proxy.query_items_change_feed(continuation="c2.1", mode="invalid")
    assert not feed.calls


def test_start_time_returns_empty_first_page_without_an_extra_request(feed):
    feed.pages = [(200, []), (200, [CHANGE]), (304, [])]
    start = datetime(2024, 1, 2, 3, 4, 5, tzinfo=timezone.utc)
    pager = feed.proxy.query_items_change_feed(start_time=start)
    _, read = feed.page_iterator(pager)
    assert read() == []
    assert len(feed.calls) == 1
    assert read() == [CHANGE]
    assert len(feed.calls) == 2
    assert _body(feed.calls[0][0])["start"] == "2024-01-02T03:04:05+00:00"


def test_next_page_does_not_keep_the_etag_of_the_empty_page(feed):
    feed.pages = [(200, []), (200, [CHANGE]), (304, [])]
    feed.etag_name, feed.etag_pages = "etag", {1}
    pager = feed.proxy.query_items_change_feed(start_time=datetime(2024, 1, 2, tzinfo=timezone.utc))
    iterator, read = feed.page_iterator(pager)
    assert read() == []
    assert pager.get_response_headers()["etag"] == '"service-1"'
    assert read() == [CHANGE]
    assert len(feed.calls) == 2
    headers = {key.lower(): value for key, value in pager.get_response_headers().items()}
    assert "etag" not in headers
    assert headers["x-ms-continuation"] == iterator.continuation_token
    assert float(headers["x-ms-request-charge"]) == 1


def test_all_versions_and_deletes_returns_change_records(feed):
    record = {"current": CHANGE["current"], "metadata": {"operationType": "create"}}
    feed.pages = [(200, [record]), (304, [])]
    pager = feed.proxy.query_items_change_feed(mode="AllVersionsAndDeletes")
    assert feed.read_pages(pager) == [[record], []]
    assert _body(feed.calls[0][0])["mode"] == "AllVersionsAndDeletes"


@pytest.mark.parametrize("kwargs,error,message", [
    ({"mode": "Incremental"}, ValueError, "mode must be"),
    ({"mode": 1}, TypeError, "mode must be"),
    ({"start_time": "Yesterday"}, ValueError, "start_time must be"),
    ({"start_time": 5}, TypeError, "start_time must be"),
    ({"start_time": 1.2}, TypeError, "start_time must be"),
    ({"is_start_from_beginning": True, "start_time": "Now"}, ValueError, "exclusive"),
    ({"partition_key": "p1", "partition_key_range_id": "0"}, ValueError, "exclusive"),
    ({"mode": "AllVersionsAndDeletes", "start_time": "Beginning"}, ValueError, "must start from 'Now'"),
    ({"mode": "AllVersionsAndDeletes", "start_time": datetime(2024, 1, 2, 9, tzinfo=timezone.utc)},
     ValueError, "must start from 'Now'"),
    ({"partition_key": [1, 2, 3, 4]}, ValueError, "one to three"),
    ({"max_item_count": 0}, ValueError, None),
])
@pytest.mark.filterwarnings("ignore::DeprecationWarning")
def test_invalid_settings_fail_before_any_request(feed, kwargs, error, message):
    with pytest.raises(error, match=message):
        feed.proxy.query_items_change_feed(**kwargs)
    assert feed.calls == []


@pytest.mark.parametrize("name", ["retry_total", "no_response", "stream", "max_integrated_cache_staleness_in_ms"])
def test_unsupported_options_are_rejected(feed, name):
    with pytest.raises(TypeError, match=name):
        feed.proxy.query_items_change_feed(**{name: 1})
    assert feed.calls == []


def test_positional_arguments_are_rejected(feed):
    with pytest.raises(TypeError, match="positional argument"):
        feed.proxy.query_items_change_feed("p1")


@pytest.mark.parametrize("name,replacement", [
    ("partition_key_range_id", "feed_range"), ("is_start_from_beginning", "start_time"),
])
def test_deprecated_keywords_warn_at_the_caller(feed, name, replacement):
    with pytest.warns(DeprecationWarning, match=f"use '{replacement}'") as caught:
        feed.proxy.query_items_change_feed(**{name: "0" if name == "partition_key_range_id" else True})
    assert caught[0].filename == __file__


@pytest.fixture
def page_clock(monkeypatch):
    clock = SimpleNamespace(now=1000.0)
    clock.monotonic = lambda: clock.now
    monkeypatch.setattr(_feed_paging, "time", clock)
    monkeypatch.setattr(item_client_module, "time", clock)
    return clock


@pytest.mark.usefixtures("page_clock")
@pytest.mark.parametrize("kwargs,limit", [
    ({"timeout": 5}, 5),
])
def test_time_limit_comes_from_the_keyword(feed, kwargs, limit):
    feed.pages = [(304, [])]
    feed.read_pages(feed.proxy.query_items_change_feed(**kwargs))
    sent = feed.calls[0][0].settings.timeout_seconds
    assert sent == limit


@pytest.mark.usefixtures("page_clock")
def test_short_timeout_is_kept(feed):
    """A fraction of a second is used as given."""
    feed.pages = [(304, [])]
    feed.read_pages(feed.proxy.query_items_change_feed(timeout=0.25))
    assert feed.calls[0][0].settings.timeout_seconds == 0.25


@pytest.mark.usefixtures("page_clock")
def test_timeout_none_uses_the_client_default(feed):
    feed.connection.item_client._default_timeout = 17
    feed.pages = [(304, [])]
    feed.read_pages(feed.proxy.query_items_change_feed(timeout=None))
    sent = feed.calls[0][0].settings.timeout_seconds
    assert sent == 17


def test_time_limit_applies_to_each_page(feed, page_clock):
    feed.pages = [(200, [CHANGE]), (200, [CHANGE]), (304, [])]
    pager = feed.proxy.query_items_change_feed(timeout=5)
    iterator, read = feed.page_iterator(pager)
    for _ in feed.pages:
        read()
        page_clock.now += 60
    assert [prepared.settings.timeout_seconds for prepared, _ in feed.calls] == [5, 5, 5]


@pytest.mark.parametrize("mode", ["LatestVersion", "AllVersionsAndDeletes"])
def test_plain_documents_keep_their_own_change_fields(feed, mode):
    documents = [{"id": "a"}, {"id": "b", "current": 2, "metadata": {"tag": "order"}, "previous": 1}]
    feed.pages = [(200, documents), (304, [])]
    pager = feed.proxy.query_items_change_feed(mode=mode)
    assert feed.read_pages(pager) == [[{"current": doc} for doc in documents], []]


def test_latest_version_page_without_current_item_fails(feed):
    feed.pages = [(200, [{"metadata": {"lsn": 42}}])]
    with pytest.raises(ValueError, match="valid latest version"):
        feed.read_pages(feed.proxy.query_items_change_feed())


def test_page_headers_get_the_resumable_token(feed):
    pager = feed.proxy.query_items_change_feed()
    iterator, read = feed.page_iterator(pager)
    assert read() == [CHANGE]
    headers = pager.get_response_headers()
    assert headers["x-ms-continuation"].endswith(".c1.1")
    assert headers["x-ms-continuation"] == iterator.continuation_token
    assert float(headers["x-ms-request-charge"]) == 1
    assert not hasattr(feed.connection, "last_response_headers")


@pytest.mark.parametrize("kwargs,saved", [
    ({"feed_range": LOWER_HALF}, {"partition_key": None, "feed_range": ["", "7F"]}),
    ({"feed_range": {"Range": {"min": "af", "max": "B0"}}}, {"partition_key": None, "feed_range": ["AF", "B0"]}),
    ({"partition_key": ["tenant", 1]}, {"partition_key": ["tenant", 1], "feed_range": None}),
])
def test_feed_range_and_hierarchical_key_are_supplied_on_resume(feed, kwargs, saved):
    pager = feed.proxy.query_items_change_feed(start_time="Beginning", **kwargs)
    iterator, read = feed.page_iterator(pager)
    read()
    assert iterator.continuation_token.endswith(".c1.1")

    feed.calls.clear()
    feed.pages = [(304, [])]
    feed.read_pages(feed.proxy.query_items_change_feed(continuation=iterator.continuation_token, **kwargs))
    prepared, _ = feed.calls[0]
    assert _body(prepared)["feed_range"] == saved["feed_range"]
    expected_key = saved["partition_key"]
    assert prepared.partition_key == (RequestPartitionKey("cross_partition") if expected_key is None
                                      else RequestPartitionKey("components", tuple(expected_key)))


@pytest.mark.parametrize("feed_range,error,message", [
    ("abc", TypeError, "feed-range dictionary"),
    ({"x": 1}, ValueError, "requires a Range"),
    ({"Range": 1}, TypeError, "must be a dictionary"),
])
def test_invalid_feed_range_fails_before_any_request(feed, feed_range, error, message):
    with pytest.raises(error, match=message):
        feed.proxy.query_items_change_feed(feed_range=feed_range)
    assert feed.calls == []


def test_custom_headers_are_sent_but_not_saved_in_the_token(feed):
    feed.connection.item_client._config["headers"] = {"x-client": "2"}
    pager = feed.proxy.query_items_change_feed(initial_headers={"x-custom": "1"})
    iterator, read = feed.page_iterator(pager)
    read()
    assert feed.calls[0][0].headers == {"x-client": "2", "x-custom": "1"}
    assert iterator.continuation_token.endswith(".c1.1")


def test_malformed_change_feed_page_does_not_advance_checkpoint(feed):
    iterator, read = feed.page_iterator(feed.proxy.query_items_change_feed(start_time="Beginning"))
    read()
    token = iterator.continuation_token
    assert token
    fetch = feed.driver.fetch_page_with_cursor_async if feed.async_mode else feed.driver.fetch_page_with_cursor
    fetch.side_effect = [(200, 0, {"x-ms-continuation": "c1.2"}, b'{"Documents":', None)]
    with pytest.raises(DecodeError) as caught:
        read()
    assert caught.value.response.body() == b'{"Documents":'
    assert iterator.continuation_token == token


def test_failed_page_keeps_the_last_token_and_the_pager_stops(feed):
    feed.pages = [(200, [CHANGE]), (503, []), (304, [])]
    pager = feed.proxy.query_items_change_feed(start_time="Beginning")
    iterator, read = feed.page_iterator(pager)
    read()
    token = iterator.continuation_token
    with pytest.raises(exceptions.CosmosHttpResponseError) as error:
        read()
    assert error.value.status_code == 503
    assert iterator.continuation_token == token
    with pytest.raises(RuntimeError, match="Start a new change feed"):
        read()
    assert len(feed.calls) == 2


def test_delete_records_are_returned_unchanged(feed):
    record = {"metadata": {"operationType": "delete"}, "previous": {"id": "a", "pk": "p1"}}
    feed.pages = [(200, [record]), (304, [])]
    pager = feed.proxy.query_items_change_feed(mode="AllVersionsAndDeletes")
    assert feed.read_pages(pager) == [[record], []]


@pytest.mark.parametrize("feed", [True], ids=["async"], indirect=True)
def test_async_cancellation_and_concurrent_use_keep_the_last_token(feed):
    async def run():
        pages = feed.proxy.query_items_change_feed(start_time="Beginning").by_page()
        await pages.__anext__()
        token = pages.continuation_token
        started, cancelled = asyncio.Event(), asyncio.Event()

        async def blocked(*args, **kwargs):
            started.set()
            try:
                await asyncio.Event().wait()
            finally:
                cancelled.set()

        feed.driver.fetch_page_with_cursor_async = AsyncMock(side_effect=blocked)
        pending = asyncio.create_task(pages.__anext__())
        await asyncio.wait_for(started.wait(), timeout=5)
        assert pages.continuation_token == token
        with pytest.raises(RuntimeError, match="Concurrent"):
            await pages.__anext__()
        pending.cancel()
        with pytest.raises(asyncio.CancelledError):
            await pending
        assert cancelled.is_set()
        assert pages.continuation_token == token
        with pytest.raises(RuntimeError, match="Start a new change feed"):
            await pages.__anext__()

    asyncio.run(run())


def _load_change_feed_sample(async_mode, monkeypatch):
    name = "change_feed_management_async" if async_mode else "change_feed_management"
    path = Path(__file__).resolve().parents[2] / "samples" / f"{name}.py"
    settings = {"host": "https://localhost", "master_key": "key", "database_id": "db", "container_id": "orders"}
    monkeypatch.setitem(sys.modules, "config", SimpleNamespace(settings=settings))
    spec = importlib.util.spec_from_file_location(f"sample_{name}", path)
    sample = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(sample)
    return sample


@pytest.mark.parametrize("scenario", [
    "read_change_feed_with_continuation",
    "read_change_feed_with_all_versions_and_delete_mode",
    "read_change_feed_with_all_versions_and_delete_mode_with_partition_key",
])
def test_change_feed_samples_resume_where_the_last_read_stopped(feed, scenario, monkeypatch):
    sample = _load_change_feed_sample(feed.async_mode, monkeypatch)
    all_versions = scenario != "read_change_feed_with_continuation"
    created = {"current": {"id": "created"}, "metadata": {"operationType": "create"}}
    deleted = {"current": {"id": "deleted"}, "metadata": {"operationType": "delete"}}
    rows = [[], [created], [], [deleted], []] if all_versions else [[{"current": {"id": "old"}}], [], [created], []]
    feed.pages = [(200, page) if page else (304, []) for page in rows]
    feed.resume_from_token = True
    mock = AsyncMock if feed.async_mode else MagicMock
    monkeypatch.setattr(sample, "create_items", mock())
    monkeypatch.setattr(sample, "clean_up", mock())
    printed = []
    monkeypatch.setattr(sample, "print", printed.append, raising=False)
    query = feed.proxy.query_items_change_feed
    requests, pagers = [], []

    def observe(**kwargs):
        requests.append(kwargs)
        pagers.append(query(**kwargs))
        return pagers[-1]

    monkeypatch.setattr(feed.proxy, "query_items_change_feed", observe)
    result = getattr(sample, scenario)(feed.proxy)
    if feed.async_mode:
        asyncio.run(result)

    for index in range(1, len(requests)):
        assert requests[index]["continuation"] == pagers[index - 1].get_response_headers()["x-ms-continuation"]
        assert requests[index].get("partition_key") == requests[0].get("partition_key")
        assert requests[index].get("mode") == requests[0].get("mode")
    documents = [value for value in printed if isinstance(value, dict)]
    assert documents == ([created, deleted] if all_versions else [{"current": {"id": "old"}}, created])
    assert len(feed.calls) == len(rows)
    if all_versions:
        sample.clean_up.assert_called_once_with(feed.proxy)


def _read_one_page(feed, pager):
    return feed.page_iterator(pager)[1]()


def _key_text(prepared):
    # The text form keeps False, 0 and None apart, which == on the values does not.
    return repr(prepared.partition_key.values)


_POINTS = {
    "11622DAA78F835834610ABE56EFF5CB5": ["11622DAA78F835834610ABE56EFF5CB5", "11622DAA78F835834610ABE56EFF5CB6"],
    "00FF": ["00FF", "0100"],
}


@pytest.mark.parametrize("low,high,expected", [
    ("2928", "2928", ["2928", "2929"]),
    ("292800", "2928", ["292800", "292801"]),
])
def test_change_feed_resumes_point_range_in_either_form(feed, low, high, expected):
    """A one-key range keeps the same request range whether its ends are equal or the end is excluded."""
    point = {"Range": {"min": low, "max": high, "isMinInclusive": True, "isMaxInclusive": False}}
    iterator, read = feed.page_iterator(feed.proxy.query_items_change_feed(feed_range=point))
    read()
    point = {"Range": {"min": low, "max": low, "isMinInclusive": True, "isMaxInclusive": True}}
    _read_one_page(feed, feed.proxy.query_items_change_feed(
        feed_range=point, continuation=iterator.continuation_token,
    ))
    assert [_body(prepared)["feed_range"] for prepared, _ in feed.calls] == [expected] * 2


@pytest.mark.parametrize("mode", ["LatestVersion", "AllVersionsAndDeletes"])
@pytest.mark.parametrize("point", sorted(_POINTS))
@pytest.mark.parametrize("by_page", [False, True])
def test_feed_range_for_one_partition_key_resumes_with_the_same_range(feed, mode, point, by_page):
    reply = {"Range": {"min": point, "max": point, "isMinInclusive": True, "isMaxInclusive": True}}
    result = (200, 0, {}, json.dumps(reply).encode(), None)
    lookup = AsyncMock(return_value=result) if feed.async_mode else Mock(return_value=result)
    setattr(feed.driver, "feed_range_from_partition_key" + ("_async" if feed.async_mode else ""), lookup)
    feed_range = feed.proxy.feed_range_from_partition_key("customer-501")
    if feed.async_mode:
        feed_range = asyncio.run(feed_range)
    original = deepcopy(feed_range)
    iterator, read = feed.page_iterator(feed.proxy.query_items_change_feed(feed_range=feed_range, mode=mode))
    read()
    token = iterator.continuation_token
    pager = feed.proxy.query_items_change_feed(mode=mode, feed_range=feed_range, continuation=None if by_page else token)
    feed.page_iterator(pager, token if by_page else None)[1]()
    assert feed.calls[-1][0].settings.query.continuation == "c1.1"
    assert [_body(prepared)["feed_range"] for prepared, _ in feed.calls] == [_POINTS[point]] * 2
    assert feed_range == original
    lookup.assert_called_once()


@pytest.mark.parametrize("mode", ["LatestVersion", "AllVersionsAndDeletes"])
@pytest.mark.parametrize("key,values", [
    (None, (None,)), (False, (False,)), (0, (0,)), ("", ("",)),
    (["a", 0, None], ("a", 0, None)), (NonePartitionKeyValue, (Ellipsis,)),
    (["a", NonePartitionKeyValue], ("a", Ellipsis)),
    (["a", _Undefined()], ("a", Ellipsis)),
    (["a", NullPartitionKeyValue], ("a", None)),
    ((NonePartitionKeyValue, "a", NullPartitionKeyValue), (Ellipsis, "a", None)),
])
def test_partition_key_resumes_in_both_modes(feed, mode, key, values):
    iterator, read = feed.page_iterator(feed.proxy.query_items_change_feed(mode=mode, partition_key=key))
    read()
    _read_one_page(feed, feed.proxy.query_items_change_feed(
        continuation=iterator.continuation_token, mode=mode, partition_key=key,
    ))
    first, resumed = (prepared for prepared, _ in feed.calls)
    assert _body(resumed) == {"mode": mode, "start": "Now", "feed_range": None}
    assert resumed.partition_key.kind == "components"
    assert _key_text(resumed) == repr(values)
    assert _key_text(resumed) == _key_text(first)


def test_partition_key_in_the_options_is_used_again_on_resume(feed):
    options = {"partition_key": ["customer-17", 0]}
    iterator, read = feed.page_iterator(feed.proxy.query_items_change_feed(**options))
    read()
    _read_one_page(feed, feed.proxy.query_items_change_feed(continuation=iterator.continuation_token, **options))
    assert [_key_text(prepared) for prepared, _ in feed.calls] == ["('customer-17', 0)"] * 2
    assert options == {"partition_key": ["customer-17", 0]}


@pytest.mark.parametrize("prefix", ["c1.", "c2."])
@pytest.mark.parametrize("etag_name", ["etag", "ETag", None])
def test_caught_up_page_keeps_only_its_own_etag_and_resumes_from_its_token(feed, prefix, etag_name):
    feed.prefix, feed.etag_name = prefix, "etag"
    pager = feed.proxy.query_items_change_feed()
    iterator, read = feed.page_iterator(pager)
    assert read() == [CHANGE]
    first_token = iterator.continuation_token
    assert pager.get_response_headers()["etag"] == '"service-1"'

    feed.etag_name = etag_name
    assert read() == []
    caught_up = iterator.continuation_token
    assert caught_up != first_token and caught_up.endswith(f".{prefix}2")
    with pytest.raises((StopIteration, StopAsyncIteration)):
        read()
    assert len(feed.calls) == 2
    headers = {key.lower(): value for key, value in pager.get_response_headers().items()}
    if etag_name is None:
        assert "etag" not in headers
    else:
        assert headers["etag"] == '"service-2"'
    assert headers["x-ms-continuation"] == caught_up
    assert float(headers["x-ms-request-charge"]) == 1

    feed.pages.append((200, [{"current": {"id": "b"}}]))
    feed.resume_from_token = True
    assert _read_one_page(feed, feed.proxy.query_items_change_feed(continuation=caught_up)) == [{"current": {"id": "b"}}]
    assert feed.calls[-1][0].settings.query.continuation == f"{prefix}2"


@pytest.mark.parametrize("kwargs,error", [
    ({"max_item_count": True}, TypeError),
    ({"max_item_count": -2}, ValueError),
    ({"timeout": False}, TypeError),
    ({"mode": ""}, ValueError),
    ({"is_start_from_beginning": "yes"}, TypeError),
    ({"partition_key": {}, "feed_range": {}}, ValueError),
    ({"partition_key": []}, ValueError),
    ({"partition_key": float("nan")}, ValueError),
    ({"feed_range": {"Range": {"min": "FF", "max": ""}}}, ValueError),
    ({"request_options": {}, "feed_options": {"stream": True}}, TypeError),
    ({"request_options": None, "feed_options": {"populateQueryMetrics": False}}, TypeError),
    ({"partition_key": None, "feed_options": {"partitionKey": "A"}}, TypeError),
])
@pytest.mark.filterwarnings("ignore::DeprecationWarning")
def test_more_invalid_inputs_fail_before_any_request(feed, kwargs, error):
    with pytest.raises(error):
        feed.proxy.query_items_change_feed(**kwargs)
    feed.connection.item_client._acquire.assert_not_called()
    assert feed.calls == []


@pytest.mark.parametrize("name,nested_name,value", [
    ("disable_ru_per_minute_usage", "disableRUPerMinuteUsage", True),
    ("offer_enable_ru_per_minute_throughput", "offerEnableRUPerMinuteThroughput", True),
    ("query_version", "queryVersion", "1.0"),
    ("supported_query_features", "supportedQueryFeatures", "Aggregate"),
    ("is_query_plan_request", "isQueryPlanRequest", True),
    ("content_type", "contentType", "application/json"),
    ("availability_strategy", "availabilityStrategy", {"threshold_ms": 100}),
    ("access_condition", "accessCondition", {"type": "IfMatch", "condition": '"1"'}),
    *[(name, name, 1) for name in (
        "retry_connect", "retry_read", "retry_status", "retry_backoff_factor", "retry_backoff_max",
        "retry_write", "connection_timeout",
    )],
    ("retry_on_methods", "retry_on_methods", ["GET"]),
    ("proxy", "proxy", "http://localhost:8888"),
])
def test_options_that_do_not_apply_are_rejected_from_every_source(feed, name, nested_name, value):
    kwargs = {name: value}
    original = deepcopy(kwargs)
    with pytest.raises(TypeError, match=f"{name}|{nested_name}"):
        feed.proxy.query_items_change_feed(**kwargs)
    assert kwargs == original
    feed.connection.item_client._acquire.assert_not_called()
    assert feed.calls == []


@pytest.mark.parametrize("kwargs", [
    {"etag": None}, {"match_condition": None}, {"if_match": None}, {"if_none_match": None},
    {"access_condition": None},
])
def test_undeclared_conditions_are_rejected_even_when_none(feed, kwargs):
    with pytest.raises(TypeError, match=next(iter(kwargs))):
        feed.proxy.query_items_change_feed(**kwargs)
    assert not feed.calls


@pytest.mark.parametrize("name,value", [
    ("X-Ms-Start-Epk", "00"),
    ("x-ms-end-epk", "01"),
    ("X-MS-READ-KEY-TYPE", "EffectivePartitionKeyRange"),
])
def test_range_routing_headers_are_rejected_before_paging(feed, name, value):
    with pytest.raises(TypeError, match=name.lower()):
        feed.proxy.query_items_change_feed(initial_headers={name: value})
    feed.connection.item_client._acquire.assert_not_called()
    assert not feed.calls


def test_container_id_header_is_rejected(feed):
    with pytest.raises(TypeError, match="x-ms-cosmos-intended-collection-rid is not supported"):
        feed.proxy.query_items_change_feed(initial_headers={"X-Ms-Cosmos-Intended-Collection-Rid": "AQAAAAIAAAA="})
    assert not feed.calls


@pytest.mark.parametrize("name,kind", [("If-None-Match", "If-None-Match"), ("if-match", "If-Match")])
def test_condition_headers_are_rejected_from_every_source(feed, name, kind):
    headers = {name: '"position"', "x-app": "value"}
    kwargs = {"initial_headers": headers}
    original = deepcopy(kwargs)
    with pytest.raises(TypeError, match=f"does not support {kind} conditions") as error:
        feed.proxy.query_items_change_feed(**kwargs)
    assert "To resume a change feed, use continuation" in str(error.value)
    assert kwargs == original
    feed.connection.item_client._acquire.assert_not_called()
    assert feed.calls == []


def test_options_are_copied_when_the_pager_is_created(feed):
    options = {"max_item_count": 1, "initial_headers": {"x-test": "before"}}
    pager = feed.proxy.query_items_change_feed(**options)
    assert options == {"max_item_count": 1, "initial_headers": {"x-test": "before"}}
    options["initial_headers"]["x-test"] = "after"
    assert _read_one_page(feed, pager) == [CHANGE]
    assert feed.calls[0][0].headers["x-test"] == "before"
    assert pager.get_response_headers()["x-ms-continuation"].endswith(".c1.1")
