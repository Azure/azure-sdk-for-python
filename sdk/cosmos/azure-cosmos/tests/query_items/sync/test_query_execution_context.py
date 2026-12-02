# The MIT License (MIT)
# Copyright (c) Microsoft Corporation. All rights reserved.
"""Copied query execution context test against the ``_backend="rust"`` path.

Self-contained: ``setUpClass`` creates an owned database and ``/id`` container
with the original 20 documents and deletes the database in ``tearDownClass``.
The original's key/data client split is kept (key client provisions, data
client reads and queries). The
``setUp`` partition-range sanity check uses public ``read_feed_ranges()``
and the public query pager checks row IDs, page size and exhaustion.
Class and method names match ``tests/test_query_execution_context.py``; no
original test module is imported.

Run with::

    pytest --noconftest tests/query_items/sync/test_query_execution_context.py -v
"""
import unittest
import uuid

import pytest

from config.clients import create_data_client, create_setup_client

from azure.cosmos import CosmosClient
from azure.cosmos.exceptions import CosmosHttpResponseError
from azure.cosmos.partition_key import PartitionKey



@pytest.mark.cosmosEmulator
class TestQueryExecutionContextEndToEnd(unittest.TestCase):
    """Routing Map Functionalities end-to-end Tests.
    """

    created_collection = None
    document_definitions = None
    created_db = None
    key_db = None
    client: CosmosClient = None
    key_client: CosmosClient = None

    @classmethod
    def setUpClass(cls):
        # Key/data client setup: key-auth for control-plane, AAD for data-plane.
        cls.key_client = create_setup_client()
        cls.client = create_data_client(_backend="rust")
        cls.database_id = "legacy_query_exec_context_" + uuid.uuid4().hex[:8]
        cls.key_db = cls.key_client.create_database(cls.database_id)
        print(f"\nOwned query execution context database: {cls.database_id}")
        try:
            cls.created_db = cls.client.get_database_client(cls.database_id)
            container_id = 'query_execution_context_tests_' + str(uuid.uuid4())
            cls.key_db.create_container(
                id=container_id,
                partition_key=PartitionKey(path='/id', kind='Hash')
            )
            cls.created_collection = cls.created_db.get_container_client(container_id)
            cls.document_definitions = []

            # create a document using the document definition
            for i in range(20):
                d = {'id': str(i),
                     'name': 'sample document',
                     'spam': 'eggs' + str(i),
                     'key': 'value'}
                cls.document_definitions.append(d)
            cls.insert_doc(cls.document_definitions)
        except Exception:
            cls.key_client.delete_database(cls.database_id)
            cls.client.close()
            cls.key_client.close()
            raise

    @classmethod
    def tearDownClass(cls):
        try:
            cls.key_client.delete_database(cls.database_id)
            print(f"\nDeleted owned query execution context database: {cls.database_id}")
        except CosmosHttpResponseError:
            pass
        finally:
            cls.client.close()
            cls.key_client.close()

    def setUp(self):
        # sanity check:
        feed_ranges = list(self.created_collection.read_feed_ranges())
        self.assertGreaterEqual(len(feed_ranges), 1)

        # sanity check: read documents after creation
        queried_docs = list(self.created_collection.read_all_items())
        self.assertEqual(
            len(queried_docs),
            len(self.document_definitions),
            'create should increase the number of documents')

    def test_simple_query_default_execution_context_rust(self):
        # pylint: disable-next=line-too-long
        # Source: tests/test_query_execution_context.py::TestQueryExecutionContextEndToEnd.test_simple_query_default_execution_context

        query = {
            'query': 'SELECT * FROM root r WHERE r.id != @id',
            'parameters': [
                {'name': '@id', 'value': '5'}
            ]
        }

        res = self.created_collection.query_items(
            query=query,
            enable_cross_partition_query=True,
            max_item_count=2
        )
        expected = {doc["id"] for doc in self.document_definitions} - {"5"}
        iterator = iter(res)
        self.assertCountEqual([next(iterator)["id"] for _ in expected], expected)
        with self.assertRaises(StopIteration):
            next(iterator)
        ids = []
        pages = res.by_page()
        for page in pages:
            rows = list(page)
            self.assertLessEqual(len(rows), 2)
            ids.extend(row["id"] for row in rows)
        self.assertCountEqual(ids, expected)
        with self.assertRaises(StopIteration):
            next(pages)

    @classmethod
    def insert_doc(cls, document_definitions):
        # create a document using the document definition
        created_docs = []
        for d in document_definitions:
            created_doc = cls.created_collection.create_item(body=d)
            created_docs.append(created_doc)

        return created_docs


if __name__ == "__main__":
    unittest.main()
