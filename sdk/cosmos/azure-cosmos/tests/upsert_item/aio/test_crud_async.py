# The MIT License (MIT)
# Copyright (c) Microsoft Corporation. All rights reserved.
"""Async CRUD tests that upsert items.

Tests use the session database and its shared ``/pk``
multi-partition container; tests that need an empty container create their own.
Tests that use unique item IDs reuse the session's single-partition container.
"""

import asyncio
from collections import UserDict
import pytest
from common.partition_delete import assert_remaining_items_async
import os
import unittest
import uuid

from azure.core import MatchConditions
from azure.cosmos import CosmosRuntime

import azure.cosmos.exceptions as exceptions
from common.priority_contract import assert_priority_contract_async
from config.clients import create_data_client_async, create_setup_client_async
from config.diagnostics import fault_rule_hit_count_async
from config.resources import wait_for_container_aad, wait_for_container_aad_async
from config.settings import TestSettings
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

    @classmethod
    def setUpClass(cls):
        # Session setup checks Microsoft Entra ID access only on the single-partition container.
        wait_for_container_aad(TestSettings.TEST_DATABASE_ID, TestSettings.TEST_MULTI_PARTITION_CONTAINER_ID,
                               query=True, read_feed=True)

    async def asyncSetUp(self):
        self.host = os.environ["ACCOUNT_HOST"]
        self.masterKey = os.environ["ACCOUNT_KEY"]
        # The key client provisions, the data
        # client (which uses Microsoft Entra ID when the tests are set up for it) runs the tested operations.
        self.key_client = create_setup_client_async()
        await self.key_client.__aenter__()
        self.addAsyncCleanup(self.key_client.close)
        self.client = create_data_client_async()
        await self.client.__aenter__()
        self.addAsyncCleanup(self.client.close)
        # Use the session database and its shared /pk multi-partition container.
        self.configs = TestSettings
        self.key_database_for_test = self.key_client.get_database_client(self.configs.TEST_DATABASE_ID)
        self.database_for_test = self.client.get_database_client(self.configs.TEST_DATABASE_ID)

    async def _create_container_for_test(self, container_id, partition_key, **kwargs):
        await self.key_database_for_test.create_container(id=container_id, partition_key=partition_key, **kwargs)
        self.addAsyncCleanup(self._delete_container_if_exists, container_id)
        await wait_for_container_aad_async(self.configs.TEST_DATABASE_ID, container_id, query=True, read_feed=True)
        return self.database_for_test.get_container_client(container_id)

    async def _delete_container_if_exists(self, container_id):
        try:
            await self.key_database_for_test.delete_container(container_id)
        except exceptions.CosmosResourceNotFoundError:
            pass

    @staticmethod
    async def _delete_item_if_exists(container, item_id, partition_key):
        try:
            await container.delete_item(item_id, partition_key=partition_key)
        except exceptions.CosmosResourceNotFoundError:
            pass

    async def _delete_container_for_test(self, container_id_or_container):
        cid = container_id_or_container if isinstance(container_id_or_container, str) else container_id_or_container.id
        await self.key_database_for_test.delete_container(cid)

    async def test_upsert_mapping_body_async(self):
        # Upsert a dictionary-like body and read the saved item.
        container = self.database_for_test.get_container_client(self.configs.TEST_MULTI_PARTITION_CONTAINER_ID)
        order_id = str(uuid.uuid4())
        order = UserDict({"id": order_id, "pk": "north", "status": "shipped"})
        self.addAsyncCleanup(self._delete_item_if_exists, container, order_id, "north")
        await container.upsert_item(order)
        stored = await container.read_item(order_id, partition_key="north")
        self.assertEqual(stored["status"], "shipped")

    async def test_document_upsert_async(self):

        # create collection
        created_collection = self.database_for_test.get_container_client(self.configs.TEST_MULTI_PARTITION_CONTAINER_ID)
        # The shared container outlives this test and other tests write to it. Use a partition
        # only this run writes to, count only that partition, and remove its items even if an
        # assertion fails.
        pk = 'upsert-' + str(uuid.uuid4())
        for item_id in ('doc', 'new id'):
            self.addAsyncCleanup(self._delete_item_if_exists, created_collection, item_id, pk)

        async def count_documents():
            return len([item_id async for item_id in created_collection.query_items(
                "SELECT VALUE c.id FROM c", partition_key=pk)])

        # read documents and check count
        before_create_documents_count = await count_documents()

        # create document definition
        document_definition = {'id': 'doc',
                               'name': 'sample document',
                               'spam': 'eggs',
                               'key': 'value',
                               'pk': pk}

        # create document using Upsert API
        created_document = await created_collection.upsert_item(body=document_definition, no_response=False)

        # verify id property
        assert created_document['id'] == document_definition['id']

        # test error for non-string id
        with self.assertRaises(TypeError):
            document_definition['id'] = 7
            await created_collection.upsert_item(body=document_definition)

        # read documents after creation and verify updated count
        assert await count_documents() == before_create_documents_count + 1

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
        assert await count_documents() == before_create_documents_count + 1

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
        assert await count_documents() == before_create_documents_count + 2

        # delete documents
        await created_collection.delete_item(item=upserted_document, partition_key=upserted_document['pk'])
        await created_collection.delete_item(item=new_document, partition_key=new_document['pk'])

        # read documents after delete and verify count remains the same
        assert await count_documents() == before_create_documents_count

    async def _assert_concurrent_upserts(self, container):
        orders = [{"id": str(uuid.uuid4()), "pk": "north"} for _ in range(10)]
        # Register cleanup before writing, so items from a partly failed run never leak into later tests.
        for order in orders:
            self.addAsyncCleanup(self._delete_if_present, order)
        # Let every write settle before failing, so cleanup cannot race a write still in flight.
        results = await asyncio.gather(
            *(container.upsert_item(body, no_response=False) for body in orders), return_exceptions=True)
        for result in results:
            if isinstance(result, BaseException):
                raise result
        self.assertEqual([result["id"] for result in results], [order["id"] for order in orders])

    async def _delete_if_present(self, order):
        try:
            await self.shared_container.delete_item(order["id"], order["pk"])
        except exceptions.CosmosResourceNotFoundError:
            pass

    @property
    def shared_container(self):
        return self.client.get_database_client(TestSettings.TEST_DATABASE_ID).get_container_client(
            TestSettings.TEST_SINGLE_PARTITION_CONTAINER_ID)

    async def test_concurrent_upsert_results_async(self):
        await self._assert_concurrent_upserts(self.shared_container)

    async def test_read_collection_only_once_async(self):
        name = TestSettings.TEST_SINGLE_PARTITION_CONTAINER_ID
        rule = {"id": "lookup", "operation_type": "MetadataReadContainer", "container_id": name, "delay_ms": 50}
        async with create_data_client_async(runtime=await CosmosRuntime.create_async(), _fault_injection_rules=[rule]) as client:
            container = client.get_database_client(TestSettings.TEST_DATABASE_ID).get_container_client(name)
            await self._assert_concurrent_upserts(container)
            self.assertEqual(await fault_rule_hit_count_async(client, "lookup"), 1)

    async def test_request_level_timeout_overrides_client_read_timeout_async(self):
        # `read_timeout` is rejected even when set to None.
        container = self.shared_container
        order = {"id": str(uuid.uuid4()), "pk": "north"}
        with self.assertRaisesRegex(TypeError, "read_timeout"):
            await container.upsert_item(order, read_timeout=30)
        with self.assertRaises(exceptions.CosmosResourceNotFoundError):
            await container.read_item(order["id"], partition_key="north")

    async def test_query_iterable_functionality_async(self):

        collection = await self._create_container_for_test("query-iterable-container-async-" + uuid.uuid4().hex[:8],
                                                            partition_key=PartitionKey("/pk"))
        doc1 = await collection.upsert_item(body={'id': 'doc1', 'prop1': 'value1'}, no_response=False)
        doc2 = await collection.upsert_item(body={'id': 'doc2', 'prop1': 'value2'}, no_response=False)
        doc3 = await collection.upsert_item(body={'id': 'doc3', 'prop1': 'value3'}, no_response=False)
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

        # Container delete and replace require preliminary metadata. The delete_container step first reads the container metadata (possibly an extra GET) before the DELETE.
        await self._delete_container_for_test(collection.id)

    async def test_delete_all_items_by_partition_key_async(self):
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
        # Reuse an ID from partition key 1, so the delete must match on the partition key and not the ID.
        pk2_item = await created_collection.upsert_item(dict(id="item1", pk=partition_key2), no_response=False)

        try:
            # delete all items for partition key 1
            assert await created_collection.delete_all_items_by_partition_key(partition_key1) == {}
        except exceptions.CosmosHttpResponseError as e:
            error_text = " ".join(
                message for message in (getattr(e, "http_error_message", None), str(e))
                if message
            ).lower()
            if e.status_code == 400 and "partition key delete feature is disabled" in error_text:
                await self._delete_container_for_test(created_collection)
                pytest.skip("environment-gap: partition-key deletion is disabled on this account.")
            raise

        await assert_remaining_items_async(created_collection.read_all_items, [pk2_item])

        # attempting to delete a non-existent partition key or passing none should not delete
        # anything and leave things unchanged
        await created_collection.delete_all_items_by_partition_key(None)

        # check that no changes were made by checking if the only item is still there
        items = [item async for item in created_collection.read_all_items()]

        # items should only have 1 item, and it should equal pk2_item
        self.assertEqual([pk2_item], items)

        await self._delete_container_for_test(created_collection)

    async def test_priority_level_async(self):
        container = self.database_for_test.get_container_client(
            self.configs.TEST_MULTI_PARTITION_CONTAINER_ID
        )
        await assert_priority_contract_async(container)


if __name__ == "__main__":
    unittest.main()
