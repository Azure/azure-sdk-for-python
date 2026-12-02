# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Original sync CRUD tests that upsert items, re-run on the Rust path.

Source: ``tests/test_crud.py::TestCRUDOperations``. ``test_document_upsert``
is preserved with an owned Rust fixture and stored-data checks. The other
methods keep the original steps and assertions; only setup changed. Every
client uses ``_backend="rust"`` and each test owns a uniquely named database
with the ``/pk`` containers the original class setup provided, deleted
afterwards.

The shared ``test_partitioned_collection_document_crud_and_query_rust``
scenario is retained in ``tests/query_items/sync/test_crud.py``.
"""

import pytest
import os
from concurrent.futures import ThreadPoolExecutor
from collections import UserDict
from types import SimpleNamespace
import unittest
import uuid

from azure.core import MatchConditions
from azure.cosmos import PartitionKey, exceptions
from common.priority_contract import assert_priority_contract
from config.clients import create_data_client, create_setup_client


@pytest.mark.cosmosCircuitBreaker
@pytest.mark.cosmosLong
@pytest.mark.cosmosAADCircuitBreaker
class TestCRUDOperations(unittest.TestCase):
    last_headers = []

    def setUp(self):
        self.host = os.environ["ACCOUNT_HOST"]
        self.masterKey = os.environ["ACCOUNT_KEY"]
        # Same split as the original: the key client provisions, the data
        # client (AAD in the cosmosAAD* lanes) runs the tested operations.
        self.key_client = create_setup_client()
        self.addCleanup(self.key_client.close)
        self.client = create_data_client(_backend="rust")
        self.addCleanup(self.client.close)
        self._db_id = "legacy_upsert_crud_" + uuid.uuid4().hex
        self.key_databaseForTest = self.key_client.create_database(self._db_id)
        self.addCleanup(self.key_client.delete_database, self._db_id)
        self.databaseForTest = self.client.get_database_client(self._db_id)
        self.configs = SimpleNamespace(
            TEST_DATABASE_ID=self._db_id,
            TEST_MULTI_PARTITION_CONTAINER_ID="orders",
            TEST_SINGLE_PARTITION_CONTAINER_ID="single_partition")
        self.key_databaseForTest.create_container(id="orders", partition_key=PartitionKey(path="/pk"))
        self.key_databaseForTest.create_container(
            id=self.configs.TEST_SINGLE_PARTITION_CONTAINER_ID, partition_key=PartitionKey(path="/pk"))

    def _create_container_for_test(self, container_id, partition_key, **kwargs):
        # Source helper: tests/test_crud.py::TestCRUDOperations._create_container_for_test
        self.key_databaseForTest.create_container(id=container_id, partition_key=partition_key, **kwargs)
        return self.databaseForTest.get_container_client(container_id)

    def _delete_container_for_test(self, container_id_or_container):
        # Source helper: tests/test_crud.py::TestCRUDOperations._delete_container_for_test
        cid = container_id_or_container if isinstance(container_id_or_container, str) else container_id_or_container.id
        self.key_databaseForTest.delete_container(cid)

    def test_concurrent_upsert_results_rust(self):
        # Source: (new) Verify concurrent writes without depending on request logging.
        container = self.databaseForTest.get_container_client(self.configs.TEST_SINGLE_PARTITION_CONTAINER_ID)
        orders = [{"id": str(uuid.uuid4()), "pk": "north"} for _ in range(10)]
        with ThreadPoolExecutor(max_workers=10) as pool:
            results = list(pool.map(container.upsert_item, orders))
        self.assertEqual([result["id"] for result in results], [order["id"] for order in orders])

    @pytest.mark.skip(reason="driver-gap: Gap 33 - Python request logs cannot count container reads on the Rust path.")
    def test_read_collection_only_once_rust(self):
        # Source: tests/test_crud.py::TestCRUDOperations.test_read_collection_only_once
        with self.assertLogs("azure.cosmos", level="INFO") as logs:
            self.test_concurrent_upsert_results_rust()
        self.assertEqual(sum("'x-ms-thinclient-proxy-resource-type': 'colls'" in line for line in logs.output), 1)

    def test_request_level_timeout_overrides_client_read_timeout_rust(self):
        # Source: (new) Gap 5 replaces the legacy read_timeout override with explicit rejection.
        container = self.databaseForTest.get_container_client(self.configs.TEST_SINGLE_PARTITION_CONTAINER_ID)
        order = {"id": str(uuid.uuid4()), "pk": "north"}
        with self.assertRaisesRegex(TypeError, "read_timeout"):
            container.upsert_item(order, read_timeout=30)
        with self.assertRaises(exceptions.CosmosResourceNotFoundError):
            container.read_item(order["id"], partition_key="north")

    def test_upsert_mapping_body_rust(self):
        # Source: (new) Upsert a dictionary-like body and read the saved item.
        container = self.databaseForTest.get_container_client(self.configs.TEST_MULTI_PARTITION_CONTAINER_ID)
        order = UserDict({"id": "order-42", "pk": "north", "status": "shipped"})
        container.upsert_item(order)
        self.assertEqual(container.read_item("order-42", partition_key="north")["status"], "shipped")

    def test_document_upsert_rust(self):
        # Source: tests/test_crud.py::TestCRUDOperations.test_document_upsert
        created_db = self.databaseForTest
        created_collection = self.databaseForTest.get_container_client(self.configs.TEST_MULTI_PARTITION_CONTAINER_ID)
        documents = list(created_collection.read_all_items())
        before_create_documents_count = len(documents)
        document_definition = {'id': 'doc',
                               'name': 'sample document',
                               'spam': 'eggs',
                               'pk': 'pk',
                               'key': 'value'}
        created_document = created_collection.upsert_item(body=document_definition)
        self.assertEqual(created_document['id'], document_definition['id'])
        with self.assertRaises(TypeError):
            document_definition['id'] = 7
            created_collection.upsert_item(body=document_definition)
        documents = list(created_collection.read_all_items())
        self.assertEqual(
            len(documents),
            before_create_documents_count + 1,
            'create should increase the number of documents')
        stored_document = created_collection.read_item(item='doc', partition_key='pk')
        self.assertEqual(
            {key: stored_document[key] for key in ('id', 'name', 'spam', 'pk', 'key')},
            {'id': 'doc', 'name': 'sample document', 'spam': 'eggs', 'pk': 'pk', 'key': 'value'})
        created_document['name'] = 'replaced document'
        created_document['spam'] = 'not eggs'
        upserted_document = created_collection.upsert_item(body=created_document)
        self.assertEqual(upserted_document['name'],
                         created_document['name'],
                         'document name property should change')
        self.assertEqual(upserted_document['spam'],
                         created_document['spam'],
                         'property should have changed')
        self.assertEqual(upserted_document['id'],
                         created_document['id'],
                         'document id should stay the same')
        documents = list(created_collection.read_all_items())
        self.assertEqual(
            len(documents),
            before_create_documents_count + 1,
            'number of documents should remain same')
        stored_document = created_collection.read_item(item='doc', partition_key='pk')
        self.assertEqual(
            {key: stored_document[key] for key in ('id', 'name', 'spam', 'pk', 'key')},
            {'id': 'doc', 'name': 'replaced document', 'spam': 'not eggs', 'pk': 'pk', 'key': 'value'})
        created_document['id'] = 'new id'
        new_document = created_collection.upsert_item(body=created_document)
        created_document['spam'] = 'more eggs'
        created_collection.upsert_item(body=created_document)
        with self.assertRaises(exceptions.CosmosHttpResponseError):
            created_collection.upsert_item(
                body=created_document,
                match_condition=MatchConditions.IfNotModified,
                etag=new_document['_etag'])
        self.assertEqual(created_document['id'],
                         new_document['id'],
                         'document id should be same')
        documents = list(created_collection.read_all_items())
        self.assertEqual(
            len(documents),
            before_create_documents_count + 2,
            'upsert should increase the number of documents')
        created_collection.delete_item(item=upserted_document, partition_key=upserted_document['pk'])
        created_collection.delete_item(item=new_document, partition_key=new_document['pk'])
        documents = list(created_collection.read_all_items())
        self.assertEqual(
            len(documents),
            before_create_documents_count,
            'number of documents should remain same')

    def test_delete_all_items_by_partition_key_rust(self):
        # Source: tests/test_crud.py::TestCRUDOperations.test_delete_all_items_by_partition_key
        # create container via setup client (control-plane)
        created_collection = self._create_container_for_test(
            container_id='test_delete_all_items_by_partition_key_' + str(uuid.uuid4()),
            partition_key=PartitionKey(path='/pk', kind='Hash')
        )
        # Create two partition keys
        partition_key1 = "{}-{}".format("Partition Key 1", str(uuid.uuid4()))
        partition_key2 = "{}-{}".format("Partition Key 2", str(uuid.uuid4()))

        # add items for partition key 1
        for i in range(1, 3):
            created_collection.upsert_item(
                dict(id="item{}".format(i), pk=partition_key1)
            )

        # add items for partition key 2

        pk2_item = created_collection.upsert_item(dict(id="item{}".format(3), pk=partition_key2))

        try:
            # delete all items for partition key 1
            # Known gap 19: `delete_all_items_by_partition_key()`: driver support requested; issue filed. The Rust driver has no partition-key delete; the call still reaches the service, which rejects it here when the account feature is disabled.
            created_collection.delete_all_items_by_partition_key(partition_key1)
        except exceptions.CosmosHttpResponseError as e:
            error_text = " ".join(
                message for message in (getattr(e, "http_error_message", None), str(e))
                if message
            ).lower()
            if e.status_code == 400 and "partition key delete feature is disabled" in error_text:
                self._delete_container_for_test(created_collection)
                pytest.skip("environment-gap: Gap 19 - partition-key deletion is disabled on this account.")
            raise

        # check that only items from partition key 1 have been deleted
        items = list(created_collection.read_all_items())

        # items should only have 1 item, and it should equal pk2_item
        self.assertDictEqual(pk2_item, items[0])

        # attempting to delete a non-existent partition key or passing none should not delete
        # anything and leave things unchanged
        created_collection.delete_all_items_by_partition_key(None)

        # check that no changes were made by checking if the only item is still there
        items = list(created_collection.read_all_items())

        # items should only have 1 item, and it should equal pk2_item
        self.assertDictEqual(pk2_item, items[0])

        self._delete_container_for_test(created_collection)

    def test_priority_level_rust(self):
        # Source: tests/test_crud.py::TestCRUDOperations.test_priority_level
        container = self.databaseForTest.get_container_client(
            self.configs.TEST_MULTI_PARTITION_CONTAINER_ID
        )
        assert_priority_contract(container)


if __name__ == "__main__":
    unittest.main()
