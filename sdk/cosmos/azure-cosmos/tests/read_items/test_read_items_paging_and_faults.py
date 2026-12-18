# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Live read_items tests: paging, typed and hierarchical keys, injected faults and full-key validation."""

import asyncio
import inspect
import json
import time
import uuid
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from azure.cosmos import CosmosClient, _rust
from azure.cosmos.aio import CosmosClient as AsyncCosmosClient
from azure.cosmos._backend._read_many import PreparedReadMany, ReadManyItem
from azure.cosmos._backend.partition_key_input import BindingPartitionKey as RequestPartitionKey
from azure.cosmos._backend.request_settings import RequestSettings
from azure.cosmos.exceptions import CosmosClientTimeoutError, CosmosHttpResponseError
from azure.cosmos.partition_key import NonePartitionKeyValue
from config.settings import TestSettings
from config.diagnostics import _client_handle, fault_rule_hit_count, fault_rule_hit_count_async
from read_items._items_database import items_database, key_identity

pytestmark = [pytest.mark.cosmosEmulator, pytest.mark.cosmosSdkFaultInjection]


@pytest.fixture(scope="module")
def read_database():
    with items_database() as database:
        yield database


@pytest.mark.asyncio
@pytest.mark.parametrize("asynchronous", [False, True])
async def test_collection_paging_keys_and_read_all_cursor(read_database, asynchronous, monkeypatch):
    client = (AsyncCosmosClient if asynchronous else CosmosClient)(
        TestSettings.host, TestSettings.masterKey, timeout=30
    )
    if asynchronous:
        await client.__aenter__()
    try:
        container = client.get_database_client(read_database.id).get_container_client("items")
        container._get_properties_with_options = MagicMock(side_effect=AssertionError("container metadata"))
        name = "read_items_async" if asynchronous else "read_items"
        original = getattr(_rust, name)
        captured = []

        def page(result):
            cursor, _, raw = result
            captured.append(SimpleNamespace(has_more=cursor is not None, headers=raw[2] if raw else None))
            return result

        def execute(*args, **kwargs):
            return page(original(*args, **kwargs))

        async def execute_async(*args, **kwargs):
            return page(await original(*args, **kwargs))

        monkeypatch.setattr(_rust, name, execute_async if asynchronous else execute)
        pairs = [(str(index), "p") for index in reversed(range(70))]
        pairs.extend([("69", "p"), ("missing", "p")])
        hook = MagicMock()
        result = container.read_items(pairs, max_item_count=4, response_hook=hook)
        result = await result if asynchronous else result
        assert [(row["id"], row["pk"]) for row in result] == pairs[:-1]
        assert result[0] is not result[-1] and result[0]["nested"] is not result[-1]["nested"]
        assert all(row["text"] == "\u00e9" for row in result)
        assert len(captured) > 2 and any(page.has_more for page in captured)
        assert all("x-ms-continuation" not in (page.headers or {}) for page in captured)
        assert captured[-1].has_more is False
        charge = sum(float((page.headers or {}).get("x-ms-request-charge", 0)) for page in captured)
        assert float(result.get_response_headers()["x-ms-request-charge"]) == pytest.approx(charge)
        assert charge > 0
        hook.assert_called_once_with(result.get_response_headers(), result)

        keys = [True, 1, False, 0, None, NonePartitionKeyValue]
        result = container.read_items([("typed", key) for key in keys])
        result = await result if asynchronous else result
        assert [key_identity(row.get("pk", NonePartitionKeyValue)) for row in result] == [
            key_identity(key) for key in keys
        ]
        container._get_properties_with_options.assert_not_called()
        monkeypatch.undo()

        pages = container.read_all_items(max_item_count=5).by_page()
        if asynchronous:
            first = [row async for row in await pages.__anext__()]
        else:
            first = list(next(pages))
        with pytest.raises(ValueError, match="cannot be resumed"):
            _ = pages.continuation_token
        if asynchronous:
            rest = [row async for group in pages async for row in group]
        else:
            rest = [row for group in pages for row in group]
        assert rest
        all_rows = first + rest
        identities = {(row["id"], key_identity(row.get("pk", NonePartitionKeyValue))) for row in all_rows}
        assert len(all_rows) == len(identities) == 76

        hpk = client.get_database_client(read_database.id).get_container_client("hpk")
        selected = hpk.read_items([("a", ["t", "u"]), ("missing", ["t", "u"])])
        selected = await selected if asynchronous else selected
        assert [row["id"] for row in selected] == ["a"]
        with pytest.raises(ValueError):
            invalid = hpk.read_items([("a", ["t"])])
            if asynchronous:
                await invalid
    finally:
        result = client.close()
        if inspect.isawaitable(result):
            await result


