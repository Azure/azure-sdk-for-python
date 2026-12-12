# The MIT License (MIT)
# Copyright (c) Microsoft Corporation. All rights reserved.
"""Check that the item is gone and the container's feed ranges are still available."""

import os
import unittest
import uuid

import pytest

from config import settings
from azure.cosmos import CosmosClient, PartitionKey
from azure.cosmos.exceptions import CosmosResourceNotFoundError


def _delete_database_if_present(client, database_id):
    try:
        client.delete_database(database_id)
    except CosmosResourceNotFoundError:
        pass


@pytest.mark.cosmosEmulator
class TestSharedCacheIntegration(unittest.TestCase):
    """Integration tests requiring the Cosmos emulator."""

    host = os.environ.get("ACCOUNT_HOST", settings.TestSettings.host)
    master_key = os.environ.get("ACCOUNT_KEY", settings.TestSettings.masterKey)

    @classmethod
    def setUpClass(cls):
        cls.client1 = CosmosClient(cls.host, cls.master_key)
        cls.addClassCleanup(cls.client1.close)
        cls.TEST_DATABASE_ID = "delete_shared_cache_" + uuid.uuid4().hex
        cls.db = cls.client1.create_database(cls.TEST_DATABASE_ID)
        # The database is removed even if setup fails after this point. The client was
        # registered first, so it closes last.
        cls.addClassCleanup(_delete_database_if_present, cls.client1, cls.TEST_DATABASE_ID)
        cls.container = cls.db.create_container(
            id="MultiPartitionTestContainer-" + str(uuid.uuid4()),
            partition_key=PartitionKey(path="/pk"),
            offer_throughput=settings.TestSettings.THROUGHPUT_FOR_5_PARTITIONS,
        )
        # Seed data
        for i in range(20):
            cls.container.upsert_item({"id": f"shared-cache-item-{i}", "pk": f"pk-{i % 5}", "value": i})

    def test_pkrange_survives_full_crud_lifecycle(self):
        crud_id = f"crud-{uuid.uuid4()}"

        # Create
        item = self.container.create_item({"id": crud_id, "pk": "crud-pk", "data": "test"}, no_response=False)
        self.assertEqual(item["id"], crud_id)

        # Read
        read = self.container.read_item(crud_id, partition_key="crud-pk")
        self.assertEqual(read["data"], "test")

        # Replace
        read["data"] = "updated"
        replaced = self.container.replace_item(crud_id, read, no_response=False)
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
        upserted = self.container.upsert_item(read, no_response=False)
        self.assertEqual(upserted["data"], "upserted")

        # Delete
        self.container.delete_item(crud_id, partition_key="crud-pk")
        with self.assertRaises(CosmosResourceNotFoundError):
            self.container.read_item(crud_id, partition_key="crud-pk")

        self.assertTrue(list(self.container.read_feed_ranges()))
