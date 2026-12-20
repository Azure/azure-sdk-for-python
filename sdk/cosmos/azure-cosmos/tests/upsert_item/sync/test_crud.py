# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Sync CRUD tests that upsert items.

Tests use the session database and its shared ``/pk``
multi-partition container; tests that need an empty container create their own.
Tests that use unique item IDs reuse the session's single-partition container.
"""

import pytest
from common.partition_delete import assert_remaining_items
import os
from concurrent.futures import ThreadPoolExecutor
from functools import partial
from collections import UserDict
import unittest
import uuid

from azure.core import MatchConditions
from azure.cosmos import CosmosRuntime, PartitionKey, exceptions
from common.priority_contract import assert_priority_contract
from config.clients import create_data_client, create_setup_client
from config.diagnostics import fault_rule_hit_count
from config.resources import wait_for_container_aad
from config.settings import TestSettings


@pytest.mark.cosmosCircuitBreaker
@pytest.mark.cosmosLong
@pytest.mark.cosmosAADCircuitBreaker
class TestCRUDOperations(unittest.TestCase):
    last_headers = []

    @classmethod
    def setUpClass(cls):
        # Session setup checks Microsoft Entra ID access only on the single-partition container.
        wait_for_container_aad(TestSettings.TEST_DATABASE_ID, TestSettings.TEST_MULTI_PARTITION_CONTAINER_ID,
                               query=True, read_feed=True)

    def setUp(self):
        self.host = os.environ["ACCOUNT_HOST"]
        self.masterKey = os.environ["ACCOUNT_KEY"]
        # The key client provisions, the data
        # client (which uses Microsoft Entra ID when the tests are set up for it) runs the tested operations.
        self.key_client = create_setup_client()
        self.addCleanup(self.key_client.close)
        self.client = create_data_client()
        self.addCleanup(self.client.close)
        # Use the session database and its shared /pk multi-partition container.
        self.configs = TestSettings
        self.key_databaseForTest = self.key_client.get_database_client(self.configs.TEST_DATABASE_ID)
        self.databaseForTest = self.client.get_database_client(self.configs.TEST_DATABASE_ID)

    def _create_container_for_test(self, container_id, partition_key, **kwargs):
        self.key_databaseForTest.create_container(id=container_id, partition_key=partition_key, **kwargs)
        self.addCleanup(self._delete_container_if_exists, container_id)
        wait_for_container_aad(self.configs.TEST_DATABASE_ID, container_id, query=True, read_feed=True)
        return self.databaseForTest.get_container_client(container_id)

    def _delete_container_if_exists(self, container_id):
        try:
            self.key_databaseForTest.delete_container(container_id)
        except exceptions.CosmosResourceNotFoundError:
            pass

    def _delete_container_for_test(self, container_id_or_container):
        cid = container_id_or_container if isinstance(container_id_or_container, str) else container_id_or_container.id
        self.key_databaseForTest.delete_container(cid)

    def _assert_concurrent_upserts(self, container):
        orders = [{"id": str(uuid.uuid4()), "pk": "north"} for _ in range(10)]
        # Register cleanup before writing, so items from a partly failed run never leak into later tests.
        for order in orders:
            self.addCleanup(self._delete_if_present, order)
        # The executor waits for every write before re-raising the first failure.
        with ThreadPoolExecutor(max_workers=10) as pool:
            results = list(pool.map(partial(container.upsert_item, no_response=False), orders))
        self.assertEqual([result["id"] for result in results], [order["id"] for order in orders])

    @staticmethod
    def _delete_item_if_exists(container, item_id, partition_key):
        try:
            container.delete_item(item_id, partition_key=partition_key)
        except exceptions.CosmosResourceNotFoundError:
            pass

    def _delete_if_present(self, order):
        try:
            self.shared_container.delete_item(order["id"], order["pk"])
        except exceptions.CosmosResourceNotFoundError:
            pass

    @property
    def shared_container(self):
        return self.client.get_database_client(TestSettings.TEST_DATABASE_ID).get_container_client(
            TestSettings.TEST_SINGLE_PARTITION_CONTAINER_ID)

    def test_concurrent_upsert_results(self):
        self._assert_concurrent_upserts(self.shared_container)

    def test_read_collection_only_once(self):
        name = TestSettings.TEST_SINGLE_PARTITION_CONTAINER_ID
        rule = {"id": "lookup", "operation_type": "MetadataReadContainer", "container_id": name, "delay_ms": 50}
        with create_data_client(runtime=CosmosRuntime.create(), _fault_injection_rules=[rule]) as client:
            container = client.get_database_client(TestSettings.TEST_DATABASE_ID).get_container_client(name)
            self._assert_concurrent_upserts(container)
            self.assertEqual(fault_rule_hit_count(client, "lookup"), 1)

    def test_request_level_timeout_overrides_client_read_timeout(self):
        # `read_timeout` is rejected even when set to None.
        container = self.shared_container
        order = {"id": str(uuid.uuid4()), "pk": "north"}
        with self.assertRaisesRegex(TypeError, "read_timeout"):
            container.upsert_item(order, read_timeout=30)
        with self.assertRaises(exceptions.CosmosResourceNotFoundError):
            container.read_item(order["id"], partition_key="north")

    def test_upsert_mapping_body(self):
        # Upsert a dictionary-like body and read the saved item.
        container = self.databaseForTest.get_container_client(self.configs.TEST_MULTI_PARTITION_CONTAINER_ID)
        order_id = str(uuid.uuid4())
        order = UserDict({"id": order_id, "pk": "north", "status": "shipped"})
        self.addCleanup(self._delete_item_if_exists, container, order_id, "north")
        container.upsert_item(order)
        self.assertEqual(container.read_item(order_id, partition_key="north")["status"], "shipped")

    def test_document_upsert(self):
        created_collection = self.databaseForTest.get_container_client(self.configs.TEST_MULTI_PARTITION_CONTAINER_ID)
        # The shared container outlives this test and other tests write to it. Use a partition
        # only this run writes to, count only that partition, and remove its items even if an
        # assertion fails.
        pk = 'upsert-' + str(uuid.uuid4())
        for item_id in ('doc', 'new id'):
            self.addCleanup(self._delete_item_if_exists, created_collection, item_id, pk)

        def count_documents():
            return len(list(created_collection.query_items("SELECT VALUE c.id FROM c", partition_key=pk)))

        before_create_documents_count = count_documents()
        document_definition = {'id': 'doc',
                               'name': 'sample document',
                               'spam': 'eggs',
                               'pk': pk,
                               'key': 'value'}
        created_document = created_collection.upsert_item(body=document_definition, no_response=False)
        self.assertEqual(created_document['id'], document_definition['id'])
        with self.assertRaises(TypeError):
            document_definition['id'] = 7
            created_collection.upsert_item(body=document_definition)
        self.assertEqual(
            count_documents(),
            before_create_documents_count + 1,
            'create should increase the number of documents')
        stored_document = created_collection.read_item(item='doc', partition_key=pk)
        self.assertEqual(
            {key: stored_document[key] for key in ('id', 'name', 'spam', 'pk', 'key')},
            {'id': 'doc', 'name': 'sample document', 'spam': 'eggs', 'pk': pk, 'key': 'value'})
        created_document['name'] = 'replaced document'
        created_document['spam'] = 'not eggs'
        upserted_document = created_collection.upsert_item(body=created_document, no_response=False)
        self.assertEqual(upserted_document['name'],
                         created_document['name'],
                         'document name property should change')
        self.assertEqual(upserted_document['spam'],
                         created_document['spam'],
                         'property should have changed')
        self.assertEqual(upserted_document['id'],
                         created_document['id'],
                         'document id should stay the same')
        self.assertEqual(
            count_documents(),
            before_create_documents_count + 1,
            'number of documents should remain same')
        stored_document = created_collection.read_item(item='doc', partition_key=pk)
        self.assertEqual(
            {key: stored_document[key] for key in ('id', 'name', 'spam', 'pk', 'key')},
            {'id': 'doc', 'name': 'replaced document', 'spam': 'not eggs', 'pk': pk, 'key': 'value'})
        created_document['id'] = 'new id'
        new_document = created_collection.upsert_item(body=created_document, no_response=False)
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
        self.assertEqual(
            count_documents(),
            before_create_documents_count + 2,
            'upsert should increase the number of documents')
        created_collection.delete_item(item=upserted_document, partition_key=upserted_document['pk'])
        created_collection.delete_item(item=new_document, partition_key=new_document['pk'])
        self.assertEqual(
            count_documents(),
            before_create_documents_count,
            'number of documents should remain same')

    def test_delete_all_items_by_partition_key(self):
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

        # Reuse an ID from partition key 1, so the delete must match on the partition key and not the ID.
        pk2_item = created_collection.upsert_item(dict(id="item1", pk=partition_key2), no_response=False)

        try:
            # delete all items for partition key 1
            assert created_collection.delete_all_items_by_partition_key(partition_key1) == {}
        except exceptions.CosmosHttpResponseError as e:
            error_text = " ".join(
                message for message in (getattr(e, "http_error_message", None), str(e))
                if message
            ).lower()
            if e.status_code == 400 and "partition key delete feature is disabled" in error_text:
                self._delete_container_for_test(created_collection)
                pytest.skip("environment-gap: partition-key deletion is disabled on this account.")
            raise

        assert_remaining_items(lambda: created_collection.query_items("SELECT * FROM c"), [pk2_item])

        # attempting to delete a non-existent partition key or passing none should not delete
        # anything and leave things unchanged
        created_collection.delete_all_items_by_partition_key(None)

        # check that no changes were made by checking if the only item is still there
        items = list(created_collection.query_items("SELECT * FROM c"))

        # items should only have 1 item, and it should equal pk2_item
        self.assertEqual([pk2_item], items)

        self._delete_container_for_test(created_collection)

    def test_priority_level(self):
        container = self.databaseForTest.get_container_client(
            self.configs.TEST_MULTI_PARTITION_CONTAINER_ID
        )
        assert_priority_contract(container)


if __name__ == "__main__":
    unittest.main()
