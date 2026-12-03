# The MIT License (MIT)
# Copyright (c) Microsoft Corporation. All rights reserved.
"""Sync ``query_items`` header tests on the Rust path.

Builds its own database + container with a key client and runs the tested operations through
the data client from ``config.clients``.

The test checks the throughput bucket passed to the Rust binding. It cannot
inspect the outgoing HTTP request, so it does not establish that
Gateway V2 sends the header.

Run: ``pytest --noconftest tests/query_items/sync/test_headers.py -v``
"""
import importlib
import unittest
import uuid
from unittest.mock import patch

import pytest

from azure.cosmos import PartitionKey
from config.clients import create_data_client, create_setup_client


request_throughput_bucket_number = 3


@pytest.mark.cosmosEmulator
@pytest.mark.cosmosAADLong
class TestHeaders(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        # The key client provisions, the data
        # client (AAD in the cosmosAAD* lanes) backs data_container.
        cls.key_client = create_setup_client()
        cls.client = create_data_client()
        cls._db_id = "query_headers_" + uuid.uuid4().hex[:8]
        cls._container_id = "c_" + uuid.uuid4().hex[:8]
        cls.database = cls.key_client.create_database(cls._db_id)
        cls.container = cls.database.create_container(
            id=cls._container_id,
            partition_key=PartitionKey(path="/pk"),
        )
        cls.data_database = cls.client.get_database_client(cls._db_id)
        cls.data_container = cls.data_database.get_container_client(cls._container_id)

    @classmethod
    def tearDownClass(cls):
        try:
            cls.key_client.delete_database(cls._db_id)
        except Exception:  # pylint: disable=broad-except
            pass
        cls.client.close()
        cls.key_client.close()

    def test_correlated_activity_id_rust(self):
        query = 'SELECT * from c ORDER BY c._ts'
        binding = importlib.import_module(type(self.client._adapter).__module__)._rust_module
        with patch.object(binding, "fetch_page_with_cursor", wraps=binding.fetch_page_with_cursor) as fetch:
            list(self.data_container.query_items(query=query, partition_key="pk-1"))
        self.assertTrue(fetch.called)
        ids = {call.args[1].settings.correlated_activity_id for call in fetch.call_args_list}
        self.assertEqual(len(ids), 1)
        self.assertIsNotNone(uuid.UUID(ids.pop()))

    def test_container_query_items_throughput_bucket_rust(self):
        """Verify the operation prepares the requested throughput bucket."""
        doc_id = 'MyId' + str(uuid.uuid4())
        document_definition = {'pk': 'pk', 'id': doc_id}
        self.data_container.create_item(body=document_definition)

        query = 'SELECT * from c'
        binding = importlib.import_module(type(self.client._adapter).__module__)._rust_module
        with patch.object(binding, "fetch_page_with_cursor", wraps=binding.fetch_page_with_cursor) as operation:
            list(self.data_container.query_items(
                query=query,
                partition_key='pk',
                throughput_bucket=request_throughput_bucket_number))
        self.assertTrue(operation.called)
        for call in operation.call_args_list:
            self.assertEqual(call.args[1].settings.throughput_bucket, request_throughput_bucket_number)


if __name__ == "__main__":
    unittest.main()
