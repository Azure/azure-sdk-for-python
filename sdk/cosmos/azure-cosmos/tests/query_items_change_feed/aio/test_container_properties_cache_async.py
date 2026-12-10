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


    async def test_container_recreate_change_feed(self):
        client = self.client
        created_db = self.databaseForTest
        container_name = str(uuid.uuid4())
        container_pk = "PK"

        # Create the container
        try:
            created_container = await self._create_container_for_test_async(id=container_name,
                                                                  partition_key=PartitionKey(path="/" + container_pk))
        except exceptions.CosmosResourceExistsError:
            self.fail("Container should not already exist.")

        # Create initial items
        try:
            item_to_read = await created_container.create_item(body={'id': 'item1', container_pk: 'val'})
            item_to_read2 = await created_container.create_item(body={'id': 'item2', container_pk: 'OtherValue'})
        except exceptions.CosmosHttpResponseError as e:
            self.fail("{}".format(e.http_error_message))

        # Save old container cache and recreate container
        old_cache = copy.deepcopy(client.client_connection._CosmosClientConnection__container_properties_cache)
        await self._delete_container_for_test_async(created_container)
        try:
            created_container = await self._create_container_for_test_async(id=container_name,
                                                                  partition_key=PartitionKey(path="/" + container_pk))
        except exceptions.CosmosResourceExistsError:
            self.fail("Container should not already exist.")

        # Create new items in the recreated container
        try:
            new_item1 = await created_container.create_item(body={'id': 'item3', container_pk: 'newVal'})
            new_item2 = await created_container.create_item(body={'id': 'item4', container_pk: 'newOtherValue'})
        except exceptions.CosmosHttpResponseError as e:
            self.fail("{}".format(e.http_error_message))

        client.client_connection._CosmosClientConnection__container_properties_cache = copy.deepcopy(old_cache)

        # Query change feed for the new items
        change_feed = [item async for item in created_container.query_items_change_feed(start_time='Beginning')]
        assert len(change_feed) == 2

        # Verify that the change feed contains the new items
        assert any(item['id'] == 'item3' and item[container_pk] == 'newVal' for item in change_feed)
        assert any(item['id'] == 'item4' and item[container_pk] == 'newOtherValue' for item in change_feed)

        # Verify that the change feed does not contain the old items
        assert not any(item['id'] == 'item1' and item[container_pk] == 'val' for item in change_feed)
        assert not any(item['id'] == 'item2' and item[container_pk] == 'OtherValue' for item in change_feed)

        await self._delete_container_for_test_async(container_name)


if __name__ == '__main__':
    unittest.main()
