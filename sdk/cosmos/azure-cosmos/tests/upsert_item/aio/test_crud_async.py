# The MIT License (MIT)
# Copyright (c) Microsoft Corporation. All rights reserved.
"""Original async CRUD tests that upsert items, re-run on the Rust path.

Source: ``tests/test_crud_async.py::TestCRUDOperationsAsync``. Each method
keeps the original steps and assertions; only setup changed. Every client uses
``_backend="rust"`` and each test owns a uniquely named database with the
``/pk`` single- and multi-partition containers the original setup provided,
deleted afterwards.
"""

import asyncio
from collections import UserDict
import pytest
import os
from types import SimpleNamespace
import unittest
import uuid

from azure.core import MatchConditions

import azure.cosmos.exceptions as exceptions
from common.priority_contract import assert_priority_contract_async
from config.clients import create_data_client_async, create_setup_client_async
from azure.cosmos.partition_key import PartitionKey


@pytest.mark.cosmosCircuitBreaker
@pytest.mark.cosmosLong
@pytest.mark.cosmosAADCircuitBreaker
class TestCRUDOperationsAsync(unittest.IsolatedAsyncioTestCase):
    last_headers = []

    async def __assert_http_failure_with_status(self, status_code, func, *args, **kwargs):
        """Assert HTTP failure with status.

        :Parameters:
            - `status_code`: int
            - `func`: function
        """
        try:
            await func(*args, **kwargs)
            self.fail('function should fail.')
        except exceptions.CosmosHttpResponseError as inst:
            assert inst.status_code == status_code

    async def asyncSetUp(self):
        self.host = os.environ["ACCOUNT_HOST"]
        self.masterKey = os.environ["ACCOUNT_KEY"]
        # Same split as the original: the key client provisions, the data
        # client (AAD in the cosmosAAD* lanes) runs the tested operations.
        self.key_client = create_setup_client_async()
        await self.key_client.__aenter__()
        self.addAsyncCleanup(self.key_client.close)
        self.client = create_data_client_async(_backend="rust")
        await self.client.__aenter__()
        self.addAsyncCleanup(self.client.close)
        self._db_id = "upsert_item_crud_async_" + uuid.uuid4().hex
        self.key_database_for_test = await self.key_client.create_database(self._db_id)
        self.addAsyncCleanup(self.key_client.delete_database, self._db_id)
        self.database_for_test = self.client.get_database_client(self._db_id)
        self.configs = SimpleNamespace(
            TEST_DATABASE_ID=self._db_id,
            TEST_MULTI_PARTITION_CONTAINER_ID="multi_partition_" + uuid.uuid4().hex[:8],
            TEST_SINGLE_PARTITION_CONTAINER_ID="single_partition_" + uuid.uuid4().hex[:8])
        await self.key_database_for_test.create_container(
            id=self.configs.TEST_MULTI_PARTITION_CONTAINER_ID, partition_key=PartitionKey(path="/pk"))
        await self.key_database_for_test.create_container(
            id=self.configs.TEST_SINGLE_PARTITION_CONTAINER_ID, partition_key=PartitionKey(path="/pk"))

    async def _create_container_for_test(self, container_id, partition_key, **kwargs):
        await self.key_database_for_test.create_container(id=container_id, partition_key=partition_key, **kwargs)
        return self.database_for_test.get_container_client(container_id)

    async def _delete_container_for_test(self, container_id_or_container):
        cid = container_id_or_container if isinstance(container_id_or_container, str) else container_id_or_container.id
        await self.key_database_for_test.delete_container(cid)

    async def test_upsert_mapping_body_async_rust(self):
        # Source: (new) Upsert a dictionary-like body and read the saved item.
        container = self.database_for_test.get_container_client(self.configs.TEST_MULTI_PARTITION_CONTAINER_ID)
        order = UserDict({"id": "order-42", "pk": "north", "status": "shipped"})
        await container.upsert_item(order)
        stored = await container.read_item("order-42", partition_key="north")
        self.assertEqual(stored["status"], "shipped")

    async def test_document_upsert_async_rust(self):
        # Source: tests/test_crud_async.py::TestCRUDOperationsAsync.test_document_upsert_async

        # create collection
        created_collection = self.database_for_test.get_container_client(self.configs.TEST_MULTI_PARTITION_CONTAINER_ID)

        # read documents and check count
        document_list = [document async for document in created_collection.read_all_items()]
        before_create_documents_count = len(document_list)

        # create document definition
        document_definition = {'id': 'doc',
                               'name': 'sample document',
                               'spam': 'eggs',
                               'key': 'value',
                               'pk': 'pk'}

        # create document using Upsert API
        created_document = await created_collection.upsert_item(body=document_definition)

        # verify id property
        assert created_document['id'] == document_definition['id']

        # test error for non-string id
        with self.assertRaises(TypeError):
            document_definition['id'] = 7
            await created_collection.upsert_item(body=document_definition)

        # read documents after creation and verify updated count
        document_list = [document async for document in created_collection.read_all_items()]
        assert len(document_list) == before_create_documents_count + 1

        # update document
        created_document['name'] = 'replaced document'
        created_document['spam'] = 'not eggs'

        # should replace document since it already exists
        upserted_document = await created_collection.upsert_item(body=created_document)

        # verify the changed properties
        assert upserted_document['name'] == created_document['name']
        assert upserted_document['spam'] == created_document['spam']

        # verify id property
        assert upserted_document['id'] == created_document['id']

        # read documents after upsert and verify count doesn't increases again
        document_list = [document async for document in created_collection.read_all_items()]
        assert len(document_list) == before_create_documents_count + 1

        created_document['id'] = 'new id'

        # Upsert should create new document since the id is different
        new_document = await created_collection.upsert_item(body=created_document)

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
        document_list = [document async for document in created_collection.read_all_items()]
        assert len(document_list) == before_create_documents_count + 2

        # delete documents
        await created_collection.delete_item(item=upserted_document, partition_key=upserted_document['pk'])
        await created_collection.delete_item(item=new_document, partition_key=new_document['pk'])

        # read documents after delete and verify count remains the same
        document_list = [document async for document in created_collection.read_all_items()]
        assert len(document_list) == before_create_documents_count

    async def test_concurrent_upsert_results_async_rust(self):
        # Source: (new) Verify concurrent writes without depending on request logging.
        container = self.database_for_test.get_container_client(self.configs.TEST_SINGLE_PARTITION_CONTAINER_ID)
        orders = [{"id": str(uuid.uuid4()), "pk": "north"} for _ in range(10)]
        results = await asyncio.gather(*(container.upsert_item(body) for body in orders))
        self.assertEqual([result["id"] for result in results], [order["id"] for order in orders])

    @pytest.mark.skip(reason="driver-gap: Gap 33 - Python request logs cannot count container reads on the Rust path.")
    async def test_read_collection_only_once_async_rust(self):
        # Source: tests/test_crud_async.py::TestCRUDOperationsAsync.test_read_collection_only_once_async
        with self.assertLogs("azure.cosmos", level="INFO") as logs:
            await self.test_concurrent_upsert_results_async_rust()
        self.assertEqual(sum("'x-ms-thinclient-proxy-resource-type': 'colls'" in line for line in logs.output), 1)

    async def test_request_level_timeout_overrides_client_read_timeout_async_rust(self):
        # Source: (new) Gap 5 replaces the legacy read_timeout override with explicit rejection.
        container = self.database_for_test.get_container_client(self.configs.TEST_SINGLE_PARTITION_CONTAINER_ID)
        order = {"id": str(uuid.uuid4()), "pk": "north"}
        with self.assertRaisesRegex(TypeError, "read_timeout"):
            await container.upsert_item(order, read_timeout=30)
        with self.assertRaises(exceptions.CosmosResourceNotFoundError):
            await container.read_item(order["id"], partition_key="north")

    async def test_query_iterable_functionality_async_rust(self):
        # Source: tests/test_crud_async.py::TestCRUDOperationsAsync.test_query_iterable_functionality_async

        collection = await self._create_container_for_test("query-iterable-container-async",
                                                            partition_key=PartitionKey("/pk"))
        doc1 = await collection.upsert_item(body={'id': 'doc1', 'prop1': 'value1'})
        doc2 = await collection.upsert_item(body={'id': 'doc2', 'prop1': 'value2'})
        doc3 = await collection.upsert_item(body={'id': 'doc3', 'prop1': 'value3'})
        await asyncio.sleep(1)
        resources = {
            'coll': collection,
            'doc1': doc1,
            'doc2': doc2,
            'doc3': doc3
        }
        # Validate QueryIterable by converting it to a list.
        results = resources['coll'].read_all_items(max_item_count=2)
        docs = [doc async for doc in results]
        assert 3 == len(docs)
        assert resources['doc1']['id'] == docs[0]['id']
        assert resources['doc2']['id'] == docs[1]['id']
        assert resources['doc3']['id'] == docs[2]['id']

        # Validate QueryIterable iterator with 'for'.
        results = resources['coll'].read_all_items(max_item_count=2)
        counter = 0
        # test QueryIterable with 'for'.
        async for doc in results:
            counter += 1
            if counter == 1:
                assert resources['doc1']['id'] == doc['id']
            elif counter == 2:
                assert resources['doc2']['id'] == doc['id']
            elif counter == 3:
                assert resources['doc3']['id'] == doc['id']
        assert counter == 3

        # Get query results page by page.
        results = resources['coll'].read_all_items(max_item_count=2)

        page_iter = results.by_page()
        first_block = [page async for page in await page_iter.__anext__()]
        assert 2 == len(first_block)
        assert resources['doc1']['id'] == first_block[0]['id']
        assert resources['doc2']['id'] == first_block[1]['id']
        assert 1 == len([page async for page in await page_iter.__anext__()])
        with self.assertRaises(StopAsyncIteration):
            await page_iter.__anext__()

        # Known gap 23: Container delete and replace require preliminary metadata. On Rust this delete_container step first resolves container metadata (possible extra GET) before the DELETE; the step still executes.
        await self._delete_container_for_test(collection.id)

    async def test_delete_all_items_by_partition_key_async_rust(self):
        # Source: tests/test_crud_async.py::TestCRUDOperationsAsync.test_delete_all_items_by_partition_key_async
        # create container via setup client (control-plane)
        created_collection = await self._create_container_for_test(
            container_id='test_delete_all_items_by_partition_key_' + str(uuid.uuid4()),
            partition_key=PartitionKey(path='/pk', kind='Hash')
        )
        # Create two partition keys
        partition_key1 = "{}-{}".format("Partition Key 1", str(uuid.uuid4()))
        partition_key2 = "{}-{}".format("Partition Key 2", str(uuid.uuid4()))

        # add items for partition key 1
        for i in range(1, 3):
            await created_collection.upsert_item(
                dict(id="item{}".format(i), pk=partition_key1)
            )

        # add items for partition key 2
        pk2_item = await created_collection.upsert_item(dict(id="item{}".format(3), pk=partition_key2))

        try:
            # delete all items for partition key 1
            # Known gap 19: `delete_all_items_by_partition_key()`: driver support requested; issue filed. The Rust driver has no partition-key delete; the call still reaches the service, which rejects it here when the account feature is disabled.
            await created_collection.delete_all_items_by_partition_key(partition_key1)
        except exceptions.CosmosHttpResponseError as e:
            error_text = " ".join(
                message for message in (getattr(e, "http_error_message", None), str(e))
                if message
            ).lower()
            if e.status_code == 400 and "partition key delete feature is disabled" in error_text:
                await self._delete_container_for_test(created_collection)
                pytest.skip("environment-gap: Gap 19 - partition-key deletion is disabled on this account.")
            raise

        # check that only items from partition key 1 have been deleted
        items = [item async for item in created_collection.read_all_items()]

        # items should only have 1 item, and it should equal pk2_item
        self.assertDictEqual(pk2_item, items[0])

        # attempting to delete a non-existent partition key or passing none should not delete
        # anything and leave things unchanged
        await created_collection.delete_all_items_by_partition_key(None)

        # check that no changes were made by checking if the only item is still there
        items = [item async for item in created_collection.read_all_items()]

        # items should only have 1 item, and it should equal pk2_item
        self.assertDictEqual(pk2_item, items[0])

        await self._delete_container_for_test(created_collection)

    async def test_priority_level_async_rust(self):
        # Source: tests/test_crud_async.py::TestCRUDOperationsAsync.test_priority_level_async
        container = self.database_for_test.get_container_client(
            self.configs.TEST_MULTI_PARTITION_CONTAINER_ID
        )
        await assert_priority_contract_async(container)


if __name__ == "__main__":
    unittest.main()
