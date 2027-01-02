# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Hedging, write retries and session tokens on a two-write-region account."""

import uuid
from contextlib import AsyncExitStack, asynccontextmanager

import pytest

from azure.cosmos import CosmosRuntime, _rust, exceptions
from azure.cosmos.http_constants import HttpHeaders
from _fault_evidence import capture_attempts
from _item_routing import contacted_regions
from config import clients, resources
from config.diagnostics import _client_handle
from config.settings import TestSettings
from fault_injection._regional_routing import (
    READ_REGION, WRITE_REGION, emulator_endpoints, mock_account, rules, topology,
    wait_topology, wait_topology_async,
)

pytestmark = [pytest.mark.cosmosEmulator, pytest.mark.cosmosSdkFaultInjection, pytest.mark.asyncio,
              pytest.mark.parametrize("asynchronous", [False, True], ids=["sync", "async"])]


@asynccontextmanager
async def multi_write_client(
    asynchronous, fault=None, secondary_status=None, *, regions=None, availability_strategy=None
):
    """Use the supplied write regions or simulate two regions on the emulator.

    ``fault`` injects a failure in the first region; ``secondary_status`` also fails
    the same operation in the second region.
    """
    container_id = TestSettings.TEST_SINGLE_PARTITION_CONTAINER_ID
    if regions is None:
        endpoint, west = emulator_endpoints(TestSettings.host)
        account = topology(mock_account(), endpoint, west, False)
        account.update(writableLocations=account["readableLocations"], enableMultipleWriteLocations=True)
        configured = rules("writes", container_id, account)[:1]
        preferred = [WRITE_REGION, READ_REGION]
    else:
        endpoint = TestSettings.host
        configured = []
        preferred = regions[:2]
    if fault:
        configured.append(dict(id="primary-failure", container_id=container_id, region=preferred[0], **fault))
        if secondary_status is not None:
            configured.append(dict(id="secondary-failure", operation_type=fault["operation_type"],
                                   container_id=container_id, region=preferred[1], status_code=secondary_status))
    async with AsyncExitStack() as stack:
        options = dict(preferred_locations=preferred, read_consistency_strategy="Session",
                       fault_rules=configured, availability_strategy=availability_strategy)
        if regions and len(regions) > len(preferred):
            options["excluded_locations"] = regions[len(preferred):]
        if asynchronous:
            client = await stack.enter_async_context(clients.create_data_client_async_for_endpoint(
                endpoint, runtime=await CosmosRuntime.create_async(), **options))
        else:
            client = stack.enter_context(clients.create_data_client_for_endpoint(
                endpoint, runtime=CosmosRuntime.create(), **options))

        async def call(function, *args, **kwargs):
            return await function(*args, **kwargs) if asynchronous else function(*args, **kwargs)

        container = client.get_database_client(TestSettings.TEST_DATABASE_ID).get_container_client(container_id)
        # The first call opens the connection that the fault rules and counters belong to.
        await call(container.read)
        if regions is None:
            if asynchronous:
                await wait_topology_async(client, "writes", False, multi_write=True)
            else:
                wait_topology(client, "writes", False, multi_write=True)
        yield container, call, _client_handle(client)


@pytest.fixture(scope="module")
def hedging_regions():
    if TestSettings.is_emulator:
        return None
    writes, reads = resources.account_regions()
    assert len(set(writes[:2])) == 2, "Hedging tests require two writable regions"
    return list(dict.fromkeys(writes + reads))


@pytest.mark.cosmosMultiRegion
@pytest.mark.cosmosAADMultiRegion
@pytest.mark.parametrize("operation", [
    "CreateItem", "UpsertItem", "ReplaceItem", "DeleteItem", "PatchItem", "BatchItem",
])
async def test_write_is_not_hedged_to_another_region(monkeypatch, asynchronous, hedging_regions, operation):
    monkeypatch.delenv("AZURE_COSMOS_HEDGING_ENABLED", raising=False)
    fault = dict(operation_type=operation, status_code=400, delay_ms=500)
    async with multi_write_client(
        asynchronous, fault, secondary_status=409, regions=hedging_regions, availability_strategy={"threshold_ms": 100},
    ) as (container, call, handle):
        key = uuid.uuid4().hex
        item = {"id": key, "pk": key}
        if operation in ("ReplaceItem", "DeleteItem", "PatchItem"):
            await call(container.create_item, dict(item, value=0))
        with pytest.raises(exceptions.CosmosHttpResponseError) as caught:
            if operation == "CreateItem":
                await call(container.create_item, item)
            elif operation == "UpsertItem":
                await call(container.upsert_item, item)
            elif operation == "ReplaceItem":
                await call(container.replace_item, key, item)
            elif operation == "DeleteItem":
                await call(container.delete_item, key, key)
            elif operation == "PatchItem":
                await call(container.patch_item, key, key, [{"op": "replace", "path": "/value", "value": 1}])
            else:
                await call(container.execute_item_batch, [("upsert", (item,))], key)
        assert caught.value.status_code == 400
        assert _rust._debug_fault_injection_rule_hit_count(handle, "primary-failure") == 1
        assert _rust._debug_fault_injection_rule_hit_count(handle, "secondary-failure") == 0


