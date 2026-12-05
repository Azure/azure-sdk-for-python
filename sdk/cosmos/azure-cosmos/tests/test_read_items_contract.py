# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Offline tests for read_items: how results from several pages are combined, and which inputs are rejected."""
import asyncio
from concurrent.futures import Future
import json
import time
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest

from azure.cosmos._backend.item_client import ItemOperationClient
from azure.cosmos.aio._container import ContainerProxy as AsyncContainerProxy
from azure.cosmos.container import ContainerProxy
from azure.cosmos.exceptions import CosmosClientTimeoutError, CosmosHttpResponseError
from azure.cosmos.partition_key import NonePartitionKeyValue

pytestmark = pytest.mark.cosmosEmulator


def page(rows, charge=None, paths=("/pk",), cursor=None, status=200):
    headers = {"activity": "page"}
    if charge is not None:
        headers["X-MS-REQUEST-CHARGE"] = str(charge)
    return cursor, paths, (status, 0, headers, json.dumps({"Documents": rows}).encode(), None)


def reader(asynchronous):
    client = ItemOperationClient({})
    connection = SimpleNamespace(item_client=client, default_headers={})
    proxy = (AsyncContainerProxy if asynchronous else ContainerProxy)(connection, "dbs/db", "orders")
    send = AsyncMock() if asynchronous else Mock()
    binding = SimpleNamespace(read_items_async=send, read_items=send,
                              _DriverTransportError=ConnectionError, _DriverResponseError=type("DriverError", (Exception,), {}))
    handle = Future()
    handle.set_result(object())
    client._acquire = Mock(return_value=(binding, handle))
    return proxy, send


@pytest.fixture(params=[False, True], ids=["sync", "async"])
def read_with_proxy(request):
    asynchronous = request.param
    proxy, send = reader(asynchronous)

    def call(items, **kwargs):
        result = proxy.read_items(items, **kwargs)
        return asyncio.run(result) if asynchronous else result

    return call, send, proxy


@pytest.fixture
def read(read_with_proxy):
    call, send, _ = read_with_proxy
    return call, send


def test_order_duplicates_missing_and_empty_pages(read):
    """Results follow the requested order, repeat duplicates, and skip missing items across pages."""
    call, send = read
    first, second = object(), object()
    pairs = [("same", "a"), ("other", "a"), ("same", "b"), ("same", "a"), ("missing", "b")]
    send.side_effect = [
        page([{"id": "same", "pk": "b"}], 2, cursor=first), page([], 0.5, cursor=second),
        page([{"id": "other", "pk": "a"}, {"id": "same", "pk": "a", "nested": [2]}], 3),
    ]

    def mutate(headers, body):
        assert headers == body.get_response_headers() == {"x-ms-request-charge": "5.5"}
        headers.clear()
        body[0]["nested"].clear()
        body.clear()

    hook = Mock(side_effect=mutate)
    result = call(pairs, response_hook=hook)
    assert [(row["id"], row["pk"]) for row in result] == pairs[:-1]
    assert result[0]["nested"] == [2] and result[0]["nested"] is not result[3]["nested"]
    assert result.get_response_headers() == {"x-ms-request-charge": "5.5"}
    hook.assert_called_once()
    assert [entry.kwargs["cursor"] for entry in send.call_args_list] == [None, first, second]


def test_missing_or_empty_selection(read):
    """An empty list sends nothing; a list of missing items returns an empty result."""
    call, send = read
    hook = Mock()
    assert call([], response_hook=hook).get_response_headers() == {}
    send.assert_not_called()
    hook.assert_not_called()
    send.return_value = page([])
    assert call([("missing", "p")], response_hook=hook) == []
    hook.assert_called_once_with({}, [])


def test_large_selection_is_planned_by_the_driver(read):
    """A large list is passed on in one call, in the requested order."""
    call, send = read
    pairs = [(str(i), str(i)) for i in range(2500)]
    send.return_value = page([])
    assert call(pairs) == []
    send.assert_called_once()
    selection = send.call_args.args[1].read_many_items
    assert [(item.item_id, item.partition_key.values[0]) for item in selection] == pairs


def test_customer_timeout_in_hook_is_not_replayed_or_translated(read):
    """A TimeoutError raised by the hook reaches the caller unchanged, with no resend."""
    call, send = read
    send.return_value = page([])
    error = TimeoutError("customer callback")
    hook = Mock(side_effect=error)
    with pytest.raises(TimeoutError) as caught:
        call([("a", "p")], timeout=5, response_hook=hook)
    assert caught.value is error
    hook.assert_called_once()
    send.assert_called_once()


