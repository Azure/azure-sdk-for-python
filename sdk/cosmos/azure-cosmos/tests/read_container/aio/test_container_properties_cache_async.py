# -*- coding: utf-8 -*-
# The MIT License (MIT)
# Copyright (c) Microsoft Corporation. All rights reserved.

"""End-to-end test.
"""

import copy
import unittest
import uuid

import pytest

import azure.cosmos.exceptions as exceptions
import test_config
from azure.cosmos.aio import CosmosClient, _retry_utility_async, DatabaseProxy
from azure.cosmos.partition_key import PartitionKey


@pytest.mark.cosmosLong
@pytest.mark.cosmosAADLong
class TestContainerPropertiesCache(unittest.IsolatedAsyncioTestCase):
    """Python CRUD Tests.
        """

    client: CosmosClient = None
    key_client: CosmosClient = None
    configs = test_config.TestConfig
    host = configs.host
    masterKey = configs.masterKey
    connectionPolicy = configs.connectionPolicy
    database_for_test: DatabaseProxy = None

    @classmethod
    def setUpClass(cls):
        if (cls.masterKey == '[YOUR_KEY_HERE]' or
                cls.host == '[YOUR_ENDPOINT_HERE]'):
            raise Exception(
                "You must specify your Azure Cosmos account values for "
                "'masterKey' and 'host' at the top of this class to run the "
                "tests.")

    async def asyncSetUp(self):
        # Key-auth client for control-plane (create/delete container, throughput).
        self.key_client = CosmosClient(self.host, self.masterKey)
        await self.key_client.__aenter__()
        self.key_databaseForTest = await self.key_client.create_database_if_not_exists(
            self.configs.TEST_DATABASE_ID)
        # AAD data-plane client.
        self.client = test_config.TestConfig.create_data_client_async()
        await self.client.__aenter__()
        self.databaseForTest = self.client.get_database_client(self.configs.TEST_DATABASE_ID)

    async def asyncTearDown(self):
        await self.client.close()
        await self.key_client.close()

    async def _create_container_for_test_async(self, *args, **kwargs):
        # Container create runs on key-auth setup client (control-plane).
        # Returns an AAD-side container proxy so data-plane ops execute under AAD.
        container_ref = await self.key_databaseForTest.create_container(*args, **kwargs)
        return self.databaseForTest.get_container_client(container_ref.id)

    async def _delete_container_for_test_async(self, *args, **kwargs):
        # Container delete runs on key-auth setup client (control-plane).
        return await self.key_databaseForTest.delete_container(*args, **kwargs)

    async def test_container_properties_cache_async(self):
        client = self.client
        database_name = self.configs.TEST_DATABASE_ID
        created_db = self.databaseForTest
        container_name = "Container Properties Cache Test " + str(uuid.uuid4())
        container_pk = "PK"
        # Create The Container
        try:
            await self._create_container_for_test_async(id=container_name, partition_key=PartitionKey(
                path="/" + container_pk))
        except exceptions.CosmosResourceExistsError:
            self.fail("Container Should not Already Exist.")

        # Delete The cache as this is meant to test calling operations on a preexisting container
        # and not a freshly made one. It's a private attribute so use mangled name.
        client.client_connection._CosmosClientConnection__container_properties_cache = {}
        # We will hot path operations to verify cache persists
        # This will extract partition key from the item body, which will need partition key definition from
        # container properties. We test to check the cache is empty since we just created the container
        assert client.client_connection._container_properties_cache == {}
        await client.get_database_client(database_name).get_container_client(container_name).create_item(
            body={'id': 'item1', container_pk: 'value'})
        # Item writes no longer fill this cache, so get the container's properties, which fills it.
        await created_db.get_container_client(container_name)._get_properties()
        assert client.client_connection._container_properties_cache != {}
        # We can test if the cache properties are correct by comparing them to a fresh read.
        # First lets save the old cache values
        cached_properties = await created_db.get_container_client(container_name)._get_properties()
        # Get the container dictionary out of a fresh container read
        fresh_container_read = await created_db.get_container_client(container_name).read()
        # Now we can compare the RID and Partition Key Definition
        assert cached_properties.get("_rid") == fresh_container_read.get("_rid")
        assert cached_properties.get("partitionKey") == fresh_container_read.get("partitionKey")
        await self._delete_container_for_test_async(container_name)

    async def test_write_after_recreate_with_new_partition_key_path_async(self):
        container_name = "Recreate New Key Path Test " + str(uuid.uuid4())
        container = await self._create_container_for_test_async(
            id=container_name, partition_key=PartitionKey(path="/PK"))
        # The key is read from the item, so this write makes the SDK keep the "/PK" path.
        await container.create_item({"id": "first", "PK": "A"})
        await self._delete_container_for_test_async(container_name)
        await self._create_container_for_test_async(id=container_name, partition_key=PartitionKey(path="/partkey"))

        # No container.read() first: the write must still use the new "/partkey" path.
        created = await container.create_item({"id": "second", "partkey": "B"})

        assert created["id"] == "second"
        assert (await container.read_item("second", partition_key="B"))["partkey"] == "B"
        await self._delete_container_for_test_async(container_name)


    async def test_offer_throughput_container_recreate_async(self):
        # get_throughput / replace_throughput are control-plane offer ops.
        # Container handle bound to key-auth key_db so these calls succeed.
        client = self.client
        created_db = self.key_databaseForTest
        container_name = str(uuid.uuid4())
        container_pk = "PK"
        container2_pk = "partkey"
        # Create The Container
        try:
            created_container = await created_db.create_container(id=container_name, partition_key=PartitionKey(
                path="/" + container_pk), offer_throughput=600)
        except exceptions.CosmosResourceExistsError:
            assert False, "Container Should not Already Exist."

        # Simulate container recreation by saving the old cache and creating a new container
        old_cache = copy.deepcopy(client.client_connection._CosmosClientConnection__container_properties_cache)
        await created_db.delete_container(created_container)
        try:
            created_container = await created_db.create_container(id=container_name, partition_key=PartitionKey(
                path="/" + container2_pk), offer_throughput=800)
        except exceptions.CosmosResourceExistsError:
            assert False, "Container Should not Already Exist."

        # Test offer throughput by replacing current container properties cache with the old one
        client.client_connection._CosmosClientConnection__container_properties_cache = copy.deepcopy(old_cache)
        try:
            offer = await created_container.get_throughput()
            assert offer.offer_throughput == 800
        except exceptions.CosmosHttpResponseError as e:
            assert False, "{}".format(e.http_error_message)

        # Check for replace throughput
        client.client_connection._CosmosClientConnection__container_properties_cache = copy.deepcopy(old_cache)
        new_throughput = 900
        try:
            new_offer = await created_container.replace_throughput(new_throughput)
            assert new_offer.offer_throughput == new_throughput
        except exceptions.CosmosHttpResponseError as e:
            assert False, "{}".format(e.http_error_message)

        await created_db.delete_container(container_name)

    async def test_offer_throughput_container_recreate_sub_partition_async(self):
        # get_throughput / replace_throughput are control-plane offer ops.
        # Container handle bound to key-auth key_db so these calls succeed.
        client = self.client
        created_db = self.key_databaseForTest
        container_name = str(uuid.uuid4())
        container_pk = ["/country", "/state"]
        container2_pk = ["/county", "/city"]
        # Create The Container
        try:
            created_container = await created_db.create_container(id=container_name, partition_key=PartitionKey(
                path=container_pk), offer_throughput=600)
        except exceptions.CosmosResourceExistsError:
            assert False, "Container Should not Already Exist."

        # Simulate container recreation by saving the old cache and creating a new container
        old_cache = copy.deepcopy(client.client_connection._CosmosClientConnection__container_properties_cache)
        await created_db.delete_container(created_container)
        try:
            created_container = await created_db.create_container(id=container_name, partition_key=PartitionKey(
                path=container2_pk), offer_throughput=800)
        except exceptions.CosmosResourceExistsError:
            assert False, "Container Should not Already Exist."

        # Test offer throughput by replacing current container properties cache with the old one
        client.client_connection._CosmosClientConnection__container_properties_cache = copy.deepcopy(old_cache)
        try:
            offer = await created_container.get_throughput()
            assert offer.offer_throughput == 800
        except exceptions.CosmosHttpResponseError as e:
            assert False, "{}".format(e.http_error_message)

        # Check for replace throughput
        client.client_connection._CosmosClientConnection__container_properties_cache = copy.deepcopy(old_cache)
        new_throughput = 900
        try:
            new_offer = await created_container.replace_throughput(new_throughput)
            assert new_offer.offer_throughput == new_throughput
        except exceptions.CosmosHttpResponseError as e:
            assert False, "{}".format(e.http_error_message)

        await created_db.delete_container(container_name)


    async def test_container_recreate_transactional_batch(self):
        container_name = str(uuid.uuid4())
        container_pk = "PK"
        container2_pk = "partkey"

        # Create The Container
        try:
            created_container = await self._create_container_for_test_async(id=container_name,
                                                                  partition_key=PartitionKey(path="/" + container_pk))
        except exceptions.CosmosResourceExistsError:
            self.fail("Container Should not Already Exist.")

        try:
            batch_operations = []
            for i in range(100):
                batch_operations.append(("create", ({"id": "item" + str(i), container_pk: "Microsoft"},)))

            batch_response = await created_container.execute_item_batch(batch_operations=batch_operations,
                                                                        partition_key="Microsoft")
            assert len(batch_response) == 100
        except exceptions.CosmosHttpResponseError as e:
            self.fail("{}".format(e.http_error_message))

        # Reuse the same proxy after recreating its container with a new partition key.
        await self._delete_container_for_test_async(created_container)
        try:
            await self._create_container_for_test_async(
                id=container_name, partition_key=PartitionKey(path="/" + container2_pk))
        except exceptions.CosmosResourceExistsError:
            self.fail("Container Should not Already Exist.")

        try:
            batch_operations = []
            for i in range(100):
                batch_operations.append(("create", ({"id": "item" + str(i), container2_pk: "Microsoft"},)))

            batch_response = await created_container.execute_item_batch(batch_operations=batch_operations,
                                                                        partition_key="Microsoft")
            assert len(batch_response) == 100
        except exceptions.CosmosHttpResponseError as e:
            self.fail("{}".format(e.http_error_message))

        # A document containing only the old partition key cannot be written with this key.
        with pytest.raises(exceptions.CosmosBatchOperationError) as caught:
            await created_container.execute_item_batch(
                [("create", ({"id": "old-key-item", container_pk: "Microsoft"},))], partition_key="Microsoft"
            )
        assert caught.value.status_code == 400

        await self._delete_container_for_test_async(container_name)


if __name__ == '__main__':
    unittest.main()