async def test_multi_write_response_session_tokens(asynchronous):
    """Each write returns a new session token, and reads return the token of the latest write."""
    async with multi_write_client(asynchronous) as (container, call, _):
        key = uuid.uuid4().hex
        item = {"id": key, "pk": key}
        created = await call(container.create_item, item)
        token = created.get_response_headers()[HttpHeaders.SessionToken]
        assert token
        for _ in range(2):
            read = await call(container.read_item, key, key)
            assert read["id"] == key and read.get_response_headers()[HttpHeaders.SessionToken] == token
        batch = await call(container.execute_item_batch, [("replace", (key, dict(item, updated=True)))], key)
        batch_token = batch.get_response_headers()[HttpHeaders.SessionToken]
        assert batch_token and batch_token != token
        deleted = await call(container.delete_item, key, key)
        delete_token = deleted.get_response_headers()[HttpHeaders.SessionToken]
        assert delete_token and delete_token != batch_token


@pytest.mark.parametrize("operation", ["CreateItem", "UpsertItem", "ReplaceItem", "PatchItem"])
@pytest.mark.parametrize("failure", [{"status_code": 408}, {"status_code": 500}, {"error_type": "ResponseTimeout"}],
                         ids=["408", "500", "response-timeout"])
async def test_multi_write_regional_failure(monkeypatch, asynchronous, operation, failure):
    """A write that fails in the first region (408, 500 or a timeout) is retried in the second region and succeeds."""
    fault = dict(operation_type=operation, **failure)
    async with multi_write_client(asynchronous, fault) as (container, call, handle):
        key = uuid.uuid4().hex
        item = {"id": key, "pk": key, "value": "updated"}
        if operation in ("ReplaceItem", "PatchItem"):
            await call(container.create_item, dict(item, value="original"))
        if operation == "CreateItem":
            capture_attempts(monkeypatch, [], asynchronous, handle)
        name = operation.removesuffix("Item").lower() + ("_item_async" if asynchronous else "_item")
        original = getattr(_rust, name)
        responses = []

        def record(*args, **kwargs):
            responses.append(original(*args, **kwargs))
            return responses[-1]

        async def record_async(*args, **kwargs):
            responses.append(await original(*args, **kwargs))
            return responses[-1]

        monkeypatch.setattr(_rust, name, record_async if asynchronous else record)
        if operation == "CreateItem":
            result = await call(container.create_item, item, no_response=False)
        elif operation == "UpsertItem":
            result = await call(container.upsert_item, item, no_response=False)
        elif operation == "ReplaceItem":
            result = await call(container.replace_item, key, item, no_response=False)
        else:
            result = await call(container.patch_item, key, key, [{"op": "replace", "path": "/value", "value": "updated"}])
        assert _rust._debug_fault_injection_rule_hit_count(handle, "primary-failure") > 0
        assert responses[-1][0] in (200, 201)
        assert contacted_regions(responses[-1][4])[-1].replace(" ", "").lower() == READ_REGION.replace(" ", "").lower()
        assert result["value"] == "updated"
        stored = await call(container.read_item, key, key)
        assert stored["value"] == "updated"


async def test_multi_write_patch_preserves_item_on_terminal_failure(asynchronous):
    """A patch that fails in both regions raises the error and leaves the item unchanged."""
    fault = dict(operation_type="PatchItem", status_code=500)
    async with multi_write_client(asynchronous, fault, secondary_status=400) as (container, call, handle):
        key = uuid.uuid4().hex
        await call(container.create_item, {"id": key, "pk": key, "value": "original"})
        with pytest.raises(exceptions.CosmosHttpResponseError) as error:
            await call(container.patch_item, key, key, [{"op": "replace", "path": "/value", "value": "updated"}])
        assert error.value.status_code == 400
        for rule in ("primary-failure", "secondary-failure"):
            assert _rust._debug_fault_injection_rule_hit_count(handle, rule) > 0
        assert (await call(container.read_item, key, key))["value"] == "original"