@pytest.mark.asyncio
@pytest.mark.parametrize("asynchronous", [False, True])
async def test_enabling_hedging_keeps_client_threshold(asynchronous):
    """availability_strategy=True uses the client's configured threshold."""
    proxy, send = reader(asynchronous)
    proxy.client_connection.availability_strategy = SimpleNamespace(threshold_ms=25)
    send.return_value = page([])
    result = proxy.read_items([("a", "p")], availability_strategy=True)
    if asynchronous:
        await result
    assert send.call_args.args[1].settings.hedging.threshold_ms == 25


def test_typed_hierarchical_key_and_input_snapshot(read):
    """Hierarchical keys match by value type, and later changes to the input do not affect the request."""
    call, send = read
    key = ["a", NonePartitionKeyValue]
    pairs = [("same", ["a", True]), ("same", ["a", 1.0]), ("same", key), ("same", ["a", None])]
    docs = [{"id": "same", "tenant": {"id": "a"}, "user/id": v} for v in [True, 1]]
    docs += [{"id": "same", "tenant": {"id": "a"}}, {"id": "same", "tenant": {"id": "a"}, "user/id": None}]

    def respond(handle, prepared, **kwargs):
        key[0] = "changed"
        assert prepared.read_many_items[2].partition_key.values == ("a", Ellipsis)
        return page(list(reversed(docs)), paths=("/tenant/id", '/"user/id"'))

    send.side_effect = respond
    result = call(pairs)
    assert result == docs
    assert result[0]["user/id"] is True and type(result[1]["user/id"]) is int


def test_wrong_partition_rejected_without_hook(read):
    """An item from a partition that was not requested raises an error, and the hook is not called."""
    call, send = read
    send.return_value = page([{"id": "x", "pk": "wrong"}])
    hook = Mock()
    with pytest.raises(CosmosHttpResponseError, match="outside the requested"):
        call([("x", "p")], response_hook=hook)
    hook.assert_not_called()


@pytest.mark.parametrize("items,kwargs,error", [
    (None, {}, TypeError), ([("", "p")], {}, ValueError), ([("bad/id", "p")], {}, ValueError),
    ([("a", [])], {}, ValueError), ([("a", float("nan"))], {}, ValueError), ([("a", {"a": 1})], {}, TypeError),
    ([], {"max_concurrency": None}, TypeError), ([], {"executor": None}, TypeError),
    ([], {"consistency_level": None}, TypeError), ([], {"continuation": "token"}, TypeError),
    ([], {"feed_options": {"responsePayloadOnWriteDisabled": None}}, TypeError),
    ([], {"request_options": {"maxItemCount": 0}}, ValueError), ([], {"max_item_count": True}, TypeError),
    ([], {"max_integrated_cache_staleness_in_ms": False}, TypeError),
    ([], {"request_options": {"maxIntegratedCacheStaleness": -1}}, ValueError),
    ([], {"initial_headers": {"If-None-Match": "version"}}, TypeError),
    ([], {"feed_options": {"initialHeaders": {"X-MS-DocumentDB-PopulateQueryMetrics": "true"}}}, TypeError),
    ([], {"response_hook": AsyncMock()}, TypeError),
])
def test_invalid_input_rejected_before_backend(read, items, kwargs, error):
    """Invalid items or options raise an error before anything is sent."""
    call, send = read
    with pytest.raises(error):
        call(items, **kwargs)
    send.assert_not_called()


@pytest.mark.parametrize("options,message", [
    ({"no_response": True}, "no_response"),
    ({"availabilityStrategy": {"threshold_steps_ms": 10}}, "threshold_steps_ms"),
    ({"initialHeaders": {"x-ms-documentdb-pre-trigger-include": "trigger"}}, "trigger"),
    ({"raw_response_hook": None}, "raw_response_hook"),
])
def test_request_options_cannot_mask_unsupported_feed_options(read, options, message):
    """Unsupported feed_options are rejected even when request_options is also passed."""
    call, send = read
    with pytest.raises(TypeError, match=message):
        call([], request_options={}, feed_options=options)
    send.assert_not_called()


def test_whole_call_deadline_does_not_restart_on_next_page(read, monkeypatch):
    """The timeout covers the whole call, so later pages get only the time that is left."""
    from azure.cosmos._backend import _read_many, item_client

    call, send = read
    clock = SimpleNamespace(now=100.0)
    clock.monotonic = lambda: clock.now
    monkeypatch.setattr(item_client, "time", clock)
    monkeypatch.setattr(_read_many, "time", clock)

    def respond(*args, **kwargs):
        clock.now += 3
        return page([{"id": "a", "pk": "p"}], cursor=object())

    send.side_effect = respond
    hook = Mock()
    with pytest.raises(CosmosClientTimeoutError):
        call([("a", "p")], timeout=5, response_hook=hook)
    assert [entry.kwargs["timeout_seconds"] for entry in send.call_args_list] == [5, 2]
    hook.assert_not_called()


