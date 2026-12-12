# The MIT License (MIT)
# Copyright (c) Microsoft Corporation. All rights reserved.
"""Verify cross-client queries and CRUD results using a test-owned container."""

import os
import unittest
import uuid

import pytest

from config import settings
from azure.cosmos import CosmosClient, PartitionKey


@pytest.mark.cosmosEmulator
class TestSharedCacheIntegration(unittest.TestCase):
    """Integration tests requiring the Cosmos emulator."""

    host = os.environ.get("ACCOUNT_HOST", settings.TestSettings.host)
    master_key = os.environ.get("ACCOUNT_KEY", settings.TestSettings.masterKey)

    @classmethod
    def setUpClass(cls):
        cls.client1 = CosmosClient(cls.host, cls.master_key)
        cls.TEST_DATABASE_ID = "query_shared_cache_" + uuid.uuid4().hex
        cls.db = cls.client1.create_database(cls.TEST_DATABASE_ID)
        cls.container = cls.db.create_container(
            id="MultiPartitionTestContainer-" + str(uuid.uuid4()),
            partition_key=PartitionKey(path="/pk"),
            offer_throughput=settings.TestSettings.THROUGHPUT_FOR_5_PARTITIONS,
        )
        cls.TEST_CONTAINER_ID = cls.container.id
        # Seed data
        for i in range(20):
            cls.container.upsert_item({"id": f"shared-cache-item-{i}", "pk": f"pk-{i % 5}", "value": i})

    @classmethod
    def tearDownClass(cls):
        try:
            cls.client1.delete_database(cls.TEST_DATABASE_ID)
        except Exception:  # pylint: disable=broad-except
            pass
        cls.client1.close()

    def test_second_client_reads_seeded_items(self):
        """A second client can query items written by the first."""
        with CosmosClient(self.host, self.master_key) as client2:
            container2 = client2.get_database_client(self.TEST_DATABASE_ID).get_container_client(
                self.TEST_CONTAINER_ID)

            results = list(container2.query_items(
                "SELECT * FROM c WHERE c.pk = 'pk-0'",
                enable_cross_partition_query=True
            ))
            self.assertTrue(len(results) > 0)

    def test_query_reflects_crud_results(self):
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
        with self.assertRaises(Exception):
            self.container.read_item(crud_id, partition_key="crud-pk")
