# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""First-use account discovery through the Rust driver's in-memory emulator."""

import asyncio
from threading import Event
from unittest.mock import Mock

import pytest
import pytest_asyncio

from azure.core.exceptions import ServiceRequestError, ServiceResponseError
from azure.cosmos import CosmosClient, _rust
from azure.cosmos.aio import CosmosClient as AsyncCosmosClient
from config.clients import create_test_client
from config.diagnostics import fault_rule_hit_count
from in_memory_emulator._emulator import ENDPOINT, KEY, create_runtime, requires_emulator

pytestmark = [requires_emulator, pytest.mark.asyncio]


def discovery_client(factory, fault, hit_limit):
    rule = {
        "id": "account-lookup",
        "operation_type": "MetadataReadDatabaseAccount",
        "error_type": fault,
        "hit_limit": hit_limit,
    }
    return create_test_client(factory, ENDPOINT, KEY, runtime=create_runtime(), fault_rules=[rule])


@pytest_asyncio.fixture(params=[CosmosClient, AsyncCosmosClient], ids=["sync", "async"])
async def client(request, fault, hit_limit):
    instance = discovery_client(request.param, fault, hit_limit)
    if request.param is AsyncCosmosClient:
        async with instance:
            yield instance
    else:
        with instance:
            yield instance


@pytest.mark.parametrize("fault,error", [
    ("ResponseTimeout", ServiceResponseError),
    ("ConnectionError", ServiceRequestError),
])
@pytest.mark.parametrize("hit_limit", [1, None], ids=["transient", "exhausted"])
async def test_first_use_account_discovery(client, error, hit_limit):
    async def create_database():
        database = client.create_database("orders")
        return await database if isinstance(client, AsyncCosmosClient) else database

    if hit_limit is None:
        with pytest.raises(error) as caught:
            await create_database()
        assert caught.value.diagnostics.request_count > 1
        # Failed discovery leaves no driver handle on which to disable the rule.
        # Remove only the fault configuration, not the client's acquisition state.
        client.client_connection.item_client._config.pop("fault_injection_rules")

    assert (await create_database()).id == "orders"
    if hit_limit == 1:
        assert fault_rule_hit_count(client, "account-lookup") == 1


@pytest.mark.parametrize("hit_limit", [1, None], ids=["recovered", "exhausted"])
async def test_concurrent_first_operations_share_discovery(monkeypatch, hit_limit):
    names = ["orders", "customers", "products"]
    ready = Event()
    acquire_driver = _rust.acquire_driver_handle
    participants = set()

    def start_driver(*args, **kwargs):
        # Hold the real discovery until all three operations have joined it.
        assert ready.wait(timeout=5), "First operations did not reach account discovery together"
        return acquire_driver(*args, **kwargs)

    discovery = Mock(side_effect=start_driver)
    monkeypatch.setattr(_rust, "acquire_driver_handle", discovery)
    async with discovery_client(AsyncCosmosClient, "ResponseTimeout", hit_limit) as shared:
        backend = shared.client_connection.item_client
        acquire = backend._acquire

        def join_discovery(*args, **kwargs):
            result = acquire(*args, **kwargs)
            participants.add(asyncio.current_task())
            if len(participants) == len(names):
                ready.set()
            return result

        monkeypatch.setattr(backend, "_acquire", join_discovery)
        results = await asyncio.gather(*(shared.create_database(name) for name in names), return_exceptions=True)
        discovery.assert_called_once()
        if hit_limit is None:
            assert all(isinstance(result, ServiceResponseError) for result in results)
        else:
            assert [database.id for database in results] == names
            assert fault_rule_hit_count(shared, "account-lookup") == 1