@pytest.mark.asyncio
@pytest.mark.parametrize("asynchronous", [False, True])
@pytest.mark.parametrize("failure", ["retry", "gone", "failure", "later-page", "timeout"])
async def test_read_many_faults_and_same_client_recovery(read_database, asynchronous, failure, monkeypatch):
    identifier = uuid.uuid4().hex
    rule = {
        "id": identifier, "operation_type": "QueryItem", "container_id": "items",
        "status_code": 410 if failure == "gone" else 429,
        "sub_status": 1002 if failure == "gone" else 32001,
        "probability": 1.0, "hit_limit": 1, "delay_ms": 5000 if failure == "timeout" else 0,
        "enabled": failure != "later-page",
    }
    client = (AsyncCosmosClient if asynchronous else CosmosClient)(
        TestSettings.host, TestSettings.masterKey, timeout=20,
        retry_throttle_total=2 if failure == "retry" else 0, _fault_injection_rules=[rule],
    )
    if asynchronous:
        await client.__aenter__()
    try:
        container = client.get_database_client(read_database.id).get_container_client("items")
        delivered = []
        if failure == "later-page":
            name = "read_items_async" if asynchronous else "read_items"
            original = getattr(_rust, name)

            def arm(result):
                if result[2] is not None:
                    if not delivered:
                        _rust._debug_set_fault_injection_rule_enabled(_client_handle(client), identifier, True)
                    delivered.append(result[2])
                return result

            def execute(*args, **kwargs):
                return arm(original(*args, **kwargs))

            async def execute_async(*args, **kwargs):
                return arm(await original(*args, **kwargs))

            monkeypatch.setattr(_rust, name, execute_async if asynchronous else execute)
        hook = MagicMock()
        pairs = [("0", "p"), ("1", "p")]
        started = time.monotonic()
        if failure in ("failure", "later-page", "timeout"):
            expected = CosmosClientTimeoutError if failure == "timeout" else CosmosHttpResponseError
            with pytest.raises(expected) as caught:
                result = container.read_items(
                    pairs, max_item_count=1, response_hook=hook, timeout=1 if failure == "timeout" else 10
                )
                if asynchronous:
                    await result
            if failure == "timeout":
                assert time.monotonic() - started < 3
            else:
                assert caught.value.status_code == 429
                assert caught.value.headers["x-ms-substatus"] == "32001"
            hook.assert_not_called()
            if failure == "later-page":
                assert [response[0] for response in delivered] == [200, 429]
                partial = json.loads(delivered[0][3])["Documents"]
                assert len(partial) == 1 and partial[0]["id"] in ("0", "1")
                monkeypatch.undo()
        else:
            result = container.read_items(pairs, response_hook=hook)
            result = await result if asynchronous else result
            assert [row["id"] for row in result] == ["0", "1"]
            hook.assert_called_once()
        counter = fault_rule_hit_count_async if asynchronous else fault_rule_hit_count
        hits = counter(client, identifier)
        assert (await hits if asynchronous else hits) == 1
        recovered = container.read_items(pairs)
        recovered = await recovered if asynchronous else recovered
        assert [row["id"] for row in recovered] == ["0", "1"]
    finally:
        result = client.close()
        if inspect.isawaitable(result):
            await result


@pytest.mark.asyncio
async def test_read_many_cancellation_then_same_client_recovery(read_database):
    identifier = uuid.uuid4().hex
    rule = {
        "id": identifier, "operation_type": "QueryItem", "container_id": "items",
        "status_code": 429, "probability": 1.0, "hit_limit": 1, "delay_ms": 5000,
    }
    async with AsyncCosmosClient(
        TestSettings.host, TestSettings.masterKey, timeout=20,
        _fault_injection_rules=[rule],
    ) as client:
        container = client.get_database_client(read_database.id).get_container_client("items")
        hook = MagicMock()
        pending = asyncio.create_task(container.read_items([("0", "p"), ("1", "p")], response_hook=hook))
        try:
            async def started():
                while True:
                    try:
                        if await fault_rule_hit_count_async(client, identifier) > 0:
                            return
                    except (AssertionError, AttributeError):
                        # The client is still connecting.
                        pass
                    await asyncio.sleep(0.01)

            await asyncio.wait_for(started(), 5)
            assert not pending.done()
            pending.cancel()
            with pytest.raises(asyncio.CancelledError):
                await asyncio.wait_for(pending, 1)
            hook.assert_not_called()
            recovered = await container.read_items([("0", "p"), ("1", "p")])
            assert [row["id"] for row in recovered] == ["0", "1"]
            assert await fault_rule_hit_count_async(client, identifier) == 1
        finally:
            if not pending.done():
                pending.cancel()
            await asyncio.gather(pending, return_exceptions=True)


@pytest.mark.asyncio
@pytest.mark.parametrize("method", ["read_items", "read_items_async"])
@pytest.mark.parametrize("invalid,error,message", [
    pytest.param("prefix", ValueError, "read_items requires every component of the container's partition key", id="prefix"),
    pytest.param("untyped", TypeError, r"azure\.cosmos\._rust does not match this version of the SDK", id="untyped"),
])
async def test_driver_read_many_rejects_invalid_selection(read_database, method, invalid, error, message):
    container = read_database.get_container_client("hpk")
    handle = _client_handle(read_database)
    key = RequestPartitionKey("components", ("t",) if invalid == "prefix" else ("t", "u"))
    request = PreparedReadMany(container.container_link, (ReadManyItem("a", key),), {}, RequestSettings())
    if invalid == "untyped":
        object.__setattr__(request, "read_many_items", ({"item_id": "a", "partition_key": key},))
    with pytest.raises(error, match=message):
        result = getattr(_rust, method)(handle, request)
        if inspect.isawaitable(result):
            await result
