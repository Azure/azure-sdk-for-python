# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Exercise partition routing through the sync or async Python client."""

import asyncio
import time
import uuid

from azure.cosmos import CosmosRuntime, _rust
from azure.cosmos.exceptions import CosmosHttpResponseError
from config import clients
from config.settings import TestSettings as Settings
from fault_injection._regional_routing import (
    READ_REGION, WRITE_REGION, capture_native, emulator_endpoints, mock_account, rules, topology,
    wait_topology, wait_topology_async,
)


def _partition_keys(container):
    """Return two partition key values that belong to different physical partitions."""
    ranges = list(container.read_feed_ranges())
    assert len(ranges) >= 2, "Partition isolation requires two physical partitions"
    keys = {}
    for i in range(128):
        key = f"routing-{i}"
        logical = container.feed_range_from_partition_key(key)
        index, = (n for n, parent in enumerate(ranges) if container.is_feed_range_subset(parent, logical))
        keys.setdefault(index, key)
        if len(keys) == 2:
            return tuple(keys.values())
    raise AssertionError("Could not select keys in two distinct physical partitions")


async def exercise(monkeypatch, *, asynchronous, policy, operation, multi_write=False, status=503, check_isolation=True):
    """Inject failures for one partition and check which region serves each request.

    Requests for the failing partition must move to the other region, while a
    healthy partition stays in the preferred region. With the circuit breaker
    (``ppcb``), the failing partition must also return to the preferred region
    after the failures stop.
    """
    container_id = Settings.TEST_MULTI_PARTITION_CONTAINER_ID
    database_id = Settings.TEST_DATABASE_ID
    with clients.create_setup_client() as setup:
        seed = setup.get_database_client(database_id).get_container_client(container_id)
        affected, healthy = _partition_keys(seed)
        config = []
        endpoint = Settings.host
        if Settings.is_emulator:
            primary, secondary = WRITE_REGION, READ_REGION
            endpoint, read_endpoint = emulator_endpoints(Settings.host)
            account = topology(mock_account(), endpoint, read_endpoint, False)
            if multi_write:
                account["enableMultipleWriteLocations"] = True
                account["writableLocations"] = account["readableLocations"]
            elif policy == "ppaf":
                account["enablePerPartitionFailoverBehavior"] = True
            config = rules("partition", container_id, account)[:1]
        else:
            writes, reads = _rust._debug_cached_account_regions(setup._adapter._ensure_driver_handle())
            assert len(writes) >= 2 if multi_write else len(writes) == 1
            primary = writes[0]
            alternates = [region for region in (writes if multi_write else reads) if region != primary]
            assert alternates, f"Expected another region: writable={writes}, readable={reads}"
            secondary = alternates[0]

        rule = "partition-failure"
        config.append(dict(id=rule, operation_type=operation, region=primary, container_id=container_id,
                           status_code=status, sub_status=0 if policy == "ppcb" else 3, enabled=False))
        if policy == "ppcb":
            threshold = "READ" if operation == "ReadItem" else "WRITE"
            monkeypatch.setenv(f"AZURE_COSMOS_PPCB_{threshold}_FAILURE_THRESHOLD", "2")
            monkeypatch.setenv("AZURE_COSMOS_PPCB_PARTITION_UNAVAILABILITY_DURATION_MS", "5000")
            monkeypatch.setenv("AZURE_COSMOS_PPCB_FAILBACK_SWEEP_INTERVAL_MS", "1000")
        factory = clients.create_data_client_async_for_endpoint if asynchronous else clients.create_data_client_for_endpoint
        runtime = await CosmosRuntime.create_async() if asynchronous else CosmosRuntime.create()
        client = factory(endpoint, runtime=runtime, preferred_locations=[primary, secondary], _fault_injection_rules=config)

        async def call(function, *args, **kwargs):
            return await function(*args, **kwargs) if asynchronous else function(*args, **kwargs)

        try:
            if asynchronous:
                await client.__aenter__()
            if Settings.is_emulator:
                if asynchronous:
                    await wait_topology_async(client, "partition", False, multi_write=multi_write)
                else:
                    wait_topology(client, "partition", False, multi_write=multi_write)
            handle = await call(client._adapter._ensure_driver_handle)
            records = []
            capture_native(monkeypatch, records, asynchronous, driver_handle=handle)
            container = client.get_database_client(database_id).get_container_client(container_id)
            # Warm the physical partition map on the same client that handles the fault.
            ranges = container.read_feed_ranges()
            physical = [part async for part in ranges] if asynchronous else list(ranges)
            assert len(physical) >= 2
            item_id = uuid.uuid4().hex
            for key in (affected, healthy):
                seed.create_item({"id": item_id, "pk": key})

            async def send(key):
                records.clear()
                if operation == "ReadItem":
                    result = await call(container.read_item, item_id, partition_key=key)
                    assert result["id"] == item_id
                else:
                    new_id = uuid.uuid4().hex
                    result = await call(container.create_item, {"id": new_id, "pk": key})
                    assert result["id"] == new_id
                assert result["pk"] == key
                assert records and records[-1]["status"] in (200, 201)
                return [r["region"].replace(" ", "").lower() for r in records]

            home, alternate = (region.replace(" ", "").lower() for region in (primary, secondary))
            for key in (affected, healthy):
                assert set(await send(key)) == {home}
            _rust._debug_set_fault_injection_rule_enabled(handle, rule, True)
            for _ in range(6 if policy == "ppcb" else 1):
                try:
                    destinations = await send(affected)
                    if policy == "ppaf":
                        assert destinations[0] == home and destinations[-1] == alternate
                except CosmosHttpResponseError as error:
                    if policy != "ppcb" or error.status_code != status:
                        raise
            assert _rust._debug_fault_injection_rule_hit_count(handle, rule) > 0
            # Turn off injection before checking either key. An ordinary regional
            # retry cannot explain a fresh request starting in the alternate region.
            _rust._debug_set_fault_injection_rule_enabled(handle, rule, False)
            assert set(await send(affected)) == {alternate}
            if check_isolation:
                assert set(await send(healthy)) == {home}
            if policy == "ppcb":
                deadline = time.monotonic() + 30
                while set(await send(affected)) != {home}:
                    assert time.monotonic() < deadline, "Partition did not return to the preferred region"
                    await asyncio.sleep(0.5)
        finally:
            await call(client.close)
