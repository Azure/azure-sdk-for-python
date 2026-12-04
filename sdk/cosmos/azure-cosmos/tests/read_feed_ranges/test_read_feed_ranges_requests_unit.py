# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for
# license information.
# -------------------------------------------------------------------------
"""Offline tests for ``read_feed_ranges`` and ``feed_range_from_partition_key``.

They cover option checks, the requests that are built, how responses are read,
and that each call returns its own results and headers. Fake responses are used,
so these tests do not cover live partition splits or cache refreshes.
"""
from __future__ import annotations
from common.typed_requests import partition_key_header_text

from types import SimpleNamespace
import asyncio
import inspect
import json
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from typing import get_type_hints
from unittest.mock import AsyncMock, Mock

import pytest

from azure.cosmos._helpers._client_context import CosmosClientContext
from azure.cosmos import ContainerProxy
from azure.cosmos.exceptions import CosmosClientTimeoutError, CosmosResourceNotFoundError
from azure.cosmos.aio import ContainerProxy as AsyncContainerProxy
from azure.cosmos._backend.contracts import BackendResponse
from azure.cosmos._backend.partition_key_input import BindingPartitionKey, UNDEFINED_PARTITION_KEY
from azure.cosmos.partition_key import NonePartitionKeyValue, _Undefined
from azure.cosmos._backend.cosmos_adapter import CosmosAdapter
from azure.cosmos._cosmos_responses import CosmosAsyncItemPaged, CosmosItemPaged
from azure.cosmos.aio._backend.cosmos_adapter import AsyncCosmosAdapter
from azure.cosmos._backend.operations import OP_FEED_RANGE_FROM_PARTITION_KEY
from azure.cosmos._feed_range_requests import (
    build_partition_key_range_request,
    build_read_feed_ranges_request,
    is_read_feed_ranges_supported,
    parse_partition_key_range_payload,
    parse_read_feed_ranges_payload,
)



def test_parser_preserves_order_and_normalizes_multi_range_bounds():
    """Ranges keep their order and their bounds are upper-cased."""
    raw = [
        {"minInclusive": "", "maxExclusive": "3fffffffffffffff"},
        {"minInclusive": "3fffffffffffffff", "maxExclusive": "7fffffffffffffff"},
        {"minInclusive": "7fffffffffffffff", "maxExclusive": "ff"},
    ]

    assert parse_read_feed_ranges_payload({"PartitionKeyRanges": raw}) == [
        {"Range": {"min": low, "max": high, "isMinInclusive": True, "isMaxInclusive": False}}
        for low, high in (("", "3FFFFFFFFFFFFFFF"), ("3FFFFFFFFFFFFFFF", "7FFFFFFFFFFFFFFF"),
                          ("7FFFFFFFFFFFFFFF", "FF"))
    ]


def test_parser_rejects_missing_partition_key_ranges():
    """A missing range list raises the expected public parsing error."""
    with pytest.raises(ValueError):
        parse_read_feed_ranges_payload({})


def test_parser_rejects_non_list_partition_key_ranges():
    """A non-list range value raises the expected public parsing error."""
    with pytest.raises(ValueError):
        parse_read_feed_ranges_payload({"PartitionKeyRanges": {"minInclusive": ""}})


def test_parser_rejects_non_object_entry():
    """A non-object range entry raises the expected public parsing error."""
    with pytest.raises(ValueError):
        parse_read_feed_ranges_payload({"PartitionKeyRanges": ["not-an-object"]})


def test_parser_rejects_non_string_bounds():
    """Non-string boundaries raise the expected public parsing error."""
    with pytest.raises(ValueError):
        parse_read_feed_ranges_payload(
            {"PartitionKeyRanges": [{"minInclusive": 0, "maxExclusive": 1}]}
        )


def test_read_feed_ranges_supported_without_options():
    """A call with no extra options is supported."""
    assert is_read_feed_ranges_supported(kwargs={}) is True


def test_read_feed_ranges_not_supported_with_extra_options():
    """A call with an unsupported option is not supported."""
    assert (
        is_read_feed_ranges_supported(
            kwargs={"partition_key": "x"}
        )
        is False
    )



def test_feed_range_from_partition_key_builds_prepared_request():
    """The request targets the correct container and partition key."""
    prepared = build_partition_key_range_request(
        container_link="/dbs/d/colls/c/",
        partition_key_value="customerA",
    )
    assert prepared.op == OP_FEED_RANGE_FROM_PARTITION_KEY
    assert prepared.container_link == "dbs/d/colls/c"
    assert partition_key_header_text(prepared) == '["customerA"]'
    assert prepared.body_bytes == b""


