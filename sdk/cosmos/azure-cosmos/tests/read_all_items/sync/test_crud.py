# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Sync ``test_query_iterable_functionality`` test against a
live account.

The test creates its own container in the session database and deletes it
afterwards.

Run with::

    pytest tests/read_all_items/sync/test_crud.py -v
"""
import unittest
import uuid

import pytest

from azure.cosmos import PartitionKey, exceptions
from config.clients import create_data_client, create_setup_client
from config.resources import wait_for_container_aad
from config.settings import TestSettings


@pytest.mark.cosmosCircuitBreaker
@pytest.mark.cosmosLong
@pytest.mark.cosmosAADCircuitBreaker
class TestCRUDOperations(unittest.TestCase):

    def setUp(self) -> None:
        # Key client owns the container; the data client (Microsoft Entra ID
        # when configured) does item work.
        self.key_client = create_setup_client(timeout=30)
        self.addCleanup(self.key_client.close)
        self.client = create_data_client(timeout=30)
        self.addCleanup(self.client.close)
        self._db_id = TestSettings.TEST_DATABASE_ID
        self._container_id = "query-iterable-container-" + uuid.uuid4().hex[:8]
        key_database = self.key_client.get_database_client(self._db_id)
        key_database.create_container(
            id=self._container_id,
            partition_key=PartitionKey(path="/pk"),
        )
        self.addCleanup(self._delete_container_if_exists, key_database, self._container_id)
        self.container = self.client.get_database_client(
            self._db_id
        ).get_container_client(self._container_id)
        # read_all_items is a query, so check query permission as well.
        wait_for_container_aad(self._db_id, self._container_id, query=True, read_feed=True)

    @staticmethod
    def _delete_container_if_exists(database, container_id):
        try:
            database.delete_container(container_id)
        except exceptions.CosmosResourceNotFoundError:
            pass

    def test_query_iterable_functionality(self):
        """Enumerating a whole container works item by item and page by page.

        Three items are created, then read back three ways with a page size of
        two: as a flat iterator, as a manually counted loop, and page by page.

        All three must see the same three items in the same order. Paging must
        split them 2 then 1 and then stop cleanly, which proves the page size
        is honoured and the end of the feed is signalled properly rather than
        looping or repeating the last page.

        This runs against a real account because read_all_items takes no
        partition key, so it is a whole-container read served page by page by
        the same iterator. No continuation token is required between pages.
        """
        doc1 = self.container.create_item(body={"id": "doc1", "prop1": "value1", "pk": "pk"}, no_response=False)
        doc2 = self.container.create_item(body={"id": "doc2", "prop1": "value2", "pk": "pk"}, no_response=False)
        doc3 = self.container.create_item(body={"id": "doc3", "prop1": "value3", "pk": "pk"}, no_response=False)
        resources = {
            "coll": self.container,
            "doc1": doc1,
            "doc2": doc2,
            "doc3": doc3,
        }

        results = resources["coll"].read_all_items(max_item_count=2)
        docs = list(iter(results))
        self.assertEqual(3, len(docs))
        self.assertEqual(resources["doc1"]["id"], docs[0]["id"])
        self.assertEqual(resources["doc2"]["id"], docs[1]["id"])
        self.assertEqual(resources["doc3"]["id"], docs[2]["id"])

        results = resources["coll"].read_all_items(max_item_count=2)
        counter = 0
        for doc in iter(results):
            counter += 1
            if counter == 1:
                self.assertEqual(resources["doc1"]["id"], doc["id"])
            elif counter == 2:
                self.assertEqual(resources["doc2"]["id"], doc["id"])
            elif counter == 3:
                self.assertEqual(resources["doc3"]["id"], doc["id"])
        self.assertEqual(counter, 3)

        results = resources["coll"].read_all_items(max_item_count=2)
        page_iter = results.by_page()
        first_block = list(next(page_iter))
        self.assertEqual(2, len(first_block))
        self.assertEqual(resources["doc1"]["id"], first_block[0]["id"])
        self.assertEqual(resources["doc2"]["id"], first_block[1]["id"])
        self.assertEqual(1, len(list(next(page_iter))))
        with self.assertRaises(StopIteration):
            next(page_iter)
