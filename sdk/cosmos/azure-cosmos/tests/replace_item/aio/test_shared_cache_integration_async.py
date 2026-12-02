# The MIT License (MIT)
# Copyright (c) Microsoft Corporation. All rights reserved.
"""Async original full CRUD lifecycle from the shared-cache tests, on the Rust path.

The CRUD steps run separately from the legacy cache assertion.
"""

import os
import unittest
import uuid

import pytest

from config import settings
from azure.cosmos import PartitionKey
from azure.cosmos.aio import CosmosClient


@pytest.mark.cosmosEmulator
@pytest.mark.asyncio
class TestSharedCacheIntegrationAsync(unittest.IsolatedAsyncioTestCase):
    """Async integration tests requiring the Cosmos emulator."""

    host = os.environ.get("ACCOUNT_HOST", settings.TestSettings.host)
    master_key = os.environ.get("ACCOUNT_KEY", settings.TestSettings.masterKey)

    async def asyncSetUp(self):
        self.client1 = CosmosClient(self.host, self.master_key, _backend="rust")
        self.addAsyncCleanup(self.client1.close)
        self.TEST_DATABASE_ID = "replace_shared_cache_async_" + uuid.uuid4().hex
        self.db = await self.client1.create_database(self.TEST_DATABASE_ID)
        self.addAsyncCleanup(self.client1.delete_database, self.TEST_DATABASE_ID)
        self.container = await self.db.create_container(
            id="MultiPartitionTestContainer-" + str(uuid.uuid4()),
            partition_key=PartitionKey(path="/pk"),
            offer_throughput=settings.TestSettings.THROUGHPUT_FOR_5_PARTITIONS,
        )
        for i in range(20):
            await self.container.upsert_item(
                {"id": f"async-cache-item-{i}", "pk": f"pk-{i % 5}", "value": i}
            )

    @pytest.mark.skip(reason="internals-only: LR-05 - Rust does not expose the legacy Python partition-routing cache.")
    async def test_pkrange_survives_full_crud_lifecycle_async_rust(self):
        # Source: tests/test_shared_cache_integration_async.py::TestSharedCacheIntegrationAsync.test_pkrange_survives_full_crud_lifecycle_async
        await self._exercise_crud()
        provider = self.client1.client_connection._routing_map_provider
        await provider.get_routing_map(self.container.container_link, feed_options=None)
        cache = provider._collection_routing_map_by_item
        self.assertTrue(len(cache) > 0)

    async def test_crud_results_rust(self):
        # Source: (new) Customer-visible CRUD assertions from the shared-cache test.
        await self._exercise_crud()

    async def _exercise_crud(self):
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
        with self.assertRaises(Exception):
            await self.container.read_item(crud_id, partition_key="crud-pk")
