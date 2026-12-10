# The MIT License (MIT)
# Copyright (c) Microsoft Corporation. All rights reserved.

import time
import unittest
import test_config
from _item_routing import check_item_regions
import pytest
import pytest_asyncio

from read_item.sync.test_excluded_locations import (TestDataType, set_test_data_type,
                                     read_item_test_data)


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

set_test_data_type(TestDataType.ALL_TESTS)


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
    @pytest.mark.parametrize('test_data', read_item_test_data())
    async def test_read_item_async(self, test_data):
        preferred, client_excluded, request_excluded, expected = test_data
        options = {} if request_excluded is None else {"excluded_locations": request_excluded}
        async with test_config.TestConfig.create_data_client_async(
            preferred_locations=preferred, excluded_locations=client_excluded
        ) as client:
            _, container = await init_container_async(client)
            with check_item_regions("read_item_async", expected):
                item = await container.read_item(ITEM_ID, partition_key=PARTITION_KEY_VALUES, **options)
                assert all(item[key] == value for key, value in TEST_ITEM.items())


if __name__ == "__main__":
    unittest.main()
