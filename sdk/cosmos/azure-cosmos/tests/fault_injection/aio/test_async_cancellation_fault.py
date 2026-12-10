# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Cancel an asynchronous read that a fault rule delays, then reuse the same client."""
import asyncio
import os
import time
import uuid

import pytest

from azure.cosmos.aio import CosmosClient
from config.diagnostics import _binding_operation_count, fault_rule_hit_count_async
from fault_injection._delayed_create import assert_route, emit
from fault_injection._async_cancellation import (
    CANCELLATION_ALLOWANCE, OPERATION_TIMEOUT, assert_cancelled, cancellation_rule,
    capture_read_lifecycle, wait_for_evidence,
)

pytestmark = pytest.mark.cosmosTestProbes


@pytest.mark.skip(reason="The SDK does not yet offer a test hook that shows whether a cancelled read has stopped.")
@pytest.mark.asyncio
@pytest.mark.timeout(90)
@pytest.mark.parametrize("inject", [True, False], ids=["cancel-delayed-read", "no-injection"])
async def test_cancelled_read_stops_and_client_recovers(owned_target, monkeypatch, inject):
    database_id, observer = owned_target
    item_id = uuid.uuid4().hex
    item = {"id": item_id, "pk": item_id, "name": "order-17", "state": "confirmed"}
    await asyncio.to_thread(observer.create_item, item)
    rule_id = "cancel-read-" + uuid.uuid4().hex
    async with CosmosClient(
        os.environ["ACCOUNT_HOST"], os.environ["ACCOUNT_KEY"],
        read_consistency_strategy="Session",
        _fault_injection_rules=[cancellation_rule(rule_id, observer.id, inject)],
    ) as client:
        container = client.get_database_client(database_id).get_container_client(observer.id)
        await container.read(timeout=30)
        assert await fault_rule_hit_count_async(client, rule_id) == 0
        probes = capture_read_lifecycle(monkeypatch)
        before = _binding_operation_count()
        pending = asyncio.create_task(container.read_item(item_id, partition_key=item_id, timeout=OPERATION_TIMEOUT))
        error, returned, started_status = None, None, None
        try:
            if inject:
                async def fault_started():
                    return await fault_rule_hit_count_async(client, rule_id) == 1

                await wait_for_evidence(fault_started, 2.0, "The delayed read never started")
                assert len(probes) == 1
                started_status = probes[0].status
                assert started_status == "running" and not pending.done()
                start = time.perf_counter()
                assert pending.cancel()
                done, _ = await asyncio.wait({pending}, timeout=CANCELLATION_ALLOWANCE)
                assert pending in done, "The caller remained blocked after cancellation"
                try:
                    returned = await pending
                except asyncio.CancelledError as caught:
                    error = caught

                async def operation_stopped():
                    return probes[0].status == "dropped"

                await wait_for_evidence(operation_stopped, CANCELLATION_ALLOWANCE, "The read kept running after cancellation")
                elapsed = time.perf_counter() - start
                assert_cancelled(error, probes[0].status, elapsed)
                assert returned is None
            else:
                start = time.perf_counter()
                done, _ = await asyncio.wait({pending}, timeout=2.0)
                assert pending in done, "The no-injection control did not complete"
                returned = await pending
                elapsed = time.perf_counter() - start
                assert len(probes) == 1 and probes[0].status == "completed"
                assert {field: returned[field] for field in item} == item

            after = _binding_operation_count()
            hits = await fault_rule_hit_count_async(client, rule_id)
            emit("async_cancellation", surface="async", database_id=database_id, inject=inject,
                 hits=hits, elapsed=elapsed, started_status=started_status, operation_status=probes[0].status,
                 error_type=None if error is None else type(error).__name__,
                 operation_delta=after - before)
            assert_route(before, after)
            assert hits == (1 if inject else 0)

            recovery_before = _binding_operation_count()
            recovered = await container.read_item(item_id, partition_key=item_id, timeout=OPERATION_TIMEOUT)
            recovery_after = _binding_operation_count()
            assert_route(recovery_before, recovery_after)
            assert len(probes) == 2 and probes[1].status == "completed"
            assert probes[0].status == ("dropped" if inject else "completed")
            assert {field: recovered[field] for field in item} == item
            assert await fault_rule_hit_count_async(client, rule_id) == hits
            emit("same_client_recovery", database_id=database_id, inject=inject,
                 first_status=probes[0].status, recovery_status=probes[1].status,
                 fields={field: recovered[field] for field in item},
                 operation_delta=recovery_after - recovery_before)
            stored = await asyncio.to_thread(observer.read_item, item_id, partition_key=item_id)
            assert {field: stored[field] for field in item} == item
            emit("stored_state", database_id=database_id, inject=inject, item_id=item_id,
                 fields={field: stored[field] for field in item})
        finally:
            if not pending.done():
                pending.cancel()
            done, _ = await asyncio.wait({pending}, timeout=2.0)
            assert pending in done, "The read task did not finish"
            # Collect the cancellation or failure even when an earlier assertion failed.
            await asyncio.gather(pending, return_exceptions=True)
