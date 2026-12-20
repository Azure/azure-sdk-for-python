# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Core async flows against the in-memory emulator.

The real async ``CosmosClient`` runs end to end;
only the network is replaced by an in-process fake account.
"""

import asyncio
import logging
from uuid import uuid4

import pytest
import pytest_asyncio

from azure.core import MatchConditions
from azure.cosmos import PartitionKey, _rust
from azure.cosmos.aio import CosmosClient
from azure.cosmos.exceptions import (
    CosmosAccessConditionFailedError,
    CosmosBatchOperationError,
    CosmosHttpResponseError,
    CosmosResourceExistsError,
    CosmosResourceNotFoundError,
)
from config.clients import create_test_client
from fault_injection._throttle_retry import throttle_rule
from in_memory_emulator._emulator import (
    ENDPOINT, KEY, batch_response_modes, create_runtime, requires_emulator, write_response_modes,
)

pytestmark = [requires_emulator, pytest.mark.asyncio]


@pytest_asyncio.fixture
async def client(request):
    options = getattr(request, "param", {})
    async with CosmosClient(ENDPOINT, credential=KEY, runtime=create_runtime(), **options) as cosmos_client:
        yield cosmos_client


@pytest_asyncio.fixture
async def container(client):
    database = await client.create_database("db")
    return await database.create_container("orders", PartitionKey(path="/pk"))


async def test_fault_rules_are_copied_before_first_async_request(monkeypatch):
    monkeypatch.setenv("COSMOS_ENABLE_FAULT_INJECTION", "1")
    rule = throttle_rule("one-retry", "orders", True)
    rule.update(hit_limit=1, response_headers={"x-ms-retry-after-ms": "10"})
    async with create_test_client(CosmosClient, ENDPOINT, KEY, runtime=create_runtime(), fault_rules=[rule]) as cl:
        rule.clear()
        database = await cl.create_database("db")
        orders = await database.create_container("orders", PartitionKey(path="/pk"))
        await orders.create_item({"id": "1", "pk": "a"})
        result = await orders.read_item("1", "a")
        assert result.diagnostics.request_count == 2


async def _ids(pager):
    return sorted([d["id"] async for d in pager])


async def _seed(container):
    for item_id, pk, total in (("1", "a", 10), ("2", "a", 20), ("3", "b", 30)):
        await container.create_item({"id": item_id, "pk": pk, "total": total})


async def test_concurrent_reads_capture_attempts_independently_of_logging(client, container, monkeypatch, caplog):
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
        container.read_item("1", "a"),
        container.read_item("2", "a"),
    )
    assert captured == {"1": True, "2": True}
    assert not caplog.records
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


@write_response_modes
async def test_item_crud(container, call_options, body, patch_body):
    created = await container.create_item({"id": "1", "pk": "a", "total": 10}, **call_options)
    assert created.get_response_headers()["etag"]
    assert created["total"] == 10 if body else created == {}
    with pytest.raises(CosmosResourceExistsError):
        await container.create_item({"id": "1", "pk": "a", "total": 99})
    assert (await container.read_item("1", partition_key="a"))["total"] == 10

    replaced = await container.replace_item("1", {"id": "1", "pk": "a", "total": 11}, **call_options)
    upserted = await container.upsert_item({"id": "1", "pk": "a", "total": 12}, **call_options)
    inserted = await container.upsert_item({"id": "2", "pk": "a", "total": 5}, **call_options)
    for result, total in ((replaced, 11), (upserted, 12), (inserted, 5)):
        assert result.get_response_headers()["etag"]
        assert result["total"] == total if body else result == {}
    patched = await container.patch_item(
        "1", partition_key="a", patch_operations=[{"op": "incr", "path": "/total", "value": 3}], **call_options
    )
    assert patched.get_response_headers()["etag"]
    assert patched["total"] == 15 if patch_body else patched == {}
    assert (await container.read_item("1", "a"))["total"] == 15
    server_patch = await container.patch_item("1", "a", [{"op": "set", "path": "/total", "value": 20}],
                                              patch_strategy="ServerSide", **call_options)
    assert server_patch["total"] == 20 if patch_body else server_patch == {}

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
    etag = (await container.create_item({"id": "1", "pk": "a", "total": 1})).get_response_headers()["etag"]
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


async def test_server_side_patch_does_not_fall_back_to_client_side(container):
    await container.create_item({"id": "1", "pk": "a", "total": 0})
    operations = [{"op": "incr", "path": "/total", "value": 1}] * 11
    with pytest.raises(CosmosHttpResponseError):
        await container.patch_item("1", "a", operations, patch_strategy="ServerSide")
    assert (await container.read_item("1", "a"))["total"] == 0
    assert (await container.patch_item("1", "a", operations, patch_strategy="ClientSide"))["total"] == 11


async def test_patch_tracking_id_on_response_and_error(container):
    tracking_id = str(uuid4())
    increment = [{"op": "incr", "path": "/total", "value": 1}]
    await container.create_item({"id": "1", "pk": "a", "total": 10})
    tracked = await container.patch_item("1", "a", increment, patch_tracking_id=tracking_id)
    assert tracked.patch_tracking_id == tracking_id
    assert "patch_tracking_id" not in tracked
    assert tracking_id not in tracked.get_response_headers().values()
    untracked = await container.patch_item("1", "a", increment, patch_tracking_id=tracking_id,
                                           patch_strategy="ServerSide")
    assert untracked.patch_tracking_id is None and untracked["total"] == 12
    with pytest.raises(CosmosResourceNotFoundError) as failed:
        await container.patch_item("missing", "a", increment, patch_tracking_id=tracking_id)
    assert failed.value.patch_tracking_id == tracking_id


@pytest.mark.parametrize("operations,options", [
    ([{"op": "incr", "path": "/total", "value": 1}], {"filter_predicate": "FROM c WHERE c.status = 'open'"}),
    ([{"op": "incr", "path": "/total", "value": 1}], {}),
    ([{"op": "set", "path": "/total", "value": 2}], {"patch_strategy": "ClientSide"}),
    ([{"op": "set", "path": f"/n{i}", "value": 2} for i in range(10)], {"patch_strategy": "Auto"}),
    ([{"op": "set", "path": f"/n{i}", "value": 2} for i in range(11)], {}),
    ([{"op": "set", "path": "/tags/-", "value": "new"}], {}),
    ([{"op": "set", "path": "/nested", "value": {}}, {"op": "set", "path": "/nested/n", "value": 1}], {}),
])
async def test_cancelled_patch_does_not_report_tracking_id(container, monkeypatch, operations, options):
    await container.create_item({"id": "1", "pk": "a", "status": "open", "total": 10, "tags": []})
    patch = _rust.patch_item_async
    committed = []

    async def cancel_after_commit(*args, **kwargs):
        response = await patch(*args, **kwargs)
        committed.append(response)
        raise asyncio.CancelledError()

    monkeypatch.setattr(_rust, "patch_item_async", cancel_after_commit)
    with pytest.raises(asyncio.CancelledError) as raised:
        await container.patch_item("1", "a", operations, patch_tracking_id=uuid4(), **options)
    assert len(committed) == 1
    assert not hasattr(raised.value, "patch_tracking_id")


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


@batch_response_modes
async def test_mixed_batch_content(container, call_options, write_body):
    item = {"id": "1", "pk": "a", "total": 10}
    results = await container.execute_item_batch(
        [("create", (item,)), ("read", ("1",)), ("delete", ("1",))], "a", **call_options)
    assert [row["statusCode"] for row in results] == [201, 200, 204]
    assert results[0]["resourceBody"]["total"] == 10 if write_body else not results[0].get("resourceBody")
    assert results[1]["resourceBody"]["total"] == 10
    assert not results[2].get("resourceBody")
    assert results.get_response_headers()["x-ms-request-charge"]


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
    await container.create_item({"id": "1", "pk": "b"})
    found = await container.read_items([("1", "a"), ("1", "b"), ("missing", "a"), ("2", "b"), ("1", "a")])
    assert sorted((d["id"], d["pk"]) for d in found) == [("1", "a"), ("1", "b")]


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
    assert await _ids(container.query_items("SELECT * FROM c")) == ["3"]


async def test_change_feed_reads_past_empty_ranges(container):
    await container.create_item({"id": "42", "pk": "a"})
    feed = container.query_items_change_feed(start_time="Beginning")
    assert [row["current"]["id"] async for row in feed] == ["42"]


async def test_change_feed_for_partition_key(container):
    await _seed(container)
    pages = container.query_items_change_feed(partition_key="a", start_time="Beginning").by_page()
    changes = [change async for change in await pages.__anext__()]
    assert sorted(change["current"]["id"] for change in changes) == ["1", "2"]
    assert all("crts" in change["metadata"] for change in changes)
    assert [d async for d in await pages.__anext__()] == []
    token = pages.continuation_token

    await container.create_item({"id": "4", "pk": "a"})
    await container.create_item({"id": "5", "pk": "b"})
    assert [d["current"]["id"] async for d in await pages.__anext__()] == ["4"]
    newer = container.query_items_change_feed(partition_key="a", continuation=token)
    assert [change["current"]["id"] async for change in newer] == ["4"]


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
    for key, expected in [(["t1"], ["1", "2"]), (["t1", "u1"], ["1"])]:
        feed_range = await container.feed_range_from_partition_key(key)
        assert await _ids(container.query_items("SELECT * FROM c", feed_range=feed_range)) == expected
