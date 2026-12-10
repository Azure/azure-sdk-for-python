# The MIT License (MIT)
# Copyright (c) Microsoft Corporation. All rights reserved.

import unittest
import uuid
from asyncio import sleep
from datetime import datetime, timedelta, timezone

import pytest
import pytest_asyncio
from _pytest.outcomes import fail

import azure.cosmos.exceptions as exceptions
import test_config
from azure.cosmos.aio import CosmosClient
from azure.cosmos.partition_key import PartitionKey


@pytest_asyncio.fixture()
async def setup():
    config = test_config.TestConfig()
    if config.masterKey == '[YOUR_KEY_HERE]' or config.host == '[YOUR_ENDPOINT_HERE]':
        raise Exception(
            "You must specify your Azure Cosmos account values for "
            "'masterKey' and 'host' at the top of this class to run the "
            "tests.")
    # Key-auth client for control-plane operations (create/delete containers)
    key_client = CosmosClient(config.host, config.masterKey)
    await key_client.__aenter__()
    key_db = key_client.get_database_client(config.TEST_DATABASE_ID)

    # Data-plane client (AAD when configured, else key auth)
    data_client = test_config.TestConfig.create_data_client_async()
    await data_client.__aenter__()
    data_db = data_client.get_database_client(config.TEST_DATABASE_ID)

    yield {
        "key_db": key_db,
        "data_db": data_db,
        "is_emulator": config.is_emulator
    }
    await data_client.close()
    await key_client.close()

def round_time():
    utc_now = datetime.now(timezone.utc)
    return utc_now - timedelta(microseconds=utc_now.microsecond)

@pytest.mark.cosmosCircuitBreaker
@pytest.mark.cosmosQuery
@pytest.mark.cosmosAADCircuitBreaker
@pytest.mark.asyncio
@pytest.mark.usefixtures("setup")
class TestChangeFeedAsync:
    """Test to ensure escaping of non-ascii characters from partition key"""


    async def test_get_feed_ranges(self, setup):
        created_collection_ref = await setup["key_db"].create_container("get_feed_ranges_" + str(uuid.uuid4()),
                                                              PartitionKey(path="/pk"))
        created_collection = setup["data_db"].get_container_client(created_collection_ref.id)
        try:
            result = [feed_range async for feed_range in created_collection.read_feed_ranges()]
            assert len(result) == 1
        finally:
            await setup["key_db"].delete_container(created_collection_ref.id)


if __name__ == '__main__':
    unittest.main()
