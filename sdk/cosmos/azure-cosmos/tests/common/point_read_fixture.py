# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.

import asyncio
import inspect
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock
from azure.cosmos import CosmosDict, _operation_deadline
from azure.cosmos.container import ContainerProxy
from azure.cosmos.aio._container import ContainerProxy as AsyncContainerProxy
from azure.cosmos._backend import binding_adapter as sync_rust
from azure.cosmos.aio._backend import binding_adapter as async_rust
from azure.cosmos._backend.contracts import BackendResponse
from azure.cosmos._helpers import _item_prep
from azure.cosmos._helpers._client_context import CosmosClientContext
from azure.cosmos._helpers._response_parse import process_backend_response
from azure.cosmos.exceptions import CosmosClientTimeoutError


def make_point_read(request, monkeypatch):
    """Set up ``read_item`` four ways: sync or async client, on the old or the current
    request path.

    Yields a context object. ``call(...)`` runs the real public ``read_item``, and
    ``events`` records each step (container lookup or item read) with the time limit
    it was given. Tests change ``metadata_delay``, ``read_delay``, ``init_delay``,
    ``status``, ``body`` and ``headers`` to set up the situation they need.
    """
    async_mode, current_path = request.param
    clock = SimpleNamespace(now=100.0)
    clock.monotonic = lambda: clock.now
    monkeypatch.setattr(_item_prep, "time", clock)
    monkeypatch.setattr(_operation_deadline, "time", clock)
    context = SimpleNamespace(
        clock=clock, events=[], metadata_delay=0.0, read_delay=0.0, init_delay=0.0,
        status=200, body={"id": "item", "nested": {"values": [1]}}, headers={"etag": '"current"'},
        properties={"_rid": "rid", "partitionKey": {"paths": ["/pk"], "kind": "Hash"}},
        current_path=current_path, compiled_calls=0, on_metadata=lambda: None,
    )
    link = "dbs/db/colls/c"
    connection = MagicMock()
    connection._container_properties_cache = {}

    def advance(phase, timeout):
        context.events.append((phase, timeout))
        delay = getattr(context, phase + "_delay")
        if timeout is not None and delay > timeout:
            clock.now += timeout
            if current_path:
                raise TimeoutError("native point-read budget exhausted")
            raise CosmosClientTimeoutError()
        clock.now += delay

    def reply():
        body = b"" if context.status == 304 else json.dumps(context.body).encode()
        return context.status, 0, dict(context.headers), body, None

    def metadata(_driver_handle, _link, *, timeout_seconds=None):
        advance("metadata", timeout_seconds)
        definition = context.properties.get("partitionKey")
        return (
            context.properties["_rid"], tuple(definition["paths"]) if definition else (),
            definition["kind"] if definition else None, definition.get("systemKey") if definition else None,
        )

    def read(_driver_handle, prepared, *, timeout_seconds=None):
        context.prepared = prepared
        timeout_seconds = resolve_for_item(timeout_seconds)
        advance("read", timeout_seconds)
        return reply()

    def resolve_for_item(timeout_seconds):
        context.compiled_calls += 1
        started = clock.now
        context.on_metadata()
        metadata("test-handle", link, timeout_seconds=timeout_seconds)
        if timeout_seconds is not None:
            timeout_seconds -= clock.now - started
            if timeout_seconds <= 0:
                raise TimeoutError("native item budget exhausted during metadata")
        return timeout_seconds

    def ensure_driver_handle(*, deadline=None):
        clock.now += context.init_delay
        _operation_deadline.remaining_timeout(deadline)
        return "test-handle"

    def wrap(function):
        return AsyncMock(side_effect=function) if async_mode else MagicMock(side_effect=function)

    if current_path:
        module = async_rust if async_mode else sync_rust
        binding = SimpleNamespace(
            read_item=wrap(read), read_item_async=wrap(read),
            get_container_metadata=MagicMock(side_effect=AssertionError("Unexpected metadata FFI call")),
            get_container_metadata_async=MagicMock(side_effect=AssertionError("Unexpected metadata FFI call")),
        )
        monkeypatch.setattr(module, "_rust_module", binding)
        backend_type = async_rust.AsyncBindingAdapter if async_mode else sync_rust.BindingAdapter
        backend = backend_type("https://point-read.invalid", master_key="ZmFrZQ==")
        monkeypatch.setattr(backend, "_ensure_driver_handle", wrap(ensure_driver_handle))
    else:
        from azure.cosmos._backend.legacy import LEGACY_BACKEND
        from azure.cosmos.aio._backend.legacy import ASYNC_LEGACY_BACKEND

        backend = ASYNC_LEGACY_BACKEND if async_mode else LEGACY_BACKEND

    connection._backend = backend
    client_context = CosmosClientContext(backend)
    proxy = (AsyncContainerProxy if async_mode else ContainerProxy)(
        connection, "dbs/db", "c", _client_context=client_context,
    )

    def legacy_metadata(**kwargs):
        advance("metadata", kwargs.get("timeout"))
        assert "etag" not in kwargs and "match_condition" not in kwargs
        assert "response_hook" not in kwargs
        connection._container_properties_cache[link] = context.properties
        return CosmosDict(context.properties, response_headers={})

    def legacy_read(**kwargs):
        context.options = kwargs["options"]
        context.document_link = kwargs["document_link"]
        assert "response_hook" not in kwargs
        assert not {"etag", "match_condition", "_item_operation_deadline"}.intersection(kwargs)
        advance("read", kwargs.get("timeout"))
        response = BackendResponse(*reply())
        result = process_backend_response(response)
        connection.last_response_headers = result.get_response_headers()
        return result

    proxy.read = wrap(legacy_metadata)
    connection.ReadItem = wrap(legacy_read)

    def call(*args, **kwargs):
        result = proxy.read_item(*args, **kwargs)
        return asyncio.run(result) if inspect.isawaitable(result) else result

    context.resolve_for_item = resolve_for_item
    context.call, context.proxy, context.connection = call, proxy, connection
    context.state = client_context.response_state
    yield context
    if current_path:
        binding.get_container_metadata.assert_not_called()
        binding.get_container_metadata_async.assert_not_called()
        closed = backend.close()
        if inspect.isawaitable(closed):
            asyncio.run(closed)
