# The MIT License (MIT)
# Copyright (c) Microsoft Corporation. All rights reserved.

"""Check that item operations and change feed still work, and that the container's feed ranges are still available."""

import unittest
import uuid

import pytest

import test_config
from azure.cosmos import CosmosClient
from azure.cosmos.exceptions import CosmosResourceNotFoundError


@pytest.mark.cosmosEmulator
class TestSharedCacheIntegration(unittest.TestCase):
    """Integration tests requiring the Cosmos emulator."""

    host = test_config.TestConfig.host
    master_key = test_config.TestConfig.masterKey
    TEST_DATABASE_ID = test_config.TestConfig.TEST_DATABASE_ID

    @classmethod
    def setUpClass(cls):
        cls.client1 = CosmosClient(cls.host, cls.master_key)
        cls.db = cls.client1.get_database_client(cls.TEST_DATABASE_ID)
        cls.container = cls.db.get_container_client(test_config.TestConfig.TEST_MULTI_PARTITION_CONTAINER_ID)
        # Seed data
        for i in range(20):
            cls.container.upsert_item({"id": f"shared-cache-item-{i}", "pk": f"pk-{i % 5}", "value": i})

    @classmethod
    def tearDownClass(cls):
        for i in range(20):
            try:
                cls.container.delete_item(f"shared-cache-item-{i}", partition_key=f"pk-{i % 5}")
            except Exception:  # pylint: disable=broad-except
                pass
        cls.client1.close()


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
