# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Offline tests for read_items: how results from several pages are combined, and which inputs are rejected."""
import asyncio
from concurrent.futures import Future
from enum import IntEnum
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest
from azure.core.exceptions import DecodeError

from azure.cosmos._backend.item_client import ItemOperationClient
from azure.cosmos._diagnostic_logging import DiagnosticLogging
from azure.cosmos.aio._container import ContainerProxy as AsyncContainerProxy
from azure.cosmos.container import ContainerProxy
from azure.cosmos.exceptions import CosmosClientTimeoutError, CosmosHttpResponseError
from azure.cosmos.partition_key import NonePartitionKeyValue, NullPartitionKeyValue, _Undefined


def page(rows, charge=None, cursor=None, status=200, headers=None):
    headers = {"activity": "page", **(headers or {})}
    if charge is not None:
        headers["X-MS-REQUEST-CHARGE"] = str(charge)
    return cursor, (status, 0, headers, json.dumps({"Documents": rows}).encode(), None)


def reader(asynchronous, **options):
    client = ItemOperationClient(options)
    connection = SimpleNamespace(item_client=client, default_headers={})
    proxy = (AsyncContainerProxy if asynchronous else ContainerProxy)(connection, "dbs/db", "orders")
    send = AsyncMock() if asynchronous else Mock()
    driver = SimpleNamespace(read_items_async=send, read_items=send,
                              _DriverTransportError=ConnectionError, _DriverResponseError=type("DriverError", (Exception,), {}))
    handle = Future()
    handle.set_result(object())
    client._acquire = Mock(return_value=(driver, handle))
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


def test_malformed_second_page_preserves_the_failed_response(read):
    call, send = read
    send.side_effect = [page([{"id": "first"}], cursor=object()), (None, (200, 0, {}, b'{"Documents":', None))]
    with pytest.raises(DecodeError) as caught:
        call([("first", "pk"), ("second", "pk")])
    assert caught.value.response.body() == b'{"Documents":'
    assert isinstance(caught.value.__cause__, json.JSONDecodeError)


def test_rows_and_charges_are_collected_across_pages(read):
    """Rows from every page are kept in page order, an empty page adds no rows, and the charges are added up."""
    call, send = read
    first, second = object(), object()
    pairs = [("same", "a"), ("other", "a"), ("same", "b"), ("same", "a"), ("missing", "b")]
    send.side_effect = [
        page([{"id": "same", "pk": "b"}], 2, cursor=first), page([], 0.5, cursor=second),
        page([{"id": "other", "pk": "a"}, {"id": "same", "pk": "a", "nested": [2]}], 3),
    ]
    result = call(pairs)
    assert [(row["id"], row["pk"]) for row in result] == [("same", "b"), ("other", "a"), ("same", "a")]
    assert result[-1]["nested"] == [2]
    assert result.get_response_headers() == {"x-ms-request-charge": "5.5"}
    assert [entry.kwargs["cursor"] for entry in send.call_args_list] == [None, first, second]


@pytest.mark.parametrize("charges", [(None, 2), (2, None), (0, 0)])
def test_read_items_distinguishes_incomplete_charge_from_zero(read, charges):
    call, send = read
    send.side_effect = [page([], charges[0], cursor=object()), page([{"id": "a"}], charges[1])]
    result = call([("a", "pk")])
    headers = result.get_response_headers()
    if None in charges:
        assert "x-ms-request-charge" not in headers
        assert result.diagnostics.request_charge is None
    else:
        assert float(headers["x-ms-request-charge"]) == result.diagnostics.request_charge == 0


def test_empty_read_notifies_handler_without_a_service_request(read_with_proxy):
    call, send, proxy = read_with_proxy
    seen = []
    proxy.client_connection._diagnostic_logging = DiagnosticLogging(None, seen.append)
    result = call([])
    send.assert_not_called()
    details, = seen
    assert result.diagnostics is details
    assert details.request_count == 0 and details.status_code is None and details.activity_id is None
    report = json.loads(str(details))
    assert report["summary"]["outcome"] == "success"
    assert report["summary"]["final_response_received"] is False
    assert "evidence_incomplete" not in report["summary"]
    assert report["routing"]["requests"] == 0 and report["attempts"] == []