def test_feed_range_from_partition_key_payload_round_trips_and_normalizes_case():
    """The returned feed range has upper-case bounds and can be passed back unchanged."""
    parsed = parse_partition_key_range_payload(
        {"Range": {"min": "3c", "max": "3cff", "isMinInclusive": True, "isMaxInclusive": False}}
    )
    assert parsed == {
        "Range": {"min": "3C", "max": "3CFF", "isMinInclusive": True, "isMaxInclusive": False}
    }


def test_feed_range_from_partition_key_payload_requires_range_object():
    """A missing or invalid range raises the expected public parsing error."""
    with pytest.raises(ValueError):
        parse_partition_key_range_payload({})
    with pytest.raises(ValueError):
        parse_partition_key_range_payload({"Range": "not-an-object"})


def test_feed_range_from_partition_key_payload_requires_string_bounds():
    """Missing or non-string boundaries raise the expected public parsing error."""
    with pytest.raises(ValueError):
        parse_partition_key_range_payload(
            {"Range": {"max": "3cff", "isMinInclusive": True, "isMaxInclusive": False}}
        )
    with pytest.raises(ValueError):
        parse_partition_key_range_payload(
            {"Range": {"min": 60, "max": "3cff", "isMinInclusive": True, "isMaxInclusive": False}}
        )


def test_feed_range_from_partition_key_payload_requires_boolean_flags():
    """Missing or non-boolean boundary flags raise the expected public error."""
    with pytest.raises(ValueError):
        parse_partition_key_range_payload(
            {"Range": {"min": "3c", "max": "3cff", "isMaxInclusive": False}}
        )
    with pytest.raises(ValueError):
        parse_partition_key_range_payload(
            {"Range": {"min": "3c", "max": "3cff", "isMinInclusive": "true", "isMaxInclusive": False}}
        )


class _RecordingBackend(CosmosAdapter):
    name = "rust"

    def __init__(self):
        self.requests = []
        self.deadlines = []
        self.error = None
        self.response = BackendResponse(
            200, 0,
            {"content-type": "application/json", "x-ms-item-count": "0"},
            b'{"PartitionKeyRanges":[{"minInclusive":"","maxExclusive":"FF"}]}',
        )

    def execute(self, prepared, *, deadline=None):
        self.requests.append(prepared)
        self.deadlines.append(deadline)
        if self.error is not None:
            raise self.error
        return self.response


class _AsyncRecordingBackend(AsyncCosmosAdapter):
    name = "rust"

    def __init__(self):
        self.recording = _RecordingBackend()
        self.started = None
        self.release = None

    async def execute(self, prepared, *, deadline=None):
        if self.started is not None:
            self.started.set()
            await self.release.wait()
        return self.recording.execute(prepared, deadline=deadline)


def _container(async_client=False):
    backend = _AsyncRecordingBackend() if async_client else _RecordingBackend()
    connection = SimpleNamespace(
        _adapter=backend,
        last_response_headers={"previous": "response"},
    )
    proxy_type = AsyncContainerProxy if async_client else ContainerProxy
    container = proxy_type.__new__(proxy_type)
    container._client_context = CosmosClientContext(backend, response_state=connection)
    container._response_state = connection
    container.container_link = "dbs/sales/colls/orders"
    container._get_properties_with_options = AsyncMock() if async_client else Mock()
    return container, backend.recording if async_client else backend



@pytest.mark.parametrize("async_client", [False, True])
@pytest.mark.parametrize("missing", [NonePartitionKeyValue, _Undefined(), {}])
def test_feed_range_from_partition_key_dispatch_preserves_missing_components(async_client, missing):
    """A missing partition key value is sent as an undefined component."""
    container, recording = _container(async_client)
    expected = {
        "Range": {
            "min": "11622DAA78F835834610ABE56EFF5CB5",
            "max": "11622DAA78F835834610ABE56EFF5CB5FF",
            "isMinInclusive": True,
            "isMaxInclusive": False,
        }
    }
    recording.response = BackendResponse(200, 0, {}, json.dumps(expected).encode())
    result = container.feed_range_from_partition_key([missing])
    if async_client:
        result = asyncio.run(result)
    assert result == expected
    assert len(recording.requests) == 1
    assert recording.requests[0].partition_key == BindingPartitionKey(
        "components", (UNDEFINED_PARTITION_KEY,)
    )
    container._get_properties_with_options.assert_not_called()


async def _collect_async(values):
    return [value async for value in values]


def _collect(values, async_client):
    return asyncio.run(_collect_async(values)) if async_client else list(values)


