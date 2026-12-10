# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Exercise partition routing through the sync or async Python client."""

import asyncio
import json
import time
import uuid

import pytest

from azure.cosmos import CosmosRuntime, _rust
from azure.cosmos.exceptions import CosmosHttpResponseError
from _account_discovery import read_account
from test_config import TestConfig
from routing.regional_seed import wait_for_regional_seed


def _capture_attempts(monkeypatch, records, asynchronous, handle, operation):
    """Keep the tested client's item attempts, preserving the caller's result shape."""
    op = {"CreateItem": "create_item", "ReadItem": "read_item"}[operation]
    name = op + ("_async" if asynchronous else "")
    original = getattr(_rust, name)

    def record(payload):
        assert payload["schema_version"] == 2 and payload["error"] is None
        # A container lookup may lack diagnostics; none of the item attempts may be missing.
        assert payload["complete"] or payload["incomplete_reasons"] == ["metadata_diagnostics_unavailable"]
        rows = payload["attempts"]
        assert payload["request_count"] == payload["retained_request_count"] == len(rows)
        item_rows = [row for row in rows if row["operation_name"] == op]
        assert item_rows, f"No {op} attempt diagnostics"
        for row in item_rows:
            assert row["region"] and row["execution_context"]
        records.extend(item_rows)

    def capture(*args, **kwargs):
        if args[0] is not handle:
            return original(*args, **kwargs)
        try:
            response, payload = original(*args, **{**kwargs, "include_attempts": True})
        except (_rust._DriverTransportError, _rust._DriverResponseError) as error:
            record(error._cosmos_attempt_payload)
            raise
        record(payload)
        return (response, payload) if kwargs.get("include_attempts") else response

    async def capture_async(*args, **kwargs):
        if args[0] is not handle:
            return await original(*args, **kwargs)
        try:
            response, payload = await original(*args, **{**kwargs, "include_attempts": True})
        except (_rust._DriverTransportError, _rust._DriverResponseError) as error:
            record(error._cosmos_attempt_payload)
            raise
        record(payload)
        return (response, payload) if kwargs.get("include_attempts") else response

    monkeypatch.setattr(_rust, name, capture_async if asynchronous else capture)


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
    if TestConfig.is_emulator:
        pytest.skip("Requires a live multi-region account")
    container_id = TestConfig.TEST_MULTI_PARTITION_CONTAINER_ID
    database_id = TestConfig.TEST_DATABASE_ID
    with TestConfig.create_data_client() as setup:
        seed = setup.get_database_client(database_id).get_container_client(container_id)
        affected, healthy = _partition_keys(seed)
        writes, reads = _rust._debug_cached_account_regions(setup.client_connection.item_client._handle)
        assert len(writes) >= 2 if multi_write else len(writes) == 1
        primary = writes[0]
        alternates = [region for region in (writes if multi_write else reads) if region != primary]
        assert alternates, f"Expected another region: writable={writes}, readable={reads}"
        secondary = alternates[0]
        config = []
        if policy == "ppaf":
            account = read_account(TestConfig.host, TestConfig.masterKey)
            account["enablePerPartitionFailoverBehavior"] = True
            config.append(dict(id="partition-topology", operation_type="MetadataReadDatabaseAccount",
                               status_code=200, response_body=json.dumps(account).encode()))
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
        factory = TestConfig.create_data_client_async if asynchronous else TestConfig.create_data_client
        runtime = await CosmosRuntime.create_async() if asynchronous else CosmosRuntime.create()
        client = factory(runtime=runtime, preferred_locations=[primary, secondary],
                         **({"excluded_locations": [secondary]} if exclude_secondary else {}),
                         _fault_injection_rules=config)

        async def call(function, *args, **kwargs):
            return await function(*args, **kwargs) if asynchronous else function(*args, **kwargs)

        try:
            if asynchronous:
                await client.__aenter__()
            container = client.get_database_client(database_id).get_container_client(container_id)
            # Warm the physical partition map on the same client that handles the fault.
            ranges = container.read_feed_ranges()
            physical = [part async for part in ranges] if asynchronous else list(ranges)
            assert len(physical) >= 2
            handle = client.client_connection.item_client._handle
            records = []
            _capture_attempts(monkeypatch, records, asynchronous, handle, operation)
            item_id = uuid.uuid4().hex
            for key in (affected, healthy):
                seed.create_item({"id": item_id, "pk": key})
                if operation == "ReadItem":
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
                assert records and records[-1]["driver_status_code"] in (200, 201)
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
                        assert records[0]["driver_status_code"] == status and records[0]["sub_status_code"] == 3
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
                assert records[0]["driver_status_code"] == 403 and records[0]["sub_status_code"] == 3
                assert await send(affected) == [home]
            if policy == "ppcb":
                deadline = time.monotonic() + 30
                while set(await send(affected)) != {home}:
                    assert time.monotonic() < deadline, "Partition did not return to the preferred region"
                    await asyncio.sleep(0.5)
        finally:
            await call(client.close)