def test_missing_or_empty_selection(read):
    """An empty list sends nothing; a list of missing items returns an empty result."""
    call, send = read
    assert call([]).get_response_headers() == {}
    send.assert_not_called()
    send.return_value = page([])
    result = call([("missing", "p")])
    assert result == []
    assert result.get_response_headers() == {}
    send.assert_called_once()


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
    # The first query on range 1 must not send range 0's token.
    assert observed["query"] == [("p", None), ("pk", None), ("p", "0:-1#8"), ("pk", "1:-1#8")]


@pytest.mark.parametrize("kwargs,expected", [({}, None), ({"max_fan_out": None}, None),
                                            ({"max_fan_out": 0}, None), ({"max_fan_out": 101}, 101)])
def test_fan_out_only_sets_the_read_many_plan_limit(read, kwargs, expected):
    call, send = read
    send.return_value = page([])
    call([("item", "pk")], **kwargs)
    assert send.call_args.args[1].max_fan_out == expected


@pytest.mark.parametrize("limit,error", [(False, TypeError), (1.5, TypeError), (-1, ValueError), (2**32, ValueError)])
def test_invalid_fan_out_fails_before_sending(read, limit, error):
    call, send = read
    with pytest.raises(error, match="max_fan_out"):
        call([("item", "pk")], max_fan_out=limit)
    send.assert_not_called()


def test_fan_out_rejection_keeps_service_error_and_suggests_max_fan_out(read):
    call, send = read
    send.return_value = None, (400, 20118, {"x-ms-substatus": "20118"}, b"plan too wide", None)
    with pytest.raises(CosmosHttpResponseError, match=r"plan too wide.*read_items\(max_fan_out") as raised:
        call([("item", "pk")])
    assert (raised.value.status_code, raised.value.sub_status) == (400, 20118)


def test_large_selection_is_planned_by_the_driver(read):
    """A large list is passed on in one call, in the requested order."""
    call, send = read
    pairs = [(str(i), str(i)) for i in range(2500)]
    send.return_value = page([])
    assert call(pairs) == []
    send.assert_called_once()
    selection = send.call_args.args[1].read_many_items
    assert [(item.item_id, item.partition_key.values[0]) for item in selection] == pairs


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
        return page(list(reversed(docs)))

    send.side_effect = respond
    result = call(pairs)
    assert result == docs[::-1]
    assert result[-1]["user/id"] is True and type(result[-2]["user/id"]) is int


def test_recovered_row_does_not_require_the_old_partition_key_path(read):
    call, send = read
    rows = [{"id": "x", "new_key": "p"}]
    send.return_value = page(rows)
    assert call([("x", "p")]) == rows


@pytest.mark.parametrize("items", [[], [("a", "p")]])
def test_oversized_page_size_rejected_before_backend(read, items):
    call, send = read
    with pytest.raises(ValueError, match="max_item_count"):
        call(items, max_item_count=2**63)
    send.assert_not_called()


@pytest.mark.parametrize("count", [-1, 2**32, 2**63 - 1])
def test_read_items_preserves_supported_page_size(read, count):
    call, send = read
    send.return_value = page([])
    call([("a", "p")], max_item_count=count)
    assert send.call_args.args[1].settings.query.max_item_count == count


