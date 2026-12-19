# The MIT License (MIT)
# Copyright (c) Microsoft Corporation. All rights reserved.
"""Async null/absent partition-key operation sweeps.

``_perform_operations_on_pk`` runs create, read, read_items, change feed,
query, the replace/upsert cycle, patch, batch, feed ranges and item deletion
against an item whose partition key is null or absent. Partition deletion is checked
separately so it does not skip the supported operations.
"""

import uuid

import pytest
from azure.cosmos.exceptions import CosmosHttpResponseError
import pytest_asyncio
from azure.cosmos import PartitionKey


import azure.cosmos.partition_key as partition_key
from azure.cosmos.aio import CosmosClient, ContainerProxy
from typing import Any, Dict, Optional, Union

from config import clients, settings

ItemDict = Dict[str, Any]
PkField = Union[str, None, type[partition_key.NonePartitionKeyValue], type[partition_key.NullPartitionKeyValue]]
VERSIONS = [1, 2]


PK_DELETE_DISABLED_SKIP_REASON = (
    "environment-gap: the service returned 400 'partition key delete feature is disabled' for this "
    "account, even though test-resources.bicep lists the DeleteAllItemsByPartitionKey capability."
)


def _is_pk_delete_feature_disabled_error(error: CosmosHttpResponseError) -> bool:
    error_text = " ".join(
        message for message in (getattr(error, "http_error_message", None), str(error))
        if message
    ).lower()
    return error.status_code == 400 and "partition key delete feature is disabled" in error_text


def _new_null_pk_doc(pk_field: PkField) -> ItemDict:
    if pk_field is None:
        return {'id': str(uuid.uuid4())}
    return {'id': str(uuid.uuid4()), pk_field: None}


def _assert_pk(item: ItemDict, pk_field: PkField = 'pk') -> None:
    if pk_field:
        assert item[pk_field] is None
    else:
        assert pk_field not in item


COLLECTION = "created_collection"
DATABASE = "created_db"
CLIENT = "client"

async def _read_and_assert(container: ContainerProxy, doc_id: str, pk_field: Optional[str] = 'pk', pk_value: Any = None) -> None:
    item = await container.read_item(item=doc_id, partition_key=pk_value)
    _assert_pk(item, pk_field)

async def _query_and_assert_single(container: ContainerProxy, pk_field: Optional[str] = 'pk', pk_value: Any = None) -> None:
    query_iterable = container.query_items(query='SELECT * from c', partition_key=pk_value)
    counter = 0
    async for item in query_iterable:
        _assert_pk(item, pk_field)
        counter += 1
    assert counter > 0

async def _change_feed_and_assert(container: ContainerProxy, pk_field: Optional[str] = 'pk', pk_value: Any = None) -> None:
    changes_iterable = container.query_items_change_feed(is_start_from_beginning=True, partition_key=pk_value)
    counter = 0
    async for change in changes_iterable:
        _assert_pk(change['current'], pk_field)
        counter += 1
    assert counter > 0

async def _replace_update_cycle(container: ContainerProxy, doc: ItemDict, pk_field: Optional[str] = 'pk') -> None:
    doc['newField'] = 'newValue'
    item = await container.replace_item(item=doc['id'], body=doc, no_response=False)
    assert item['newField'] == 'newValue'
    _assert_pk(item, pk_field)
    item = await container.upsert_item(body=doc, no_response=False)
    _assert_pk(item, pk_field)

async def _patch_and_assert(container: ContainerProxy, doc_id: str, pk_field: Optional[str] = 'pk', pk_value: Any = None) -> None:
    operations = [{"op": "add", "path": "/favorite_color", "value": "red"}]
    item = await container.patch_item(item=doc_id, partition_key=pk_value, patch_operations=operations)
    assert item['favorite_color'] == 'red'
    _assert_pk(item, pk_field)

async def _batch_and_assert(container: ContainerProxy, pk_field: Optional[str] = 'pk', pk_value: Any = None) -> None:
    if pk_value == partition_key.NullPartitionKeyValue:
        batch_operations = [("upsert", (({"id": str(uuid.uuid4()), pk_field: None}),)),]
    elif pk_field:
        batch_operations = [("upsert", (({"id": str(uuid.uuid4()), pk_field: pk_value}),)),]
    else:
        batch_operations = [("upsert", (({"id": str(uuid.uuid4())}),)),]
    items = await container.execute_item_batch(batch_operations=batch_operations, partition_key=pk_value, no_response=False)
    assert len(items) == 1
    _assert_pk(items[0]['resourceBody'], pk_field)

