# The MIT License (MIT)
# Copyright (c) Microsoft Corporation. All rights reserved.

"""Async: check that item operations and change feed still work, and that the container's feed ranges are still available."""

import unittest
import uuid

import pytest

import test_config
from azure.cosmos.aio import CosmosClient
from azure.cosmos.exceptions import CosmosResourceNotFoundError


async def _delete_item_if_present(container, item_id, partition_key):
    # The item may already be deleted, or its write may have failed, so "not found" is fine here.
    try:
        await container.delete_item(item_id, partition_key=partition_key)
    except CosmosResourceNotFoundError:
        pass


@pytest.mark.cosmosEmulator
@pytest.mark.asyncio
class TestSharedCacheIntegrationAsync(unittest.IsolatedAsyncioTestCase):
    """Async integration tests requiring the Cosmos emulator."""

    host = test_config.TestConfig.host
    master_key = test_config.TestConfig.masterKey
    TEST_DATABASE_ID = test_config.TestConfig.TEST_DATABASE_ID
    TEST_CONTAINER_ID = test_config.TestConfig.TEST_MULTI_PARTITION_CONTAINER_ID

    async def asyncSetUp(self):
        self.client1 = CosmosClient(self.host, self.master_key)
        self.addAsyncCleanup(self.client1.close)
        self.db = self.client1.get_database_client(self.TEST_DATABASE_ID)
        self.container = self.db.get_container_client(self.TEST_CONTAINER_ID)
        # Each delete is registered before its write, so the items are removed even if setup
        # fails partway through. The client was registered first, so it closes last.
        for i in range(20):
            item_id, pk = f"async-cache-item-{i}", f"pk-{i % 5}"
            self.addAsyncCleanup(_delete_item_if_present, self.container, item_id, pk)
            await self.container.upsert_item({"id": item_id, "pk": pk, "value": i})

    async def test_pkrange_survives_full_crud_lifecycle_async(self):
        crud_id = f"async-crud-{uuid.uuid4()}"

        item = await self.container.create_item({"id": crud_id, "pk": "crud-pk", "data": "test"})
        self.assertEqual(item["id"], crud_id)

        read = await self.container.read_item(crud_id, partition_key="crud-pk")
        self.assertEqual(read["data"], "test")

        read["data"] = "updated"
        replaced = await self.container.replace_item(crud_id, read)
        self.assertEqual(replaced["data"], "updated")

        results = []
        async for r in self.container.query_items(
            f"SELECT * FROM c WHERE c.id = '{crud_id}'"
        ):
            results.append(r)
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]["data"], "updated")

        read["data"] = "upserted"
        upserted = await self.container.upsert_item(read)
        self.assertEqual(upserted["data"], "upserted")

        await self.container.delete_item(crud_id, partition_key="crud-pk")
        with self.assertRaises(CosmosResourceNotFoundError):
            await self.container.read_item(crud_id, partition_key="crud-pk")

        self.assertTrue([r async for r in self.container.read_feed_ranges()])

    async def test_pkrange_in_change_feed_async(self):
        cf_id = f"async-cf-{uuid.uuid4()}"
        await self.container.create_item({"id": cf_id, "pk": "cf-pk", "data": "change-feed-test"})

        results = []
        async for item in self.container.query_items_change_feed(
            start_time="Beginning",
            partition_key="cf-pk"
        ):
            results.append(item)
        self.assertTrue(len(results) > 0, "Change feed should return results")

        # A container with several partitions is read one feed range at a time.
        all_results = []
        async for feed_range in self.container.read_feed_ranges():
            async for item in self.container.query_items_change_feed(
                    feed_range=feed_range, start_time="Beginning"):
                all_results.append(item)
        self.assertTrue(len(all_results) > 0, "Cross-partition change feed should return results")

        await self.container.delete_item(cf_id, partition_key="cf-pk")


if __name__ == "__main__":
    unittest.main()
