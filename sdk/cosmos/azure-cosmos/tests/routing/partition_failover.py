# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Exercise partition routing through the sync or async Python client."""

import asyncio
import json
import time
import uuid

from azure.cosmos import CosmosRuntime, _rust
from azure.cosmos.exceptions import CosmosHttpResponseError
from config import clients
from config.account_discovery import read_account
from config.settings import TestSettings as Settings
from fault_injection._regional_routing import (
    READ_REGION, WRITE_REGION, capture_native, emulator_endpoints, mock_account, rules, topology,
    wait_topology, wait_topology_async,
)
from routing.regional_seed import wait_for_regional_seed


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


async def exercise(monkeypatch, *, asynchronous, policy, operation, multi_write=False, status=503, check_isolation=True,
                   exclude_secondary=False):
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
        account = None
        endpoint = Settings.host
        if Settings.is_emulator:
            primary, secondary = WRITE_REGION, READ_REGION
            endpoint, read_endpoint = emulator_endpoints(Settings.host)
            account = topology(mock_account(), endpoint, read_endpoint, False)
            if multi_write:
                account["enableMultipleWriteLocations"] = True
                account["writableLocations"] = account["readableLocations"]
        else:
            writes, reads = _rust._debug_cached_account_regions(setup._adapter._ensure_driver_handle())
            assert len(writes) >= 2 if multi_write else len(writes) == 1
            primary = writes[0]
            alternates = [region for region in (writes if multi_write else reads) if region != primary]
            assert alternates, f"Expected another region: writable={writes}, readable={reads}"
            secondary = alternates[0]
            if policy == "ppaf":
                account = read_account(endpoint, Settings.masterKey)

        if policy == "ppaf":
            account["enablePerPartitionFailoverBehavior"] = True
        config = rules("partition", container_id, account)[:1] if account is not None else []
        if policy == "ppaf":
            # The second region did not really take over. Simulate its reply, not the driver's route.
            simulated_item = {"id": uuid.uuid4().hex, "pk": affected}
            config.extend([
                dict(id="alternate-success", operation_type=operation, region=secondary, container_id=container_id,
                     status_code=201, response_body=json.dumps(simulated_item).encode(), enabled=False),
                dict(id="alternate-forbidden", operation_type=operation, region=secondary, container_id=container_id,
                     status_code=403, sub_status=3, enabled=False, hit_limit=1),
            ])

        rule = "partition-failure"
        config.append(dict(id=rule, operation_type=operation, region=primary, container_id=container_id,
                           status_code=status, sub_status=0 if policy == "ppcb" else 3, enabled=False,
                           hit_limit=1 if policy == "ppaf" else None))
        if policy == "ppcb":
            threshold = "READ" if operation == "ReadItem" else "WRITE"
            monkeypatch.setenv(f"AZURE_COSMOS_PPCB_{threshold}_FAILURE_THRESHOLD", "2")
            monkeypatch.setenv("AZURE_COSMOS_PPCB_PARTITION_UNAVAILABILITY_DURATION_MS", "5000")
            monkeypatch.setenv("AZURE_COSMOS_PPCB_FAILBACK_SWEEP_INTERVAL_MS", "1000")
        factory = clients.create_data_client_async_for_endpoint if asynchronous else clients.create_data_client_for_endpoint
        runtime = await CosmosRuntime.create_async() if asynchronous else CosmosRuntime.create()
        client = factory(endpoint, runtime=runtime, preferred_locations=[primary, secondary],
                         **({"excluded_locations": [secondary]} if exclude_secondary else {}),
                         _fault_injection_rules=config)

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
                if operation == "ReadItem" and not Settings.is_emulator:
                    for target in (primary, secondary):
                        await asyncio.to_thread(wait_for_regional_seed, database_id, container_id, item_id, key,
                                                regions=reads, target=target)

            async def send(key, *, simulated=False):
                records.clear()
                if operation == "ReadItem":
                    result = await call(container.read_item, item_id, partition_key=key)
                    assert result["id"] == item_id
                else:
                    new_id = simulated_item["id"] if simulated else uuid.uuid4().hex
                    result = await call(container.create_item, {"id": new_id, "pk": key})
                    assert result["id"] == new_id
                assert result["pk"] == key
                assert records and records[-1]["status"] in (200, 201)
                return [r["region"].replace(" ", "").lower() for r in records]

            home, alternate = (region.replace(" ", "").lower() for region in (primary, secondary))
            for key in (affected, healthy):
                assert set(await send(key)) == {home}
            if policy == "ppaf":
                assert _rust._debug_fault_injection_rule_hit_count(handle, "partition-topology") > 0
                _rust._debug_set_fault_injection_rule_enabled(handle, "alternate-success", True)
            _rust._debug_set_fault_injection_rule_enabled(handle, rule, True)
            for _ in range(6 if policy == "ppcb" else 1):
                try:
                    destinations = await send(affected, simulated=policy == "ppaf")
                    if policy == "ppaf":
                        assert destinations == [home, alternate], (destinations, [home, alternate])
                        assert records[0]["status"] == status and records[0]["sub_status"] == 3
                except CosmosHttpResponseError as error:
                    if policy != "ppcb" or error.status_code != status:
                        raise
            assert _rust._debug_fault_injection_rule_hit_count(handle, rule) > 0
            # Turn off injection before checking either key. An ordinary regional
            # retry cannot explain a fresh request starting in the alternate region.
            _rust._debug_set_fault_injection_rule_enabled(handle, rule, False)
            assert set(await send(affected, simulated=policy == "ppaf")) == {alternate}
            if policy == "ppaf":
                assert _rust._debug_fault_injection_rule_hit_count(handle, "alternate-success") == 2
                _rust._debug_set_fault_injection_rule_enabled(handle, "alternate-success", False)
            if check_isolation:
                healthy_destinations = await send(healthy)
                assert set(healthy_destinations) == {home}, (healthy_destinations, home)
            if policy == "ppaf":
                _rust._debug_set_fault_injection_rule_enabled(handle, "alternate-forbidden", True)
                assert await send(affected) == [alternate, home]
                assert records[0]["status"] == 403 and records[0]["sub_status"] == 3
                assert await send(affected) == [home]
            if policy == "ppcb":
                deadline = time.monotonic() + 30
                while set(await send(affected)) != {home}:
                    assert time.monotonic() < deadline, "Partition did not return to the preferred region"
                    await asyncio.sleep(0.5)
        finally:
            await call(client.close)
