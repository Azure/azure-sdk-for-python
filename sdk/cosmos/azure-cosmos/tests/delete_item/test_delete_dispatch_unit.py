# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.

import asyncio
from unittest.mock import AsyncMock, MagicMock

import pytest

from azure.cosmos._backend.binding_adapter import BindingAdapter
from azure.cosmos._helpers._client_context import CosmosClientContext
from azure.cosmos.aio._backend.binding_adapter import AsyncBindingAdapter
from azure.cosmos.aio._container import ContainerProxy as AsyncContainerProxy
from azure.cosmos.container import ContainerProxy


@pytest.fixture(params=[False, True], ids=["sync", "async"])
def delete(request, monkeypatch):
    asynchronous = request.param
    backend = (AsyncBindingAdapter if asynchronous else BindingAdapter)(
        endpoint="https://delete.invalid", master_key="ZmFrZQ=="
    )
    send = AsyncMock() if asynchronous else MagicMock()
    monkeypatch.setattr(backend, "execute", send)
    connection = MagicMock()
    connection._adapter = backend
    container = (AsyncContainerProxy if asynchronous else ContainerProxy)(
        connection, "dbs/sales", "orders", _client_context=CosmosClientContext(backend)
    )

    def call(**kwargs):
        result = container.delete_item("order-42", "customer-17", **kwargs)
        return asyncio.run(result) if asynchronous else result

    return call, send, connection.DeleteItem


@pytest.mark.parametrize("kwargs, option", [
    ({"retry_write": False}, "retry_write"),
    ({"feed_options": {"retry_write": 1}}, "retry_write"),
    ({"connection_timeout": 2}, "connection_timeout"),
    ({"request_options": {"read_timeout": 2}}, "read_timeout"),
    ({"raw_request_hook": None}, "raw_request_hook"),
    ({"raw_response_hook": None}, "raw_response_hook"),
    ({"post_trigger_include": "audit"}, "post_trigger_include"),
    ({"availability_strategy": True}, "availability_strategy"),
    ({"request_options": {"availabilityStrategy": {"threshold_ms": 5}}}, "availability_strategy"),
    ({"patch_operations": []}, "patch_operations"),
])
def test_unsupported_delete_is_not_sent_rust(delete, kwargs, option):
    call, send, legacy = delete
    with pytest.raises(TypeError, match=option):
        call(**kwargs)
    send.assert_not_called()
    legacy.assert_not_called()


@pytest.mark.parametrize("header", ["Accept", "Cache-Control", "User-Agent", "x-ms-version"])
def test_standard_initial_headers_are_passed_on_rust(delete, header):
    """Standard headers such as ``User-Agent`` or ``x-ms-version`` in
    ``initial_headers`` are passed on with the delete instead of being rejected.
    """
    call, send, legacy = delete
    send.side_effect = TimeoutError("stop after dispatch")
    with pytest.raises(TimeoutError, match="stop after dispatch"):
        call(initial_headers={header: "custom"})
    send.assert_called_once()
    headers = {name.lower(): value for name, value in send.call_args.args[0].headers.items()}
    assert headers[header.lower()] == "custom"
    legacy.assert_not_called()


def test_failed_delete_is_not_replayed_rust(delete):
    call, send, legacy = delete
    send.side_effect = TimeoutError("delete outcome unknown")
    with pytest.raises(TimeoutError, match="delete outcome unknown"):
        call()
    send.assert_called_once()
    legacy.assert_not_called()


@pytest.mark.parametrize("hook", [42, AsyncMock()], ids=["not-callable", "async-hook"])
def test_invalid_response_hook_does_not_send_delete_rust(delete, hook):
    call, send, legacy = delete
    with pytest.raises(TypeError, match="delete_item response_hook"):
        call(response_hook=hook)
    send.assert_not_called()
    legacy.assert_not_called()
