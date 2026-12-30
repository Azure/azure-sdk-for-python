# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Offline tests for read_feed_ranges, feed_range_from_partition_key and is_feed_range_subset."""

import asyncio
from concurrent.futures import Future, ThreadPoolExecutor
import json
import threading
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest
from azure.core.exceptions import DecodeError

from azure.cosmos._backend import item_client as item_client_module
from azure.cosmos._backend.item_client import ItemOperationClient
from azure.cosmos._backend.partition_key_input import BindingPartitionKey as RequestPartitionKey, UNDEFINED_PARTITION_KEY
from azure.cosmos._helpers import _feed_ranges
from azure.cosmos._backend import _resource_request
from azure.cosmos.aio._container import ContainerProxy as AsyncContainerProxy
from azure.cosmos.container import ContainerProxy
from azure.cosmos.exceptions import CosmosClientTimeoutError, CosmosHttpResponseError
from azure.cosmos.partition_key import NonePartitionKeyValue, NullPartitionKeyValue, _Empty, _Undefined

RANGES = {"PartitionKeyRanges": [
    {"minInclusive": "", "maxExclusive": "7f"}, {"minInclusive": "7F", "maxExclusive": "FF"},
]}
EXPECTED = [
    {"Range": {"min": "", "max": "7F", "isMinInclusive": True, "isMaxInclusive": False}},
    {"Range": {"min": "7F", "max": "FF", "isMinInclusive": True, "isMaxInclusive": False}},
]
FULL = {"Range": {"min": "", "max": "FF", "isMinInclusive": True, "isMaxInclusive": False}}


class _Service:
    """A container whose feed-range requests are answered by a fake driver."""

    def __init__(self, asynchronous, monkeypatch):
        self.asynchronous = asynchronous
        self.sent = []
        self.now = 1000.0
        # Tests can set these to hold a request open before it is sent.
        self.before_send = self.before_send_async = None
        self.replies = {
            "read_feed_ranges": (200, RANGES),
            "feed_range_from_partition_key": (200, {"Range": dict(FULL["Range"], min="0a", max="0b")}),
        }
        clock = SimpleNamespace(monotonic=lambda: self.now)
        monkeypatch.setattr(item_client_module, "time", clock)
        monkeypatch.setattr(_resource_request, "time", clock)
        backend = ItemOperationClient({})
        self.connection = SimpleNamespace(item_client=backend, default_headers={}, last_response_headers={})
        module = SimpleNamespace(_DriverResponseError=type("DriverError", (Exception,), {}),
                                 _DriverTransportError=ConnectionError)
        for op in self.replies:
            setattr(module, op, self._send)
            setattr(module, op + "_async", self._send_async)
        handle = Future()
        handle.set_result("handle")
        backend._acquire = Mock(return_value=(module, handle))
        self.proxy = (AsyncContainerProxy if asynchronous else ContainerProxy)(self.connection, "dbs/db", "orders")

    def _send(self, _handle, prepared, **options):
        if self.before_send:
            self.before_send()
        self.sent.append((prepared, options))
        status, body = self.replies[prepared.op]
        body = body if isinstance(body, bytes) else json.dumps(body).encode()
        return status, 0, {"x-ms-request-charge": "1", "x-ms-activity-id": str(len(self.sent))}, body, None

    async def _send_async(self, handle, prepared, **options):
        if self.before_send_async:
            await self.before_send_async()
        return self._send(handle, prepared, **options)

    def run(self, value):
        return asyncio.run(value) if self.asynchronous else value

    def collect(self, pager):
        async def run():
            return [item async for item in pager]
        return asyncio.run(run()) if self.asynchronous else list(pager)

    def pages(self, pager):
        async def run():
            return [[item async for item in page] async for page in pager.by_page()]
        return asyncio.run(run()) if self.asynchronous else [list(page) for page in pager.by_page()]


@pytest.fixture(params=[False, True], ids=["sync", "async"])
def service(request, monkeypatch):
    return _Service(request.param, monkeypatch)


