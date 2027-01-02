# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""With one write region and two read regions, asynchronous creates go to the write
region and reads go to the preferred read region.
"""
import asyncio
import os
import time
import uuid

import pytest

from azure.core.exceptions import ServiceResponseError
from azure.cosmos import exceptions
from azure.cosmos.aio import CosmosClient
from config.clients import create_test_client
from config.diagnostics import _extension_operation_count, fault_rule_hit_count_async
from fault_injection._delayed_create import assert_route, emit
from _fault_evidence import assert_fields, capture_attempts, driver_handle
from fault_injection._regional_routing import (
    READ_REGION, WRITE_REGION, READ_SECONDS, REGIONAL_ROUTING_CASES, TIMEOUT, assert_destination,
    assert_guard, emulator_endpoints, isolate,
    mock_account, rules, topology, wait_topology_async,
)

pytestmark = [pytest.mark.cosmosEmulator, pytest.mark.cosmosSdkFaultInjection]


@pytest.mark.timeout(180)
@pytest.mark.parametrize("case", REGIONAL_ROUTING_CASES)
def test_swr_mrr_succeeds_async(request, regional_target, monkeypatch, case):
    if isolate(request, regional_target):
        return
    database_id, observer = regional_target
    endpoint, key = os.environ["ACCOUNT_HOST"], os.environ["ACCOUNT_KEY"]
    write_endpoint, read_endpoint = emulator_endpoints(endpoint)
    account = topology(mock_account(), write_endpoint, read_endpoint, case != "routing")
    rule_id = "forbidden-write-" + uuid.uuid4().hex
    item_id = uuid.uuid4().hex
    item = {"id": item_id, "pk": item_id, "name": "sample document", "key": "value"}
    records = []

    async def run():
        async with create_test_client(
            CosmosClient,
            write_endpoint, key, read_consistency_strategy="Session",
            preferred_locations=[READ_REGION, WRITE_REGION], timeout=TIMEOUT,
            fault_rules=rules(rule_id, observer.id, account, case != "guard-disabled"),
        ) as client:
            container = client.get_database_client(database_id).get_container_client(observer.id)
            # One call creates the connection whose item requests are recorded.
            await container.read()
            capture_attempts(monkeypatch, records, True, driver_handle(client))
            await wait_topology_async(client, rule_id, case != "routing")
            assert await fault_rule_hit_count_async(client, rule_id) == 0
            await container.read()
            records.clear()
            before = _extension_operation_count()
            error, created = None, None
            try:
                created = await container.create_item(item, timeout=TIMEOUT, no_response=False)
            except (exceptions.CosmosHttpResponseError, ServiceResponseError) as caught:
                error = caught
            assert_route(before, _extension_operation_count())
            hits = await fault_rule_hit_count_async(client, rule_id)
            emit("regional_create", surface="async", case=case, hits=hits, attempts=records,
                 error_type=None if error is None else type(error).__name__, error=str(error))
            if case == "guard":
                with pytest.raises(exceptions.CosmosResourceNotFoundError) as absent:
                    await asyncio.to_thread(observer.read_item, item_id, partition_key=item_id)
                assert absent.value.status_code == 404
                emit("regional_stored_state", case=case, status=404)
                assert_guard(error, records, read_endpoint, hits, rule_id)
                return
            assert error is None, f"Create unexpectedly failed: {error}"
            assert hits == 0
            destination = write_endpoint if case == "routing" else read_endpoint
            assert_destination(records, destination, 201)
            assert_fields(created, item)
            assert_fields(await asyncio.to_thread(observer.read_item, item_id, partition_key=item_id), item)
            reads = 0
            start = time.perf_counter()
            while time.perf_counter() - start < READ_SECONDS:
                records.clear()
                before = _extension_operation_count()
                read = await container.read_item(item_id, partition_key=item_id, timeout=TIMEOUT)
                assert_route(before, _extension_operation_count())
                assert_destination(records, read_endpoint, 200)
                assert_fields(read, item)
                reads += 1
                await asyncio.sleep(0.02)  # Routing coverage, not a throughput/throttling workload.
            assert reads > 0, "No reads were exercised"
            emit("regional_reads", surface="async", case=case, count=reads,
                 elapsed=time.perf_counter() - start, expected_fields=item)

    asyncio.run(run())
