# The MIT License (MIT)
# Copyright (c) Microsoft Corporation. All rights reserved.
"""``list_containers`` includes a newly created container, with its id and partition key,
when the client doesn't return write payloads and when the container uses a hierarchical partition key.
"""
import os
import unittest
import uuid

import pytest

import azure.cosmos.exceptions as exceptions
from azure.cosmos import CosmosClient
from azure.cosmos.partition_key import PartitionKey


HOST = os.environ.get("ACCOUNT_HOST", "https://localhost:8081/")
KEY = os.environ.get(
    "ACCOUNT_KEY",
    "C2y6yDjf5/R+ob0N8A7Cgv30VRDJIWEHLM+4QDU5DE2nQ9nDuVTqobD4b8mGGyPMbIZnqyMsEcaGQy67XIw/Jw==",
)


@pytest.mark.cosmosLong
class TestCRUDContainerOperations(unittest.TestCase):

    def setUp(self) -> None:
        self.key_client = CosmosClient(HOST, KEY)
        self.addCleanup(self.key_client.close)
        self._database_id = "list_containers_" + str(uuid.uuid4())
        self.addCleanup(self._delete_owned_database)
        self.databaseForTest = self.key_client.create_database(self._database_id)

    def _delete_owned_database(self) -> None:
        try:
            self.key_client.delete_database(self._database_id)
        except exceptions.CosmosResourceNotFoundError:
            pass

    @pytest.mark.cosmosAADLong
    def test_collection_listing_with_write_payload_disabled(self):
        """A client created with ``no_response_on_write=True`` still lists the new container."""
        client = CosmosClient(HOST, KEY, no_response_on_write=True)
        self.addCleanup(client.close)
        created_db = client.get_database_client(self._database_id)
        collections = list(created_db.list_containers())
        before_create_collections_count = len(collections)
        collection_id = 'test_collection_crud ' + str(uuid.uuid4())
        created_db.create_container(
            id=collection_id,
            indexing_policy={'indexingMode': 'consistent'},
            partition_key=PartitionKey(path="/pk", kind="Hash"),
        )

        collections = list(created_db.list_containers())
        self.assertEqual(len(collections),
                         before_create_collections_count + 1,
                         'create should increase the number of collections')
        self.assertIn(collection_id, [collection["id"] for collection in collections])

    @pytest.mark.cosmosAADLong
    def test_collection_listing_with_subpartitions(self):
        """A container with a three-level partition key is listed with that partition key."""
        created_db = self.databaseForTest
        collections = list(created_db.list_containers())
        before_create_collections_count = len(collections)
        collection_id = 'test_collection_crud_MH ' + str(uuid.uuid4())
        partition_key = PartitionKey(path=["/pk1", "/pk2", "/pk3"], kind="MultiHash")
        created_db.create_container(
            id=collection_id,
            indexing_policy={'indexingMode': 'consistent'},
            partition_key=partition_key,
        )

        collections = list(created_db.list_containers())
        self.assertEqual(len(collections),
                         before_create_collections_count + 1,
                         'create should increase the number of collections')
        listed = {collection["id"]: collection for collection in collections}
        self.assertDictEqual(partition_key, listed[collection_id]["partitionKey"])


if __name__ == "__main__":
    unittest.main()
