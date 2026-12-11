# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Offline tests for read_items: how results from several pages are combined, and which inputs are rejected."""
import asyncio
from concurrent.futures import Future
from enum import IntEnum
import json
import time
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest

from azure.cosmos._backend.item_client import ItemOperationClient
from azure.cosmos._session import Session
from azure.cosmos.aio._container import ContainerProxy as AsyncContainerProxy
from azure.cosmos.container import ContainerProxy
from azure.cosmos.exceptions import CosmosClientTimeoutError, CosmosHttpResponseError
from azure.cosmos.partition_key import NonePartitionKeyValue, NullPartitionKeyValue, _Undefined

pytestmark = pytest.mark.cosmosEmulator


def page(rows, charge=None, paths=("/pk",), cursor=None, status=200, headers=None):
    headers = {"activity": "page", **(headers or {})}
    if charge is not None:
        headers["X-MS-REQUEST-CHARGE"] = str(charge)
    return cursor, paths, (status, 0, headers, json.dumps({"Documents": rows}).encode(), None)


def reader(asynchronous, **options):
    client = ItemOperationClient(options)
    connection = SimpleNamespace(item_client=client, default_headers={}, session=None, _item_session=None)
    proxy = (AsyncContainerProxy if asynchronous else ContainerProxy)(connection, "dbs/db", "orders")
    send = AsyncMock() if asynchronous else Mock()
    binding = SimpleNamespace(read_items_async=send, read_items=send,
                              _DriverTransportError=ConnectionError, _DriverResponseError=type("DriverError", (Exception,), {}))
    handle = Future()
    handle.set_result(object())
    client._acquire = Mock(return_value=(binding, handle))
    return proxy, send


@pytest.fixture(name="read_with_proxy", params=[False, True], ids=["sync", "async"])
def fixture_read_with_proxy(request):
    asynchronous = request.param
    proxy, send = reader(asynchronous)

    def call(items, **kwargs):
        result = proxy.read_items(items, **kwargs)
        return asyncio.run(result) if asynchronous else result

    return call, send, proxy


@pytest.fixture(name="read")
def fixture_read(read_with_proxy):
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


@pytest.mark.parametrize("asynchronous", [False, True], ids=["sync", "async"])
@pytest.mark.parametrize("strategy,overrides,expected", [
    (None, {}, "0:-1#5,1:-1#7"),
    ("Session", {}, "0:-1#5,1:-1#7"),
    ("Session", {"initial_headers": {"X-MS-SESSION-TOKEN": "0:-1#3"}}, "0:-1#3"),
    ("Eventual", {}, None),
])
def test_point_read_and_read_items_share_session(asynchronous, strategy, overrides, expected):
    """read_items sends the session token saved by an earlier item read and saves each successful page's token,
    even if a later page fails.
    """
    proxy, send = reader(asynchronous)
    connection = proxy.client_connection
    connection._item_session = Session("https://unused.invalid")
    connection.session = None if strategy == "Session" else connection._item_session
    connection._container_properties_cache = {
        proxy.container_link: {"_rid": "rid", "partitionKey": {"paths": ["/pk"], "kind": "Hash", "version": 2}},
    }
    double = AsyncMock if asynchronous else Mock
    connection._routing_map_provider = SimpleNamespace(
        _collection_routing_map_by_item={}, get_overlapping_ranges=double(return_value=[{"id": "0"}]),
    )
    binding, _ = connection.item_client._acquire.return_value
    point = double(return_value=(200, 0, {
        "x-ms-alt-content-path": proxy.container_link, "x-ms-owner-id": "rid", "x-ms-session-token": "0:-1#5",
    }, b'{"id":"a","pk":"p"}', None))
    setattr(binding, "read_item_async" if asynchronous else "read_item", point)

    def run(result):
        return asyncio.run(result) if asynchronous else result

    run(proxy.read_item("a", "p", read_consistency_strategy="Session"))
    connection._routing_map_provider.get_overlapping_ranges.return_value = [{"id": "1"}]
    point.return_value[2]["x-ms-session-token"] = "1:-1#7"
    run(proxy.read_item("b", "q", read_consistency_strategy="Session"))
    send.side_effect = [
        page([], headers={"x-ms-session-token": "0:-1#8"}, cursor=object()),
        page([], headers={"x-ms-session-token": "1:-1#12"}, cursor=object()),
        page([], status=400, headers={"x-ms-session-token": "0:-1#99"}),
    ]
    with pytest.raises(CosmosHttpResponseError):
        run(proxy.read_items([("a", "p"), ("b", "q")], read_consistency_strategy=strategy, **overrides))
    assert send.call_args_list[0].args[1].settings.session_token == expected

    connection._routing_map_provider.get_overlapping_ranges.return_value = [{"id": "0"}]
    run(proxy.read_item("a", "p", read_consistency_strategy="Session"))
    assert point.call_args.args[1].settings.session_token == ("0:-1#5" if strategy == "Eventual" else "0:-1#8")
    connection._routing_map_provider.get_overlapping_ranges.return_value = [{"id": "1"}]
    run(proxy.read_item("b", "q", read_consistency_strategy="Session"))
    assert point.call_args.args[1].settings.session_token == ("1:-1#7" if strategy == "Eventual" else "1:-1#12")


