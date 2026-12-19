# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Read items by dictionary and object reference (async).

The test creates an item, waits, then reads it by id and by its dictionary. It uses the
session database's shared multi-partition container, which session setup created before
any test runs.
"""

from asyncio import sleep
import unittest
import uuid

import pytest

from config.clients import create_data_client_async
from config.settings import TestSettings


@pytest.mark.cosmosCircuitBreaker
@pytest.mark.cosmosLong
@pytest.mark.cosmosAADCircuitBreaker
class TestCRUDOperationsAsync(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        # The data client (which uses Microsoft Entra ID when the tests are set up for it) does item work.
        self.client = create_data_client_async()
        self.addAsyncCleanup(self.client.close)
        await self.client.__aenter__()
        self.container = self.client.get_database_client(TestSettings.TEST_DATABASE_ID).get_container_client(
            TestSettings.TEST_MULTI_PARTITION_CONTAINER_ID
        )

    async def test_get_resource_with_dictionary_and_object_async(self):
        created_container = self.container
        created_item = await created_container.create_item({'id': '1' + str(uuid.uuid4()), 'pk': 'pk'}, no_response=False)
        self.addAsyncCleanup(created_container.delete_item, created_item['id'], partition_key=created_item['pk'])
        await sleep(5)

        # read item with id
        read_item = await created_container.read_item(item=created_item['id'], partition_key=created_item['pk'])
        assert read_item['id'] == created_item['id']

        # read item with properties
        read_item = await created_container.read_item(item=created_item, partition_key=created_item['pk'])
        assert read_item['id'] == created_item['id']