@pytest.mark.parametrize("async_client", [False, True])
@pytest.mark.parametrize("value", [None, 0, 1, "false", "true", [], {}, object()])
def test_read_feed_ranges_rejects_non_boolean_refresh_before_execution(async_client, value):
    """A ``force_refresh`` value that is not True or False raises TypeError and sends no request."""
    container, recording = _container(async_client)
    with pytest.raises(TypeError, match="force_refresh.*bool"):
        container.read_feed_ranges(force_refresh=value)
    assert not recording.requests


@pytest.mark.parametrize("value", [None, 0, 1, "false", [], {}])
def test_read_feed_ranges_builder_does_not_coerce_refresh(value):
    """The request builder does not turn other values into True or False."""
    with pytest.raises(TypeError, match="force_refresh.*bool"):
        build_read_feed_ranges_request(container_link="dbs/sales/colls/orders", force_refresh=value)


@pytest.mark.parametrize("async_client", [False, True])
@pytest.mark.parametrize("options", [
    {"response_hook": None}, {"timeout": 5, "response_hook": None},
    {"excluded_locations": ["West US"]}, {"max_item_count": 1},
    {"initial_headers": {"x-customer": "orders"}}, {"request_options": {}},
    {"unknown_option": False},
    {"availability_strategy": object()}, {"raw_request_hook": None},
    {"raw_response_hook": None}, {"transport": object()},
])
def test_read_feed_ranges_rejects_extra_options_before_sending(async_client, options):
    """Unsupported options raise TypeError when the method is called, and no request is sent."""
    container, recording = _container(async_client)
    with pytest.raises(TypeError):
        container.read_feed_ranges(**options)
    assert not recording.requests
    container._get_properties_with_options.assert_not_called()


@pytest.mark.parametrize("async_client", [False, True])
@pytest.mark.parametrize("force_refresh", [False, True])
@pytest.mark.parametrize("timeout", [None, 5])
def test_read_feed_ranges_is_lazy_and_returns_an_owned_result(async_client, force_refresh, timeout, monkeypatch):
    """The request is sent once, when results are first read.

    Changing a returned value or making other calls does not change the stored
    results or their headers.
    """
    clock = [100.0]
    monkeypatch.setattr(time, "monotonic", lambda: clock[0])
    container, recording = _container(async_client)
    results = container.read_feed_ranges(force_refresh=force_refresh, timeout=timeout)
    assert not recording.requests
    assert results.get_response_headers() == {}
    values = _collect(results, async_client)
    assert values == [{"Range": {"min": "", "max": "FF", "isMinInclusive": True, "isMaxInclusive": False}}]
    assert len(recording.requests) == 1
    assert recording.deadlines == [None if timeout is None else 105]
    assert json.loads(recording.requests[0].body_bytes) == {"forceRefresh": force_refresh}
    assert results.get_response_headers() == {"content-type": "application/json", "x-ms-item-count": "0"}
    assert container.last_response_headers == {"previous": "response"}
    values[0]["Range"]["max"] = "changed by the customer"
    clock[0] += 100
    if async_client:

        async def repeat():
            pages = results.by_page()
            return await _collect_async(await pages.__anext__())

        again = asyncio.run(repeat())
    else:
        again = list(next(results.by_page()))
    assert again[0]["Range"]["max"] == "FF"
    assert len(recording.requests) == 1
    headers = results.get_response_headers()
    headers["x-ms-item-count"] = "changed"
    container.last_response_headers["x-ms-item-count"] = "another call"
    assert results.get_response_headers()["x-ms-item-count"] == "0"
    container._get_properties_with_options.assert_not_called()


@pytest.mark.parametrize("async_client", [False, True])
@pytest.mark.parametrize("timeout", [True, False, 0, -1, 0.5, "5", float("inf"), float("nan"), 2**64])
def test_read_feed_ranges_rejects_invalid_timeout_without_dispatch(async_client, timeout):
    """An invalid timeout raises an error when the method is called, and no request is sent.

    A value that is not a number, including a boolean or text, raises TypeError. A
    number below one second, infinity, NaN, or a value that is too large raises ValueError.
    """
    container, recording = _container(async_client)
    expected = TypeError if isinstance(timeout, (bool, str)) else ValueError
    with pytest.raises(expected, match="read_feed_ranges timeout"):
        container.read_feed_ranges(timeout=timeout)
    assert not recording.requests
    container._get_properties_with_options.assert_not_called()