@pytest.mark.parametrize("items,kwargs,error", [
    (None, {}, TypeError), ([("", "p")], {}, ValueError), ([("bad/id", "p")], {}, ValueError),
    ([("a", [])], {}, ValueError), ([("a", float("nan"))], {}, ValueError), ([("a", {"a": 1})], {}, TypeError),
    ([], {"max_concurrency": None}, TypeError), ([], {"executor": None}, TypeError),
    ([], {"consistency_level": None}, TypeError), ([], {"continuation": "token"}, TypeError),
    ([], {"feed_options": {"responsePayloadOnWriteDisabled": None}}, TypeError),
    ([], {"max_item_count": 0}, ValueError), ([], {"max_item_count": True}, TypeError),
    ([], {"max_integrated_cache_staleness_in_ms": False}, TypeError),
    ([], {"max_integrated_cache_staleness_in_ms": -1}, ValueError),
    ([], {"initial_headers": {"If-None-Match": "version"}}, TypeError),
    ([], {"feed_options": {"initialHeaders": {"X-MS-DocumentDB-PopulateQueryMetrics": "true"}}}, TypeError),
    ([], {"response_hook": None}, TypeError),
    ("ab", {}, TypeError), ([("a",)], {}, TypeError), ([("a", "p", "extra")], {}, TypeError),
    ([(3, "p")], {}, TypeError), ([("a", float("inf"))], {}, ValueError), ([("a", [object()])], {}, TypeError),
    ([], {"timeout": -0.5}, ValueError), ([], {"timeout": float("nan")}, ValueError), ([], {"timeout": True}, TypeError),
    ([], {"max_concurrency": 0}, TypeError),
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
    ({"availability_strategy": {"threshold_steps_ms": 10}}, "threshold_steps_ms"),
    ({"initial_headers": {"x-ms-documentdb-pre-trigger-include": "trigger"}}, "trigger"),
    ({"initial_headers": {"X-Ms-Start-Epk": "00"}}, "x-ms-start-epk"),
    ({"initial_headers": {"x-ms-end-epk": "01"}}, "x-ms-end-epk"),
    ({"initial_headers": {"X-MS-READ-KEY-TYPE": "EffectivePartitionKeyRange"}}, "x-ms-read-key-type"),
    ({"raw_response_hook": None}, "raw_response_hook"),
])
def test_unsupported_read_options(read, options, message):
    call, send = read
    with pytest.raises(TypeError, match=message):
        call([], **options)
    send.assert_not_called()


def test_no_response_error_uses_the_public_option_name(read):
    """The error names the public option, not the internal setting behind it."""
    call, _ = read
    with pytest.raises(TypeError, match="'no_response'") as caught:
        call([], no_response=True)
    assert "responsePayloadOnWriteDisabled" not in str(caught.value)


@pytest.mark.parametrize("elapsed", [0.25, 1, 1.3])
def test_driver_setup_counts_against_first_read_items_request(read_with_proxy, monkeypatch, elapsed):
    from azure.cosmos._backend import _read_many, item_client

    call, send, proxy = read_with_proxy
    clock = SimpleNamespace(now=100.0)
    clock.monotonic = lambda: clock.now
    monkeypatch.setattr(item_client, "time", clock)
    monkeypatch.setattr(_read_many, "time", clock)
    acquire = proxy.client_connection.item_client._acquire

    def slow_setup(*_):
        clock.now += elapsed
        return acquire.return_value

    acquire.side_effect = slow_setup
    if elapsed >= 1:
        with pytest.raises(CosmosClientTimeoutError):
            call([("a", "p")], timeout=1)
        send.assert_not_called()
    else:
        send.return_value = page([{"id": "a", "pk": "p"}])
        call([("a", "p")], timeout=1)
        assert send.call_args.kwargs["timeout_seconds"] == 1 - elapsed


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
    with pytest.raises(CosmosClientTimeoutError):
        call([("a", "p")], timeout=5)
    assert [entry.kwargs["timeout_seconds"] for entry in send.call_args_list] == [5, 2]


@pytest.mark.parametrize("timeout,expected", [(0, 1), (0.25, 0.25)])
def test_short_timeout_is_kept_and_zero_means_one_second(read, monkeypatch, timeout, expected):
    """A fraction of a second is used as given. Zero means one second."""
    from azure.cosmos._backend import _read_many, item_client

    call, send = read
    clock = SimpleNamespace(monotonic=lambda: 100.0)
    monkeypatch.setattr(item_client, "time", clock)
    monkeypatch.setattr(_read_many, "time", clock)
    send.return_value = page([{"id": "a", "pk": "p"}])
    call([("a", "p")], timeout=timeout)
    assert [entry.kwargs["timeout_seconds"] for entry in send.call_args_list] == [expected]


@pytest.mark.parametrize("regions,error", [
    ({"East US"}, TypeError), ([None, "East US"], TypeError), (["", "East US"], ValueError),
])
def test_invalid_excluded_locations_fail_before_read(read, regions, error):
    call, send = read
    with pytest.raises(error, match="excluded_locations"):
        call([("a", "p")], excluded_locations=regions)
    send.assert_not_called()


