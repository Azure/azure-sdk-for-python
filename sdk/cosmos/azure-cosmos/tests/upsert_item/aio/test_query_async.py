# The MIT License (MIT)
# Copyright (c) Microsoft Corporation. All rights reserved.
import asyncio
import unittest
import uuid
from asyncio import gather

import pytest

import azure.cosmos.exceptions as exceptions
import azure.cosmos.cosmos_client as sync_cosmos_client
import test_config
from azure.cosmos import http_constants
from azure.cosmos._retry_options import RetryOptions
from azure.cosmos.aio import CosmosClient, DatabaseProxy, ContainerProxy
from azure.cosmos.partition_key import PartitionKey

@pytest.mark.cosmosCircuitBreaker
@pytest.mark.cosmosQuery
@pytest.mark.cosmosAADQuery
class TestQueryAsync(unittest.IsolatedAsyncioTestCase):
    """Test to ensure escaping of non-ascii characters from partition key"""

    created_db: DatabaseProxy = None
    created_container: ContainerProxy = None
    client: CosmosClient = None
    key_client: sync_cosmos_client.CosmosClient = None
    key_db = None
    config = test_config.TestConfig
    TEST_CONTAINER_ID = config.TEST_MULTI_PARTITION_CONTAINER_ID
    TEST_DATABASE_ID = config.TEST_DATABASE_ID
    host = config.host
    masterKey = config.masterKey
    connectionPolicy = config.connectionPolicy

    @classmethod
    def setUpClass(cls):
        if (cls.masterKey == '[YOUR_KEY_HERE]' or
                cls.host == '[YOUR_ENDPOINT_HERE]'):
            raise Exception(
                "You must specify your Azure Cosmos account values for "
                "'masterKey' and 'host' at the top of this class to run the "
                "tests.")
        # key_client is a sync key-auth client used for control-plane operations
        # (create/delete containers) inside async tests. This works but is not ideal  -  a future
        # cleanup could use an async key-auth client instead once the project decides on async
        # key-auth client handling.
        cls.key_client = sync_cosmos_client.CosmosClient(cls.host, cls.masterKey)
        cls.key_db = cls.key_client.get_database_client(cls.TEST_DATABASE_ID)

    @classmethod
    def tearDownClass(cls):
        # Close the sync key-auth setup client created in setUpClass to release its
        # underlying requests.Session (otherwise it leaks until process exit).
        if cls.key_client is not None:
            cls.key_client.close()

    async def asyncSetUp(self):
        # AAD (or key, depending on env var) async client for data-plane operations
        self.client = test_config.TestConfig.create_data_client_async()
        await self.client.__aenter__()
        self.created_db = self.client.get_database_client(self.TEST_DATABASE_ID)

    async def asyncTearDown(self):
        await self.client.close()

    def _create_container_for_test(self, container_id, partition_key, **kwargs):
        """Create container via sync key-auth setup client (control-plane), return async data-plane proxy."""
        self.key_db.create_container(id=container_id, partition_key=partition_key, **kwargs)
        return self.created_db.get_container_client(container_id)

    def _create_container_if_not_exists_for_test(self, container_id, partition_key, **kwargs):
        """Create container if not exists via sync key-auth setup client, return async data-plane proxy."""
        self.key_db.create_container_if_not_exists(id=container_id, partition_key=partition_key, **kwargs)
        return self.created_db.get_container_client(container_id)

    def _delete_container_for_test(self, container_id):
        """Delete container via sync key-auth setup client (control-plane)."""
        self.key_db.delete_container(container_id)


    async def test_cosmos_query_retryable_error_async(self):
        async def query_items(database):
            # Tests to make sure 429 exception is surfaced when retries run out in the first page of a query.
            try:
                # create_container here is control-plane. Using key_db (sync, key-auth).
                # Container access for data is through the async AAD client.
                self.key_db.create_container(
                    id="query_retryable_error_test", partition_key=PartitionKey(path="/pk"), offer_throughput=400
                )
                container = database.get_container_client("query_retryable_error_test")
            except exceptions.CosmosResourceExistsError:
                container = database.get_container_client("query_retryable_error_test")
            query = "SELECT * FROM c"
            try:
                query_iterable = [d async for d in container.query_items(query, max_item_count=10)]
                if len(query_iterable) == 0:
                    # Query should not return empty if it has items to query on a retryable exception is raised
                    pytest.fail("Expected 429 Exception.")
            except exceptions.CosmosHttpResponseError as ex:
                # A retryable exception should be surfaced when retries run out
                assert ex.status_code == 429

        self._create_container_if_not_exists_for_test("query_retryable_error_test", PartitionKey(path="/pk"))
        created_collection = self.created_db.get_container_client("query_retryable_error_test")
        # Created items to query
        for _ in range(150):
            partition_key = 'pk' + str(uuid.uuid4())
            item = {
                'id': 'item' + str(uuid.uuid4()),
                'partitionKey': partition_key,
                'content': 'This is some random content',
            }

            try:
                await created_collection.upsert_item(item)
            except exceptions.CosmosHttpResponseError as e:
                pytest.fail(e)
        # Set retry options to fail much more easily to avoid too much concurrency
        retry_options = RetryOptions(max_retry_attempt_count=1,
                                     fixed_retry_interval_in_milliseconds=1, max_wait_time_in_seconds=1)
        old_retry = self.client.client_connection.connection_policy.RetryOptions
        self.client.client_connection.connection_policy.RetryOptions = retry_options
        self._create_container_if_not_exists_for_test("query_retryable_error_test", PartitionKey(path="/pk"))
        # Force a 429 exception by having multiple concurrent queries.
        num_queries = 4
        await gather(*[query_items(self.created_db) for _ in range(num_queries)])

        self.client.client_connection.connection_policy.RetryOptions = old_retry
        self._delete_container_for_test("query_retryable_error_test")


if __name__ == '__main__':
    unittest.main()