@pytest.mark.parametrize("stale", [False, True], ids=["empty-cache", "recreated-container"])
def test_empty_page_saves_session_under_the_returned_container_id(read_with_proxy, stale):
    call, send, proxy = read_with_proxy
    connection = proxy.client_connection
    link = proxy.container_link
    session = connection.session = Session("https://unused.invalid")
    connection._container_properties_cache = {link: {"_rid": "old"}} if stale else {}
    connection._routing_map_provider = SimpleNamespace(_collection_routing_map_by_item={})
    if stale:
        session.update_session(connection, {}, {
            "x-ms-alt-content-path": link, "x-ms-owner-id": "old", "x-ms-session-token": "0:-1#99",
        })
    send.return_value = page([], headers={"x-ms-content-path": "new", "x-ms-session-token": "0:-1#8"})

    assert call([("missing", "p")]) == []
    cache = session.session_container
    assert cache.collection_name_to_rid[link] == "new"
    assert cache.rid_to_session_token["new"]["0"].convert_to_string() == "-1#8"
    assert not cache.rid_to_session_token.get("old")


@pytest.mark.parametrize("asynchronous", [False, True], ids=["sync", "async"])
def test_query_and_read_items_share_session_on_classic_gateway(asynchronous):
    """Observe query → native point GETs → query at the HTTP boundary, across two physical ranges."""
    from _failover_test_gateway import failover_gateway
    from azure.cosmos import CosmosClient
    from azure.cosmos.aio import CosmosClient as AsyncClient

    ranges = [{"id": "0", "minInclusive": "", "maxExclusive": "20"},
              {"id": "1", "minInclusive": "20", "maxExclusive": "FF"}]
    range_ids = {"p": "0", "pk": "1"}
    observed = {"query": [], "read": []}

    def reply(operation, headers):
        key, = json.loads(headers["x-ms-documentdb-partitionkey"])
        observed[operation].append((key, headers.get("x-ms-session-token")))
        item = {"id": "item", "pk": key}
        body = {"Documents": [item], "_count": 1} if operation == "query" else item
        token = f"{range_ids[key]}:-1#{5 if operation == 'query' else 8}"
        return 200, body, {"x-ms-session-token": token, "x-ms-alt-content-path": "dbs/db/colls/coll",
                           "x-ms-owner-id": "k6ZZALiESzY="}

    pairs = [("item", key) for key in range_ids]
    with failover_gateway(200, regions=("East US",), partition_ranges=ranges, data_reply=reply) as (options, _, _):
        if asynchronous:
            async def run():
                async with AsyncClient(**options) as client:
                    proxy = client.get_database_client("db").get_container_client("coll")
                    for step in ("query", "read", "query"):
                        if step == "read":
                            assert len(await proxy.read_items(pairs)) == 2
                        else:
                            for key in range_ids:
                                assert [row async for row in proxy.query_items("SELECT * FROM c", partition_key=key)]

            asyncio.run(run())
        else:
            with CosmosClient(**options) as client:
                proxy = client.get_database_client("db").get_container_client("coll")
                for step in ("query", "read", "query"):
                    if step == "read":
                        assert len(proxy.read_items(pairs)) == 2
                    else:
                        for key in range_ids:
                            assert list(proxy.query_items("SELECT * FROM c", partition_key=key))

    assert sorted(observed["read"]) == [("p", "0:-1#5"), ("pk", "1:-1#5")]
    # Before range 1 has a token, the gateway uses the container's saved progress.
    assert observed["query"] == [("p", None), ("pk", "0:-1#5"), ("p", "0:-1#8"), ("pk", "1:-1#8")]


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
    ("ab", {}, TypeError), ([("a",)], {}, TypeError), ([("a", "p", "extra")], {}, TypeError),
    ([(3, "p")], {}, TypeError), ([("a", float("inf"))], {}, ValueError), ([("a", [object()])], {}, TypeError),
    ([], {"timeout": -0.5}, ValueError), ([], {"timeout": float("nan")}, ValueError), ([], {"timeout": True}, TypeError),
    ([], {"response_hook": False}, TypeError), ([], {"max_concurrency": 0}, TypeError),
    ([], {"max_concurrency": 1}, TypeError), ([], {"request_options": {"maxConcurrency": 1}}, TypeError),
    ([], {"max_item_count": 0}, ValueError), ([], {"max_integrated_cache_staleness_in_ms": -1}, ValueError),
    ([], {"initial_headers": {"x-ms-continuation": "token"}}, TypeError),
    ([], {"initial_headers": {"If-Match": "version"}}, TypeError),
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


