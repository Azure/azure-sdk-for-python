# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Offline tests for query_items_change_feed, with scripted pages and no account."""

import asyncio
import base64
import importlib.util
from concurrent.futures import Future
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, Mock

import pytest

from azure.cosmos import exceptions
from azure.cosmos._backend.item_client import ItemOperationClient
from azure.cosmos._backend import item_client as item_client_module
from azure.cosmos._backend.partition_key_input import BindingPartitionKey
from azure.cosmos._helpers import _feed_paging
from azure.cosmos.aio._container import ContainerProxy as AsyncContainerProxy
from azure.cosmos.container import ContainerProxy

pytestmark = pytest.mark.cosmosEmulator

CHANGE = {"id": "a", "pk": "p1"}
LOWER_HALF = {"Range": {"min": "", "max": "7F", "isMinInclusive": True, "isMaxInclusive": False}}


@pytest.fixture(params=[False, True], ids=["sync", "async"])
def feed(request):
    """A container whose change-feed requests return the pages in ``feed.pages``.

    Each page is ``(status, rows)``. The fake service returns a continuation token
    "c1.<n>" with every page, where n is the number of pages read so far. When
    ``feed.resume_from_token`` is True, a new pager starts at the page its token names.
    """
    async_mode = request.param
    context = SimpleNamespace(calls=[], async_mode=async_mode, pages=[(200, [{"current": CHANGE}]), (304, [])],
                              resume_from_token=False)

    def page(handle, prepared, cursor, **options):
        context.calls.append((prepared, options))
        if context.resume_from_token and cursor.index == 0 and prepared.settings.query.continuation:
            cursor.index = int(prepared.settings.query.continuation.split(".")[1])
        status, rows = context.pages[cursor.index]
        cursor.index += 1
        cursor.has_more = cursor.index < len(context.pages)
        headers = {"x-ms-continuation": f"c1.{cursor.index}", "x-ms-request-charge": "1"}
        body = b"" if status == 304 else json.dumps({"Documents": rows, "_count": len(rows)}).encode()
        return status, 0, headers, body, None

    binding = SimpleNamespace(
        _ItemFeedCursor=Mock(side_effect=lambda: SimpleNamespace(
            index=0, has_more=True, continuation_supported=True, can_retry_setup=False,
        )),
        _DriverTransportError=ConnectionError,
        _DriverResponseError=type("DriverResponseError", (Exception,), {}),
        fetch_page_with_cursor=Mock(side_effect=page),
        fetch_page_with_cursor_async=AsyncMock(side_effect=page),
    )
    backend = ItemOperationClient({})
    connection = SimpleNamespace(item_client=backend, default_headers={}, last_response_headers={})
    handle = Future()
    handle.set_result(object())
    backend._acquire = Mock(return_value=(binding, handle))
    context.proxy = (AsyncContainerProxy if async_mode else ContainerProxy)(connection, "dbs/db", "orders")
    context.connection = connection
    context.binding = binding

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


def _body(prepared):
    return json.loads(prepared.body_bytes)


def _saved(token):
    return json.loads(base64.urlsafe_b64decode(token[len("cf1."):] + "=" * (-len(token) % 4)))


def test_pages_are_read_only_when_iterated(feed):
    pager = feed.proxy.query_items_change_feed(start_time="Beginning")
    assert feed.calls == []
    assert feed.read_pages(pager) == [[CHANGE], []]
    prepared, _ = feed.calls[0]
    assert prepared.op == "query_items_change_feed"
    assert prepared.settings.query.continuation is None
    assert prepared.partition_key == BindingPartitionKey("cross_partition")
    assert _body(prepared) == {"mode": "LatestVersion", "start": "Beginning", "feed_range": None}


def test_no_new_changes_returns_an_empty_page_then_stops(feed):
    feed.pages = [(304, [])]
    pager = feed.proxy.query_items_change_feed()
    assert feed.read_pages(pager) == [[]]
    token = pager.get_response_headers()["x-ms-continuation"]
    assert token.startswith("cf1.")
    assert len(feed.calls) == 1


def test_corrupt_continuation_fails_before_reading_another_page(feed):
    iterator, read = feed.page_iterator(feed.proxy.query_items_change_feed(start_time="Beginning"))
    read()
    token = iterator.continuation_token
    for damaged in (token + "!!!!", token[:6] + "!!!!" + token[6:], token + "="):
        with pytest.raises(ValueError, match="Invalid change-feed continuation"):
            feed.proxy.query_items_change_feed(continuation=damaged)
    assert len(feed.calls) == 1


