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
        cls.addClassCleanup(cls.client.__exit__, None, None, None)
        cls.databaseForTest = cls.client.get_database_client(cls.configs.TEST_DATABASE_ID)
        cls.containerForTest = cls.databaseForTest.get_container_client(cls.configs.TEST_SINGLE_PARTITION_CONTAINER_ID)
        # AAD (or key) client for data-plane operations
        cls.data_client = test_config.TestConfig.create_data_client()
        cls.addClassCleanup(cls.data_client.__exit__, None, None, None)
        cls.data_database = cls.data_client.get_database_client(cls.configs.TEST_DATABASE_ID)

    def test_offer_methods(self):
        database_offer = self.databaseForTest.get_throughput()
        container_offer = self.containerForTest.get_throughput()

        self.assertTrue("ThroughputProperties" in str(type(database_offer)))
        self.assertTrue("ThroughputProperties" in str(type(container_offer)))

        self.assertTrue(isinstance(database_offer, Offer))
        self.assertTrue(isinstance(container_offer, Offer))

    def test_populate_quota_info(self):
        properties = self.containerForTest.read(populate_quota_info=True)
        assert properties.get_response_headers().get("x-ms-resource-usage")

    def test_populate_partition_key_range_statistics(self):
        properties = self.containerForTest.read(populate_partition_key_range_statistics=True)
        assert properties.get("statistics") is not None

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

    def test_etag_match_condition_compatibility(self):
        db = self.databaseForTest
        db_id = test_config.unique_database_id("backcompat")
        container_id = str(uuid.uuid4())
        definition = (container_id, PartitionKey(path="/pk"))
        for operation, args, condition in (
            (self.client.create_database, (db_id,), MatchConditions.IfModified),
            (self.client.create_database_if_not_exists, (db_id,), MatchConditions.IfNotModified),
            (self.client.delete_database, (db_id,), MatchConditions.IfModified),
            (db.create_container, definition, MatchConditions.IfModified),
            (db.create_container_if_not_exists, definition, MatchConditions.IfNotModified),
            (db.replace_container, definition, MatchConditions.IfModified),
            (db.delete_container, (container_id,), MatchConditions.IfModified),
        ):
            with self.subTest(operation=operation.__name__), pytest.raises(TypeError, match="does not support"):
                operation(*args, etag=str(uuid.uuid4()), match_condition=condition)

        container = db.create_container(*definition)
        self.addCleanup(db.delete_container, container)
        data_container = self.data_database.get_container_client(container.id)
        # A new item has no version yet, so create_item rejects etag and match_condition before sending.
        with pytest.raises(TypeError, match="create_item\\(\\) does not support 'etag'"):
            data_container.create_item({"id": str(uuid.uuid4()), "pk": 0}, etag=str(uuid.uuid4()),
                                       match_condition=MatchConditions.IfModified)
        item2 = data_container.upsert_item({"id": str(uuid.uuid4()), "pk": 0}, etag=str(uuid.uuid4()),
                                     match_condition=MatchConditions.IfNotModified)
        assert item2 is not None
        item = data_container.create_item({"id": str(uuid.uuid4()), "pk": 0}, etag=None, match_condition=None)
        assert item is not None
        item2 = data_container.upsert_item({"id": str(uuid.uuid4()), "pk": 0}, etag=None, match_condition=None)
        assert item2 is not None
        batch_operations = [
            ("create", ({"id": str(uuid.uuid4()), "pk": 0},)),
            ("replace", (item2['id'], {"id": str(uuid.uuid4()), "pk": 0})),
            ("read", (item['id'],)),
            ("upsert", ({"id": str(uuid.uuid4()), "pk": 0},)),
        ]
        # A condition applies to one item, so a batch rejects etag and match_condition for the whole batch.
        with pytest.raises(TypeError, match="does not support batch-wide etag"):
            data_container.execute_item_batch(
                batch_operations, partition_key=0, etag=str(uuid.uuid4()), match_condition=MatchConditions.IfModified)


if __name__ == "__main__":
    unittest.main()
