# The MIT License (MIT)
# Copyright (c) Microsoft Corporation. All rights reserved.

import gc
import threading
import tracemalloc
import unittest
import uuid
from collections.abc import Mapping
from concurrent.futures import ThreadPoolExecutor, as_completed

import pytest
from azure.core.utils import CaseInsensitiveDict

import azure.cosmos.cosmos_client as cosmos_client
import test_config
from azure.cosmos import DatabaseProxy
from azure.cosmos._cosmos_responses import CosmosItemPaged
from azure.cosmos.partition_key import PartitionKey


@pytest.mark.cosmosEmulator
@pytest.mark.cosmosQuery
@pytest.mark.cosmosAADQuery
class TestQueryResponseHeaders(unittest.TestCase):
    """Tests for query response headers functionality."""

    created_db: DatabaseProxy = None
    key_db: DatabaseProxy = None
    client: cosmos_client.CosmosClient = None
    key_client: cosmos_client.CosmosClient = None
    config = test_config.TestConfig
    host = config.host
    masterKey = config.masterKey
    TEST_DATABASE_ID = config.TEST_DATABASE_ID

    @classmethod
    def setUpClass(cls):
        # Key-auth client for control-plane operations (create/delete containers)
        cls.key_client, cls.key_db, cls.client, cls.created_db = (
            test_config.TestConfig.create_test_clients(cls.TEST_DATABASE_ID))

    def _create_container_for_test(self, container_id, partition_key, **kwargs):
        """Create container via key-auth setup client (control-plane), return data-plane proxy."""
        # Container creation is a control-plane operation routed through key_client (key-auth).
        self.key_db.create_container(id=container_id, partition_key=partition_key, **kwargs)
        return self.created_db.get_container_client(container_id)

    def _delete_container_for_test(self, container_id):
        """Delete container via key-auth setup client (control-plane)."""
        self.key_db.delete_container(container_id)


    def test_read_all_items_response_headers(self):
        """read_all_items pagers expose the same headers contract as queries."""
        container_id = "test_headers_readall_" + str(uuid.uuid4())
        created_collection = self._create_container_for_test(container_id, PartitionKey(path="/pk"))
        try:
            for i in range(8):
                created_collection.create_item(body={"pk": "test", "id": f"item_{i}"})

            paged = created_collection.read_all_items(max_item_count=3)
            items = list(paged)
            self.assertEqual(len(items), 8)

            self.assertTrue(
                hasattr(paged, "get_response_headers"),
                "read_all_items pager must expose get_response_headers",
            )
            headers = paged.get_response_headers()
            self.assertIsInstance(headers, CaseInsensitiveDict)
            self.assertIn("x-ms-request-charge", headers)
        finally:
            self._delete_container_for_test(container_id)


if __name__ == "__main__":
    unittest.main()
