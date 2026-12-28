# The MIT License (MIT)
# Copyright (c) Microsoft Corporation. All rights reserved.

"""Integration tests for the shared partition key range cache and PKRange namedtuple.

These tests validate that multiple CosmosClient instances sharing the same endpoint
correctly share the routing map cache, that clear_cache() works transparently,
and that PKRange namedtuples are compatible with all CRUD and query operations.
"""

import sys
import unittest
import uuid
from unittest.mock import MagicMock

import pytest

import test_config
from azure.cosmos import CosmosClient
from azure.cosmos._routing.routing_map_provider import PartitionKeyRangeCache
from azure.cosmos.exceptions import CosmosResourceNotFoundError


def _delete_item_if_present(container, item_id, partition_key):
    # The item may already be deleted, or its write may have failed, so "not found" is fine here.
    try:
        container.delete_item(item_id, partition_key=partition_key)
    except CosmosResourceNotFoundError:
        pass


@pytest.mark.cosmosEmulator
class TestSharedCacheIntegration(unittest.TestCase):
    """Integration tests requiring the Cosmos emulator."""

    host = test_config.TestConfig.host
    master_key = test_config.TestConfig.masterKey
    TEST_DATABASE_ID = test_config.TestConfig.TEST_DATABASE_ID
    TEST_CONTAINER_ID = test_config.TestConfig.TEST_MULTI_PARTITION_CONTAINER_ID

    @classmethod
    def setUpClass(cls):
        cls.client1 = CosmosClient(cls.host, cls.master_key)
        cls.addClassCleanup(cls.client1.__exit__, None, None, None)
        cls.db = cls.client1.get_database_client(cls.TEST_DATABASE_ID)
        cls.container = cls.db.get_container_client(test_config.TestConfig.TEST_MULTI_PARTITION_CONTAINER_ID)
        # Seed data. Each delete is registered before its write, so the items are removed even if
        # setup fails partway through. The client was registered first, so it closes last.
        for i in range(20):
            item_id, pk = f"shared-cache-item-{i}", f"pk-{i % 5}"
            cls.addClassCleanup(_delete_item_if_present, cls.container, item_id, pk)
            cls.container.upsert_item({"id": item_id, "pk": pk, "value": i})

    def _get_routing_provider(self, client):
        return client.client_connection._routing_map_provider

    def _get_cache_dict(self, client):
        return self._get_routing_provider(client)._collection_routing_map_by_item

    def _populate_cache(self, client, container):
        """Force PK range cache population by directly calling the routing-map provider.

        This avoids relying on incidental population by particular query
        execution paths, which are an implementation detail of the SDK.
        """
        provider = self._get_routing_provider(client)
        return provider.get_routing_map(container.container_link, feed_options=None)

    def test_multi_client_shared_cache_reads(self):
        """Two clients to the same endpoint share the routing map after the first read."""
        with CosmosClient(self.host, self.master_key) as client2:
            container2 = client2.get_database_client(self.TEST_DATABASE_ID).get_container_client(
                self.TEST_CONTAINER_ID)

            # Client1 read triggers routing map population
            self.container.read_item("shared-cache-item-0", partition_key="pk-0")

            cache1 = self._get_cache_dict(self.client1)
            cache2 = self._get_cache_dict(client2)

            # Both clients point to the same cache dict
            self.assertIs(cache1, cache2)

            # Client2 can read without triggering a new _ReadPartitionKeyRanges
            result = container2.read_item("shared-cache-item-1", partition_key="pk-1")
            self.assertEqual(result["id"], "shared-cache-item-1")

    def test_multi_client_shared_cache_queries(self):
        """Client2 uses cached routing map populated by client1 for queries."""
        with CosmosClient(self.host, self.master_key) as client2:
            container2 = client2.get_database_client(self.TEST_DATABASE_ID).get_container_client(
                self.TEST_CONTAINER_ID)

            # Populate the routing-map cache deterministically (mirror the async
            # sibling test). Asserting on incidental population from a
            # particular query path is fragile.
            self._populate_cache(self.client1, self.container)

            cache = self._get_cache_dict(self.client1)
            self.assertTrue(len(cache) > 0, "Cache should be populated after routing-map fetch")

            # Client2 query should use the cached routing map
            results = list(container2.query_items(
                "SELECT * FROM c WHERE c.pk = 'pk-0'",
                enable_cross_partition_query=True
            ))
            self.assertTrue(len(results) > 0)

    def test_clear_cache_triggers_repopulation(self):
        """The next routing map lookup repopulates the cleared cache."""
        original = self._populate_cache(self.client1, self.container)
        cache = self._get_cache_dict(self.client1)
        self.assertIn(original, cache.values())

        # Clear cache
        provider = self._get_routing_provider(self.client1)
        provider.clear_cache()

        self.assertFalse(cache)
        result = self.container.read_item("shared-cache-item-0", partition_key="pk-0")
        self.assertEqual(result["id"], "shared-cache-item-0")
        refreshed = self._populate_cache(self.client1, self.container)
        self.assertIsNot(refreshed, original)
        self.assertIn(refreshed, cache.values())

    def test_clear_cache_propagates_to_shared_clients(self):
        """clear_cache() clears the shared dict in place, preserving identity across clients."""
        with CosmosClient(self.host, self.master_key) as client2:
            container2 = client2.get_database_client(self.TEST_DATABASE_ID).get_container_client(
                self.TEST_CONTAINER_ID)

            self._populate_cache(self.client1, self.container)
            old_cache = self._get_cache_dict(self.client1)
            self.assertTrue(len(old_cache) > 0)

            # Clear via client1
            self._get_routing_provider(self.client1).clear_cache()

            # Both clients still reference the same (now empty) shared dict
            # because clear_cache uses .clear() to preserve references
            cache1 = self._get_cache_dict(self.client1)
            cache2 = self._get_cache_dict(client2)
            self.assertIs(cache1, cache2, "Both clients should reference the same dict after clear_cache")
            self.assertEqual(len(cache1), 0)

            result = container2.read_item("shared-cache-item-2", partition_key="pk-2")
            self.assertEqual(result["id"], "shared-cache-item-2")
            refreshed = self._populate_cache(client2, container2)
            self.assertIn(refreshed, cache1.values())
            self.assertIs(self._populate_cache(self.client1, self.container), refreshed)

    def test_different_endpoints_isolated_with_emulator(self):
        """Emulator client cache is isolated from a different endpoint."""
        # Create a dummy provider for a different endpoint
        class DummyClient:
            url_connection = "https://other-account.documents.azure.com:443/"

        dummy_cache = PartitionKeyRangeCache(DummyClient())
        self.addCleanup(dummy_cache.release)
        dummy_cache._collection_routing_map_by_item["dummy-coll"] = "dummy-data"

        # Populate emulator cache
        self.container.read_item("shared-cache-item-0", partition_key="pk-0")
        emulator_cache = self._get_cache_dict(self.client1)

        # Verify isolation
        self.assertNotIn("dummy-coll", emulator_cache)
        self.assertIn("dummy-coll", dummy_cache._collection_routing_map_by_item)

    def test_pkrange_survives_full_crud_lifecycle(self):
        """All CRUD operations work correctly with PKRange-based routing maps."""
        crud_id = f"crud-{uuid.uuid4()}"
        self.addCleanup(_delete_item_if_present, self.container, crud_id, "crud-pk")
        original = self._populate_cache(self.client1, self.container)

        # Create
        item = self.container.create_item({"id": crud_id, "pk": "crud-pk", "data": "test"})
        self.assertEqual(item["id"], crud_id)

        # Read
        read = self.container.read_item(crud_id, partition_key="crud-pk")
        self.assertEqual(read["data"], "test")

        # Replace
        read["data"] = "updated"
        replaced = self.container.replace_item(crud_id, read)
        self.assertEqual(replaced["data"], "updated")

        # Query
        results = list(self.container.query_items(
            f"SELECT * FROM c WHERE c.id = '{crud_id}'",
            enable_cross_partition_query=True
        ))
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]["data"], "updated")

        # Upsert
        read["data"] = "upserted"
        upserted = self.container.upsert_item(read)
        self.assertEqual(upserted["data"], "upserted")

        # Delete
        self.container.delete_item(crud_id, partition_key="crud-pk")
        with self.assertRaises(Exception):
            self.container.read_item(crud_id, partition_key="crud-pk")

        # Verify cache still has PKRange-based routing map
        cache = self._get_cache_dict(self.client1)
        self.assertIn(original, cache.values())

    def test_pkrange_in_change_feed(self):
        """Change feed operations work with PKRange-based routing maps."""
        # Insert a new item for change feed
        cf_id = f"cf-{uuid.uuid4()}"
        self.addCleanup(_delete_item_if_present, self.container, cf_id, "cf-pk")
        self.container.create_item({"id": cf_id, "pk": "cf-pk", "data": "change-feed-test"})

        # Read change feed from beginning
        results = list(self.container.query_items_change_feed(
            start_time="Beginning",
            partition_key="cf-pk"
        ))
        self.assertIn(cf_id, [item["id"] for item in results])

        all_ids = []
        for feed_range in self.container.read_feed_ranges():
            changes = self.container.query_items_change_feed(start_time="Beginning", feed_range=feed_range)
            all_ids.extend(item["id"] for item in changes)
        self.assertIn(cf_id, all_ids)


