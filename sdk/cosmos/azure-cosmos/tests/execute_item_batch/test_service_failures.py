# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Batch calls that meet injected faults, checked against what is stored, then retried on the same client.

A fault before the service is reached must leave nothing written. A fault after the
service has the batch lets the batch commit and then drops the response; the stored
items, not the fault count, show that it committed before the timeout or cancellation.
No account settings are changed.
"""

import asyncio
from copy import deepcopy
from unittest.mock import Mock
import uuid

import pytest

from azure.core.exceptions import ServiceRequestError, ServiceResponseError
from azure.cosmos import CosmosRuntime, _rust, exceptions
from config.diagnostics import _client_handle
from config.settings import TestSettings
from execute_item_batch._helpers import invoke, requires_fault_probes, rule
from fault_injection._query_resume import set_rule
from routing.regional_seed import wait_for_regional_seed

pytestmark = [pytest.mark.cosmosSdkFaultInjection, requires_fault_probes, pytest.mark.cosmosEmulator,
              pytest.mark.cosmosAADLong, pytest.mark.asyncio]


@pytest.fixture(name="transaction")
def _transaction_fixture(observer):
    key = uuid.uuid4().hex
    seed = {"id": "seed", "pk": key, "value": 0}
    observer.create_item(seed)
    return [
        ("create", ({"id": "first", "pk": key, "value": 1},)),
        ("replace", ("seed", dict(seed, value=1))),
        ("create", ({"id": "last", "pk": key, "value": 1},)),
    ]


def partition_key(operations):
    return operations[0][1][0]["pk"]


async def assert_state(observer, operations, *, committed):
    key = partition_key(operations)
    seed = await invoke(observer.read_item, "seed", partition_key=key)
    assert seed["value"] == (1 if committed else 0)
    for identifier in ("first", "last"):
        if committed:
            item = await invoke(observer.read_item, identifier, partition_key=key)
            assert (item["id"], item["pk"], item["value"]) == (identifier, key, 1)
        else:
            with pytest.raises(exceptions.CosmosResourceNotFoundError) as missing:
                await invoke(observer.read_item, identifier, partition_key=key)
            assert missing.value.status_code == 404


async def wait_for_commit(observer, operations):
    key = partition_key(operations)
    while True:
        try:
            await invoke(observer.read_item, "last", partition_key=key)
        except exceptions.CosmosResourceNotFoundError as missing:
            assert missing.status_code == 404
            await asyncio.sleep(0.05)
        else:
            await assert_state(observer, operations, committed=True)
            return


async def wait_for_fault(handle, identifier):
    while not await asyncio.to_thread(_rust._debug_fault_injection_rule_hit_count, handle, identifier):
        await asyncio.sleep(0.01)


async def recover(run, observer, operations, faults, *, committed):
    for fault in faults:
        set_rule(run.handle, fault["id"], False)
    key = partition_key(operations)
    run.batch_call.reset_mock()
    if committed:
        replay = deepcopy(operations)
        replay[1][1][1]["value"] = 99
        with pytest.raises(exceptions.CosmosBatchOperationError) as duplicate:
            await invoke(run.container.execute_item_batch, replay, key)
        assert (duplicate.value.status_code, duplicate.value.error_index) == (409, 0)
        assert [item["statusCode"] for item in duplicate.value.operation_responses] == [409, 424, 424]
        await assert_state(observer, operations, committed=True)
        run.batch_call.assert_called_once()
        operations = deepcopy(operations)
        operations[0][1][0]["id"] = "recovered-first"
        operations[2][1][0]["id"] = "recovered-last"
        run.batch_call.reset_mock()
    results = await invoke(run.container.execute_item_batch, operations, key)
    run.batch_call.assert_called_once()
    assert [item["statusCode"] for item in results] == [201, 200, 201]
    token = results.get_response_headers()["x-ms-session-token"]
    for operation in (operations[0], operations[2]):
        body = operation[1][0]
        actual = await invoke(observer.read_item, body["id"], partition_key=key, session_token=token)
        assert all(actual[field] == value for field, value in body.items())
    assert (await invoke(observer.read_item, "seed", partition_key=key, session_token=token))["value"] == 1


@pytest.mark.parametrize("error_type", ["ConnectionError", "ResponseTimeout"])
async def test_batch_unsent_transport_failure_and_recovery(fault_client, observer, transaction, error_type):
    fault = rule(observer, error_type=error_type)
    run = await fault_client([fault])
    await invoke(run.container.read)
    hook = Mock()
    with pytest.raises(ServiceRequestError if error_type == "ConnectionError" else ServiceResponseError) as caught:
        await invoke(run.container.execute_item_batch, transaction, partition_key(transaction), response_hook=hook)
    assert caught.value.__cause__.__class__.__name__ == "_DriverTransportError"
    run.batch_call.assert_called_once()
    hook.assert_not_called()
    assert _rust._debug_fault_injection_rule_hit_count(run.handle, fault["id"]) > 0
    await assert_state(observer, transaction, committed=False)
    await recover(run, observer, transaction, [fault], committed=False)


async def test_batch_lost_success_response_preserves_atomic_commit(fault_client, observer, transaction):
    fault = rule(observer, error_type="ResponseTimeoutAfterService", hit_limit=1)
    run = await fault_client([fault])
    await invoke(run.container.read)
    hook = Mock()
    with pytest.raises((ServiceResponseError, exceptions.CosmosBatchOperationError)) as caught:
        await invoke(run.container.execute_item_batch, transaction, partition_key(transaction), response_hook=hook)
    if isinstance(caught.value, exceptions.CosmosBatchOperationError):
        assert (caught.value.status_code, caught.value.error_index) == (409, 0)
        assert [item["statusCode"] for item in caught.value.operation_responses] == [409, 424, 424]
    else:
        assert caught.value.__cause__.__class__.__name__ == "_DriverTransportError"
    run.batch_call.assert_called_once()
    hook.assert_not_called()
    assert _rust._debug_fault_injection_rule_hit_count(run.handle, fault["id"]) == 1
    await assert_state(observer, transaction, committed=True)
    await recover(run, observer, transaction, [fault], committed=True)


@pytest.mark.parametrize("after_service", [False, True], ids=["before-service", "after-commit"])
async def test_batch_deadline_and_recovery(fault_client, observer, transaction, after_service):
    result = {"error_type": "ResponseTimeoutAfterService"} if after_service else {"status_code": 502}
    fault = rule(observer, **result, delay_ms=30000, hit_limit=1)
    run = await fault_client([fault])
    await invoke(run.container.read)
    hook = Mock()
    pending = asyncio.create_task(
        invoke(
            run.container.execute_item_batch, transaction, partition_key(transaction), timeout=15, response_hook=hook
        )
    )
    try:
        if after_service:
            await asyncio.wait_for(wait_for_commit(observer, transaction), timeout=10)
            assert not pending.done(), "Batch response was not held after commit"
        with pytest.raises(exceptions.CosmosClientTimeoutError):
            await asyncio.wait_for(pending, timeout=20)
    finally:
        if not pending.done():
            pending.cancel()
            with pytest.raises(asyncio.CancelledError):
                await pending
    run.batch_call.assert_called_once()
    hook.assert_not_called()
    assert _rust._debug_fault_injection_rule_hit_count(run.handle, fault["id"]) <= 1
    if not after_service:
        assert _rust._debug_fault_injection_rule_hit_count(run.handle, fault["id"]) == 1
    await assert_state(observer, transaction, committed=after_service)
    await recover(run, observer, transaction, [fault], committed=after_service)


@pytest.mark.parametrize("asynchronous", [True], ids=["async"])
@pytest.mark.parametrize("after_service", [False, True], ids=["before-service", "after-commit"])
async def test_batch_cancellation_and_recovery(fault_client, observer, transaction, after_service):
    result = {"error_type": "ResponseTimeoutAfterService"} if after_service else {"status_code": 502}
    fault = rule(observer, **result, delay_ms=30000, hit_limit=1)
    run = await fault_client([fault])
    await run.container.read()
    hook = Mock()
    pending = asyncio.create_task(
        run.container.execute_item_batch(transaction, partition_key(transaction), response_hook=hook)
    )
    try:
        ready = wait_for_commit(observer, transaction) if after_service else wait_for_fault(run.handle, fault["id"])
        await asyncio.wait_for(ready, timeout=10)
        assert not pending.done(), "Batch finished before cancellation"
    finally:
        pending.cancel()
        with pytest.raises(asyncio.CancelledError):
            await pending
    run.batch_call.assert_called_once()
    hook.assert_not_called()
    await assert_state(observer, transaction, committed=after_service)
    await recover(run, observer, transaction, [fault], committed=after_service)


async def test_batch_cold_metadata_failure_and_recovery(fault_client, observer, transaction):
    metadata = rule(observer, "MetadataReadContainer", status_code=403, sub_status=32002)
    guard = rule(observer, status_code=400, sub_status=32003)
    # A new client can share warmed metadata through the default runtime.
    run = await fault_client([metadata, guard], runtime=await CosmosRuntime.create_async())
    hook = Mock()
    with pytest.raises(exceptions.CosmosHttpResponseError) as caught:
        await invoke(run.container.execute_item_batch, transaction, partition_key(transaction), response_hook=hook)
    assert (caught.value.status_code, caught.value.sub_status) == (403, 32002)
    assert _rust._debug_fault_injection_rule_hit_count(run.handle, metadata["id"]) == 1
    assert _rust._debug_fault_injection_rule_hit_count(run.handle, guard["id"]) == 0
    run.batch_call.assert_called_once()
    hook.assert_not_called()
    await assert_state(observer, transaction, committed=False)
    set_rule(run.handle, metadata["id"], False)
    with pytest.raises(exceptions.CosmosHttpResponseError) as guarded:
        await invoke(run.container.execute_item_batch, transaction, partition_key(transaction))
    assert (guarded.value.status_code, guarded.value.sub_status) == (400, 32003)
    assert _rust._debug_fault_injection_rule_hit_count(run.handle, guard["id"]) == 1
    await assert_state(observer, transaction, committed=False)
    await recover(run, observer, transaction, [metadata, guard], committed=False)


async def regional_case(fault_client, observer, transaction, case, *, database_id, require_multiple):
    handle = _client_handle(observer)
    writes, reads = _rust._debug_cached_account_regions(handle)
    assert writes, "The account has no writable regions"
    if require_multiple and len(reads) < 2:
        pytest.skip("environment-gap: the regional routing matrix needs two readable regions.")
    preferred = list(reads[:2])
    first, second = preferred[0], preferred[-1]
    all_regions = list(dict.fromkeys([*reads, *writes]))
    client_exclusions, request_exclusions, expected = (
        ([], None, first),
        ([first], None, second),
        ([first], [], first),
        ([first], [second], first),
        ([first, second], [first], second),
        (all_regions, all_regions, writes[0]),
    )[case]
    if len(writes) == 1:
        expected = writes[0]
    else:
        assert set(preferred).issubset(set(writes)), "Preferred multi-write regions must both be writable"
    guards = [rule(observer, region=region, status_code=400, sub_status=32004) for region in writes]
    run = await fault_client(guards, preferred_locations=preferred, excluded_locations=client_exclusions)
    if require_multiple:
        # Recovery uses the client's exclusions, not the failed request's override.
        recovery_region = (writes[0] if len(writes) == 1 else
                           next((region for region in preferred if region not in client_exclusions), writes[0]))
        for target in dict.fromkeys((expected, recovery_region)):
            await asyncio.to_thread(wait_for_regional_seed, database_id, observer.id, "seed",
                                    partition_key(transaction), regions=reads, target=target)
    options = {} if request_exclusions is None else {"excluded_locations": request_exclusions}
    before = deepcopy(options)
    with pytest.raises(exceptions.CosmosHttpResponseError) as caught:
        await invoke(run.container.execute_item_batch, transaction, partition_key(transaction), **options)
    assert (caught.value.status_code, caught.value.sub_status) == (400, 32004)
    assert options == before
    run.batch_call.assert_called_once()
    for guard in guards:
        assert _rust._debug_fault_injection_rule_hit_count(run.handle, guard["id"]) == int(guard["region"] == expected)
    await assert_state(observer, transaction, committed=False)
    await recover(run, observer, transaction, guards, committed=False)


@pytest.mark.parametrize("case", [0, 5], ids=["preferred-write", "all-excluded-fallback"])
async def test_batch_writable_region_policy(fault_client, observer, transaction, case):
    await regional_case(fault_client, observer, transaction, case,
                        database_id=TestSettings.TEST_DATABASE_ID, require_multiple=False)


@pytest.mark.cosmosCircuitBreaker
@pytest.mark.cosmosAADCircuitBreaker
@pytest.mark.cosmosMultiRegion
@pytest.mark.parametrize("case", range(6))
async def test_batch_regional_exclusion_matrix(fault_client, observer, transaction, case):
    await regional_case(fault_client, observer, transaction, case,
                        database_id=TestSettings.TEST_DATABASE_ID, require_multiple=True)
