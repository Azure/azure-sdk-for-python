# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Core async flows against the Rust driver's in-memory emulator.

The real async ``CosmosClient`` runs the full Python, binding, and driver stack;
only the network is replaced by an in-process fake account.
"""

import pytest
import pytest_asyncio

from azure.core import MatchConditions
from azure.cosmos import PartitionKey
from azure.cosmos.aio import CosmosClient
from azure.cosmos.exceptions import (
    CosmosAccessConditionFailedError,
    CosmosResourceExistsError,
    CosmosResourceNotFoundError,
)
from in_memory_emulator._emulator import ENDPOINT, KEY, create_runtime, requires_emulator

pytestmark = [requires_emulator, pytest.mark.asyncio]


@pytest_asyncio.fixture
async def client():
    async with CosmosClient(ENDPOINT, credential=KEY, runtime=create_runtime()) as cosmos_client:
        yield cosmos_client


@pytest_asyncio.fixture
async def container(client):
    database = await client.create_database("db")
    return await database.create_container("orders", PartitionKey(path="/pk"))


async def _ids(pager):
    return sorted([d["id"] async for d in pager])


async def test_database_lifecycle(client):
    await client.create_database("db1")
    assert (await client.get_database_client("db1").read())["id"] == "db1"
    with pytest.raises(CosmosResourceExistsError):
        await client.create_database("db1")
    assert (await client.create_database_if_not_exists("db1")).id == "db1"
    await client.create_database("db2")
    assert await _ids(client.list_databases()) == ["db1", "db2"]
    found = client.query_databases("SELECT * FROM r WHERE r.id = @id", parameters=[{"name": "@id", "value": "db2"}])
    assert await _ids(found) == ["db2"]

    await client.delete_database("db1")
    with pytest.raises(CosmosResourceNotFoundError):
        await client.get_database_client("db1").read()
    assert await _ids(client.list_databases()) == ["db2"]


async def test_container_lifecycle(client):
    database = await client.create_database("db")
    await database.create_container("c1", PartitionKey(path="/pk"))
    properties = await database.get_container_client("c1").read()
    assert properties["id"] == "c1"
    assert properties["partitionKey"]["paths"] == ["/pk"]
    with pytest.raises(CosmosResourceExistsError):
        await database.create_container("c1", PartitionKey(path="/pk"))
    assert (await database.create_container_if_not_exists("c1", PartitionKey(path="/pk"))).id == "c1"
    await database.create_container("c2", PartitionKey(path="/pk"))
    assert await _ids(database.list_containers()) == ["c1", "c2"]

    await database.delete_container("c1")
    with pytest.raises(CosmosResourceNotFoundError):
        await database.get_container_client("c1").read()
    assert await _ids(database.list_containers()) == ["c2"]


async def test_item_crud(container):
    created = await container.create_item({"id": "1", "pk": "a", "total": 10})
    assert created["total"] == 10 and created["_etag"]
    with pytest.raises(CosmosResourceExistsError):
        await container.create_item({"id": "1", "pk": "a", "total": 99})
    assert (await container.read_item("1", partition_key="a"))["total"] == 10

    assert (await container.replace_item("1", {"id": "1", "pk": "a", "total": 11}))["total"] == 11
    assert (await container.upsert_item({"id": "1", "pk": "a", "total": 12}))["total"] == 12
    assert (await container.upsert_item({"id": "2", "pk": "a", "total": 5}))["total"] == 5
    patched = await container.patch_item(
        "1", partition_key="a", patch_operations=[{"op": "incr", "path": "/total", "value": 3}]
    )
    assert patched["total"] == 15

    await container.delete_item("1", partition_key="a")
    with pytest.raises(CosmosResourceNotFoundError):
        await container.read_item("1", partition_key="a")
    with pytest.raises(CosmosResourceNotFoundError):
        await container.delete_item("1", partition_key="a")


async def test_same_id_in_different_partitions_are_separate_items(container):
    await container.create_item({"id": "1", "pk": "a", "total": 1})
    await container.create_item({"id": "1", "pk": "b", "total": 2})
    assert (await container.read_item("1", partition_key="a"))["total"] == 1
    assert (await container.read_item("1", partition_key="b"))["total"] == 2


async def test_replace_with_stale_etag_fails(container):
    etag = (await container.create_item({"id": "1", "pk": "a", "total": 1}))["_etag"]
    await container.replace_item("1", {"id": "1", "pk": "a", "total": 2})
    with pytest.raises(CosmosAccessConditionFailedError):
        await container.replace_item(
            "1", {"id": "1", "pk": "a", "total": 3}, etag=etag, match_condition=MatchConditions.IfNotModified
        )
    assert (await container.read_item("1", partition_key="a"))["total"] == 2


async def test_queries(container):
    for item_id, pk, total in (("1", "a", 10), ("2", "a", 20), ("3", "b", 30)):
        await container.create_item({"id": item_id, "pk": pk, "total": total})
    in_partition = container.query_items(
        "SELECT * FROM c WHERE c.total > @min", parameters=[{"name": "@min", "value": 10}], partition_key="a"
    )
    assert await _ids(in_partition) == ["2"]
    assert await _ids(container.query_items("SELECT * FROM c")) == ["1", "2", "3"]
    totals = [t async for t in container.query_items("SELECT VALUE c.total FROM c", partition_key="a")]
    assert sorted(totals) == [10, 20]
    assert await _ids(container.read_all_items()) == ["1", "2", "3"]