@pytest.mark.parametrize("options", [
    pytest.param({}, id="default"),
    pytest.param({"tracing_options": {"enabled": False}}, id="disabled-option"),
    pytest.param({"tracing_attributes": {"app.operation": "split-work"}}, id="attributes"),
])
def test_read_feed_ranges_is_lazy_and_reads_once(service, options):
    pager = service.proxy.read_feed_ranges(**options)
    assert service.sent == []
    assert service.collect(pager) == EXPECTED
    [(prepared, _)] = service.sent
    assert prepared.op == "read_feed_ranges"
    assert prepared.container_link == "dbs/db/colls/orders"
    assert json.loads(prepared.body_bytes) == {"forceRefresh": False}
    assert pager.get_response_headers()["x-ms-activity-id"] == "1"
    assert pager.diagnostics.activity_id == "1"


def test_by_page_again_returns_copies_without_another_request(service):
    pager = service.proxy.read_feed_ranges(force_refresh=True)
    first = service.collect(pager)
    first[0]["Range"]["min"] = "changed"
    assert service.pages(pager) == [EXPECTED]
    assert service.pages(pager) == [EXPECTED]
    assert len(service.sent) == 1
    assert json.loads(service.sent[0][0].body_bytes) == {"forceRefresh": True}


def test_each_call_reads_again_and_keeps_its_own_headers(service):
    first = service.proxy.read_feed_ranges()
    second = service.proxy.read_feed_ranges()
    assert service.collect(first) == service.collect(second) == EXPECTED
    assert len(service.sent) == 2
    assert first.get_response_headers()["x-ms-activity-id"] == "1"
    assert second.get_response_headers()["x-ms-activity-id"] == "2"


@pytest.mark.parametrize("service", [False], ids=["sync"], indirect=True)
def test_two_threads_reading_one_result_at_once_send_one_request(service):
    started, release = threading.Event(), threading.Event()

    def hold():
        started.set()
        assert release.wait(timeout=5)

    service.before_send = hold
    pager = service.proxy.read_feed_ranges()
    with ThreadPoolExecutor(max_workers=1) as executor:
        first = executor.submit(lambda: list(next(pager.by_page())))
        try:
            assert started.wait(timeout=5)
            with pytest.raises(RuntimeError, match="in parallel"):
                next(pager.by_page())
        finally:
            release.set()
        assert first.result(timeout=5) == EXPECTED
    assert len(service.sent) == 1


@pytest.mark.parametrize("service", [True], ids=["async"], indirect=True)
def test_two_tasks_reading_one_result_at_once_send_one_request(service):
    async def run():
        started, release = asyncio.Event(), asyncio.Event()

        async def hold():
            started.set()
            await release.wait()

        service.before_send_async = hold
        pager = service.proxy.read_feed_ranges()
        first = asyncio.create_task(pager.by_page().__anext__())
        try:
            await asyncio.wait_for(started.wait(), timeout=5)
            with pytest.raises(RuntimeError, match="in parallel"):
                await asyncio.wait_for(pager.by_page().__anext__(), timeout=5)
        finally:
            release.set()
        assert [item async for item in await first] == EXPECTED
        assert len(service.sent) == 1

    asyncio.run(run())


@pytest.mark.parametrize("service", [True], ids=["async"], indirect=True)
def test_cancelled_read_can_be_read_again(service):
    async def run():
        started, release = asyncio.Event(), asyncio.Event()

        async def hold():
            started.set()
            await release.wait()

        service.before_send_async = hold
        pager = service.proxy.read_feed_ranges()
        attempt = asyncio.create_task(pager.by_page().__anext__())
        await asyncio.wait_for(started.wait(), timeout=5)
        attempt.cancel()
        with pytest.raises(asyncio.CancelledError):
            await attempt
        assert pager.get_response_headers() == {}
        release.set()
        assert [item async for item in pager] == EXPECTED
        assert len(service.sent) == 1

    asyncio.run(run())