def test_no_response_error_uses_the_public_option_name(read):
    """The error names the public option, not the internal setting behind it."""
    call, _ = read
    with pytest.raises(TypeError, match="'no_response' option") as caught:
        call([], feed_options={"responsePayloadOnWriteDisabled": True})
    assert "responsePayloadOnWriteDisabled" not in str(caught.value)


def test_hook_that_is_falsy_is_still_called(read):
    """A hook object that tests as False is still called once."""
    call, send = read
    send.return_value = page([])
    hook = Mock()
    hook.__bool__ = Mock(return_value=False)
    call([("a", "p")], response_hook=hook)
    hook.assert_called_once()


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


@pytest.mark.parametrize("kwargs,expected", [
    ({"feed_options": {"maxIntegratedCacheStaleness": 500}}, 500),
    ({"max_integrated_cache_staleness_in_ms": 0}, None),
    ({"max_integrated_cache_staleness_in_ms": None}, None), ({}, None),
])
def test_cache_staleness_reaches_every_page(read, kwargs, expected):
    """The cache staleness limit is sent on every page as a setting, never as a raw header."""
    call, send = read
    send.side_effect = [page([], cursor=object()), page([])]
    call([("a", "p")], **kwargs)
    for entry in send.call_args_list:
        assert entry.args[1].settings.item.max_staleness_ms == expected
        assert "x-ms-dedicatedgateway-max-age" not in {key.lower() for key in entry.args[1].headers}


@pytest.mark.parametrize("value", [None, "Default", "Session", "LatestCommitted", "GlobalStrong"])
def test_read_consistency_strategy_reaches_every_page(read, value):
    """The read consistency strategy is sent on every page."""
    call, send = read
    send.side_effect = [page([], cursor=object()), page([])]
    call([("a", "p")], read_consistency_strategy=value)
    assert [entry.args[1].settings.read_consistency_strategy for entry in send.call_args_list] == [value] * 2


@pytest.mark.parametrize("value,expected", [(None, None), ({"threshold_ms": 25}, (True, 25)), (True, (True, 500))])
def test_availability_strategy_values(read, value, expected):
    """None leaves hedging off, a threshold is used as given, and True without a client setting uses 500 ms."""
    call, send = read
    send.return_value = page([])
    call([("a", "p")], availability_strategy=value)
    hedging = send.call_args.args[1].settings.hedging
    assert (None if hedging is None else (hedging.enabled, hedging.threshold_ms)) == expected


def test_omitted_options_are_not_sent(read):
    """Options the caller leaves out are not set on the request."""
    call, send = read
    send.return_value = page([])
    call([("a", "p")])
    settings = send.call_args.args[1].settings
    assert settings.read_consistency_strategy is None and settings.excluded_locations is None
    assert settings.priority is None and settings.throughput_bucket is None


@pytest.mark.parametrize("key,sent,doc", [
    (None, (None,), {"pk": None}), (NullPartitionKeyValue, (None,), {"pk": None}),
    (NonePartitionKeyValue, (Ellipsis,), {}), ({}, (Ellipsis,), {}), (_Undefined(), (Ellipsis,), {}),
    (False, (False,), {"pk": False}), (0, (0,), {"pk": 0}),
])
def test_single_path_key_values_match_their_documents(read, key, sent, doc):
    """Null, missing, False and 0 keys are sent as different values and each matches its own document."""
    call, send = read
    send.return_value = page([{"id": "a", **doc}])
    assert call([("a", key)]) == [{"id": "a", **doc}]
    assert send.call_args.args[1].read_many_items[0].partition_key.values == sent


