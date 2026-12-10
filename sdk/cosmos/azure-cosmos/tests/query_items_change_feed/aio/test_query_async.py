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


    async def test_read_timeout_rejected_by_queries_and_change_feed_async(self):
        container = self.created_db.get_container_client(self.config.TEST_MULTI_PARTITION_CONTAINER_ID)
        with pytest.raises(TypeError, match="read_timeout"):
            container.query_items("SELECT * FROM c", partition_key=0, read_timeout=25)
        with pytest.raises(TypeError, match="read_timeout"):
            container.query_items("SELECT * FROM c", read_timeout=25)
        with pytest.raises(TypeError, match="read_timeout"):
            container.read_all_items(read_timeout=25)
        with pytest.raises(TypeError, match="read_timeout"):
            container.query_items_change_feed(start_time="Beginning", read_timeout=25)


if __name__ == '__main__':
    unittest.main()
