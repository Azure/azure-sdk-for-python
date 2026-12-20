# The MIT License (MIT)
# Copyright (c) Microsoft Corporation. All rights reserved.
"""Async container lifecycle checks: create, list, query, read and delete.

Each test owns its setup database and registers cleanup for it, but service
failures can still prevent deletion.

The listing check verifies that the count goes up after creation; the filtered
query check verifies that results are not empty. Neither covers paging fully.
Lazy results are read before assertions.
"""
import os
import unittest
import uuid
from typing import Mapping

import pytest

import azure.cosmos.exceptions as exceptions
from azure.cosmos.aio import CosmosClient
from azure.cosmos.diagnostics import RecordDiagnostics  # pylint: disable=no-name-in-module
from azure.cosmos.http_constants import StatusCodes
from azure.cosmos.partition_key import PartitionKey
from common._operation_checks import run_operation_async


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
        self._database_id = "query_containers_async_" + str(uuid.uuid4())
        self.addAsyncCleanup(self._delete_owned_database)
        self.database_for_test = await self.key_client.create_database(self._database_id)

    async def _delete_owned_database(self) -> None:
        try:
            await self.key_client.delete_database(self._database_id)
        except exceptions.CosmosResourceNotFoundError:
            pass

    async def __assert_http_failure_with_status(self, status_code, func, *args, **kwargs):
        try:
            await func(*args, **kwargs)
            self.fail('function should fail.')
        except exceptions.CosmosHttpResponseError as inst:
            assert inst.status_code == status_code

    async def test_collection_crud_async(self):
        """Container creation updates listing counts and yields a nonempty id-filtered query.

        This full lifecycle checks the listing count before and after
        creation, reads the stored settings, queries by id, and verifies a 404
        when reading after deletion.
        """
        created_db = self.database_for_test
        collections = [collection async for collection in created_db.list_containers()]
        # create a collection
        before_create_collections_count = len(collections)
        collection_id = 'test_collection_crud ' + str(uuid.uuid4())
        collection_indexing_policy = {'indexingMode': 'consistent'}
        created_collection = await created_db.create_container(id=collection_id,
                                                               indexing_policy=collection_indexing_policy,
                                                               partition_key=PartitionKey(path="/pk", kind="Hash"))
        assert collection_id == created_collection.id

        created_properties = await created_collection.read()
        assert 'consistent' == created_properties['indexingPolicy']['indexingMode']
        assert PartitionKey(path='/pk', kind='Hash') == created_properties['partitionKey']

        # read collections after creation
        collections = [collection async for collection in created_db.list_containers()]
        assert len(collections) == before_create_collections_count + 1
        # query collections
        collections = [collection async for collection in created_db.query_containers(

            query='SELECT * FROM root r WHERE r.id=@id',
            parameters=[
                {'name': '@id', 'value': collection_id}
            ]
        )]

        assert len(collections) > 0
        # delete collection
        await created_db.delete_container(created_collection.id)
        # read collection after deletion
        created_container = created_db.get_container_client(created_collection.id)
        await self.__assert_http_failure_with_status(StatusCodes.NOT_FOUND,
                                                     created_container.read)

    async def test_collection_crud_with_write_payload_disabled_async(self):
        """Disabling write response bodies must not suppress queried container properties."""
        client = CosmosClient(HOST, KEY, no_response_on_write=True)
        self.addAsyncCleanup(client.close)
        await client.__aenter__()
        created_db = client.get_database_client(self._database_id)
        collections = [collection async for collection in created_db.list_containers()]
        before_create_collections_count = len(collections)
        collection_id = 'test_collection_crud ' + str(uuid.uuid4())
        partition_key = PartitionKey(path="/pk", kind="Hash")
        created_collection = await created_db.create_container(
            id=collection_id,
            indexing_policy={'indexingMode': 'consistent'},
            partition_key=partition_key,
        )
        assert collection_id == created_collection.id

        created_properties = await created_collection.read()
        assert 'consistent' == created_properties['indexingPolicy']['indexingMode']
        assert partition_key == created_properties['partitionKey']
        collections = [collection async for collection in created_db.list_containers()]
        assert len(collections) == before_create_collections_count + 1

        async def query():
            return [collection async for collection in created_db.query_containers(
                query='SELECT * FROM root r WHERE r.id=@id',
                parameters=[{'name': '@id', 'value': collection_id}],
            )]

        collections = await run_operation_async(client, query)
        assert len(collections) > 0
        assert [collection['id'] for collection in collections] == [collection_id]
        assert partition_key == collections[0]['partitionKey']

        await created_db.delete_container(created_collection.id)
        created_container = created_db.get_container_client(created_collection.id)
        await self.__assert_http_failure_with_status(StatusCodes.NOT_FOUND, created_container.read)

    async def test_collection_crud_subpartition_async(self):
        """Query a hierarchical container without requiring a Content-Type header on creation.

        A successful create response need not include any particular header. The other
        lifecycle checks still apply, and the query must return this container.
        """
        created_db = self.database_for_test
        collections = [collection async for collection in created_db.list_containers()]
        before_create_collections_count = len(collections)
        collection_id = 'test_collection_crud ' + str(uuid.uuid4())
        partition_key = PartitionKey(path=["/pk1", "/pk2"], kind="MultiHash")
        created_recorder = RecordDiagnostics()
        created_collection = await created_db.create_container(
            id=collection_id,
            indexing_policy={'indexingMode': 'consistent'},
            partition_key=partition_key,
            response_hook=created_recorder,
        )
        assert collection_id == created_collection.id
        assert isinstance(created_recorder.headers, Mapping)
        # Content-Type is not required in the modeled success headers.
        assert isinstance(created_recorder.body, Mapping)
        assert 'id' in created_recorder.body

        created_properties = await created_collection.read()
        assert 'consistent' == created_properties['indexingPolicy']['indexingMode']
        collections = [collection async for collection in created_db.list_containers()]
        assert len(collections) == before_create_collections_count + 1

        async def query():
            return [collection async for collection in created_db.query_containers(
                query='SELECT * FROM root r WHERE r.id=@id',
                parameters=[{'name': '@id', 'value': collection_id}],
            )]

        collections = await run_operation_async(self.key_client, query)
        assert collections is not None
        assert [collection['id'] for collection in collections] == [collection_id]
        assert partition_key == collections[0]['partitionKey']

        await created_db.delete_container(created_collection.id)
        created_container = created_db.get_container_client(created_collection.id)
        await self.__assert_http_failure_with_status(StatusCodes.NOT_FOUND, created_container.read)

        recreated_partition_key = PartitionKey(path=["/id1", "/id2", "/id3"], kind="MultiHash")
        container_proxy = await created_db.create_container(
            id=created_collection.id, partition_key=recreated_partition_key,
        )
        assert created_collection.id == container_proxy.id
        container_proxy_properties = await container_proxy._get_properties()
        assert recreated_partition_key == container_proxy_properties['partitionKey']
        await created_db.delete_container(created_collection.id)


if __name__ == "__main__":
    unittest.main()
