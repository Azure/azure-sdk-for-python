# The MIT License (MIT)
# Copyright (c) Microsoft Corporation. All rights reserved.

"""Async integration tests for the shared partition key range cache and PKRange namedtuple.

Async counterparts of test_shared_cache_integration.py, validating that the async
CosmosClient shares the routing map cache correctly, that clear_cache() works
transparently, and that PKRange namedtuples are compatible with all async operations.
"""

import sys
import unittest
import uuid
from unittest.mock import AsyncMock, MagicMock

import pytest

import test_config
from azure.cosmos.aio import CosmosClient
from azure.cosmos._routing.aio.routing_map_provider import PartitionKeyRangeCache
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

    def _get_routing_provider(self, client):
        return client.client_connection._routing_map_provider

    def _get_cache_dict(self, client):
        return self._get_routing_provider(client)._collection_routing_map_by_item

    async def _populate_cache(self, client, container):
        """Force PK range cache population by directly calling the routing-map provider."""
        provider = self._get_routing_provider(client)
        await provider.get_routing_map(container.container_link, feed_options=None)

    async def test_multi_client_shared_cache_reads_async(self):
        """Async: Two clients to the same endpoint share the routing map."""
        async with CosmosClient(self.host, self.master_key) as client2:
            container2 = client2.get_database_client(self.TEST_DATABASE_ID).get_container_client(
                self.TEST_CONTAINER_ID)

            await self.container.read_item("async-cache-item-0", partition_key="pk-0")

            cache1 = self._get_cache_dict(self.client1)
            cache2 = self._get_cache_dict(client2)
            self.assertIs(cache1, cache2)

            result = await container2.read_item("async-cache-item-1", partition_key="pk-1")
            self.assertEqual(result["id"], "async-cache-item-1")

    async def test_multi_client_shared_cache_queries_async(self):
        """Async: Client2 uses cached routing map populated by client1 for queries."""
        async with CosmosClient(self.host, self.master_key) as client2:
            container2 = client2.get_database_client(self.TEST_DATABASE_ID).get_container_client(
                self.TEST_CONTAINER_ID)

            await self._populate_cache(self.client1, self.container)

            cache = self._get_cache_dict(self.client1)
            self.assertTrue(len(cache) > 0, "Cache should be populated after routing-map fetch")

            results = []
            async for item in container2.query_items(
                "SELECT * FROM c WHERE c.pk = 'pk-0'"
            ):
                results.append(item)
            self.assertTrue(len(results) > 0)

    async def test_clear_cache_triggers_repopulation_async(self):
        """Async: After clear_cache(), the next routing-map fetch transparently re-populates."""
        await self._populate_cache(self.client1, self.container)
        cache = self._get_cache_dict(self.client1)
        self.assertTrue(len(cache) > 0)

        provider = self._get_routing_provider(self.client1)
        provider.clear_cache()
        self.assertEqual(len(cache), 0)

        await self._populate_cache(self.client1, self.container)
        cache = self._get_cache_dict(self.client1)
        self.assertTrue(len(cache) > 0, "Cache should be re-populated after fetch")

    async def test_clear_cache_propagates_to_shared_clients_async(self):
        """Async: clear_cache() preserves dict identity for all sharing clients."""
        async with CosmosClient(self.host, self.master_key) as client2:
            container2 = client2.get_database_client(self.TEST_DATABASE_ID).get_container_client(
                self.TEST_CONTAINER_ID)

            await self.container.read_item("async-cache-item-0", partition_key="pk-0")

            self._get_routing_provider(self.client1).clear_cache()

            cache1 = self._get_cache_dict(self.client1)
            cache2 = self._get_cache_dict(client2)
            self.assertIs(cache1, cache2, "Both clients should reference the same dict after clear_cache")
            self.assertEqual(len(cache1), 0)

            result = await container2.read_item("async-cache-item-2", partition_key="pk-2")
            self.assertEqual(result["id"], "async-cache-item-2")

    async def test_different_endpoints_isolated_with_emulator_async(self):
        """Async: Emulator client cache is isolated from a different endpoint."""
        class DummyClient:
            url_connection = "https://other-async-account.documents.azure.com:443/"

        dummy_cache = PartitionKeyRangeCache(DummyClient())
        self.addCleanup(dummy_cache.release)
        dummy_cache._collection_routing_map_by_item["dummy-coll"] = "dummy-data"

        await self.container.read_item("async-cache-item-0", partition_key="pk-0")
        emulator_cache = self._get_cache_dict(self.client1)

        self.assertNotIn("dummy-coll", emulator_cache)
        self.assertIn("dummy-coll", dummy_cache._collection_routing_map_by_item)

    async def test_pkrange_survives_full_crud_lifecycle_async(self):
        """Async: All CRUD operations work correctly with PKRange-based routing maps."""
        crud_id = f"async-crud-{uuid.uuid4()}"
        self.addAsyncCleanup(_delete_item_if_present, self.container, crud_id, "crud-pk")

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

        # Async point reads / writes don't always populate the routing-map
        # cache the way sync does (cf. _populate_cache helper). Drive a
        # routing-aware operation so the cache assertion below is meaningful.
        await self._populate_cache(self.client1, self.container)
        cache = self._get_cache_dict(self.client1)
        self.assertTrue(len(cache) > 0)

    async def test_pkrange_in_change_feed_async(self):
        """Async: Change feed operations work with PKRange-based routing maps."""
        cf_id = f"async-cf-{uuid.uuid4()}"
        self.addAsyncCleanup(_delete_item_if_present, self.container, cf_id, "cf-pk")
        await self.container.create_item({"id": cf_id, "pk": "cf-pk", "data": "change-feed-test"})

        results = []
        async for item in self.container.query_items_change_feed(
            start_time="Beginning",
            partition_key="cf-pk"
        ):
            results.append(item)
        self.assertIn(cf_id, [item["id"] for item in results])

        all_ids = []
        async for feed_range in self.container.read_feed_ranges():
            changes = self.container.query_items_change_feed(start_time="Beginning", feed_range=feed_range)
            async for item in changes:
                all_ids.append(item["id"])
        self.assertIn(cf_id, all_ids)


