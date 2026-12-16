# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Core async flows against the in-memory emulator.

The real async ``CosmosClient`` runs end to end;
only the network is replaced by an in-process fake account.
"""

import asyncio
import logging

import pytest
import pytest_asyncio

from azure.core import MatchConditions
from azure.cosmos import PartitionKey
from azure.cosmos.aio import CosmosClient
from azure.cosmos.exceptions import (
    CosmosAccessConditionFailedError,
    CosmosBatchOperationError,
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


async def _seed(container):
    for item_id, pk, total in (("1", "a", 10), ("2", "a", 20), ("3", "b", 30)):
        await container.create_item({"id": item_id, "pk": pk, "total": total})


async def test_concurrent_reads_capture_native_attempts_only_for_opted_in_call(client, container, monkeypatch, caplog):
    caplog.set_level(logging.INFO, logger="azure.cosmos")
    await _seed(container)
    backend = client.client_connection.item_client
    send = backend._send_raw_async
    captured = {}

    async def observe(connection, prepared, *args, **kwargs):
        response = await send(connection, prepared, *args, **kwargs)
        captured[prepared.item_id] = response[4][2] is not None
        return response

    monkeypatch.setattr(backend, "_send_raw_async", observe)
    results = await asyncio.gather(
        container.read_item("1", "a", enable_diagnostics_logging=True),
        container.read_item("2", "a", enable_diagnostics_logging=False),
    )
    assert captured == {"1": True, "2": False}
    assert [result.diagnostics.request_count for result in results] == [1, 1]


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
    found = database.query_containers("SELECT * FROM r WHERE r.id = @id", parameters=[{"name": "@id", "value": "c2"}])
    assert await _ids(found) == ["c2"]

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
    await _seed(container)
    in_partition = container.query_items(
        "SELECT * FROM c WHERE c.total > @min", parameters=[{"name": "@min", "value": 10}], partition_key="a"
    )
    assert await _ids(in_partition) == ["2"]
    assert await _ids(container.query_items("SELECT * FROM c")) == ["1", "2", "3"]
    totals = [t async for t in container.query_items("SELECT VALUE c.total FROM c", partition_key="a")]
    assert sorted(totals) == [10, 20]
    assert await _ids(container.read_all_items()) == ["1", "2", "3"]


async def test_patch_operations(container):
    await container.create_item({"id": "1", "pk": "a", "total": 10, "old": 1, "tags": ["x"], "from": "m"})
    patched = await container.patch_item(
        "1",
        partition_key="a",
        patch_operations=[
            {"op": "add", "path": "/added", "value": True},
            {"op": "set", "path": "/total", "value": 20},
            {"op": "replace", "path": "/tags/0", "value": "y"},
            {"op": "remove", "path": "/old"},
            {"op": "move", "from": "/from", "path": "/to"},
        ],
    )
    assert patched["added"] is True and patched["total"] == 20 and patched["tags"] == ["y"]
    assert "old" not in patched and "from" not in patched and patched["to"] == "m"

    with pytest.raises(CosmosAccessConditionFailedError):
        await container.patch_item(
            "1",
            partition_key="a",
            patch_operations=[{"op": "set", "path": "/total", "value": 0}],
            filter_predicate="from c where c.total = 999",
        )
    assert (await container.read_item("1", partition_key="a"))["total"] == 20
    matched = await container.patch_item(
        "1",
        partition_key="a",
        patch_operations=[{"op": "set", "path": "/total", "value": 30}],
        filter_predicate="from c where c.total = 20",
    )
    assert matched["total"] == 30


async def test_transactional_batch(container):
    await container.create_item({"id": "1", "pk": "a", "total": 1})
    results = await container.execute_item_batch(
        [
            ("create", ({"id": "2", "pk": "a", "total": 2},)),
            ("upsert", ({"id": "1", "pk": "a", "total": 10},)),
            ("read", ("1",)),
        ],
        partition_key="a",
    )
    assert [r["statusCode"] for r in results] == [201, 200, 200]
    assert results[2]["resourceBody"]["total"] == 10

    # The duplicate create fails, so the whole batch is rolled back.
    with pytest.raises(CosmosBatchOperationError) as error:
        await container.execute_item_batch(
            [("create", ({"id": "3", "pk": "a"},)), ("create", ({"id": "2", "pk": "a"},))],
            partition_key="a",
        )
    assert error.value.error_index == 1
    with pytest.raises(CosmosResourceNotFoundError):
        await container.read_item("3", partition_key="a")


async def test_read_items(container):
    await _seed(container)
    found = await container.read_items([("1", "a"), ("3", "b"), ("missing", "a"), ("2", "b")])
    assert sorted(d["id"] for d in found) == ["1", "3"]


async def test_query_pages_and_continuation(container):
    for i in range(5):
        await container.create_item({"id": str(i), "pk": "a"})
    query = "SELECT * FROM c ORDER BY c.id"
    pages = container.query_items(query, partition_key="a", max_item_count=2).by_page()
    assert [d["id"] async for d in await pages.__anext__()] == ["0", "1"]
    token = pages.continuation_token
    assert token

    resumed = container.query_items(query, partition_key="a", max_item_count=2).by_page(token)
    assert [[d["id"] async for d in page] async for page in resumed] == [["2", "3"], ["4"]]


async def test_cross_partition_query_operators(container):
    for i in range(6):
        await container.create_item({"id": str(i), "pk": "a" if i < 3 else "b", "n": i})
    ordered = container.query_items("SELECT * FROM c ORDER BY c.n DESC")
    assert [d["n"] async for d in ordered] == [5, 4, 3, 2, 1, 0]
    assert [c async for c in container.query_items("SELECT VALUE COUNT(1) FROM c")] == [6]
    window = container.query_items("SELECT * FROM c ORDER BY c.n OFFSET 1 LIMIT 2")
    assert [d["n"] async for d in window] == [1, 2]


async def test_replace_container(client):
    database = await client.create_database("db")
    container = await database.create_container("c", PartitionKey(path="/pk"))
    assert "defaultTtl" not in await container.read()
    await database.replace_container(container, PartitionKey(path="/pk"), default_ttl=100)
    assert (await container.read())["defaultTtl"] == 100


async def test_delete_all_items_by_partition_key(container):
    await _seed(container)
    await container.delete_all_items_by_partition_key("a")
    assert await _ids(container.read_all_items()) == ["3"]


async def test_change_feed_for_partition_key(container):
    await _seed(container)
    pages = container.query_items_change_feed(partition_key="a", start_time="Beginning").by_page()
    assert sorted([d["id"] async for page in pages async for d in page]) == ["1", "2"]
    token = pages.continuation_token

    await container.create_item({"id": "4", "pk": "a"})
    await container.create_item({"id": "5", "pk": "b"})
    newer = container.query_items_change_feed(partition_key="a", continuation=token)
    assert await _ids(newer) == ["4"]


async def test_feed_ranges(container):
    await _seed(container)
    ranges = [r async for r in container.read_feed_ranges()]
    assert ranges
    per_range = [d["id"] for r in ranges async for d in container.query_items("SELECT * FROM c", feed_range=r)]
    assert sorted(per_range) == ["1", "2", "3"]


async def test_hierarchical_partition_key(client):
    database = await client.create_database("db")
    container = await database.create_container("c", PartitionKey(path=["/tenant", "/user"], kind="MultiHash"))
    await container.create_item({"id": "1", "tenant": "t1", "user": "u1"})
    await container.create_item({"id": "2", "tenant": "t1", "user": "u2"})
    await container.create_item({"id": "3", "tenant": "t2", "user": "u1"})
    assert (await container.read_item("1", partition_key=["t1", "u1"]))["user"] == "u1"
    # A prefix of the key selects every item under that tenant.
    assert await _ids(container.query_items("SELECT * FROM c", partition_key=["t1"])) == ["1", "2"]
