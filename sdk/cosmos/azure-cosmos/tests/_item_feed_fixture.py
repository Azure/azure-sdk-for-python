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


def scripted_feed(async_mode, monkeypatch, **client_options):
    clock = SimpleNamespace(now=100.0)
    clock.monotonic = lambda: clock.now
    monkeypatch.setattr(item_client, "time", clock)
    monkeypatch.setattr(_feed_paging, "time", clock)
    context = SimpleNamespace(
        calls=[], async_mode=async_mode, clock=clock, status=200, setup_status=0, charge="2",
        delay=0, init_delay=0, resumable=True, failure=None, token_prefix="c1.", diagnostics=None,
        pages=[[{"id": "a", "nested": [1]}], [], [7, None, ["value"], "text"], None],
    )

    def page(_handle, prepared, state, *, timeout_seconds=None):
        context.calls.append((prepared, state, timeout_seconds))
        assert prepared.op == "query_items"
        token = prepared.settings.query.continuation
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
        state.has_more = rows is not None
        headers = {}
        if rows is not None:
            headers = {"x-ms-request-charge": context.charge, "x-ms-session-token": "session", "x-custom": "preserved"}
        return context.status, 0, headers, json.dumps({"Documents": rows or []}).encode(), context.diagnostics

    def cursor():
        state = SimpleNamespace(index=0, has_more=True, can_retry_setup=True)

        def bookmark():
            if not context.resumable:
                raise ValueError("This query cannot be resumed from a continuation token.")
            return context.token_prefix + str(state.index)

        state.query_continuation = Mock(side_effect=bookmark)
        return state

    extension = SimpleNamespace(
        _ItemFeedCursor=Mock(side_effect=cursor),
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
        return extension, handle

    backend._acquire = Mock(side_effect=acquire)
    context.proxy = (AsyncContainerProxy if async_mode else ContainerProxy)(connection, "dbs/db", "orders")
    context.backend, context.connection, context.compiled_module = backend, connection, extension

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
