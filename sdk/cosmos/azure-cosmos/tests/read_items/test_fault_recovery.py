# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Check that read_items stops at the caller's timeout while the service keeps throttling it."""
import time
import uuid

import pytest

from azure.cosmos import CosmosClient, PartitionKey, _rust
from azure.cosmos.exceptions import CosmosClientTimeoutError
from test_config import TestConfig


@pytest.fixture(scope="module")
def owned_database():
    """A database for this file only, created and deleted with the account key."""
    with CosmosClient(TestConfig.host, TestConfig.masterKey) as client:
        database = client.create_database("read_items_fault_" + uuid.uuid4().hex)
        try:
            yield database
        finally:
            client.delete_database(database.id)


def _add_items(database_id, container_id, pairs, count):
    """Create ``count`` items spread over 10 partition key values and add their (id, key) pairs."""
    with TestConfig.create_data_client() as client:
        container = client.get_database_client(database_id).get_container_client(container_id)
        for index in range(count):
            item_id = f"item_{index}_{uuid.uuid4()}"
            container.create_item({"id": item_id, "pk": index % 10, "data": index})
            pairs.append((item_id, index % 10))


@pytest.mark.cosmosLong
@pytest.mark.cosmosCircuitBreaker
@pytest.mark.cosmosAADCircuitBreaker
@pytest.mark.asyncio
@pytest.mark.parametrize("asynchronous", [False, True], ids=["sync", "async"])
async def test_read_items_whole_call_timeout(owned_database, record_property, asynchronous):
    """A read across several partitions gives up after the 5-second timeout.

    Every query sent for the read waits 3 seconds and then returns 429 (too many
    requests), so the SDK keeps retrying. The call must end with a timeout error
    after about 5 seconds, having been throttled at least twice.
    """
    owned = owned_database.create_container(
        "multi_partition_container_" + str(uuid.uuid4()),
        partition_key=PartitionKey(path="/pk"),
        offer_throughput=11000,
    )
    rule_id = uuid.uuid4().hex
    client = None
    handle = None
    try:
        assert len(list(owned.read_feed_ranges())) > 1, "Container should have multiple physical partitions."
        pairs = []
        _add_items(owned_database.id, owned.id, pairs, 200)
        rule = {
            "id": rule_id,
            "operation_type": "QueryItem",
            "container_id": owned.id,
            "status_code": 429,
            "delay_ms": 3000,
            "enabled": False,
        }
        if asynchronous:
            client = TestConfig.create_data_client_async(_fault_injection_rules=[rule])
            await client.__aenter__()
        else:
            client = TestConfig.create_data_client(_fault_injection_rules=[rule])
        container = client.get_database_client(owned_database.id).get_container_client(owned.id)

        async def read(**kwargs):
            result = container.read_items(items=pairs, **kwargs)
            return await result if asynchronous else result

        # The first read connects the client; the rule is still off.
        assert len(await read()) == 200
        handle = client.client_connection.item_client._handle
        _rust._debug_set_fault_injection_rule_enabled(handle, rule_id, True)
        # perf_counter measures real time. On Windows the asyncio timer can fire a few
        # milliseconds early, so allow 0.05 seconds below the 5-second timeout.
        started = time.perf_counter()
        with pytest.raises(CosmosClientTimeoutError):
            await read(timeout=5)
        elapsed = time.perf_counter() - started
        assert 5 - 0.05 < elapsed < 12
        hits = _rust._debug_fault_injection_rule_hit_count(handle, rule_id)
        assert hits >= 2
        record_property("elapsed_seconds", elapsed)
        record_property("fault_hits", hits)

        # Once the throttling stops, the same client reads every item again.
        _rust._debug_set_fault_injection_rule_enabled(handle, rule_id, False)
        if not asynchronous:
            _add_items(owned_database.id, owned.id, pairs, 500)
        result = await read()
        assert {item["id"] for item in result} == {item_id for item_id, _ in pairs}
    finally:
        if handle is not None:
            _rust._debug_set_fault_injection_rule_enabled(handle, rule_id, False)
        if client is not None:
            if asynchronous:
                await client.close()
            else:
                client.close()
        owned_database.delete_container(owned.id)
