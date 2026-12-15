# The MIT License (MIT)
# Copyright (c) Microsoft Corporation. All rights reserved.

import time
import unittest
import uuid
import test_config
import asyncio
from _item_routing import account_regions, assert_regions, expected_write_region, needs_account_regions, record_item_regions
import pytest
import pytest_asyncio

from create_item._routing import READ_LOCATION, THIRD_LOCATION, WRITE_LOCATION

L0 = "Default"
L1 = WRITE_LOCATION
L2 = READ_LOCATION
L3 = THIRD_LOCATION


def write_item_test_data():
    """Return [preferred_locations, client_excluded_locations, request_excluded_locations, expected_regions] cases."""
    inputs = [
        # Client-level excluded locations only.
        [[L1, L2], [], None],
        [[L1, L2], [L1], None],
        [[L1, L2], [L1, L2], None],
        [[L1, L2], [L3], None],
        # Client-level and request-level excluded locations.
        [[L1, L2], [], [L1]],
        [[L1, L2], [L1], [L1]],
        [[L1, L2], [L1, L2], [L1]],
        [[L1, L2], [L1], [L1, L2]],
        [[L1, L2], [L1, L2], [L1, L2]],
        [[L1, L2], [L1], [L2]],
        [[L1, L2], [L1, L2], [L3]],
        [[L1, L2], [L1, L2], []],
    ]
    outputs = [[L1], [L2], [L0], [L1], [L2], [L2], [L2], [L0], [L0], [L1], [L1], [L1]]
    return [case + [expected] for case, expected in zip(inputs, outputs)]


# Test configurations
CONFIG = test_config.TestConfig()
DATABASE_ID = CONFIG.TEST_DATABASE_ID
CONTAINER_ID = CONFIG.TEST_MULTI_PARTITION_PREFIX_PK_CONTAINER_ID
PARTITION_KEY = CONFIG.TEST_CONTAINER_PREFIX_PARTITION_KEY
ITEM_ID = 'doc1'
PARTITION_KEY_VALUES = [f'value{i+1}' for i in range(len(PARTITION_KEY))]
PARTITION_KEY_ITEMS = dict(zip(PARTITION_KEY, PARTITION_KEY_VALUES))
TEST_ITEM = {'id': ITEM_ID}
TEST_ITEM.update(PARTITION_KEY_ITEMS)



async def init_container_async(client):
    db = client.get_database_client(DATABASE_ID)
    container = db.get_container_client(CONTAINER_ID)

    return db, container

@pytest_asyncio.fixture(scope="class", loop_scope="class", autouse=True)
async def setup_and_teardown_async():
    print("Setup: This runs before any tests")

    test_client = test_config.TestConfig.create_data_client_async()
    container = test_client.get_database_client(DATABASE_ID).get_container_client(CONTAINER_ID)
    await container.upsert_item(body=TEST_ITEM)
    # Waiting some time for the new items to be replicated to other regions
    time.sleep(3)
    yield
    # Code to run after tests
    print("Teardown: This runs after all tests")

@pytest.mark.cosmosCircuitBreaker
@pytest.mark.cosmosMultiRegion
@pytest.mark.cosmosAADCircuitBreaker
@pytest.mark.asyncio(loop_scope="class")
@pytest.mark.usefixtures("setup_and_teardown_async")
class TestExcludedLocationsAsync:
    @needs_account_regions
    @pytest.mark.parametrize('test_data', write_item_test_data())
    async def test_execute_item_batch_async(self, test_data):
        preferred_locations, client_excluded_locations, request_excluded_locations, expected_locations = test_data
        options = {} if request_excluded_locations is None else {'excluded_locations': request_excluded_locations}
        async with test_config.TestConfig.create_data_client_async(
                preferred_locations=preferred_locations,
                excluded_locations=client_excluded_locations) as client:
            _, container = await init_container_async(client)
            ids = [f'doc2-{uuid.uuid4()}' for _ in range(3)]
            batch_operations = [('create', ({'id': item_id, **PARTITION_KEY_ITEMS},)) for item_id in ids]
            with record_item_regions("execute_item_batch_async") as regions:
                results = await container.execute_item_batch(
                    batch_operations=batch_operations, partition_key=PARTITION_KEY_VALUES, **options)
            assert [result['resourceBody']['id'] for result in results] == ids
            write_region = expected_write_region(await asyncio.to_thread(account_regions, client), expected_locations[-1])
            assert_regions(regions, [write_region])


if __name__ == "__main__":
    unittest.main()
