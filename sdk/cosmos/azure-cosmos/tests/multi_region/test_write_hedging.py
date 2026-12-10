# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Enabling read hedging must not hedge a write to another writable region."""

from contextlib import AsyncExitStack
import uuid

import pytest

from azure.cosmos import CosmosRuntime, _rust, exceptions
from test_config import TestConfig

pytestmark = [pytest.mark.cosmosMultiRegion, pytest.mark.cosmosAADMultiRegion,
              pytest.mark.skipif(TestConfig.is_emulator, reason="Requires a live multi-write account")]


@pytest.mark.asyncio
@pytest.mark.parametrize("asynchronous", [False, True], ids=["sync", "async"])
@pytest.mark.parametrize("operation", ["CreateItem", "UpsertItem", "ReplaceItem", "DeleteItem", "PatchItem", "BatchItem"])
async def test_write_is_not_hedged_to_another_region(asynchronous, operation):
    database_id, container_id = TestConfig.TEST_DATABASE_ID, TestConfig.TEST_SINGLE_PARTITION_CONTAINER_ID
    with TestConfig.create_data_client() as setup:
        seed = setup.get_database_client(database_id).get_container_client(container_id)
        key = uuid.uuid4().hex
        doc = {"id": key, "pk": key, "name": "original"}
        seed.create_item(doc)
        regions, _ = _rust._debug_cached_account_regions(setup.client_connection.item_client._handle)
        assert len(set(regions)) >= 2, "This lane must provide two writable regions"

        # A non-retryable response from the primary arrives after the hedge threshold.
        # A hedge would hit the alternate guard even if the primary ultimately won the race.
        guards = [
            dict(id=region, region=region, container_id=container_id, operation_type=operation,
                 delay_ms=500 if index == 0 else 0, status_code=400, sub_status=32001 + index)
            for index, region in enumerate(regions)
        ]
        options = dict(preferred_locations=regions, availability_strategy={"threshold_ms": 100},
                       _fault_injection_rules=guards)
        async with AsyncExitStack() as stack:
            if asynchronous:
                client = await stack.enter_async_context(TestConfig.create_data_client_async(
                    runtime=await CosmosRuntime.create_async(), **options))
            else:
                client = stack.enter_context(TestConfig.create_data_client(runtime=CosmosRuntime.create(), **options))
            container = client.get_database_client(database_id).get_container_client(container_id)
            new_doc = {**doc, "id": uuid.uuid4().hex}
            with pytest.raises(exceptions.CosmosHttpResponseError) as caught:
                if operation == "CreateItem":
                    result = container.create_item(new_doc)
                elif operation == "UpsertItem":
                    result = container.upsert_item(new_doc)
                elif operation == "ReplaceItem":
                    result = container.replace_item(key, body={**doc, "name": "updated"})
                elif operation == "DeleteItem":
                    result = container.delete_item(key, partition_key=key)
                elif operation == "PatchItem":
                    result = container.patch_item(key, key, [{"op": "replace", "path": "/name", "value": "updated"}])
                else:
                    result = container.execute_item_batch([("upsert", (new_doc,))], partition_key=key)
                if asynchronous:
                    await result
            assert (caught.value.status_code, caught.value.sub_status) == (400, 32001)
            handle = client.client_connection.item_client._handle
            assert _rust._debug_fault_injection_rule_hit_count(handle, regions[0]) > 0
            for alternate in regions[1:]:
                assert _rust._debug_fault_injection_rule_hit_count(handle, alternate) == 0
