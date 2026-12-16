# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Authentication failures during database listing on the local emulator."""

import base64
import uuid
from urllib.parse import urlsplit

import pytest

from azure.cosmos import CosmosClient, _rust
from azure.cosmos.aio import CosmosClient as AsyncCosmosClient
from azure.cosmos.exceptions import CosmosHttpResponseError
from config.clients import create_test_client
from config.diagnostics import _client_handle
from config.settings import TestSettings

pytestmark = [pytest.mark.cosmosSdkFaultInjection, pytest.mark.asyncio, pytest.mark.cosmosEmulator]


# Incorrect-key authentication during lazy listing initialization.
@pytest.mark.parametrize("asynchronous", [False, True], ids=["sync", "async"])
async def test_incorrect_key_preserves_401_during_listing(monkeypatch, record_property, asynchronous):
    """An invalid key is locally well formed; record where real authentication fails."""
    endpoint = TestSettings.host
    assert urlsplit(endpoint).hostname in ("localhost", "127.0.0.1", "::1")
    decoded = base64.b64decode(TestSettings.masterKey, validate=True)
    assert decoded
    incorrect_key = base64.b64encode(bytes([decoded[0] ^ 1]) + decoded[1:]).decode("ascii")
    calls = []
    acquire = _rust.acquire_driver_handle
    operation = "list_databases_async" if asynchronous else "list_databases"
    fetch = getattr(_rust, operation)

    def observed_acquire(*args, **kwargs):
        calls.append("acquire-start")
        handle = acquire(*args, **kwargs)
        calls.append("acquire-complete")
        return handle

    def observed_fetch(*args, **kwargs):
        calls.append(operation)
        return fetch(*args, **kwargs)

    monkeypatch.setattr(_rust, "acquire_driver_handle", observed_acquire)
    monkeypatch.setattr(_rust, operation, observed_fetch)
    client = (AsyncCosmosClient if asynchronous else CosmosClient)(endpoint, incorrect_key)
    try:
        listing = client.list_databases(timeout=10)
        pager = listing.by_page()
        assert calls == [], "Constructing a listing unexpectedly initialized the driver"
        with pytest.raises(CosmosHttpResponseError) as caught:
            if asynchronous:
                await pager.__anext__()
            else:
                next(pager)
        assert caught.value.status_code == 401
        assert isinstance(caught.value.__cause__, _rust._DriverResponseError)
        assert caught.value.headers["x-ms-activity-id"]
        assert not listing.get_response_headers()
        assert pager.continuation_token is None
        assert calls == ["acquire-start"], "Recheck whether authentication now reaches the database-list request"
        with pytest.raises(RuntimeError, match="page iterator failed"):
            if asynchronous:
                await pager.__anext__()
            else:
                next(pager)
        assert calls == ["acquire-start"]
    finally:
        record_property("sdk_calls", ",".join(calls))
        if asynchronous:
            await client.close()
        else:
            client.close()


# A driver-injected listing 401 after successful account initialization.
@pytest.mark.parametrize("asynchronous", [False, True], ids=["sync", "async"])
async def test_listing_response_preserves_401_after_initialization(monkeypatch, record_property, asynchronous):
    endpoint = TestSettings.host
    assert urlsplit(endpoint).hostname in ("localhost", "127.0.0.1", "::1")
    rule_id = "listing-401-" + uuid.uuid4().hex
    activity_id = str(uuid.uuid4())
    rule = {
        "id": rule_id,
        "operation_type": "All",
        "status_code": 401,
        "sub_status": 1002,
        "response_body": b'{"code":"Unauthorized","message":"listing access denied"}',
        "response_headers": {"x-ms-activity-id": activity_id},
        "enabled": False,
    }
    client = create_test_client(
        AsyncCosmosClient if asynchronous else CosmosClient,
        endpoint, TestSettings.masterKey, fault_rules=[rule]
    )
    handle = None
    calls = []

    async def successful_listing():
        if asynchronous:
            return [database async for database in client.list_databases(timeout=10)]
        return list(client.list_databases(timeout=10))

    async def next_page(pager):
        if asynchronous:
            return await pager.__anext__()
        return next(pager)

    try:
        await successful_listing()
        handle = _client_handle(client)
        assert _rust._debug_fault_injection_rule_hit_count(handle, rule_id) == 0
        operation = "list_databases_async" if asynchronous else "list_databases"
        fetch = getattr(_rust, operation)
        acquire = _rust.acquire_driver_handle

        def observed_fetch(*args, **kwargs):
            assert args[0] is handle
            calls.append(operation)
            return fetch(*args, **kwargs)

        def observed_acquire(*args, **kwargs):
            calls.append("acquire")
            return acquire(*args, **kwargs)

        monkeypatch.setattr(_rust, operation, observed_fetch)
        monkeypatch.setattr(_rust, "acquire_driver_handle", observed_acquire)
        _rust._debug_set_fault_injection_rule_enabled(handle, rule_id, True)
        listing = client.list_databases(timeout=10)
        pager = listing.by_page()
        assert calls == []
        with pytest.raises(CosmosHttpResponseError) as caught:
            await next_page(pager)
        error = caught.value
        assert error.status_code == 401
        assert error.sub_status == 1002
        assert error.headers["x-ms-activity-id"] == activity_id
        assert error.headers["x-ms-substatus"] == "1002"
        assert "listing access denied" in str(error)
        assert calls == [operation], "The failure must come from listing, not initialization"
        hits = _rust._debug_fault_injection_rule_hit_count(handle, rule_id)
        assert hits > 0
        assert not listing.get_response_headers()
        assert pager.continuation_token is None
        with pytest.raises(RuntimeError, match="page iterator failed"):
            await next_page(pager)
        assert calls == [operation]
        assert _rust._debug_fault_injection_rule_hit_count(handle, rule_id) == hits
        record_property("listing_fault_hits", hits)

        _rust._debug_set_fault_injection_rule_enabled(handle, rule_id, False)
        await successful_listing()
        assert len(calls) >= 2 and all(call == operation for call in calls)
        assert _rust._debug_fault_injection_rule_hit_count(handle, rule_id) == hits
    finally:
        record_property("sdk_calls", ",".join(calls))
        if handle is not None:
            _rust._debug_set_fault_injection_rule_enabled(handle, rule_id, False)
        if asynchronous:
            await client.close()
        else:
            client.close()
