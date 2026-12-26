# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for
# license information.
# -------------------------------------------------------------------------
"""Live async ``delete_item`` not-found behavior."""

import os
import uuid

import pytest
import pytest_asyncio

from azure.cosmos import PartitionKey
from azure.cosmos.aio import CosmosClient
from azure.cosmos.exceptions import CosmosResourceNotFoundError
from common._operation_checks import run_operation_async

pytestmark = pytest.mark.cosmosEmulator


@pytest_asyncio.fixture
async def database():
    """Yield an async client and an owned database that is deleted afterwards."""
    async with CosmosClient(os.environ["ACCOUNT_HOST"], os.environ["ACCOUNT_KEY"]) as client:
        owned = await client.create_database("delete_errors_aio_" + uuid.uuid4().hex)
        try:
            yield client, owned
        finally:
            await client.delete_database(owned.id)


@pytest.mark.asyncio
async def test_delete_missing_id_raises_not_found_async(database):
    """Async delete of an id that was never created raises CosmosResourceNotFoundError with status 404."""
    client, owned = database
    orders = await owned.create_container("orders", partition_key=PartitionKey(path="/pk"))

    with pytest.raises(CosmosResourceNotFoundError) as caught:
        await run_operation_async(
            client, lambda: orders.delete_item("does-not-exist-" + uuid.uuid4().hex, partition_key="a"),
        )
    assert caught.value.status_code == 404


@pytest.mark.asyncio
async def test_delete_by_dictionary_id_uses_explicit_partition_key_async(database):
    """Async version of test_delete_by_dictionary_id_uses_explicit_partition_key."""
    _, owned = database
    orders = await owned.create_container("orders", partition_key=PartitionKey(path="/pk"))
    target = {"id": "101", "pk": "A"}
    await orders.create_item(target)
    await orders.create_item({"id": "101", "pk": "B"})

    await orders.delete_item(target, partition_key="B")

    with pytest.raises(CosmosResourceNotFoundError):
        await orders.read_item("101", partition_key="B")
    assert (await orders.read_item("101", partition_key="A"))["pk"] == "A"


@pytest.mark.asyncio
@pytest.mark.parametrize("self_link_only", [False, True], ids=["item_dict", "self_link_only"])
async def test_delete_through_stale_item_address_leaves_recreated_container_item_async(
        database, self_link_only):
    """A stale item dict or bare _self from a deleted container cannot delete the recreated container's item.

    The container is deleted and recreated with the same name and an item with the same id. An async
    delete through the old item's address raises 404 and the new item survives unchanged.
    """
    client, owned = database
    name = "orders_" + uuid.uuid4().hex[:8]
    original = await owned.create_container(name, partition_key=PartitionKey(path="/pk"))
    old = await original.create_item({"id": "same-id", "pk": "a", "generation": "old"}, no_response=False)
    await owned.delete_container(name)
    replacement = await owned.create_container(name, partition_key=PartitionKey(path="/pk"))
    new = await replacement.create_item({"id": "same-id", "pk": "a", "generation": "new"}, no_response=False)
    assert old["_self"] != new["_self"]
    target = {"_self": old["_self"]} if self_link_only else old

    with pytest.raises(CosmosResourceNotFoundError) as caught:
        await run_operation_async(client, lambda: replacement.delete_item(target, partition_key="a"))
    assert caught.value.status_code == 404

    surviving = await replacement.read_item("same-id", partition_key="a")
    assert surviving["_self"] == new["_self"]
    assert surviving["generation"] == "new"