@pytest.mark.parametrize("regions", [["West US"], ("West US",)])
def test_options_reach_all_pages_and_do_not_mutate_input(read, regions):
    """Every page uses the caller's options, and the caller's dictionaries are not changed."""
    call, send = read
    send.side_effect = [page([], cursor=object()), page([])]
    options = {"x-test": "yes"}
    call([("a", "p")], initial_headers=options, session_token="new", excluded_locations=regions,
         session_capturing_disabled=False,
         read_consistency_strategy="Eventual", priority="High", throughput_bucket=2, max_item_count=1,
         availability_strategy=False, max_integrated_cache_staleness_in_ms=500, timeout=5)
    assert options == {"x-test": "yes"}
    for entry in send.call_args_list:
        assert 0 < entry.kwargs["timeout_seconds"] <= 5
        prepared = entry.args[1]
        assert prepared.headers == {"x-test": "yes"}
        settings = prepared.settings
        assert settings.query.max_item_count == 1 and settings.item.max_staleness_ms == 500
        assert settings.read_consistency_strategy == "Eventual" and settings.session_token == "new"
        assert settings.session_capturing_disabled is False
        assert settings.excluded_locations == ("West US",) and not settings.hedging.enabled
        assert settings.priority == "High" and settings.throughput_bucket == 2


@pytest.mark.parametrize("kwargs,expected", [
    ({"max_integrated_cache_staleness_in_ms": 500}, 500),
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
    assert call([("a", Store.NORTH), ("a", Region("north")), ("a", Price(1.5))]) == rows[::-1]
    assert [item.partition_key.values for item in send.call_args.args[1].read_many_items] == [
        (1,), ("north",), (1.5,),
    ]


def test_first_page_failure_raises_once(read):
    """A failure on the first page raises and is not retried by the SDK."""
    call, send = read
    body = json.dumps({"code": "Failed", "message": "Injected service failure"}).encode()
    send.return_value = (None, (503, 0, {}, body, None))
    with pytest.raises(CosmosHttpResponseError) as caught:
        call([("a", "p")])
    assert caught.value.status_code == 503
    assert send.call_count == 1


def test_container_lookup_failure_raises_a_service_error(read_with_proxy):
    """If the container lookup fails, the caller gets the service's status code."""
    call, send, proxy = read_with_proxy
    driver, _ = proxy.client_connection.item_client._acquire.return_value
    send.side_effect = driver._DriverResponseError((404, 0, {}, b'{"message":"missing container"}', None))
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
    send.side_effect = [page([{"id": "a", "pk": "p"}], cursor=object()), (None, (status, 0, headers, body, None))]
    with pytest.raises(CosmosHttpResponseError) as caught:
        call([("a", "p")])
    assert caught.value.status_code == status and "Injected service failure" in str(caught.value)
    assert {name: caught.value.headers[name] for name in headers} == headers
    assert send.call_count == 2


@pytest.mark.asyncio
async def test_cancelled_second_read_does_not_reuse_first_response():
    proxy, send = reader(True)
    activity = "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa"
    entered = asyncio.Event()

    async def fetch(*args, **kwargs):
        if kwargs["cursor"] is None:
            *prefix, raw = page([], cursor=object(), headers={"x-ms-activity-id": activity})
            return (*prefix, (*raw[:-1], (1, "summary")))
        entered.set()
        await asyncio.Future()

    # Python 3.10 can replace CancelledError when it crosses a task boundary.
    async def read():
        with pytest.raises(asyncio.CancelledError) as caught:
            await proxy.read_items([("a", "p")])
        return caught.value.diagnostics

    send.side_effect = fetch
    task = asyncio.create_task(read())
    await asyncio.wait_for(entered.wait(), 2)
    task.cancel()
    details = await task
    assert details.request_count is None and details.activity_id is None and details.status_code is None
    report = json.loads(str(details))
    summary = report["summary"]
    assert summary["final_response_received"] is None and summary["outcome"] == "unknown"
    assert (summary["last_response_status"], summary["last_response_activity_id"]) == (200, activity)
    assert report["routing"]["requests"] is None and summary["evidence_incomplete"]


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
        [("a", "p")], timeout=None if cancel else 1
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
