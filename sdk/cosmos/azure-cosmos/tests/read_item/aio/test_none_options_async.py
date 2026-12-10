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

    async def test_container_read_none_options_async(self):
        result = await self.container.read(populate_partition_key_range_statistics=None, populate_quota_info=None,
                                      priority=None, initial_headers=None)
        assert result


    async def test_container_read_item_rejects_options_for_other_operations_async(self):
        """Point reads reject options that only apply to writes or triggers, even when set to None."""
        with pytest.raises(TypeError, match="post_trigger_include"):
            await self.container.read_item("missing", partition_key="missing", post_trigger_include=None)
        for name in ("connection_timeout", "retry_write"):
            with pytest.raises(TypeError, match=name):
                await self.container.read_item("missing", partition_key="missing", **{name: None})
            with pytest.raises(TypeError, match=name):
                await self.container.read_item("missing", partition_key="missing", request_options={name: None})

    async def test_container_read_item_none_options_async(self):
        item = await self._create_sample_item()
        read_back = await self.container.read_item(item["id"], partition_key=item["pk"],
                                              session_token=None, initial_headers=None,
                                              max_integrated_cache_staleness_in_ms=None, priority=None,
                                              throughput_bucket=None)
        assert read_back["id"] == item["id"]


    async def test_get_throughput_none_options_async(self):
        # get_throughput is a control-plane operation routed through key-auth key_container.
        tp = await self.key_container.get_throughput(response_hook=None)
        assert tp.offer_throughput > 0
