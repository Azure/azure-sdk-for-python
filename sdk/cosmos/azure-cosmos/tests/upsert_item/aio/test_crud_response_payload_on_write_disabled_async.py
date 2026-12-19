# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Async document CRUD tests with write responses disabled that upsert items.

The clients use ``no_response_on_write=True``. Each test
owns a uniquely named database. The multi-partition container mirrors the shared
``TEST_MULTI_PARTITION_CONTAINER_ID`` container (``/pk``, 30000 RU/s).
"""

import unittest
import uuid
from types import SimpleNamespace
from typing import Any, Dict, Optional

import pytest
from common.partition_delete import assert_remaining_items_async
from azure.core import MatchConditions

import azure.cosmos.exceptions as exceptions
from common.priority_contract import assert_priority_contract_async
from azure.cosmos.partition_key import PartitionKey
from config.clients import create_data_client_async, create_setup_client_async


class CosmosResponseHeaderEnvelope:
    def __init__(self):
        self.headers: Optional[Dict[str, Any]] = None

    def capture_response_headers(self, headers: Dict[str, Any], response: Dict[str, Any]):
        self.headers = headers


@pytest.mark.cosmosLong
@pytest.mark.cosmosAADLong
class TestCRUDOperationsAsyncResponsePayloadOnWriteDisabled(unittest.IsolatedAsyncioTestCase):

    async def __assert_http_failure_with_status(self, status_code, func, *args, **kwargs):
        try:
            await func(*args, **kwargs)
            self.fail('function should fail.')
        except exceptions.CosmosHttpResponseError as inst:
            assert inst.status_code == status_code

    async def asyncSetUp(self):
        self.key_client = create_setup_client_async(no_response_on_write=True)
        await self.key_client.__aenter__()
        self.addAsyncCleanup(self.key_client.close)
        self.client = create_data_client_async(no_response_on_write=True)
        await self.client.__aenter__()
        self.addAsyncCleanup(self.client.close)
        self._db_id = "upsert_noresponse_async_" + uuid.uuid4().hex
        self.key_database_for_test = await self.key_client.create_database(self._db_id)
        self.addAsyncCleanup(self._delete_database)
        self.database_for_test = self.client.get_database_client(self._db_id)
        self.multi_partition_container_id = "multi_partition_" + uuid.uuid4().hex[:8]
        await self.key_database_for_test.create_container(
            id=self.multi_partition_container_id,
            partition_key=PartitionKey(path="/pk", kind="Hash"),
            offer_throughput=30000,
        )
        self.configs = SimpleNamespace(TEST_MULTI_PARTITION_CONTAINER_ID=self.multi_partition_container_id)

    async def _delete_database(self):
        try:
            await self.key_client.delete_database(self._db_id)
        except exceptions.CosmosResourceNotFoundError:
            pass

    async def test_document_upsert_async(self):

        # create collection
        created_collection = self.database_for_test.get_container_client(self.multi_partition_container_id)

        # read documents and check count
        document_list = [document async for document in created_collection.query_items("SELECT * FROM c")]
        before_create_documents_count = len(document_list)

        # create document definition
        document_definition = {'id': 'doc',
                               'name': 'sample document',
                               'spam': 'eggs',
                               'key': 'value',
                               'pk': 'pk'}

        # create document using Upsert API
        created_document = await created_collection.upsert_item(body=document_definition)
        self.assertDictEqual(created_document, {})
        created_document = await created_collection.upsert_item(body=document_definition, no_response=True)
        self.assertDictEqual(created_document, {})
        created_document = await created_collection.upsert_item(body=document_definition, no_response=False)
        assert created_document is not None

        # verify id property
        assert created_document['id'] == document_definition['id']

        # test error for non-string id
        with self.assertRaises(TypeError):
            document_definition['id'] = 7
            await created_collection.upsert_item(body=document_definition)

        # read documents after creation and verify updated count
        document_list = [document async for document in created_collection.query_items("SELECT * FROM c")]
        assert len(document_list) == before_create_documents_count + 1

        # update document
        created_document['name'] = 'replaced document'
        created_document['spam'] = 'not eggs'

        # should replace document since it already exists
        upserted_document = await created_collection.upsert_item(body=created_document, no_response=False)

        # verify the changed properties
        assert upserted_document['name'] == created_document['name']
        assert upserted_document['spam'] == created_document['spam']

        # verify id property
        assert upserted_document['id'] == created_document['id']

        # read documents after upsert and verify count doesn't increases again
        document_list = [document async for document in created_collection.query_items("SELECT * FROM c")]
        assert len(document_list) == before_create_documents_count + 1

        created_document['id'] = 'new id'

        # Upsert should create new document since the id is different
        new_document = await created_collection.upsert_item(body=created_document, no_response=False)

        # Test modified access conditions
        created_document['spam'] = 'more eggs'
        await created_collection.upsert_item(body=created_document)
        with self.assertRaises(exceptions.CosmosHttpResponseError):
            await created_collection.upsert_item(
                body=created_document,
                match_condition=MatchConditions.IfNotModified,
                etag=new_document['_etag'])

        # verify id property
        assert created_document['id'] == new_document['id']

        # read documents after upsert and verify count increases
        document_list = [document async for document in created_collection.query_items("SELECT * FROM c")]
        assert len(document_list) == before_create_documents_count + 2

        # delete documents
        await created_collection.delete_item(item=upserted_document, partition_key=upserted_document['pk'])
        await created_collection.delete_item(item=new_document, partition_key=new_document['pk'])

        # read documents after delete and verify count is same as original
        document_list = [document async for document in created_collection.query_items("SELECT * FROM c")]
        assert len(document_list) == before_create_documents_count

    async def test_query_iterable_functionality_async(self):

        owned = await self.key_database_for_test.create_container("query-iterable-container-async",
                                                                  PartitionKey(path="/pk"))
        collection = self.database_for_test.get_container_client(owned.id)
        doc1 = await collection.upsert_item(body={'id': 'doc1', 'prop1': 'value1'})
        self.assertDictEqual(doc1, {})
        doc1 = await collection.upsert_item(body={'id': 'doc1', 'prop1': 'value1'}, no_response=True)
        self.assertDictEqual(doc1, {})
        doc1 = await collection.upsert_item(body={'id': 'doc1', 'prop1': 'value1'}, no_response=False)
        assert doc1 is not None
        doc2 = await collection.upsert_item(body={'id': 'doc2', 'prop1': 'value2'}, no_response=False)
        doc3 = await collection.upsert_item(body={'id': 'doc3', 'prop1': 'value3'}, no_response=False)
        expected = sorted(doc["id"] for doc in (doc1, doc2, doc3))
        results = collection.query_items("SELECT * FROM c", max_item_count=2)
        assert sorted([doc["id"] async for doc in results]) == expected

        page_iter = collection.query_items("SELECT * FROM c", max_item_count=2).by_page()
        ids = []
        async for page in page_iter:
            page_ids = [doc["id"] async for doc in page]
            assert len(page_ids) <= 2
            ids.extend(page_ids)
        assert sorted(ids) == expected
        with self.assertRaises(StopAsyncIteration):
            await page_iter.__anext__()

        # Container delete and replace require preliminary metadata. The delete_container step first reads the container metadata (possibly an extra GET) before the DELETE.
        await self.key_database_for_test.delete_container(collection.id)

    async def test_delete_all_items_by_partition_key_async(self):
        key_db = self.key_database_for_test
        data_db = self.database_for_test

        # create container via setup client (control-plane)
        created_collection = await key_db.create_container(
            id='test_delete_all_items_by_partition_key_' + str(uuid.uuid4()),
            partition_key=PartitionKey(path='/pk', kind='Hash')
        )
        data_collection = data_db.get_container_client(created_collection.id)
        # Create two partition keys
        partition_key1 = "{}-{}".format("Partition Key 1", str(uuid.uuid4()))
        partition_key2 = "{}-{}".format("Partition Key 2", str(uuid.uuid4()))

        # add items for partition key 1
        for i in range(1, 3):
            newDoc = await data_collection.upsert_item(
                dict(id="item{}".format(i), pk=partition_key1)
            )
            self.assertDictEqual(newDoc, {})

        # add items for partition key 2
        pk2_item = await data_collection.upsert_item(dict(id="item{}".format(3), pk=partition_key2), no_response=False)

        try:
            # delete all items for partition key 1
            await data_collection.delete_all_items_by_partition_key(partition_key1)
        except exceptions.CosmosHttpResponseError as e:
            error_text = " ".join(
                message for message in (getattr(e, "http_error_message", None), str(e))
                if message
            ).lower()
            if e.status_code == 400 and "partition key delete feature is disabled" in error_text:
                await key_db.delete_container(created_collection.id)
                pytest.skip("environment-gap: partition-key deletion is disabled on this account.")
            raise

        await assert_remaining_items_async(lambda: data_collection.query_items("SELECT * FROM c"), [pk2_item])

        # attempting to delete a non-existent partition key or passing none should not delete
        # anything and leave things unchanged
        await data_collection.delete_all_items_by_partition_key(None)

        # check that no changes were made by checking if the only item is still there
        items = [item async for item in data_collection.query_items("SELECT * FROM c")]

        # items should only have 1 item, and it should equal pk2_item
        self.assertEqual([pk2_item], items)

        await key_db.delete_container(created_collection.id)

    async def test_priority_level_async(self):
        container = self.database_for_test.get_container_client(
            self.configs.TEST_MULTI_PARTITION_CONTAINER_ID
        )
        await assert_priority_contract_async(container)


if __name__ == '__main__':
    unittest.main()
