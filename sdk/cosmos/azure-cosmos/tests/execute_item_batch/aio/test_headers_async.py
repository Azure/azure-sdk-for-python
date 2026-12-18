# The MIT License (MIT)
# Copyright (c) Microsoft Corporation. All rights reserved.

import unittest

import pytest
import uuid


import test_config
from _write_settings_assertions import expect_write_settings
from azure.cosmos.aio import CosmosClient, DatabaseProxy
from azure.cosmos.partition_key import PartitionKey

request_throughput_bucket_number = 3


@pytest.mark.cosmosEmulator
@pytest.mark.cosmosAADLong
class TestHeadersAsync(unittest.IsolatedAsyncioTestCase):
    key_client: CosmosClient = None
    client: CosmosClient = None
    configs = test_config.TestConfig
    host = configs.host
    masterKey = configs.masterKey
    database: DatabaseProxy = None

    @classmethod
    def setUpClass(cls):
        if (cls.masterKey == '[YOUR_KEY_HERE]' or
                cls.host == '[YOUR_ENDPOINT_HERE]'):
            raise Exception(
                "You must specify your Azure Cosmos account values for "
                "'masterKey' and 'host' at the top of this class to run the "
                "tests.")

    async def asyncSetUp(self):
        # Key-auth client is used for control-plane operations in this test class.
        self.key_client = CosmosClient(self.host, self.masterKey)
        self.database = self.key_client.get_database_client(self.configs.TEST_DATABASE_ID)
        self.container = self.database.get_container_client(self.configs.TEST_MULTI_PARTITION_CONTAINER_ID)
        # Microsoft Entra ID (or key) client for data-plane operations
        self.client = test_config.TestConfig.create_data_client_async()
        self.data_database = self.client.get_database_client(self.configs.TEST_DATABASE_ID)
        self.data_container = self.data_database.get_container_client(self.configs.TEST_MULTI_PARTITION_CONTAINER_ID)

    async def asyncTearDown(self):
        if self.key_client:
            await self.key_client.close()
        if self.client:
            await self.client.close()

    async def test_container_execute_item_batch_throughput_bucket_async(self):
        # Control-plane container creation.
        created_collection_ref = await self.database.create_container(
            id='test_execute_item ' + str(uuid.uuid4()),
            partition_key=PartitionKey(path='/company'))
        data_collection = self.data_database.get_container_client(created_collection_ref.id)
        batch = []
        for i in range(100):
            batch.append(("create", ({"id": "item" + str(i), "company": "Microsoft"},)))

        with expect_write_settings("execute_item_batch_async", throughput_bucket=request_throughput_bucket_number):
            await data_collection.execute_item_batch(
                batch_operations=batch, partition_key="Microsoft", throughput_bucket=request_throughput_bucket_number)

        await self.database.delete_container(created_collection_ref)


if __name__ == "__main__":
    unittest.main()
