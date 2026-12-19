# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
import unittest
import uuid

import pytest

from azure.cosmos.aio import CosmosClient
import test_config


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

        # Microsoft Entra ID data client for data-plane operations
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
                                     session_token=None, initial_headers=None,
                                     priority=None, no_response=None, throughput_bucket=None)
        return item


    async def test_execute_item_batch_none_options_async(self):
        pk_value = "batch-pk"
        id1 = str(uuid.uuid4())
        id2 = str(uuid.uuid4())
        ops = [
            ("create", ({"id": id1, "pk": pk_value},)),
            ("create", ({"id": id2, "pk": pk_value},)),
        ]
        batch_result = await self.container.execute_item_batch(ops, partition_key=pk_value,
                                                                session_token=None, priority=None,
                                                                throughput_bucket=None)
        assert [response["statusCode"] for response in batch_result] == [201, 201]
        assert all(not response.get("resourceBody") for response in batch_result)
