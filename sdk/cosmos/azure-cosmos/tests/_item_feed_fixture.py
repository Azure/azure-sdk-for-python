# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Offline pagers backed by scripted driver pages, a clock, and real container proxies."""

import asyncio
from concurrent.futures import Future
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest

from azure.cosmos._backend import item_client
from azure.cosmos._backend.item_client import ItemOperationClient
from azure.cosmos._helpers import _feed_paging
from azure.cosmos.aio._container import ContainerProxy as AsyncContainerProxy
from azure.cosmos.container import ContainerProxy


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


def scripted_feed(operation, async_mode, monkeypatch, **client_options):
    is_query = operation == "query_items"
    clock = SimpleNamespace(now=100.0)
    clock.monotonic = lambda: clock.now
    monkeypatch.setattr(item_client, "time", clock)
    monkeypatch.setattr(_feed_paging, "time", clock)
    context = SimpleNamespace(
        calls=[], async_mode=async_mode, clock=clock, status=200, setup_status=0, charge="2",
        delay=0, init_delay=0, resumable=is_query, failure=None, token_prefix="c1.", diagnostics=None,
        pages=[[{"id": "a", "nested": [1]}], [], [7, None, ["value"], "text"] if is_query else [{"id": "b"}],
               None if is_query else []],
    )

    def page(_handle, prepared, state, *, timeout_seconds=None):
        context.calls.append((prepared, state, timeout_seconds))
        assert prepared.op == operation
        token = prepared.settings.query.continuation
        if not is_query:
            assert prepared.body_bytes == b"" and token is None
        if context.setup_status:
            return context.setup_status, 0, {}, b'{"message":"setup failed"}', None
        state.can_retry_setup = False
        if context.failure:
            raise context.failure
        if timeout_seconds is not None and context.delay > timeout_seconds:
            raise TimeoutError("query page timed out")
        clock.now += context.delay
        if token is not None:
            state.index = int(token.removeprefix(context.token_prefix))
        rows = context.pages[state.index]
        state.index += 1
        state.has_more = rows is not None if is_query else state.index < len(context.pages)
        state.continuation_supported = context.resumable
        headers = {}
        if rows is not None:
            headers = {"x-ms-request-charge": context.charge, "x-ms-session-token": "session", "x-custom": "preserved"}
            if context.resumable:
                headers["x-ms-continuation"] = context.token_prefix + str(state.index)
        return context.status, 0, headers, json.dumps({"Documents": rows or []}).encode(), context.diagnostics

    binding = SimpleNamespace(
        _ItemFeedCursor=Mock(side_effect=lambda: SimpleNamespace(
            index=0, has_more=True, continuation_supported=is_query, can_retry_setup=True,
        )),
        _DriverTransportError=ConnectionError,
        _DriverResponseError=type("DriverResponseError", (Exception,), {}),
        _UnsupportedQueryFeatureError=type("UnsupportedQueryError", (RuntimeError,), {}),
        fetch_page_with_cursor=Mock(side_effect=page),
        fetch_page_with_cursor_async=AsyncMock(side_effect=page),
    )
    backend = ItemOperationClient(client_options)
    connection = SimpleNamespace(item_client=backend, default_headers={}, last_response_headers={})
    handle = Future()
    handle.set_result(object())

    def acquire(*args):
        clock.now += context.init_delay
        return binding, handle

    backend._acquire = Mock(side_effect=acquire)
    context.proxy = (AsyncContainerProxy if async_mode else ContainerProxy)(connection, "dbs/db", "orders")
    context.backend, context.connection, context.compiled_module = backend, connection, binding

    def collect(pager):
        async def run():
            return [row async for row in pager]
        return asyncio.run(run()) if async_mode else list(pager)

    def next_page(pages):
        async def run():
            return [row async for row in await pages.__anext__()]
        return asyncio.run(run()) if async_mode else list(next(pages))

    context.collect, context.next_page = collect, next_page
    return context
