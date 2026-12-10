# The MIT License (MIT)
# Copyright (c) Microsoft Corporation. All rights reserved.

import unittest
import uuid

import pytest

import test_config
from azure.core import MatchConditions
from azure.cosmos import Offer, CosmosClient, DatabaseProxy, ContainerProxy, PartitionKey

@pytest.mark.cosmosEmulator
class TestBackwardsCompatibility(unittest.TestCase):
    configs = test_config.TestConfig
    databaseForTest: DatabaseProxy = None
    client: CosmosClient = None
    containerForTest: ContainerProxy = None
    host = configs.host
    masterKey = configs.masterKey

    @classmethod
    def setUpClass(cls):
        if cls.masterKey == '[YOUR_KEY_HERE]' or cls.host == '[YOUR_ENDPOINT_HERE]':
            raise Exception(
                "You must specify your Azure Cosmos account values for "
                "'masterKey' and 'host' at the top of this class to run the "
                "tests.")
        # Key-auth client is used for control-plane operations in this test.
        cls.client = CosmosClient(cls.host, cls.masterKey)
        cls.databaseForTest = cls.client.get_database_client(cls.configs.TEST_DATABASE_ID)
        cls.containerForTest = cls.databaseForTest.get_container_client(cls.configs.TEST_SINGLE_PARTITION_CONTAINER_ID)
        # AAD (or key) client for data-plane operations
        cls.data_client = test_config.TestConfig.create_data_client()
        cls.data_database = cls.data_client.get_database_client(cls.configs.TEST_DATABASE_ID)


    def test_session_token_compatibility(self):
        db = self.databaseForTest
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
                operation(*args, session_token=token)
        for operation, args in (
            (self.client.list_databases, ()), (self.client.query_databases, ("select * from c",)),
            (db.list_containers, ()), (db.query_containers, ("select * from c",)),
        ):
            with self.subTest(operation=operation.__name__), pytest.raises(TypeError, match="session_token"):
                operation(*args, session_token=token)


if __name__ == "__main__":
    unittest.main()