@pytest.mark.parametrize("force_refresh", [None, 1, "true"])
def test_force_refresh_must_be_a_bool(service, force_refresh):
    with pytest.raises(TypeError, match="force_refresh must be a bool"):
        service.proxy.read_feed_ranges(force_refresh=force_refresh)


@pytest.mark.parametrize("name", [
    "session_token", "partition_key", "max_item_count", "priority",
])
def test_read_feed_ranges_rejects_unsupported_options(service, name):
    with pytest.raises(TypeError, match=f"unexpected keyword arguments: '{name}'"):
        service.proxy.read_feed_ranges(**{name: "x"})


@pytest.mark.parametrize("timeout,error", [(-1, ValueError), ("5", TypeError), (True, TypeError)])
def test_read_feed_ranges_rejects_invalid_timeouts(service, timeout, error):
    with pytest.raises(error, match="timeout"):
        service.proxy.read_feed_ranges(timeout=timeout)


@pytest.mark.parametrize("timeout,expected", [(0, 1), (0.25, 0.25)])
def test_short_timeout_is_kept_and_zero_means_one_second(service, timeout, expected):
    """A fraction of a second is used as given. Zero means one second."""
    assert service.collect(service.proxy.read_feed_ranges(timeout=timeout)) == EXPECTED
    assert service.sent[0][1]["timeout_seconds"] == pytest.approx(expected)


def test_time_limit_starts_when_iteration_starts(service):
    pager = service.proxy.read_feed_ranges(timeout=5)
    service.now += 60
    assert service.collect(pager) == EXPECTED
    assert service.sent[0][1]["timeout_seconds"] == pytest.approx(5)


def test_time_limit_used_up_before_sending_raises_timeout(service):
    pager = service.proxy.read_feed_ranges(timeout=5)
    service.connection.item_client._acquire.side_effect = lambda *_: (
        setattr(service, "now", service.now + 10) or service.connection.item_client._acquire.return_value)
    with pytest.raises(CosmosClientTimeoutError):
        service.collect(pager)
    assert service.sent == []


def test_continuation_token_is_rejected(service):
    pages = service.proxy.read_feed_ranges().by_page("token")
    with pytest.raises(ValueError, match="does not support continuation tokens"):
        if service.asynchronous:
            asyncio.run(pages.__anext__())
        else:
            next(pages)


def test_ranges_keep_the_service_order(service):
    service.replies["read_feed_ranges"] = (200, {"PartitionKeyRanges": [
        {"minInclusive": "7f", "maxExclusive": "FF"}, {"minInclusive": "", "maxExclusive": "7f"},
    ]})
    assert service.collect(service.proxy.read_feed_ranges()) == [EXPECTED[1], EXPECTED[0]]


def test_response_that_arrives_after_the_time_limit_is_not_kept(service, monkeypatch):
    parse = _feed_ranges._parse_ranges

    def slow_parse(response):
        service.now += 10
        return parse(response)

    monkeypatch.setattr(_feed_ranges, "_parse_ranges", slow_parse)
    pager = service.proxy.read_feed_ranges(timeout=5)
    with pytest.raises(CosmosClientTimeoutError):
        service.collect(pager)
    monkeypatch.setattr(_feed_ranges, "_parse_ranges", parse)
    assert service.pages(pager) == [EXPECTED]
    assert len(service.sent) == 2


@pytest.mark.parametrize("body,message", [
    ({"PartitionKeyRanges": []}, "nonempty list"),
    ({"PartitionKeyRanges": [5]}, "index 0"),
    ({"PartitionKeyRanges": [{"minInclusive": 1, "maxExclusive": "FF"}]}, "bounds must be strings"),
    ([], "not a JSON object"),
    (None, "not a JSON object"),
    ({}, "nonempty list"),
    ({"PartitionKeyRanges": {"minInclusive": "", "maxExclusive": "FF"}}, "nonempty list"),
    ([["PartitionKeyRanges", [{"minInclusive": "", "maxExclusive": "FF"}]]], "not a JSON object"),
])
def test_invalid_read_feed_ranges_responses_fail(service, body, message):
    service.replies["read_feed_ranges"] = (200, body)
    with pytest.raises(ValueError, match=message):
        service.collect(service.proxy.read_feed_ranges())


