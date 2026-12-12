# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Async ``test_query_iterable_functionality_async`` test against a
live account.

The test creates its own container in the session database and deletes it
afterwards.

Run with::

    pytest tests/read_all_items/aio/test_crud_async.py -v
"""
import unittest
import uuid

import pytest

from azure.cosmos import PartitionKey, exceptions
from config.clients import create_data_client_async, create_setup_client_async
from config.resources import wait_for_container_aad_async
from config.settings import TestSettings


@pytest.mark.cosmosCircuitBreaker
@pytest.mark.cosmosLong
@pytest.mark.cosmosAADCircuitBreaker
class TestCRUDOperationsAsync(unittest.IsolatedAsyncioTestCase):

    async def asyncSetUp(self):
        # Key client owns the container; the data client (Microsoft Entra ID
        # when configured) does item work.
        self.key_client = create_setup_client_async(timeout=30)
        self.addAsyncCleanup(self.key_client.close)
        await self.key_client.__aenter__()
        self.client = create_data_client_async(timeout=30)
        self.addAsyncCleanup(self.client.close)
        await self.client.__aenter__()
        self._db_id = TestSettings.TEST_DATABASE_ID
        self._container_id = "query-iterable-container-async-" + uuid.uuid4().hex[:8]
        key_database = self.key_client.get_database_client(self._db_id)
        await key_database.create_container(
            id=self._container_id,
            partition_key=PartitionKey(path="/pk"),
        )
        self.addAsyncCleanup(self._delete_container_if_exists, key_database, self._container_id)
        self.container = self.client.get_database_client(
            self._db_id
        ).get_container_client(self._container_id)
        # read_all_items is a query, so check query permission as well.
        await wait_for_container_aad_async(self._db_id, self._container_id, query=True, read_feed=True)

    @staticmethod
    async def _delete_container_if_exists(database, container_id):
        try:
            await database.delete_container(container_id)
        except exceptions.CosmosResourceNotFoundError:
            pass

    async def test_query_iterable_functionality_async(self):
        """Enumerating a whole container works item by item and page by page.

        Three items are created, then read back three ways with a page size of
        two: as a flat async iterator, as a manually counted loop, and page by
        page.

        All three must see the same three items in the same order. Paging must
        split them 2 then 1 and then stop cleanly, which proves the page size
        is honoured and the end of the feed is signalled properly rather than
        looping or repeating the last page.

        This runs against a real account because read_all_items takes no
        partition key, so it is a whole-container read served page by page by
        the same iterator. No continuation token is required between pages.
        """
        doc1 = await self.container.upsert_item(body={"id": "doc1", "prop1": "value1"}, no_response=False)
        doc2 = await self.container.upsert_item(body={"id": "doc2", "prop1": "value2"}, no_response=False)
        doc3 = await self.container.upsert_item(body={"id": "doc3", "prop1": "value3"}, no_response=False)
        resources = {
            "coll": self.container,
            "doc1": doc1,
            "doc2": doc2,
            "doc3": doc3,
        }

        results = resources["coll"].read_all_items(max_item_count=2)
        docs = [doc async for doc in results]
        assert 3 == len(docs)
        assert resources["doc1"]["id"] == docs[0]["id"]
        assert resources["doc2"]["id"] == docs[1]["id"]
        assert resources["doc3"]["id"] == docs[2]["id"]

        results = resources["coll"].read_all_items(max_item_count=2)
        counter = 0
        async for doc in results:
            counter += 1
            if counter == 1:
                assert resources["doc1"]["id"] == doc["id"]
            elif counter == 2:
                assert resources["doc2"]["id"] == doc["id"]
            elif counter == 3:
                assert resources["doc3"]["id"] == doc["id"]
        assert counter == 3

        results = resources["coll"].read_all_items(max_item_count=2)
        page_iter = results.by_page()
        first_block = [page async for page in await page_iter.__anext__()]
        assert 2 == len(first_block)
        assert resources["doc1"]["id"] == first_block[0]["id"]
        assert resources["doc2"]["id"] == first_block[1]["id"]
        assert 1 == len([page async for page in await page_iter.__anext__()])
        with self.assertRaises(StopAsyncIteration):
            await page_iter.__anext__()
