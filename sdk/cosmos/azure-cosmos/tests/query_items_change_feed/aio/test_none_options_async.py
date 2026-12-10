# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
import unittest
import uuid

import pytest

from azure.cosmos.aio import CosmosClient
import test_config
from _partition_delete import assert_remaining_items_async, partition_delete_enabled
from azure.cosmos.exceptions import CosmosHttpResponseError


@pytest.mark.cosmosEmulator
class TestNoneOptionsAsync(unittest.IsolatedAsyncioTestCase):
    configs = test_config.TestConfig
    host = configs.host
    masterKey = configs.masterKey
    connectionPolicy = configs.connectionPolicy

    async def asyncSetUp(self):
        # Key-auth client for control-plane operations such as get_throughput
        self.key_client = CosmosClient(self.host, self.masterKey)
        await self.key_client.__aenter__()
        key_database = self.key_client.get_database_client(self.configs.TEST_DATABASE_ID)
        # get_throughput is routed here for control-plane validation.
        self.key_container = key_database.get_container_client(self.configs.TEST_SINGLE_PARTITION_CONTAINER_ID)

        # AAD data client for data-plane operations
        self.client = self.configs.create_data_client_async()
        await self.client.__aenter__()
        self.database = self.client.get_database_client(self.configs.TEST_DATABASE_ID)
        self.container = self.database.get_container_client(self.configs.TEST_SINGLE_PARTITION_CONTAINER_ID)

    async def asyncTearDown(self):
        await self.client.close()
        await self.key_client.close()

    async def _create_sample_item(self):
        item = {"id": str(uuid.uuid4()), "pk": "pk-value", "value": 42}
        await self.container.create_item(item, indexing_directive=None,
                                     enable_automatic_id_generation=False, session_token=None, initial_headers=None,
                                     priority=None, no_response=None, throughput_bucket=None)
        return item


    async def test_query_items_change_feed_none_options_async(self):
        # partition_key=None reads the items whose partition key is null.
        item_id = str(uuid.uuid4())
        await self.container.create_item({"id": item_id, "pk": None, "value": 100},
                                         indexing_directive=None,
                                         enable_automatic_id_generation=False, session_token=None, initial_headers=None,
                                         priority=None, no_response=None, throughput_bucket=None)
        pager = self.container.query_items_change_feed(max_item_count=None, start_time="Beginning", partition_key=None,
                                                       priority=None, mode=None, response_hook=None)
        changes = [doc async for doc in pager]
        assert item_id in [change["id"] for change in changes]
        assert all(change["pk"] is None for change in changes)