def test_malformed_range_response_preserves_body(service):
    service.replies["read_feed_ranges"] = (200, b"not JSON")
    with pytest.raises(DecodeError, match="Expecting value") as caught:
        service.collect(service.proxy.read_feed_ranges())
    assert caught.value.response.body() == b"not JSON"


def test_service_error_is_raised(service):
    service.replies["read_feed_ranges"] = (503, {"message": "busy"})
    with pytest.raises(CosmosHttpResponseError) as caught:
        service.collect(service.proxy.read_feed_ranges())
    assert caught.value.status_code == 503


@pytest.mark.parametrize("value,expected", [
    ("a", RequestPartitionKey("components", ("a",))),
    (["a", 1], RequestPartitionKey("components", ("a", 1))),
    (["a"], RequestPartitionKey("components", ("a",))),
    ({}, RequestPartitionKey("components", (UNDEFINED_PARTITION_KEY,))),
    (["a", {}], RequestPartitionKey("components", ("a", UNDEFINED_PARTITION_KEY))),
    (["a", NonePartitionKeyValue], RequestPartitionKey("components", ("a", UNDEFINED_PARTITION_KEY))),
    (["a", NullPartitionKeyValue], RequestPartitionKey("components", ("a", None))),
    ((NullPartitionKeyValue, NonePartitionKeyValue), RequestPartitionKey("components", (None, UNDEFINED_PARTITION_KEY))),
    (["a", _Undefined()], RequestPartitionKey("components", ("a", UNDEFINED_PARTITION_KEY))),
    (["a", _Empty()], RequestPartitionKey("components", ("a", None))),
    (NonePartitionKeyValue, RequestPartitionKey("empty_sentinel")),
])
def test_partition_key_conversion(value, expected):
    assert _feed_ranges._feed_range_key(value) == expected


def test_feed_range_from_partition_key_returns_upper_case_bounds(service):
    result = service.run(service.proxy.feed_range_from_partition_key("p1"))
    assert result.diagnostics.operation_name == "feed_range_from_partition_key"
    assert result == {"Range": {"min": "0A", "max": "0B", "isMinInclusive": True, "isMaxInclusive": False}}
    [(prepared, _)] = service.sent
    assert prepared.op == "feed_range_from_partition_key"
    assert prepared.partition_key == RequestPartitionKey("components", ("p1",))
    assert service.connection.last_response_headers["x-ms-activity-id"] == "1"


def test_partition_key_lookup_uses_client_timeout(service):
    service.connection.item_client._default_timeout = 5
    service.run(service.proxy.feed_range_from_partition_key("p1"))
    assert service.sent[0][1]["timeout_seconds"] == 5


def test_partition_key_lookup_shares_timeout_with_metadata_read(service, monkeypatch):
    service.connection.item_client._default_timeout = 5

    def read_properties(*, _resource_deadline):
        assert _resource_deadline == service.now + 5
        service.now += 3
        return {"partitionKey": {"systemKey": False}}

    lookup = AsyncMock(side_effect=read_properties) if service.asynchronous else read_properties
    monkeypatch.setattr(service.proxy, "_get_properties", lookup)
    service.run(service.proxy.feed_range_from_partition_key(NonePartitionKeyValue))
    assert service.sent[0][1]["timeout_seconds"] == 2


def test_partition_key_lookup_rejects_late_result(service):
    service.connection.item_client._default_timeout = 5
    service.before_send = lambda: setattr(service, "now", service.now + 6)
    with pytest.raises(CosmosClientTimeoutError):
        service.run(service.proxy.feed_range_from_partition_key("p1"))


