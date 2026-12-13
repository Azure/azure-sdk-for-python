# -*- coding: utf-8 -*-
# The MIT License (MIT)
# Copyright (c) Microsoft Corporation. All rights reserved.
"""Sync read_items multi-partition test that exercises query_items.

The test creates a multi-partition container, checks item distribution with a
query per feed range, then calls ``read_items`` and checks that every item comes back.
"""

import unittest
import uuid

import pytest

import azure.cosmos.exceptions as exceptions
from azure.cosmos import PartitionKey
from config.clients import create_data_client, create_setup_client


@pytest.mark.cosmosEmulator
@pytest.mark.cosmosAADLong
class TestReadItems(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.TEST_DATABASE_ID = "query_items_read_items_" + uuid.uuid4().hex
        # key-auth client for control-plane operations, and a separate data-plane client.
        cls.key_client = create_setup_client()
        cls.client = create_data_client()
        cls.key_database = cls.key_client.create_database(cls.TEST_DATABASE_ID)
        cls.database = cls.client.get_database_client(cls.TEST_DATABASE_ID)

    @classmethod
    def tearDownClass(cls):
        try:
            cls.key_client.delete_database(cls.TEST_DATABASE_ID)
        finally:
            cls.client.close()
            cls.key_client.close()

    def test_read_items_multiple_physical_partitions_and_headers(self):
        """Tests read_items on a container with multiple physical partitions and verifies the response headers."""
        container_id = 'multi_partition_container_' + str(uuid.uuid4())
        # Create a container with high throughput to force multiple physical partitions
        # control-plane container creation
        self.key_database.create_container(
            id=container_id,
            partition_key=PartitionKey(path="/pk"),
            offer_throughput=11000
        )
        multi_partition_container = self.database.get_container_client(container_id)
        try:
            # 1. Verify that we have more than one physical partition
            pk_ranges = list(multi_partition_container.read_feed_ranges())
            self.assertGreater(len(pk_ranges), 1, "Container should have multiple physical partitions.")

            # 2. Create items across different logical partitions
            items_to_read = []
            all_item_ids = set()
            for i in range(200):
                doc_id = f"item_{i}_{uuid.uuid4()}"
                pk = i % 2
                all_item_ids.add(doc_id)
                multi_partition_container.create_item({'id': doc_id, 'pk': pk, 'data': i})
                items_to_read.append((doc_id, pk))

            # 3. Check item distribution across physical partitions
            partition_item_map = {}
            for pk_range_id, pk_range in enumerate(pk_ranges):
                # Query items within this specific physical partition
                items_in_partition = list(multi_partition_container.query_items(
                    "SELECT c.id FROM c",
                    feed_range=pk_range
                ))
                if items_in_partition:
                    partition_item_map[pk_range_id] = {item['id'] for item in items_in_partition}

            # Assert that items were created on more than one physical partition
            self.assertGreater(len(partition_item_map), 1,
                               "Items were not distributed across multiple physical partitions.")

            # 4. Read every item in one call
            read_items_result = multi_partition_container.read_items(items=items_to_read)

            # 5. Verify the results and the response headers
            self.assertEqual(len(read_items_result), len(items_to_read))
            self.assertSetEqual({item['id'] for item in read_items_result}, all_item_ids)
            headers = read_items_result.get_response_headers()
            self.assertIn('x-ms-request-charge', headers)
            self.assertGreater(float(headers['x-ms-request-charge']), 0)

        finally:
            try:
                self.key_database.delete_container(container_id)  # control-plane
            except exceptions.CosmosHttpResponseError as e:
                if e.status_code != 404:
                    raise


if __name__ == '__main__':
    unittest.main()