@pytest.mark.cosmosEmulator
@pytest.mark.parametrize("setup_fails", [False, True])
def test_fixture_cleanup_deletes_items_and_preserves_other_client_cache(monkeypatch, setup_fails):
    # A made-up endpoint keeps this test away from the cache that other tests use.
    endpoint = f"https://shared-cache-test-{uuid.uuid4()}.documents.azure.com:443/"

    class DummyClient:
        url_connection = endpoint

    client = MagicMock()
    container = client.get_database_client.return_value.get_container_client.return_value
    if setup_fails:
        container.upsert_item.side_effect = [None] * 4 + [RuntimeError("write failed")]
    monkeypatch.setattr(sys.modules[__name__], "CosmosClient", MagicMock(return_value=client))
    monkeypatch.setattr(TestSharedCacheIntegration, "host", endpoint)
    for name in ("client1", "db", "container"):
        monkeypatch.setattr(TestSharedCacheIntegration, name, None, raising=False)
    monkeypatch.setattr(TestSharedCacheIntegration, "test_clear_cache_triggers_repopulation", lambda self: None)

    provider = PartitionKeyRangeCache(DummyClient())
    try:
        cache = provider._collection_routing_map_by_item
        cache["surviving-client"] = "routing-map"
        result = unittest.TestResult()

        unittest.TestSuite([TestSharedCacheIntegration("test_clear_cache_triggers_repopulation")]).run(result)

        assert len(result.errors) == int(setup_fails)
        assert container.delete_item.call_count == (5 if setup_fails else 20)
        client.__exit__.assert_called_once()
        # If the fixture had removed this endpoint's shared cache, clearing it here
        # would no longer reach the dict this provider holds.
        provider.clear_cache()
        assert not cache, "Fixture cleanup must keep other clients' shared cache registered"
    finally:
        provider.release()


if __name__ == "__main__":
    unittest.main()