def test_feed_range_from_partition_key_checks_the_response(service):
    service.replies["feed_range_from_partition_key"] = (200, {"Range": {"min": "", "max": "FF"}})
    with pytest.raises(ValueError, match="whether each bound is included"):
        service.run(service.proxy.feed_range_from_partition_key("p1"))


def test_is_feed_range_subset_does_not_acquire_a_driver(service):
    service.connection.item_client._acquire.side_effect = AssertionError("Unexpected driver setup")
    assert service.run(service.proxy.is_feed_range_subset(FULL, EXPECTED[0])) is True
    assert service.run(service.proxy.is_feed_range_subset(EXPECTED[0], FULL)) is False


@pytest.mark.parametrize("operation", ["read_feed_ranges", "feed_range_from_partition_key"])
def test_feed_range_lookup_reports_a_driver_timeout_without_a_python_deadline(service, operation):
    def timed_out():
        error = TimeoutError("lookup timed out")
        error._cosmos_client_operation_timeout = True
        raise error

    service.before_send = timed_out
    with pytest.raises(CosmosClientTimeoutError):
        if operation == "read_feed_ranges":
            service.collect(service.proxy.read_feed_ranges())
        else:
            service.run(service.proxy.feed_range_from_partition_key("p1"))


def _with(**changes):
    return {"Range": dict(FULL["Range"], **changes)}


@pytest.mark.parametrize("child,error,message", [
    ("not a range", TypeError, "must be a feed-range dictionary"),
    ({"Range": FULL["Range"], "extra": 1}, ValueError, "only a 'Range' field"),
    ({"Range": []}, TypeError, "'Range' must be a dictionary"),
    ({"Range": {"min": "", "max": "FF"}}, ValueError, "bounds and flags"),
    (_with(isMinInclusive="true"), TypeError, "True or False"),
    (_with(max=255), TypeError, "string bounds"),
    (_with(max="F"), ValueError, "even number of digits"),
    (_with(max="GG"), ValueError, "hexadecimal"),
    (_with(min="80", max="7F"), ValueError, "lower bound above its upper bound"),
])
def test_is_feed_range_subset_rejects_invalid_ranges_before_sending(service, child, error, message):
    with pytest.raises(error, match=message):
        service.run(service.proxy.is_feed_range_subset(FULL, child))
    assert service.sent == []


@pytest.mark.parametrize("max_inclusive", [False, True])
def test_is_feed_range_subset_rejects_empty_parent_and_child(service, max_inclusive):
    empty = _with(min="2928", max="2928", isMinInclusive=False, isMaxInclusive=max_inclusive)
    for parent, child in [(FULL, empty), (empty, FULL)]:
        with pytest.raises(ValueError, match="must include its lower bound"):
            service.run(service.proxy.is_feed_range_subset(parent, child))
    assert service.sent == []


@pytest.mark.parametrize("parent,child,expected", [
    (_with(min="80", isMaxInclusive=True), _with(min="80", isMaxInclusive=True), True),
    (_with(min="80", isMinInclusive=False, isMaxInclusive=True), _with(min="80", max="90"), False),
    (_with(min="00", isMinInclusive=False, isMaxInclusive=True), _with(min="80", max="90"), True),
    (_with(min="80"), _with(min="FF", isMaxInclusive=True), False),
    (_with(min="90", max="A0"), _with(min="90", max="90", isMaxInclusive=True), True),
    (_with(min="90", max="A0"), _with(min="A0", max="A0", isMaxInclusive=True), False),
])
def test_is_feed_range_subset_respects_included_and_excluded_bounds(service, parent, child, expected):
    assert service.run(service.proxy.is_feed_range_subset(parent, child)) is expected
    assert service.sent == []


def test_trailing_zero_bytes_do_not_change_a_bound():
    _feed_ranges.validate_subset_ranges(FULL, _with(min="80", max="8000"))