def test_continuation_token_resumes_with_its_saved_settings(feed):
    pager = feed.proxy.query_items_change_feed(partition_key="p1", start_time="Beginning")
    iterator, read = feed.page_iterator(pager)
    assert read() == [CHANGE]
    token = iterator.continuation_token
    assert _saved(token) == {
        "container": "dbs/db/colls/orders",
        "settings": {"mode": "LatestVersion", "start": "Beginning", "partition_key": ["p1"], "feed_range": None},
        "token": "c1.1",
    }

    # Keywords passed with a token are ignored; the token's settings are used.
    feed.calls.clear()
    feed.pages = [(304, [])]
    resumed = feed.proxy.query_items_change_feed(continuation=token, start_time="Now")
    feed.read_pages(resumed)
    prepared, _ = feed.calls[0]
    assert prepared.settings.query.continuation == "c1.1"
    assert prepared.partition_key == BindingPartitionKey("components", ("p1",))
    assert _body(prepared)["start"] == "Beginning"


@pytest.mark.parametrize("token,message", [
    ("c1.abc", "cannot be used directly"),
    ("other", "is not supported"),
    ("", "nonempty string"),
    ("cf1.!!!", "Invalid change-feed continuation"),
])
def test_invalid_continuation_tokens_fail_before_any_request(feed, token, message):
    with pytest.raises(ValueError, match=message):
        feed.proxy.query_items_change_feed(continuation=token)
    assert feed.calls == []


def test_token_from_another_container_is_rejected(feed):
    pager = feed.proxy.query_items_change_feed()
    iterator, read = feed.page_iterator(pager)
    read()
    other = (AsyncContainerProxy if feed.async_mode else ContainerProxy)(feed.connection, "dbs/db", "other")
    with pytest.raises(ValueError, match="for this container"):
        other.query_items_change_feed(continuation=iterator.continuation_token)


def test_start_time_reads_again_when_the_first_page_is_empty(feed):
    feed.pages = [(200, []), (200, [{"current": CHANGE}]), (304, [])]
    start = datetime(2024, 1, 2, 3, 4, 5, tzinfo=timezone.utc)
    pager = feed.proxy.query_items_change_feed(start_time=start)
    _, read = feed.page_iterator(pager)
    assert read() == [CHANGE]
    assert len(feed.calls) == 2
    assert _body(feed.calls[0][0])["start"] == "2024-01-02T03:04:05+00:00"


def test_all_versions_and_deletes_returns_change_records(feed):
    record = {"current": CHANGE, "metadata": {"operationType": "create"}}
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
    with pytest.raises(TypeError, match=f"does not accept {name}"):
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


@pytest.mark.parametrize("kwargs,limit", [
    ({"request_options": {"timeout": 5}}, 5),
    ({"feed_options": {"timeout": 3}}, 3),
    ({"request_options": {"timeout": 5}, "timeout": 7}, 7),
])
def test_time_limit_comes_from_the_keyword_or_the_options(feed, kwargs, limit):
    feed.pages = [(304, [])]
    feed.read_pages(feed.proxy.query_items_change_feed(**kwargs))
    sent = feed.calls[0][0].settings.timeout_seconds
    assert 0 < sent <= limit
    assert sent > limit - 1


@pytest.mark.parametrize("request_options,expected", [
    ({}, BindingPartitionKey("cross_partition")),
    ({"partitionKey": "chosen"}, BindingPartitionKey("components", ("chosen",))),
])
def test_only_selected_options_supply_the_partition_key(feed, request_options, expected):
    pager = feed.proxy.query_items_change_feed(request_options=request_options, feed_options={"partitionKey": "other"})
    feed.read_pages(pager)
    assert all(prepared.partition_key == expected for prepared, _ in feed.calls)
    assert feed.calls


def test_timeout_none_uses_the_client_default_not_the_options(feed):
    feed.connection.item_client._default_timeout = 17
    feed.pages = [(304, [])]
    feed.read_pages(feed.proxy.query_items_change_feed(timeout=None, request_options={"timeout": 2}))
    sent = feed.calls[0][0].settings.timeout_seconds
    assert 16 < sent <= 17


