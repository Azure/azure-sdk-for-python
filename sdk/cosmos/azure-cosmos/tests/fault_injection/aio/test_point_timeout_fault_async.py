# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Point-read and database-read operation timeouts through the asynchronous API."""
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
from _fault_evidence import set_rule_enabled
from fault_injection._delayed_create import assert_control, assert_route, emit
from fault_injection._point_timeout import (
    OPERATION_TIMEOUT,
    assert_point_timeout,
    assert_read_budget,
    assert_read_elapsed,
    capture_read_budget,
    read_operation_timeout_rule,
    database_read_operation_timeout_rule,
)

pytestmark = [pytest.mark.cosmosEmulator, pytest.mark.cosmosSdkFaultInjection]


@pytest.mark.asyncio
@pytest.mark.timeout(90)
@pytest.mark.parametrize("inject", [True, False], ids=["delayed-read", "no-injection"])
async def test_point_read_operation_timeout_async(owned_target, monkeypatch, inject):
    database_id, observer = owned_target
    item_id = uuid.uuid4().hex
    item = {"id": item_id, "pk": item_id, "name": "order-17", "state": "confirmed"}
    await asyncio.to_thread(observer.create_item, item)
    rule_id = "read-timeout-" + uuid.uuid4().hex
    async with create_test_client(
        CosmosClient,
        os.environ["ACCOUNT_HOST"], os.environ["ACCOUNT_KEY"],
        read_consistency_strategy="Session",
        fault_rules=[read_operation_timeout_rule(rule_id, observer.id, inject)],
    ) as client:
        container = client.get_database_client(database_id).get_container_client(observer.id)
        await container.read(timeout=30)
        assert await fault_rule_hit_count_async(client, rule_id) == 0
        budgets = capture_read_budget(monkeypatch, asynchronous=True)
        before = _extension_operation_count()
        error, returned = None, None
        start = time.perf_counter()
        try:
            # No wait_for here: only the SDK's operation timeout may satisfy the assertion.
            returned = await container.read_item(item_id, partition_key=item_id, timeout=OPERATION_TIMEOUT)
        except (exceptions.CosmosClientTimeoutError, exceptions.CosmosHttpResponseError,
                ServiceResponseError, TimeoutError) as caught:
            error = caught
        elapsed = time.perf_counter() - start
        after = _extension_operation_count()
        hits = await fault_rule_hit_count_async(client, rule_id)
        emit("point_timeout", surface="async", inject=inject, database_id=database_id,
             rule_id=rule_id, elapsed=elapsed, hits=hits, budgets=budgets,
             error_type=None if error is None else type(error).__name__,
             error_message=None if error is None else str(error),
             operation_delta=after - before)
        assert_route(before, after)
        assert_read_budget(budgets)
        stored = await asyncio.to_thread(observer.read_item, item_id, partition_key=item_id)
        assert {field: stored[field] for field in item} == item, "Stored customer fields changed"
        emit("stored_state", surface="async", inject=inject, item_id=item_id,
             fields={field: stored[field] for field in item})
        if inject:
            assert returned is None
            assert_point_timeout(error, elapsed, hits)
        else:
            assert error is None, "The no-injection read timed out"
            assert_read_elapsed(elapsed)
            assert_control(returned, stored, item, hits)


@pytest.mark.asyncio
@pytest.mark.timeout(90)
@pytest.mark.parametrize("inject", [True, False], ids=["delayed-read", "no-injection"])
async def test_database_read_operation_timeout_async(
    owned_target, monkeypatch, inject
):
    database_id, _ = owned_target
    rule_id = "database-read-timeout-" + uuid.uuid4().hex
    async with create_test_client(
        CosmosClient,
        os.environ["ACCOUNT_HOST"],
        os.environ["ACCOUNT_KEY"],
        fault_rules=[database_read_operation_timeout_rule(rule_id, inject)],
    ) as client:
        database = client.get_database_client(database_id)
        expected = await database.read(timeout=30)
        assert await fault_rule_hit_count_async(client, rule_id) == 0
        budgets = capture_read_budget(
            monkeypatch, asynchronous=True, operation="read_database"
        )
        before = _extension_operation_count()
        error, returned = None, None
        set_rule_enabled(client, rule_id, True)
        start = time.perf_counter()
        try:
            try:
                returned = await database.read(
                    timeout=OPERATION_TIMEOUT,
                )
            except (
                exceptions.CosmosClientTimeoutError,
                exceptions.CosmosHttpResponseError,
                ServiceResponseError,
                TimeoutError,
            ) as caught:
                error = caught
        finally:
            set_rule_enabled(client, rule_id, False)
        elapsed = time.perf_counter() - start
        hits = await fault_rule_hit_count_async(client, rule_id)
        after = _extension_operation_count()
        emit(
            "database_read_timeout",
            surface="async",
            inject=inject,
            hits=hits,
            elapsed=elapsed,
            budgets=budgets,
            error_type=None if error is None else type(error).__name__,
        )
        assert_route(before, after)
        assert_read_budget(budgets)
        if inject:
            assert_point_timeout(error, elapsed, hits)
            assert returned is None
            assert database._properties is expected
        else:
            assert error is None and hits == 0
            assert returned == expected
            assert returned.get_response_headers()["x-ms-activity-id"]
            assert_read_elapsed(elapsed)
        assert await database.read(timeout=30) == expected
        assert (
            await fault_rule_hit_count_async(client, rule_id) == hits
        )
