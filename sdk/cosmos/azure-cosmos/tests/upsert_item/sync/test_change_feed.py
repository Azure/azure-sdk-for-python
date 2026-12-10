# The MIT License (MIT)
# Copyright (c) Microsoft Corporation. All rights reserved.
import unittest
import uuid
from datetime import datetime, timedelta, timezone
from time import sleep

import pytest
from _pytest.outcomes import fail

import azure.cosmos.cosmos_client as cosmos_client
import azure.cosmos.exceptions as exceptions
import test_config
from azure.cosmos.partition_key import PartitionKey

@pytest.fixture(scope="class")
def setup():
    config = test_config.TestConfig()
    if (config.masterKey == '[YOUR_KEY_HERE]' or
            config.host == '[YOUR_ENDPOINT_HERE]'):
        raise Exception(
            "You must specify your Azure Cosmos account values for "
            "'masterKey' and 'host' at the top of this class to run the "
            "tests.")
    key_client = cosmos_client.CosmosClient(config.host, config.masterKey)
    data_client = test_config.TestConfig.create_data_client()
    key_db = key_client.get_database_client(config.TEST_DATABASE_ID)
    return {
        "key_db": key_db,
        "data_db": data_client.get_database_client(config.TEST_DATABASE_ID),
        "is_emulator": config.is_emulator
    }

def round_time():
    utc_now = datetime.now(timezone.utc)
    return utc_now - timedelta(microseconds=utc_now.microsecond)

@pytest.mark.cosmosCircuitBreaker
@pytest.mark.cosmosQuery
@pytest.mark.cosmosAADCircuitBreaker
@pytest.mark.unittest
@pytest.mark.usefixtures("setup")
class TestChangeFeed:
    """Test to ensure escaping of non-ascii characters from partition key"""


    def test_query_change_feed_with_start_time(self, setup):
        created_collection_ref = setup["key_db"].create_container_if_not_exists(
            "query_change_feed_start_time_test",
            PartitionKey(path="/pk"))
        created_collection = setup["data_db"].get_container_client(created_collection_ref.id)
        batchSize = 50

        def create_random_items(container, batch_size):
            created_ids = set()
            for _ in range(batch_size):
                # Generate a Random partition key
                partition_key = 'pk' + str(uuid.uuid4())

                # Generate a random item
                item = {
                    'id': 'item' + str(uuid.uuid4()),
                    'pk': partition_key,
                    'content': 'This is some random content',
                }

                try:
                    # Create the item in the container
                    container.upsert_item(item)
                    created_ids.add(item['id'])
                except exceptions.CosmosHttpResponseError as e:
                    fail(str(e))
            return created_ids

        # Create first batch of random items
        first_batch_ids = create_random_items(created_collection, batchSize)

        # wait for 1 second and record the time, then wait another second
        sleep(1)
        start_time = round_time()
        # Use an equivalent instant in a non-UTC timezone to validate SDK timezone normalization.
        not_utc_time = start_time.astimezone(timezone(timedelta(hours=5, minutes=30)))
        sleep(1)

        # now create another batch of items
        second_batch_ids = create_random_items(created_collection, batchSize)

        # now query change feed based on start time
        change_feed_iter = list(created_collection.query_items_change_feed(start_time=start_time))
        change_feed_ids = {item['id'] for item in change_feed_iter}

        # start_time is second-granular; boundary writes from the first batch can be included.
        assert second_batch_ids.issubset(change_feed_ids)
        assert change_feed_ids.issubset(first_batch_ids.union(second_batch_ids))

        # negative test: pass in a valid time in the future
        future_time = start_time + timedelta(hours=1)
        change_feed_iter = list(created_collection.query_items_change_feed(start_time=future_time))
        # A future time should return 0
        assert len(change_feed_iter) == 0

        # test a date that is not utc, will be converted to utc by sdk
        change_feed_iter = list(created_collection.query_items_change_feed(start_time=not_utc_time))
        change_feed_non_utc_ids = {item['id'] for item in change_feed_iter}
        assert change_feed_non_utc_ids == change_feed_ids

        setup["key_db"].delete_container(created_collection.id)


if __name__ == "__main__":
    unittest.main()