@pytest.mark.parametrize("async_client", [False, True])
def test_read_feed_ranges_does_not_cache_success_after_deadline(async_client, monkeypatch):
    """A response that arrives after the timeout is not kept; reading again sends a new request."""
    from azure.cosmos._helpers import _feed_range_operations as operations

    clock = [100.0]
    monkeypatch.setattr(time, "monotonic", lambda: clock[0])
    original_parse = operations.parse_read_feed_ranges_payload

    def parse(payload):
        value = original_parse(payload)
        clock[0] += 5
        return value

    monkeypatch.setattr(operations, "parse_read_feed_ranges_payload", parse)
    container, recording = _container(async_client)
    results = container.read_feed_ranges(timeout=5)
    with pytest.raises(CosmosClientTimeoutError):
        _collect(results, async_client)
    monkeypatch.setattr(operations, "parse_read_feed_ranges_payload", original_parse)
    if async_client:

        async def retry():
            return await _collect_async(await results.by_page().__anext__())

        values = asyncio.run(retry())
    else:
        values = list(next(results.by_page()))
    assert len(values) == 1
    assert recording.deadlines == [105, 110]


@pytest.mark.asyncio
async def test_read_feed_ranges_timeout_releases_async_fetch_for_retry():
    """After an async read times out, the results can be read again."""
    container, recording = _container(True)
    backend = container._response_state._adapter
    backend.started, backend.release = asyncio.Event(), asyncio.Event()
    results = container.read_feed_ranges(timeout=1)
    with pytest.raises(CosmosClientTimeoutError):
        await asyncio.wait_for(_collect_async(results), timeout=3)
    assert backend.started.is_set()
    assert not recording.requests
    backend.release.set()
    assert len(await _collect_async(results)) == 1
    assert len(recording.requests) == 1


@pytest.mark.parametrize("async_client", [False, True])
@pytest.mark.parametrize("token", ["", "not-a-range-token"])
def test_read_feed_ranges_rejects_continuation_instead_of_restarting(async_client, token):
    """A continuation token raises ValueError instead of silently starting over."""
    container, recording = _container(async_client)
    pages = container.read_feed_ranges().by_page(continuation_token=token)
    with pytest.raises(ValueError, match="continuation"):
        if async_client:
            asyncio.run(pages.__anext__())
        else:
            next(pages)
    assert not recording.requests


@pytest.mark.parametrize("payload", [None, [], {"PartitionKeyRanges": []}])
def test_read_feed_ranges_rejects_missing_or_empty_routing_data(payload):
    """A response with no feed ranges raises ValueError."""
    with pytest.raises(ValueError, match="read_feed_ranges"):
        parse_read_feed_ranges_payload(payload)


@pytest.mark.asyncio
async def test_read_feed_ranges_rejects_overlapping_async_fetches():
    """Reading the same async results twice at once raises RuntimeError, and only one request is sent."""
    container, recording = _container(True)
    backend = container._response_state._adapter
    backend.started, backend.release = asyncio.Event(), asyncio.Event()
    results = container.read_feed_ranges()
    first = asyncio.create_task(results.by_page().__anext__())
    try:
        await asyncio.wait_for(backend.started.wait(), timeout=2)
        with pytest.raises(RuntimeError, match="concurrent"):
            await asyncio.wait_for(results.by_page().__anext__(), timeout=2)
    finally:
        backend.release.set()
        await first
    assert len(recording.requests) == 1


def test_read_feed_ranges_rejects_overlapping_sync_fetches():
    """Reading the same results from two threads at once raises RuntimeError, and only one request is sent."""
    container, recording = _container()
    started, release = threading.Event(), threading.Event()
    original_execute = recording.execute

    def blocked(prepared, *, deadline=None):
        started.set()
        assert release.wait(timeout=5)
        return original_execute(prepared, deadline=deadline)

    recording.execute = blocked
    results = container.read_feed_ranges()
    with ThreadPoolExecutor(max_workers=1) as executor:
        first = executor.submit(next, results.by_page())
        try:
            assert started.wait(timeout=2)
            with pytest.raises(RuntimeError, match="concurrent"):
                next(results.by_page())
        finally:
            release.set()
            first.result(timeout=5)
    assert len(recording.requests) == 1


@pytest.mark.parametrize("async_client", [False, True])
@pytest.mark.parametrize("body", [
    b"not JSON", b"null", b"[]",
    b'[["PartitionKeyRanges",[{"minInclusive":"","maxExclusive":"FF"}]]]',
    b'{"PartitionKeyRanges":[]}', b'{"unexpected":[]}',
])
def test_read_feed_ranges_invalid_responses_do_not_become_empty_success(async_client, body):
    """An invalid response body raises ValueError instead of returning an empty list."""
    container, recording = _container(async_client)
    recording.response = replace(recording.response, body=body)
    results = container.read_feed_ranges()
    with pytest.raises(ValueError):
        _collect(results, async_client)
    assert len(recording.requests) == 1
    assert results.get_response_headers() == {}
    container._get_properties_with_options.assert_not_called()