def test_options_reach_all_pages_and_do_not_mutate_input(read):
    """Every page uses the caller's options, and the caller's dictionaries are not changed."""
    call, send = read
    send.side_effect = [page([], cursor=object()), page([])]
    options = {"sessionToken": "old", "initialHeaders": {"x-test": "yes"}}
    call([("a", "p")], request_options=options, session_token="new", excluded_locations=["West US"],
         read_consistency_strategy="Eventual", priority="High", throughput_bucket=2, max_item_count=1,
         availability_strategy=False, max_integrated_cache_staleness_in_ms=500, timeout=5)
    assert options == {"sessionToken": "old", "initialHeaders": {"x-test": "yes"}}
    for entry in send.call_args_list:
        assert 0 < entry.kwargs["timeout_seconds"] <= 5
        prepared = entry.args[1]
        assert prepared.headers == {"x-test": "yes"}
        settings = prepared.settings
        assert settings.query.max_item_count == 1 and settings.item.max_staleness_ms == 500
        assert settings.read_consistency_strategy == "Eventual" and settings.session_token == "new"
        assert settings.excluded_locations == ("West US",) and not settings.hedging.enabled
        assert settings.priority == "High" and settings.throughput_bucket == 2


@pytest.mark.parametrize("status", [429, 503])
def test_late_failure_preserves_headers_without_partial_results(read, status):
    """A failure on a later page raises with its message and headers and returns no partial results."""
    call, send = read
    headers = {"x-ms-request-charge": "12.34", "x-ms-activity-id": "failed-activity",
               "x-ms-session-token": "0:-1#9"}
    body = json.dumps({"code": "Failed", "message": "Injected service failure"}).encode()
    send.side_effect = [page([{"id": "a", "pk": "p"}], cursor=object()), (None, ("/pk",), (status, 0, headers, body, None))]
    hook = Mock()
    with pytest.raises(CosmosHttpResponseError) as caught:
        call([("a", "p")], response_hook=hook)
    assert caught.value.status_code == status and "Injected service failure" in str(caught.value)
    assert {name: caught.value.headers[name] for name in headers} == headers
    hook.assert_not_called()


@pytest.mark.asyncio
@pytest.mark.parametrize("cancel", [True, False])
async def test_cancellation_and_timeout_release_inflight_page(cancel):
    """Cancellation or a timeout stops the page that is being read."""
    proxy, send = reader(True)
    entered, cleaned = asyncio.Event(), asyncio.Event()

    async def hang(*args, **kwargs):
        entered.set()
        try:
            await asyncio.Event().wait()
        finally:
            cleaned.set()

    send.side_effect = hang
    task = asyncio.create_task(proxy.read_items(
        [("a", "p")], _item_operation_deadline=None if cancel else time.monotonic() + 0.05
    ))
    await asyncio.wait_for(entered.wait(), 2)
    if cancel:
        task.cancel()
    with pytest.raises(asyncio.CancelledError if cancel else CosmosClientTimeoutError):
        await task
    assert cleaned.is_set() and send.call_count == 1


@pytest.mark.parametrize("call_value,expected", [(None, ("Low", 4)), ("High", ("High", 4))])
def test_client_default_priority_and_throughput_bucket(read_with_proxy, call_value, expected):
    """The client's default priority and throughput bucket apply unless the call sets its own."""
    call, send, proxy = read_with_proxy
    proxy.client_connection.default_headers = {"x-ms-cosmos-priority-level": "Low", "x-ms-cosmos-throughput-bucket": 4}
    send.return_value = page([])
    call([("a", "p")], priority=call_value)
    settings = send.call_args.args[1].settings
    assert (settings.priority, settings.throughput_bucket) == expected


def test_standard_initial_headers_are_sent(read):
    """Standard HTTP headers supplied by the caller are sent unchanged."""
    call, send = read
    headers = {"Accept": "custom", "Cache-Control": "no-cache", "User-Agent": "custom-agent", "x-ms-version": "custom"}
    send.return_value = page([])
    call([("a", "p")], initial_headers=headers)
    sent = {key.lower(): value for key, value in send.call_args.args[1].headers.items()}
    assert sent == {key.lower(): value for key, value in headers.items()}


@pytest.mark.parametrize("proxy_type", [ContainerProxy, AsyncContainerProxy], ids=["sync", "async"])
def test_container_without_client_is_rejected(proxy_type):
    """A container client that was not created from a CosmosClient raises a clear error."""
    proxy = proxy_type(SimpleNamespace(default_headers={}), "dbs/db", "orders")
    with pytest.raises(RuntimeError, match="created from a CosmosClient"):
        result = proxy.read_items([("a", "p")])
        if asyncio.iscoroutine(result):
            asyncio.run(result)
