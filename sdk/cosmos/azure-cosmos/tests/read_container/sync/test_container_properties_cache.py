# -*- coding: utf-8 -*-
# The MIT License (MIT)
# Copyright (c) Microsoft Corporation. All rights reserved.

"""End-to-end test.
"""
import copy
import unittest
import uuid

import pytest

import azure.cosmos.cosmos_client as cosmos_client
import azure.cosmos.exceptions as exceptions
import test_config
from azure.cosmos.partition_key import PartitionKey


@pytest.mark.cosmosLong
@pytest.mark.cosmosAADLong
class TestContainerPropertiesCache(unittest.TestCase):
    """Python CRUD Tests.
        """

    configs = test_config.TestConfig
    host = configs.host
    masterKey = configs.masterKey
    connectionPolicy = configs.connectionPolicy
    client: cosmos_client.CosmosClient = None
    key_client: cosmos_client.CosmosClient = None


    @classmethod
    def setUpClass(cls):
        if (cls.masterKey == '[YOUR_KEY_HERE]' or
                cls.host == '[YOUR_ENDPOINT_HERE]'):
            raise Exception(
                "You must specify your Azure Cosmos account values for "
                "'masterKey' and 'host' at the top of this class to run the "
                "tests.")
        cls.key_client = cosmos_client.CosmosClient(cls.host, cls.masterKey)
        cls.key_databaseForTest = cls.key_client.create_database_if_not_exists(cls.configs.TEST_DATABASE_ID)
        cls.client = test_config.TestConfig.create_data_client()
        cls.databaseForTest = cls.client.get_database_client(cls.configs.TEST_DATABASE_ID)

    def _create_container_for_test(self, *args, **kwargs):
        container_ref = self.key_databaseForTest.create_container(*args, **kwargs)
        return self.databaseForTest.get_container_client(container_ref.id)

    def _delete_container_for_test(self, *args, **kwargs):
        return self.key_databaseForTest.delete_container(*args, **kwargs)

    def _skip_if_aad_mode(self, reason: str):
        if self.configs.data_auth_mode == 'aad':
            self.skipTest(reason)

    def test_container_properties_cache(self):
        client = self.client
        database_name = self.configs.TEST_DATABASE_ID
        created_db = self.databaseForTest
        container_name = "Container Properties Cache Test " + str(uuid.uuid4())
        container_pk = "PK"
        # Create The Container
        try:
            self._create_container_for_test(id=container_name, partition_key=PartitionKey(path="/" + container_pk))
        except exceptions.CosmosResourceExistsError:
            self.fail("Container Should not Already Exist.")

        # Delete The cache as this is meant to test calling operations on a preexisting container
        # and not a freshly made one. It's a private attribute so use mangled name.
        client.client_connection._CosmosClientConnection__container_properties_cache = {}
        # We will hot path operations to verify cache persists
        # This will extract partition key from the item body, which will need partition key definition from
        # container properties. We test to check the cache is empty since we just created the container
        self.assertTrue(client.client_connection._container_properties_cache == {})
        client.get_database_client(database_name).get_container_client(container_name).create_item(
            body={'id': 'item1', container_pk: 'value'})
        # Item writes no longer fill this cache, so get the container's properties, which fills it.
        created_db.get_container_client(container_name)._get_properties()
        self.assertTrue(client.client_connection._container_properties_cache != {})
        # We can test if the cache properties are correct by comparing them to a fresh read.
        # First lets save the old cache values
        cached_properties = created_db.get_container_client(container_name)._get_properties()
        # Get the container dictionary out of a fresh container read
        fresh_container_read = created_db.get_container_client(container_name).read()
        # Now we can compare the RID and Partition Key Definition
        self.assertEqual(cached_properties.get("_rid"), fresh_container_read.get("_rid"))
        self.assertEqual(cached_properties.get("partitionKey"), fresh_container_read.get("partitionKey"))
        self._delete_container_for_test(container_name)

    def test_write_after_recreate_with_new_partition_key_path(self):
        container_name = "Recreate New Key Path Test " + str(uuid.uuid4())
        container = self._create_container_for_test(id=container_name, partition_key=PartitionKey(path="/PK"))
        # The key is read from the item, so this write makes the SDK keep the "/PK" path.
        container.create_item({"id": "first", "PK": "A"})
        self._delete_container_for_test(container_name)
        self._create_container_for_test(id=container_name, partition_key=PartitionKey(path="/partkey"))

        # No container.read() first: the write must still use the new "/partkey" path.
        created = container.create_item({"id": "second", "partkey": "B"})

        self.assertEqual(created["id"], "second")
        self.assertEqual(container.read_item("second", partition_key="B")["partkey"], "B")
        self._delete_container_for_test(container_name)


    def test_container_recreate_transactional_batch(self):
        container_name = str(uuid.uuid4())
        container_pk = "PK"
        container2_pk = "partkey"

        # Create The Container
        try:
            created_container = self._create_container_for_test(id=container_name,
                                                                partition_key=PartitionKey(path="/" + container_pk))
        except exceptions.CosmosResourceExistsError:
            self.fail("Container Should not Already Exist.")

        try:
            batch_operations = []
            for i in range(100):
                batch_operations.append(("create", ({"id": "item" + str(i), container_pk: "Microsoft"},)))

            batch_response = created_container.execute_item_batch(batch_operations=batch_operations,
                                                                  partition_key="Microsoft")
            self.assertEqual(len(batch_response), 100)
        except exceptions.CosmosHttpResponseError as e:
            self.fail("{}".format(e.http_error_message))

        # Reuse the same proxy after recreating its container with a new partition key.
        self._delete_container_for_test(created_container)
        try:
            self._create_container_for_test(
                id=container_name, partition_key=PartitionKey(path="/" + container2_pk))
        except exceptions.CosmosResourceExistsError:
            self.fail("Container Should not Already Exist.")

        try:
            batch_operations = []
            for i in range(100):
                batch_operations.append(("create", ({"id": "item" + str(i), container2_pk: "Microsoft"},)))

            batch_response = created_container.execute_item_batch(batch_operations=batch_operations,
                                                                  partition_key="Microsoft")
            self.assertEqual(len(batch_response), 100)
        except exceptions.CosmosHttpResponseError as e:
            self.fail("{}".format(e.http_error_message))

        # A document containing only the old partition key cannot be written with this key.
        with pytest.raises(exceptions.CosmosBatchOperationError) as caught:
            created_container.execute_item_batch(
                [("create", ({"id": "old-key-item", container_pk: "Microsoft"},))], partition_key="Microsoft"
            )
        assert caught.value.status_code == 400

        self._delete_container_for_test(container_name)


if __name__ == '__main__':
    try:
        unittest.main()
    except SystemExit as inst:
        if inst.args[0] is True:  # raised by sys.exit(True) when tests failed
            raise
