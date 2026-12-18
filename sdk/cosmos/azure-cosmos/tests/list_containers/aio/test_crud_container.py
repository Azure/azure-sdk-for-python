# The MIT License (MIT)
# Copyright (c) Microsoft Corporation. All rights reserved.
"""Async ``list_containers`` includes a newly created container, with its id and partition key,
when the client doesn't return write payloads and when the container uses a hierarchical partition key.
"""
import os
import unittest
import uuid

import pytest

import azure.cosmos.exceptions as exceptions
from azure.cosmos.aio import CosmosClient
from azure.cosmos.partition_key import PartitionKey


HOST = os.environ.get("ACCOUNT_HOST", "https://localhost:8081/")
KEY = os.environ.get(
    "ACCOUNT_KEY",
    "C2y6yDjf5/R+ob0N8A7Cgv30VRDJIWEHLM+4QDU5DE2nQ9nDuVTqobD4b8mGGyPMbIZnqyMsEcaGQy67XIw/Jw==",
)


@pytest.mark.cosmosAADLong
@pytest.mark.cosmosLong
class TestCRUDContainerOperationsAsync(unittest.IsolatedAsyncioTestCase):

    async def asyncSetUp(self) -> None:
        self.key_client = CosmosClient(HOST, KEY)
        self.addAsyncCleanup(self.key_client.close)
        self._database_id = "list_containers_async_" + str(uuid.uuid4())
        self.addAsyncCleanup(self._delete_owned_database)
        self.database_for_test = await self.key_client.create_database(self._database_id)

    async def _delete_owned_database(self) -> None:
        try:
            await self.key_client.delete_database(self._database_id)
        except exceptions.CosmosResourceNotFoundError:
            pass

    async def test_collection_listing_with_write_payload_disabled_async(self):
        """A client created with ``no_response_on_write=True`` still lists the new container."""
        client = CosmosClient(HOST, KEY, no_response_on_write=True)
        self.addAsyncCleanup(client.close)
        created_db = client.get_database_client(self._database_id)
        collections = [collection async for collection in created_db.list_containers()]
        before_create_collections_count = len(collections)
        collection_id = 'test_collection_crud ' + str(uuid.uuid4())
        await created_db.create_container(
            id=collection_id,
            indexing_policy={'indexingMode': 'consistent'},
            partition_key=PartitionKey(path="/pk", kind="Hash"),
        )

        collections = [collection async for collection in created_db.list_containers()]
        assert len(collections) == before_create_collections_count + 1
        assert collection_id in [collection["id"] for collection in collections]

    async def test_collection_listing_with_subpartitions_async(self):
        """A container with a two-level partition key is listed with that partition key."""
        created_db = self.database_for_test
        collections = [collection async for collection in created_db.list_containers()]
        before_create_collections_count = len(collections)
        collection_id = 'test_collection_crud ' + str(uuid.uuid4())
        partition_key = PartitionKey(path=["/pk1", "/pk2"], kind="MultiHash")
        await created_db.create_container(
            id=collection_id,
            indexing_policy={'indexingMode': 'consistent'},
            partition_key=partition_key,
        )

        collections = [collection async for collection in created_db.list_containers()]
        assert len(collections) == before_create_collections_count + 1
        listed = {collection["id"]: collection for collection in collections}
        assert partition_key == listed[collection_id]["partitionKey"]


if __name__ == "__main__":
    unittest.main()
