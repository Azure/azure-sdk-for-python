# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""A asynchronous point read fails when the response never arrives."""
import asyncio
import os
import time
import uuid

import pytest

from azure.core.exceptions import ServiceRequestError, ServiceResponseError
from azure.cosmos import _rust, exceptions
from azure.cosmos.aio import CosmosClient
from config.clients import create_test_client
from config.diagnostics import _extension_operation_count, fault_rule_hit_count_async
from fault_injection._delayed_create import assert_control, assert_route, emit
from fault_injection._response_failure import OPERATION_TIMEOUT, assert_response_failure, response_failure_rule

pytestmark = [pytest.mark.cosmosEmulator, pytest.mark.cosmosSdkFaultInjection]


@pytest.mark.asyncio
@pytest.mark.timeout(90)
@pytest.mark.parametrize("inject", [True, False], ids=["response-failure", "no-injection"])
async def test_point_read_response_failure_async(owned_target, inject):
    database_id, observer = owned_target
    item_id = uuid.uuid4().hex
    item = {"id": item_id, "pk": item_id, "name": "order-17", "state": "confirmed"}
    await asyncio.to_thread(observer.create_item, item)
    rule_id = "response-failure-" + uuid.uuid4().hex
    async with create_test_client(
        CosmosClient,
        os.environ["ACCOUNT_HOST"], os.environ["ACCOUNT_KEY"],
        read_consistency_strategy="Session",
        fault_rules=[response_failure_rule(rule_id, observer.id, inject)],
    ) as client:
        container = client.get_database_client(database_id).get_container_client(observer.id)
        await container.read(timeout=30)
        assert await fault_rule_hit_count_async(client, rule_id) == 0
        before = _extension_operation_count()
        error, returned = None, None
        start = time.perf_counter()
        try:
            returned = await container.read_item(item_id, partition_key=item_id, timeout=OPERATION_TIMEOUT)
        except (exceptions.CosmosClientTimeoutError, exceptions.CosmosHttpResponseError,
                ServiceRequestError, ServiceResponseError, TimeoutError) as caught:
            error = caught
        elapsed = time.perf_counter() - start
        after = _extension_operation_count()
        hits = await fault_rule_hit_count_async(client, rule_id)
        emit("response_failure", surface="async", inject=inject, database_id=database_id,
             rule_id=rule_id, elapsed=elapsed, hits=hits,
             error_type=None if error is None else type(error).__name__,
             error_message=None if error is None else str(error),
             cause_type=None if error is None else type(error.__cause__).__name__,
             operation_delta=after - before)
        assert_route(before, after)
        stored = await asyncio.to_thread(observer.read_item, item_id, partition_key=item_id)
        assert {field: stored[field] for field in item} == item, "Stored customer fields changed"
        emit("stored_state", surface="async", inject=inject, item_id=item_id,
             fields={field: stored[field] for field in item})
        if inject:
            assert returned is None
            assert_response_failure(error, elapsed, hits)
            assert isinstance(error.__cause__, _rust._DriverTransportError), "The original transport error was not kept as the cause"
        else:
            assert error is None, "The no-injection read failed"
            assert_control(returned, stored, item, hits)