def test_scalar_subclasses_match_their_stored_values(read):
    class Store(IntEnum):
        NORTH = 1

        def __int__(self):
            return 99

    class Region(str):
        def __str__(self):
            return "wrong"

    class Price(float):
        def __float__(self):
            return 99.0

    call, send = read
    rows = [{"id": "a", "pk": value} for value in (1, "north", 1.5)]
    send.return_value = page(rows[::-1])
    assert call([("a", Store.NORTH), ("a", Region("north")), ("a", Price(1.5))]) == rows
    assert [item.partition_key.values for item in send.call_args.args[1].read_many_items] == [
        (1,), ("north",), (1.5,),
    ]


@pytest.mark.parametrize("key,other", [(False, 0), (0, False)])
def test_false_and_zero_are_different_keys(read, key, other):
    """A document whose key is 0 does not match a request for False, and the other way round."""
    call, send = read
    send.return_value = page([{"id": "a", "pk": other}])
    with pytest.raises(CosmosHttpResponseError, match="outside the requested"):
        call([("a", key)])


@pytest.mark.parametrize("path,doc", [("/a-b", {"a-b": "p"}), ("/naïve", {"naïve": "p"})])
def test_partition_key_paths_with_special_characters(read, path, doc):
    """Partition key paths with a dash or a non-ASCII letter still match the returned documents."""
    call, send = read
    send.return_value = page([{"id": "a", **doc}], paths=(path,))
    assert call([("a", "p")]) == [{"id": "a", **doc}]


def test_first_page_failure_raises_once_without_hook(read):
    """A failure on the first page raises, is not retried by the SDK, and does not call the hook."""
    call, send = read
    body = json.dumps({"code": "Failed", "message": "Injected service failure"}).encode()
    send.return_value = (None, ("/pk",), (503, 0, {}, body, None))
    hook = Mock()
    with pytest.raises(CosmosHttpResponseError) as caught:
        call([("a", "p")], response_hook=hook)
    assert caught.value.status_code == 503
    assert send.call_count == 1
    hook.assert_not_called()


def test_container_lookup_failure_raises_a_service_error(read_with_proxy):
    """If the container lookup fails, the caller gets the service's status code."""
    call, send, proxy = read_with_proxy
    binding, _ = proxy.client_connection.item_client._acquire.return_value
    send.side_effect = binding._DriverResponseError((404, 0, {}, b'{"message":"missing container"}', None))
    with pytest.raises(CosmosHttpResponseError) as caught:
        call([("a", "p")])
    assert caught.value.status_code == 404
    assert send.call_count == 1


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
    assert send.call_count == 2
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


@pytest.mark.parametrize("asynchronous", [False, True], ids=["sync", "async"])
def test_standard_initial_headers_are_sent(asynchronous):
    """Each page uses the same snapshot of client and request headers."""
    proxy, send = reader(asynchronous, headers={"X-Client": "first", "x-client": "kept", "ACCEPT": "default"})
    headers = {"Accept": "custom", "Cache-Control": "no-cache", "User-Agent": "custom-agent", "x-ms-version": "custom"}
    expected = {"x-client": "kept", **{key.lower(): value for key, value in headers.items()}}

    def respond(handle, prepared, *, cursor, **kwargs):
        assert dict(prepared.headers) == expected
        if cursor is None:
            headers["Accept"] = "changed"
            return page([], cursor=object())
        return page([])

    send.side_effect = respond
    result = proxy.read_items([("a", "p"), ("b", "p")], initial_headers=headers)
    assert (asyncio.run(result) if asynchronous else result) == []
    assert send.call_count == 2


@pytest.mark.parametrize("proxy_type", [ContainerProxy, AsyncContainerProxy], ids=["sync", "async"])
def test_container_without_client_is_rejected(proxy_type):
    """A container client that was not created from a CosmosClient raises a clear error."""
    proxy = proxy_type(SimpleNamespace(default_headers={}), "dbs/db", "orders")
    with pytest.raises(RuntimeError, match="created from a CosmosClient"):
        result = proxy.read_items([("a", "p")])
        if asyncio.iscoroutine(result):
            asyncio.run(result)
