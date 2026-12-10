# The MIT License (MIT)
# Copyright (c) Microsoft Corporation. All rights reserved.

import asyncio
import gc
import tracemalloc
import unittest
import uuid
from collections.abc import Mapping

import pytest
from azure.core.utils import CaseInsensitiveDict

import test_config
from azure.cosmos._cosmos_responses import CosmosAsyncItemPaged
from azure.cosmos.aio import CosmosClient, DatabaseProxy
from azure.cosmos.partition_key import PartitionKey


@pytest.mark.cosmosEmulator
@pytest.mark.cosmosQuery
@pytest.mark.cosmosAADQuery
class TestQueryResponseHeadersAsync(unittest.IsolatedAsyncioTestCase):
    """Tests for async query response headers functionality."""

    created_db: DatabaseProxy = None
    client: CosmosClient = None
    config = test_config.TestConfig
    host = config.host
    masterKey = config.masterKey
    TEST_DATABASE_ID = config.TEST_DATABASE_ID

    async def asyncSetUp(self):
        # Key-auth client for control-plane (container create/delete)
        self.key_client = CosmosClient(self.host, self.masterKey)
        await self.key_client.__aenter__()
        self.key_db = self.key_client.get_database_client(self.TEST_DATABASE_ID)

        # AAD data client for data-plane operations (queries, item create)
        self.client = self.config.create_data_client_async()
        await self.client.__aenter__()
        self.created_db = self.client.get_database_client(self.TEST_DATABASE_ID)

    async def asyncTearDown(self):
        await self.client.close()
        await self.key_client.close()

    async def _create_container_for_test(self, container_id, partition_key):
        """Create container via key-auth, return AAD data-plane proxy."""
        # container creation is control-plane; uses key-auth key_db.
        await self.key_db.create_container(container_id, partition_key)
        return self.created_db.get_container_client(container_id)

    async def _delete_container_for_test(self, container_id):
        """Delete container via key-auth."""
        # container deletion is control-plane; uses key-auth key_db.
        await self.key_db.delete_container(container_id)


    async def test_read_all_items_response_headers_async(self):
        """read_all_items pagers expose the same headers contract as queries."""
        cid = "test_headers_readall_async_" + str(uuid.uuid4())
        created_collection = await self._create_container_for_test(cid, PartitionKey(path="/pk"))
        try:
            for i in range(8):
                await created_collection.create_item(body={"pk": "test", "id": f"item_{i}"})

            paged = created_collection.read_all_items(max_item_count=3)
            items = [item async for item in paged]
            assert len(items) == 8

            assert hasattr(
                paged, "get_response_headers"
            ), "read_all_items pager must expose get_response_headers"
            headers = paged.get_response_headers()
            assert isinstance(headers, CaseInsensitiveDict)
            assert "x-ms-request-charge" in headers
        finally:
            await self._delete_container_for_test(cid)


if __name__ == "__main__":
    unittest.main()
