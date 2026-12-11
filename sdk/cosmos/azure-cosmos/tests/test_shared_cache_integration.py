# The MIT License (MIT)
# Copyright (c) Microsoft Corporation. All rights reserved.

"""Check that item operations and change feed still work, and that the container's feed ranges are still available."""

import unittest
import uuid

import pytest

import test_config
from azure.cosmos import CosmosClient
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

    @classmethod
    def setUpClass(cls):
        cls.client1 = CosmosClient(cls.host, cls.master_key)
        cls.addClassCleanup(cls.client1.close)
        cls.db = cls.client1.get_database_client(cls.TEST_DATABASE_ID)
        cls.container = cls.db.get_container_client(test_config.TestConfig.TEST_MULTI_PARTITION_CONTAINER_ID)
        # Each delete is registered before its write, so the items are removed even if setup
        # fails partway through. The client was registered first, so it closes last.
        for i in range(20):
            item_id, pk = f"shared-cache-item-{i}", f"pk-{i % 5}"
            cls.addClassCleanup(_delete_item_if_present, cls.container, item_id, pk)
            cls.container.upsert_item({"id": item_id, "pk": pk, "value": i})

    def test_pkrange_survives_full_crud_lifecycle(self):
        crud_id = f"crud-{uuid.uuid4()}"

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
        with self.assertRaises(CosmosResourceNotFoundError):
            self.container.read_item(crud_id, partition_key="crud-pk")

        self.assertTrue(list(self.container.read_feed_ranges()))

    def test_pkrange_in_change_feed(self):
        # Insert a new item for change feed
        cf_id = f"cf-{uuid.uuid4()}"
        self.container.create_item({"id": cf_id, "pk": "cf-pk", "data": "change-feed-test"})

        # Read change feed from beginning
        results = list(self.container.query_items_change_feed(
            start_time="Beginning",
            partition_key="cf-pk"
        ))
        self.assertTrue(len(results) > 0, "Change feed should return results")

        # A container with several partitions is read one feed range at a time.
        all_results = []
        for feed_range in self.container.read_feed_ranges():
            all_results.extend(self.container.query_items_change_feed(
                feed_range=feed_range, start_time="Beginning"))
        self.assertTrue(len(all_results) > 0, "Cross-partition change feed should return results")

        # Clean up
        self.container.delete_item(cf_id, partition_key="cf-pk")


if __name__ == "__main__":
    unittest.main()
