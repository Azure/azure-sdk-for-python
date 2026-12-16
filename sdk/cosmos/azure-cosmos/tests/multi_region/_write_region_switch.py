# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Verify that an open client follows a change in the account's writable region."""

import uuid

from azure.cosmos import CosmosClient, CosmosRuntime
from azure.cosmos.aio import CosmosClient as AsyncCosmosClient
from _fault_evidence import assert_fields, capture_attempts, driver_handle, set_rule_enabled
from config.clients import create_test_client
from config.settings import TestSettings
from fault_injection._regional_routing import (
    assert_destination, emulator_endpoints, mock_account,
    rules, topology, wait_topology, wait_topology_async,
)


async def exercise(monkeypatch, *, asynchronous):
    """Create an item before and after the write region changes and check where each write goes."""
    east, west = emulator_endpoints(TestSettings.host)
    container_id = TestSettings.TEST_SINGLE_PARTITION_CONTAINER_ID
    before, after = (
        rules(name, container_id, topology(mock_account(), east, west, switched))[0]
        for name, switched in (("initial", False), ("promoted", True))
    )
    after["enabled"] = False
    monkeypatch.setenv("AZURE_COSMOS_E2E_BACKGROUND_ACCOUNT_REFRESH_INTERVAL_MS", "1000")
    runtime = await CosmosRuntime.create_async() if asynchronous else CosmosRuntime.create()
    client_type = AsyncCosmosClient if asynchronous else CosmosClient
    client = create_test_client(client_type, east, TestSettings.masterKey, runtime=runtime, fault_rules=[before, after])

    async def call(function, *args, **kwargs):
        return await function(*args, **kwargs) if asynchronous else function(*args, **kwargs)

    try:
        if asynchronous:
            await client.__aenter__()
        container = client.get_database_client(TestSettings.TEST_DATABASE_ID).get_container_client(container_id)
        # The first call opens the connection that the fault rules belong to.
        await call(container.read)
        records = []
        capture_attempts(monkeypatch, records, asynchronous, driver_handle(client))
        wait = wait_topology_async if asynchronous else wait_topology
        pk = uuid.uuid4().hex
        for switched, endpoint, rule in ((False, east, before), (True, west, after)):
            if switched:
                # Keep account reads intercepted while switching the advertised topology.
                set_rule_enabled(client, after["id"], True)
                set_rule_enabled(client, before["id"], False)
            await call(wait, client, rule["id"].removesuffix("-topology"), switched)
            item = {"id": uuid.uuid4().hex, "pk": pk}
            records.clear()
            created = await call(container.create_item, item, no_response=False)
            assert_destination(records, endpoint, 201)
            assert_fields(created, item)
    finally:
        await call(client.close)
