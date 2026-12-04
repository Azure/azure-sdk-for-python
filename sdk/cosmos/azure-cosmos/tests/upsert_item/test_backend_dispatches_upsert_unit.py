# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for
# license information.
# -------------------------------------------------------------------------
"""The Rust backend routes ``upsert_item`` through the compiled binding.

``upsert_item`` is a first-class Rust operation: the driver exposes
``CosmosOperation::upsert_item``, and the binding's ``upsert_item`` entry
point maps to it (the driver sets ``x-ms-documentdb-is-upsert`` and
POSTs to the collection feed, so an existing ``(partition_key, id)`` is
replaced rather than rejected with 409). ``BindingAdapter.execute`` therefore
dispatches an ``OP_UPSERT_ITEM`` request to ``_rust_module.upsert_item`` --
the same dispatch shape create / read / delete use -- and wraps the
returned 4-tuple as a ``BackendResponse``.

These tests mock the compiled binding so they exercise the dispatch path
without a real Cosmos account. Sibling of
``tests/common/test_backend_wiring_unit.py``.
"""
from common.typed_requests import key_from_header_text
import asyncio
from unittest.mock import AsyncMock, MagicMock

import pytest

from azure.cosmos._backend.operations import OP_UPSERT_ITEM
from azure.cosmos._backend.contracts import PreparedRequest
from azure.cosmos._backend.binding_adapter import BindingAdapter
from azure.cosmos.aio._backend.binding_adapter import AsyncBindingAdapter
from azure.cosmos._helpers._client_context import CosmosClientContext
from azure.cosmos.container import ContainerProxy
from azure.cosmos.aio._container import ContainerProxy as AsyncContainerProxy


@pytest.fixture(params=[False, True], ids=["sync", "async"])
def public_upsert(request, monkeypatch):
    asynchronous = request.param
    backend = (AsyncBindingAdapter if asynchronous else BindingAdapter)(
        endpoint="https://upsert.invalid", master_key="ZmFrZQ=="
    )
    send = AsyncMock() if asynchronous else MagicMock()
    monkeypatch.setattr(backend, "execute", send)
    connection = MagicMock()
    connection._adapter = backend
    container = (AsyncContainerProxy if asynchronous else ContainerProxy)(
        connection, "dbs/sales", "orders", _client_context=CosmosClientContext(backend)
    )

    def call(**kwargs):
        result = container.upsert_item({"id": "order-42"}, **kwargs)
        return asyncio.run(result) if asynchronous else result

    return call, send, connection.UpsertItem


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
def test_unsupported_upsert_options_do_not_send_or_fall_back_rust(public_upsert, kwargs, option):
    call, send, legacy = public_upsert
    with pytest.raises(TypeError, match=option):
        call(**kwargs)
    send.assert_not_called()
    legacy.assert_not_called()


@pytest.mark.parametrize("header", ["Accept", "Cache-Control", "User-Agent", "x-ms-version"])
def test_standard_initial_headers_are_passed_on_rust(public_upsert, header):
    """Standard headers such as ``User-Agent`` or ``x-ms-version`` in
    ``initial_headers`` are passed on with the upsert instead of being rejected.
    """
    call, send, legacy = public_upsert
    send.side_effect = TimeoutError("stop after dispatch")
    with pytest.raises(TimeoutError, match="stop after dispatch"):
        call(initial_headers={header: "custom"})
    send.assert_called_once()
    headers = {name.lower(): value for name, value in send.call_args.args[0].headers.items()}
    assert headers[header.lower()] == "custom"
    legacy.assert_not_called()


def test_failed_rust_upsert_is_not_replayed_through_legacy_rust(public_upsert):
    call, send, legacy = public_upsert
    send.side_effect = TimeoutError("write outcome unknown")
    with pytest.raises(TimeoutError, match="write outcome unknown"):
        call()
    send.assert_called_once()
    legacy.assert_not_called()


def _upsert_prepared() -> PreparedRequest:
    """Build an upsert request for the operation routing tests."""
    return PreparedRequest(
        op=OP_UPSERT_ITEM,
        container_link="dbs/d/colls/c",
        body_bytes=b'{"id":"order-42","pk":"customerA"}',
        partition_key=key_from_header_text('["customerA"]'),
        headers={},
    )


def test_sync_rust_backend_dispatches_upsert_to_binding_rust(monkeypatch):
    """The sync backend calls the binding's ``upsert_item`` (not
    ``create_item``) for an upsert op and wraps the 4-tuple it returns.
    A 200 here models the replace half of insert-or-replace."""
    fake_module = MagicMock()
    fake_module.acquire_driver_handle.return_value = "handle-1"
    fake_module.upsert_item.return_value = (200, 0, {"etag": "v2"}, b'{"id":"order-42"}')
    monkeypatch.setattr("azure.cosmos._backend.binding_adapter._rust_module", fake_module)

    backend = BindingAdapter(endpoint="https://x.documents.azure.com", master_key="k")
    prepared = _upsert_prepared()
    resp = backend.execute(prepared)

    fake_module.upsert_item.assert_called_once_with("handle-1", prepared)
    # The op discriminator must route to upsert, never to create.
    fake_module.create_item.assert_not_called()
    assert resp.status_code == 200
    assert resp.body == b'{"id":"order-42"}'


def test_async_rust_backend_dispatches_upsert_to_binding_rust(monkeypatch):
    """Async sibling: the upsert op is awaited on the binding's async
    ``upsert_item_async`` function, never the sync ``upsert_item`` and never
    ``create_item_async``. A 201 here models the insert half."""
    fake_module = MagicMock()
    fake_module.acquire_driver_handle.return_value = "handle-1"
    fake_module.upsert_item_async = AsyncMock(
        return_value=(201, 0, {"etag": "v1"}, b'{"id":"order-42"}')
    )
    monkeypatch.setattr("azure.cosmos.aio._backend.binding_adapter._rust_module", fake_module)

    async def _run():
        backend = AsyncBindingAdapter(endpoint="https://x.documents.azure.com", master_key="k")
        prepared = _upsert_prepared()
        resp = await backend.execute(prepared)
        fake_module.upsert_item_async.assert_awaited_once_with("handle-1", prepared)
        fake_module.create_item_async.assert_not_called()
        fake_module.upsert_item.assert_not_called()
        assert resp.status_code == 201
        assert resp.body == b'{"id":"order-42"}'

    asyncio.run(_run())


def test_sync_rust_backend_upsert_raises_when_binding_not_built_rust(monkeypatch):
    """Before ``maturin develop``, an upsert on the Rust backend raises
    the same clear ``ImportError`` every other op raises --
    upsert is no longer special-cased to silently defer to legacy."""
    monkeypatch.setattr("azure.cosmos._backend.binding_adapter._rust_module", None)
    backend = BindingAdapter(endpoint="https://x.documents.azure.com", master_key="k")
    with pytest.raises(ImportError, match="not present") as raised:
        backend.execute(_upsert_prepared())
    assert raised.value.name == "azure.cosmos._rust"

