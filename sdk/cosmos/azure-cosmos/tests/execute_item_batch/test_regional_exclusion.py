# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Route a batch with client/request exclusions and recover on the same client."""

import asyncio
from contextlib import AsyncExitStack
from copy import deepcopy
from unittest.mock import Mock
import uuid

import pytest

from azure.cosmos import CosmosRuntime, _rust, exceptions
from routing.regional_seed import wait_for_regional_seed
from test_config import TestConfig

pytestmark = [pytest.mark.cosmosCircuitBreaker, pytest.mark.cosmosAADCircuitBreaker,
              pytest.mark.cosmosMultiRegion, pytest.mark.cosmosAADMultiRegion,
              pytest.mark.skipif(TestConfig.is_emulator, reason="Requires a live regional account")]


@pytest.mark.asyncio
@pytest.mark.parametrize("asynchronous", [False, True], ids=["sync", "async"])
@pytest.mark.parametrize("case", range(6))
async def test_batch_regional_exclusion_matrix(monkeypatch, asynchronous, case):
    database_id, container_id = TestConfig.TEST_DATABASE_ID, TestConfig.TEST_SINGLE_PARTITION_CONTAINER_ID
    with TestConfig.create_data_client() as setup:
        observer = setup.get_database_client(database_id).get_container_client(container_id)
        key = uuid.uuid4().hex
        seed = {"id": "seed", "pk": key, "value": 0}
        observer.create_item(seed)
        transaction = [
            ("create", ({"id": "first", "pk": key, "value": 1},)),
            ("replace", ("seed", dict(seed, value=1))),
            ("create", ({"id": "last", "pk": key, "value": 1},)),
        ]
        writes, reads = _rust._debug_cached_account_regions(setup.client_connection.item_client._handle)
        assert writes and len(reads) >= 2
        preferred = list(reads[:2])
        first, second = preferred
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
            expected = recovery_region = writes[0]
        else:
            assert set(preferred).issubset(set(writes))
            recovery_region = next((region for region in preferred if region not in client_exclusions), writes[0])
        for target in dict.fromkeys((expected, recovery_region)):
            await asyncio.to_thread(wait_for_regional_seed, database_id, container_id, "seed", key,
                                    regions=reads, target=target)
        guards = [dict(id=region, region=region, container_id=container_id, operation_type="BatchItem",
                       status_code=400, sub_status=32004) for region in writes]
        options = dict(read_consistency_strategy="Session", preferred_locations=preferred,
                       excluded_locations=client_exclusions, _fault_injection_rules=guards)
        async with AsyncExitStack() as stack:
            if asynchronous:
                client = await stack.enter_async_context(TestConfig.create_data_client_async(
                    runtime=await CosmosRuntime.create_async(), **options))
            else:
                client = stack.enter_context(TestConfig.create_data_client(runtime=CosmosRuntime.create(), **options))
            container = client.get_database_client(database_id).get_container_client(container_id)
            name = "execute_item_batch_async" if asynchronous else "execute_item_batch"
            native = Mock(wraps=getattr(_rust, name))
            monkeypatch.setattr(_rust, name, native)
            request_options = {} if request_exclusions is None else {"excluded_locations": request_exclusions}
            before = deepcopy(request_options)
            with pytest.raises(exceptions.CosmosHttpResponseError) as caught:
                result = container.execute_item_batch(transaction, key, **request_options)
                if asynchronous:
                    await result
            assert (caught.value.status_code, caught.value.sub_status) == (400, 32004)
            assert request_options == before
            native.assert_called_once()
            handle = client.client_connection.item_client._handle
            for region in writes:
                assert _rust._debug_fault_injection_rule_hit_count(handle, region) == int(region == expected)
                _rust._debug_set_fault_injection_rule_enabled(handle, region, False)
            assert observer.read_item("seed", key)["value"] == 0
            for identifier in ("first", "last"):
                with pytest.raises(exceptions.CosmosResourceNotFoundError):
                    observer.read_item(identifier, key)
            native.reset_mock()
            result = container.execute_item_batch(transaction, key)
            results = await result if asynchronous else result
            native.assert_called_once()
            assert [item["statusCode"] for item in results] == [201, 200, 201]
            token = results.get_response_headers()["x-ms-session-token"]
            for operation in (transaction[0], transaction[2]):
                body = operation[1][0]
                actual = observer.read_item(body["id"], key, session_token=token)
                assert all(actual[field] == value for field, value in body.items())
            assert observer.read_item("seed", key, session_token=token)["value"] == 1