@pytest.mark.cosmosEmulator
@pytest.mark.parametrize("setup_fails", [False, True])
def test_fixture_cleanup_deletes_items_and_preserves_other_client_cache_async(monkeypatch, setup_fails):
    # A made-up endpoint keeps this test away from the cache that other tests use.
    endpoint = f"https://shared-cache-test-{uuid.uuid4()}.documents.azure.com:443/"

    class DummyClient:
        url_connection = endpoint

    events = []
    client = MagicMock()
    client.close = AsyncMock(side_effect=lambda: events.append("close"))
    container = client.get_database_client.return_value.get_container_client.return_value
    container.upsert_item = AsyncMock(
        side_effect=[None] * 4 + [RuntimeError("write failed")] if setup_fails else None)
    container.delete_item = AsyncMock(side_effect=lambda *args, **kwargs: events.append("delete"))
    monkeypatch.setattr(sys.modules[__name__], "CosmosClient", MagicMock(return_value=client))
    monkeypatch.setattr(TestSharedCacheIntegrationAsync, "host", endpoint)
    monkeypatch.setattr(TestSharedCacheIntegrationAsync, "test_clear_cache_triggers_repopulation_async",
                        AsyncMock(return_value=None))

    provider = PartitionKeyRangeCache(DummyClient())
    try:
        cache = provider._collection_routing_map_by_item
        cache["surviving-client"] = "routing-map"
        result = unittest.TestResult()

        TestSharedCacheIntegrationAsync("test_clear_cache_triggers_repopulation_async").run(result)

        assert len(result.errors) == int(setup_fails)
        assert events == ["delete"] * (5 if setup_fails else 20) + ["close"]
        # If the fixture had removed this endpoint's shared cache, clearing it here
        # would no longer reach the dict this provider holds.
        provider.clear_cache()
        assert not cache, "Fixture cleanup must keep other clients' shared cache registered"
    finally:
        provider.release()


if __name__ == "__main__":
    unittest.main()