@pytest_asyncio.fixture()
async def setup_async():
    # Key-auth client is used for control-plane operations in this fixture.
    key_client = CosmosClient(settings.TestSettings.host, settings.TestSettings.masterKey)
    await key_client.__aenter__()
    database_id = "query_partition_key_async_" + uuid.uuid4().hex
    try:
        key_db = await key_client.create_database(database_id)
        try:
            # Microsoft Entra ID (or key) client for data-plane operations
            data_client = clients.create_data_client_async()
            await data_client.__aenter__()
            try:
                data_db = data_client.get_database_client(database_id)
                yield {
                    "key_db": key_db,
                    DATABASE: data_db,
                }
            finally:
                await data_client.close()
        finally:
            await key_client.delete_database(database_id)
    finally:
        await key_client.close()

async def _perform_operations_on_pk(created_container, pk_field, pk_value):
    # Create initial null PK doc
    document_definition = _new_null_pk_doc(pk_field)
    item = await created_container.create_item(body=document_definition, no_response=False)
    _assert_pk(item, pk_field)
    # Read & point reads
    await _read_and_assert(created_container, document_definition['id'], pk_field, pk_value)
    items_iter = await created_container.read_items(items=[(document_definition['id'], pk_value)])
    items_list = [i for i in items_iter]
    assert len(items_list) == 1
    _assert_pk(items_list[0], pk_field)
    # Change feed
    if pk_field:
        await _change_feed_and_assert(created_container, pk_field, pk_value)
    # Query
    if pk_value:
        await _query_and_assert_single(created_container, pk_field, pk_value)
    # Replace / Upsert cycle
    await _replace_update_cycle(created_container, document_definition, pk_field)
    # Patch
    await _patch_and_assert(created_container, document_definition['id'], pk_field, pk_value)
    # Batch
    await _batch_and_assert(created_container, pk_field, pk_value)
    # Get Feed Range
    feed_range = await created_container.feed_range_from_partition_key(partition_key=pk_value)
    assert feed_range is not None
    items_iter = created_container.query_items(query='SELECT * FROM c',
                                               feed_range=feed_range)
    items_list = [i async for i in items_iter]
    assert len(items_list) > 0
    for item in items_list:
        _assert_pk(item, pk_field)
    # Delete
    await created_container.delete_item(item=document_definition['id'], partition_key=pk_value)

@pytest.mark.asyncio
@pytest.mark.usefixtures("setup_async")
@pytest.mark.cosmosEmulator
@pytest.mark.cosmosAADLong
class TestPartitionKeyAsync:
    """Tests to verify if non-partitioned collections are properly accessed with service version 2018-12-31.
    """

    @pytest.mark.parametrize("version", VERSIONS)
    @pytest.mark.parametrize("pk_field,pk_value", [
        (None, partition_key.NonePartitionKeyValue), ("pk", None), ("pk", partition_key.NullPartitionKeyValue),
    ])
    async def test_partition_key_delete_async(self, setup_async, version, pk_field, pk_value):
        name = "partition_key_tail_" + uuid.uuid4().hex
        await setup_async["key_db"].create_container(name, partition_key=PartitionKey(path="/pk", version=version))
        try:
            container = setup_async[DATABASE].get_container_client(name)
            await container.create_item(_new_null_pk_doc(pk_field))
            try:
                await container.delete_all_items_by_partition_key(partition_key=pk_value)
            except CosmosHttpResponseError as error:
                if _is_pk_delete_feature_disabled_error(error):
                    pytest.skip(PK_DELETE_DISABLED_SKIP_REASON)
                raise
        finally:
            await setup_async["key_db"].delete_container(name)

    @pytest.mark.parametrize("version", VERSIONS)
    async def test_multi_partition_collection_read_document_with_no_pk_async(self, setup_async, version) -> None:
        pk_val = partition_key.NonePartitionKeyValue
        # Control-plane container creation.
        container_id = "container_with_no_pk" + str(uuid.uuid4())
        await setup_async["key_db"].create_container_if_not_exists(
            id=container_id,
            partition_key=PartitionKey(path="/pk", kind='Hash', version=version))
        # Data-plane proxy for data operations
        created_container = setup_async[DATABASE].get_container_client(container_id)
        try:
           await _perform_operations_on_pk(created_container, pk_field=None, pk_value=pk_val)
        finally:
            await setup_async["key_db"].delete_container(container_id)


    @pytest.mark.parametrize("version", VERSIONS)
    async def test_with_null_pk_async(self, setup_async, version) -> None:
        pk_field = 'pk'
        pk_values = [None, partition_key.NullPartitionKeyValue]
        # Control-plane container creation.
        container_id = "container_with_nul_pk" + str(uuid.uuid4())
        await setup_async["key_db"].create_container_if_not_exists(
            id=container_id,
            partition_key=PartitionKey(path="/pk", kind='Hash', version=version))
        # Data-plane proxy for data operations
        created_container = setup_async[DATABASE].get_container_client(container_id)
        try:
            for pk_value in pk_values:
                await _perform_operations_on_pk(created_container, pk_field, pk_value)
        finally:
            await setup_async["key_db"].delete_container(container_id)
