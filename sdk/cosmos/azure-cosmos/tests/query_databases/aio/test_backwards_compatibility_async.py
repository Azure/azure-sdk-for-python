# The MIT License (MIT)
# Copyright (c) Microsoft Corporation. All rights reserved.

import unittest
import uuid

import pytest

import test_config
from azure.core import MatchConditions
from azure.cosmos import PartitionKey
from azure.cosmos.aio import CosmosClient, DatabaseProxy

@pytest.mark.cosmosEmulator
class TestBackwardsCompatibilityAsync(unittest.IsolatedAsyncioTestCase):
    host = test_config.TestConfig.host
    masterKey = test_config.TestConfig.masterKey
    connectionPolicy = test_config.TestConfig.connectionPolicy

    client: CosmosClient = None
    created_database: DatabaseProxy = None

    TEST_DATABASE_ID = test_config.TestConfig.TEST_DATABASE_ID

    @classmethod
    def setUpClass(cls):
        if (cls.masterKey == '[YOUR_KEY_HERE]' or
                cls.host == '[YOUR_ENDPOINT_HERE]'):
            raise Exception(
                "You must specify your Azure Cosmos account values for "
                "'masterKey' and 'host' at the top of this class to run the "
                "tests.")

    async def asyncSetUp(self):
        # Key-auth client is used for control-plane operations in this test.
        self.client = CosmosClient(self.host, self.masterKey)
        self.addAsyncCleanup(self.client.close)
        self.created_database = self.client.get_database_client(self.TEST_DATABASE_ID)
        # AAD (or key) client for data-plane operations
        self.data_client = test_config.TestConfig.create_data_client_async()
        self.addAsyncCleanup(self.data_client.close)
        self.data_database = self.data_client.get_database_client(self.TEST_DATABASE_ID)

    async def test_session_token_compatibility_async(self):
        db = self.created_database
        db_id = test_config.unique_database_id("backcompat")
        container_id = str(uuid.uuid4())
        container = db.get_container_client(container_id)
        definition = (container_id, PartitionKey(path="/pk"))
        token = str(uuid.uuid4())
        for operation, args in (
            (self.client.create_database, (db_id,)), (self.client.create_database_if_not_exists, (db_id,)),
            (db.read, ()), (self.client.delete_database, (db_id,)),
            (db.create_container, definition), (db.create_container_if_not_exists, definition),
            (container.read, ()), (db.replace_container, definition), (db.delete_container, (container_id,)),
        ):
            with self.subTest(operation=operation.__name__), pytest.raises(TypeError, match="session_token"):
                await operation(*args, session_token=token)
        for operation, args in (
            (self.client.list_databases, ()), (self.client.query_databases, ("select * from c",)),
            (db.list_containers, ()), (db.query_containers, ("select * from c",)),
        ):
            with self.subTest(operation=operation.__name__), pytest.raises(TypeError, match="session_token"):
                operation(*args, session_token=token)


if __name__ == '__main__':
    unittest.main()