def test_time_limit_applies_to_each_page(feed, monkeypatch):
    clock = SimpleNamespace(now=1000.0)
    clock.monotonic = lambda: clock.now
    monkeypatch.setattr(_feed_paging, "time", clock)
    monkeypatch.setattr(item_client_module, "time", clock)
    feed.pages = [(200, [{"current": CHANGE}]), (200, [{"current": CHANGE}]), (304, [])]
    pager = feed.proxy.query_items_change_feed(timeout=5)
    iterator, read = feed.page_iterator(pager)
    for _ in feed.pages:
        read()
        clock.now += 60
    assert [prepared.settings.timeout_seconds for prepared, _ in feed.calls] == [5, 5, 5]


def test_latest_version_page_without_current_item_fails(feed):
    feed.pages = [(200, [{"id": "a"}])]
    with pytest.raises(ValueError, match="valid latest version"):
        feed.read_pages(feed.proxy.query_items_change_feed())


def test_hook_and_headers_get_the_resumable_token(feed):
    hook = Mock()
    pager = feed.proxy.query_items_change_feed(response_hook=hook)
    feed.read_pages(pager)
    assert hook.call_count == 2
    headers, body = hook.call_args_list[0].args
    assert headers["x-ms-continuation"].startswith("cf1.")
    assert body["Documents"] == [CHANGE] and body["_count"] == 1
    assert feed.connection.last_response_headers["x-ms-continuation"] == pager.get_response_headers()[
        "x-ms-continuation"]


@pytest.mark.parametrize("kwargs,saved", [
    ({"feed_range": LOWER_HALF}, {"partition_key": None, "feed_range": ["", "7F"]}),
    ({"partition_key": ["tenant", 1]}, {"partition_key": ["tenant", 1], "feed_range": None}),
])
def test_feed_range_and_hierarchical_key_are_saved_in_the_token(feed, kwargs, saved):
    pager = feed.proxy.query_items_change_feed(start_time="Beginning", **kwargs)
    iterator, read = feed.page_iterator(pager)
    read()
    assert _saved(iterator.continuation_token)["settings"] == {"mode": "LatestVersion", "start": "Beginning", **saved}

    feed.calls.clear()
    feed.pages = [(304, [])]
    feed.read_pages(feed.proxy.query_items_change_feed(continuation=iterator.continuation_token))
    prepared, _ = feed.calls[0]
    assert _body(prepared)["feed_range"] == saved["feed_range"]
    expected_key = saved["partition_key"]
    assert prepared.partition_key == (BindingPartitionKey("cross_partition") if expected_key is None
                                      else BindingPartitionKey("components", tuple(expected_key)))


def test_token_from_an_earlier_sdk_version_is_rejected(feed):
    earlier = base64.b64encode(json.dumps({
        "v": "v2", "rid": "abc", "Continuation": [{"token": "1", "range": {"min": "", "max": "FF"}}],
    }).encode()).decode()
    with pytest.raises(ValueError, match="Use a token returned by query_items_change_feed"):
        feed.proxy.query_items_change_feed(continuation=earlier)
    assert feed.calls == []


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
    checkpoint = json.dumps(_saved(iterator.continuation_token))
    assert "x-client" not in checkpoint and "x-custom" not in checkpoint


def test_failed_page_keeps_the_last_token_and_the_pager_stops(feed):
    feed.pages = [(200, [{"current": CHANGE}]), (503, []), (304, [])]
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


def test_hook_error_does_not_publish_the_new_token(feed):
    def hook(headers, body):
        raise RuntimeError("hook failed")
    pager = feed.proxy.query_items_change_feed(start_time="Beginning", response_hook=hook)
    iterator, read = feed.page_iterator(pager)
    with pytest.raises(RuntimeError, match="hook failed"):
        read()
    assert iterator.continuation_token is None
    assert not pager.get_response_headers()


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

        feed.binding.fetch_page_with_cursor_async = AsyncMock(side_effect=blocked)
        pending = asyncio.create_task(pages.__anext__())
        await asyncio.wait_for(started.wait(), timeout=5)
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
    path = Path(__file__).resolve().parent.parent / "samples" / f"{name}.py"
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
    # A stale ETag on the connection must not be used to resume.
    feed.connection.last_response_headers = {"etag": '"stale"'}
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
    documents = [value for value in printed if isinstance(value, dict)]
    assert documents == ([created, deleted] if all_versions else [{"id": "old"}, {"id": "created"}])
    assert len(feed.calls) == len(rows)
    if all_versions:
        sample.clean_up.assert_called_once_with(feed.proxy)
