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
PREFIX_PARTITION_KEY = [PARTITION_KEY_VALUES[0]]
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
    async def test_query_items_with_partition_key_async(self, test_data):
        # Init test variables
        preferred_locations, client_excluded_locations, request_excluded_locations, expected_locations = test_data

        # Client setup
        async with test_config.TestConfig.create_data_client_async(
                                preferred_locations=preferred_locations,
                                excluded_locations=client_excluded_locations) as client:
            db, container = await init_container_async(client)

            # API call: query_items
            query = 'select * from c'
            options = {} if request_excluded_locations is None else {"excluded_locations": request_excluded_locations}
            with check_item_regions("fetch_page_with_cursor_async", expected_locations):
                items = [item async for item in container.query_items(query, partition_key=PREFIX_PARTITION_KEY, **options)]
                assert any(item["id"] == ITEM_ID for item in items)

    @pytest.mark.parametrize('test_data', read_item_test_data())
    async def test_query_items_with_query_plan_async(self, test_data):
        # Init test variables
        preferred_locations, client_excluded_locations, request_excluded_locations, expected_locations = test_data

        # Client setup
        async with test_config.TestConfig.create_data_client_async(
                                preferred_locations=preferred_locations,
                                excluded_locations=client_excluded_locations) as client:
            db, container = await init_container_async(client)

            # API call: query_items
            query = 'Select top 10 value count(c.id) from c'
            options = {} if request_excluded_locations is None else {"excluded_locations": request_excluded_locations}
            with check_item_regions("fetch_page_with_cursor_async", expected_locations):
                counts = [item async for item in container.query_items(query, **options)]
                assert len(counts) == 1 and counts[0] >= 1


if __name__ == "__main__":
    unittest.main()