@pytest.mark.parametrize("async_client", [False, True])
def test_read_feed_ranges_preserves_service_errors_and_does_not_replay(async_client):
    """A service error is raised with its status, headers and diagnostics, and the request is not repeated."""
    container, recording = _container(async_client)
    recording.response = BackendResponse(
        404, 1002, {"x-ms-activity-id": "failed-lookup"},
        b'{"message":"Container missing"}', diagnostics="lookup diagnostics",
    )
    with pytest.raises(CosmosResourceNotFoundError) as caught:
        _collect(container.read_feed_ranges(), async_client)
    assert caught.value.status_code == 404
    assert caught.value.headers["x-ms-activity-id"] == "failed-lookup"
    assert caught.value.headers["x-ms-cosmos-sdk-diagnostics"] == "lookup diagnostics"
    assert len(recording.requests) == 1
    container._get_properties_with_options.assert_not_called()


@pytest.mark.parametrize("async_client", [False, True])
@pytest.mark.parametrize("error", [RuntimeError("binding failed"), NotImplementedError("unsupported driver call")])
def test_read_feed_ranges_raises_extension_errors_unchanged(async_client, error):
    """An error from the compiled extension is raised unchanged."""
    container, recording = _container(async_client)
    recording.error = error
    with pytest.raises(type(error), match=str(error)):
        _collect(container.read_feed_ranges(), async_client)
    assert len(recording.requests) == 1
    container._get_properties_with_options.assert_not_called()


@pytest.mark.parametrize("async_client", [False, True])
def test_read_feed_ranges_new_iterators_have_independent_results_and_headers(async_client):
    """Each call returns its own results and headers."""
    container, recording = _container(async_client)
    first = container.read_feed_ranges()
    first_values = _collect(first, async_client)
    recording.response = replace(
        recording.response, headers={"x-ms-item-count": "0", "new-result": "second"},
        body=b'{"PartitionKeyRanges":[{"minInclusive":"","maxExclusive":"3f"},{"minInclusive":"3f","maxExclusive":"FF"}]}',
    )
    second = container.read_feed_ranges(force_refresh=True)
    assert len(_collect(second, async_client)) == 2
    assert first_values[0]["Range"]["max"] == "FF"
    assert "new-result" not in first.get_response_headers()
    assert second.get_response_headers()["new-result"] == "second"
    assert len(recording.requests) == 2


@pytest.mark.asyncio
async def test_read_feed_ranges_cancellation_releases_the_fetch_guard():
    """After an async read is cancelled, the results can be read again."""
    container, recording = _container(True)
    backend = container._response_state._adapter
    backend.started, backend.release = asyncio.Event(), asyncio.Event()
    results = container.read_feed_ranges()
    attempt = asyncio.create_task(results.by_page().__anext__())
    await asyncio.wait_for(backend.started.wait(), timeout=2)
    attempt.cancel()
    with pytest.raises(asyncio.CancelledError):
        await attempt
    assert results.get_response_headers() == {}
    container._get_properties_with_options.assert_not_called()
    backend.release.set()
    values = await _collect_async(results)
    assert len(values) == 1
    assert len(recording.requests) == 1


@pytest.mark.parametrize("async_client", [False, True])
def test_read_feed_ranges_unsupported_hooks_are_not_copied_or_called(async_client):
    """An unsupported ``response_hook`` raises TypeError and is never copied or called."""
    class Hook:
        def __deepcopy__(self, memo):
            raise AssertionError("A customer callback must not be copied.")

        def __call__(self, *args):
            raise AssertionError("An unsupported callback must not be called.")

    container, recording = _container(async_client)
    with pytest.raises(TypeError, match="read_feed_ranges"):
        container.read_feed_ranges(response_hook=Hook())
    assert not recording.requests


@pytest.mark.parametrize("proxy_type, result_type", [
    (ContainerProxy, CosmosItemPaged),
    (AsyncContainerProxy, CosmosAsyncItemPaged),
])
def test_read_feed_ranges_return_type_exposes_response_headers(proxy_type, result_type):
    """read_feed_ranges is not a coroutine and returns a pager that exposes response headers."""
    method = inspect.unwrap(proxy_type.read_feed_ranges)
    assert get_type_hints(method)["return"] is result_type
    assert not inspect.iscoroutinefunction(method)
