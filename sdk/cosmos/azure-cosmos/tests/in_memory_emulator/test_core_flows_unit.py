# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Core sync flows against the Rust driver's in-memory emulator.

The real ``CosmosClient`` runs the full Python, binding, and driver stack;
only the network is replaced by an in-process fake account.
"""

import pytest

from azure.core import MatchConditions
from azure.cosmos import CosmosClient, PartitionKey
from azure.cosmos.exceptions import (
    CosmosAccessConditionFailedError,
    CosmosBatchOperationError,
    CosmosResourceExistsError,
    CosmosResourceNotFoundError,
)
from in_memory_emulator._emulator import ENDPOINT, KEY, create_runtime, requires_emulator

pytestmark = requires_emulator


@pytest.fixture
def client():
    with CosmosClient(ENDPOINT, credential=KEY, runtime=create_runtime()) as cosmos_client:
        yield cosmos_client


@pytest.fixture
def container(client):
    database = client.create_database("db")
    return database.create_container("orders", PartitionKey(path="/pk"))


def _seed(container):
    for item_id, pk, total in (("1", "a", 10), ("2", "a", 20), ("3", "b", 30)):
        container.create_item({"id": item_id, "pk": pk, "total": total})


def test_database_lifecycle(client):
    client.create_database("db1")
    assert client.get_database_client("db1").read()["id"] == "db1"
    with pytest.raises(CosmosResourceExistsError):
        client.create_database("db1")
    assert client.create_database_if_not_exists("db1").id == "db1"
    client.create_database("db2")
    assert sorted(d["id"] for d in client.list_databases()) == ["db1", "db2"]
    found = client.query_databases("SELECT * FROM r WHERE r.id = @id", parameters=[{"name": "@id", "value": "db2"}])
    assert [d["id"] for d in found] == ["db2"]

    client.delete_database("db1")
    with pytest.raises(CosmosResourceNotFoundError):
        client.get_database_client("db1").read()
    assert [d["id"] for d in client.list_databases()] == ["db2"]


def test_container_lifecycle(client):
    database = client.create_database("db")
    database.create_container("c1", PartitionKey(path="/pk"))
    properties = database.get_container_client("c1").read()
    assert properties["id"] == "c1"
    assert properties["partitionKey"]["paths"] == ["/pk"]
    with pytest.raises(CosmosResourceExistsError):
        database.create_container("c1", PartitionKey(path="/pk"))
    assert database.create_container_if_not_exists("c1", PartitionKey(path="/pk")).id == "c1"
    database.create_container("c2", PartitionKey(path="/pk"))
    assert sorted(c["id"] for c in database.list_containers()) == ["c1", "c2"]
    found = database.query_containers("SELECT * FROM r WHERE r.id = @id", parameters=[{"name": "@id", "value": "c2"}])
    assert [c["id"] for c in found] == ["c2"]

    database.delete_container("c1")
    with pytest.raises(CosmosResourceNotFoundError):
        database.get_container_client("c1").read()
    assert [c["id"] for c in database.list_containers()] == ["c2"]


def test_item_crud(container):
    created = container.create_item({"id": "1", "pk": "a", "total": 10})
    assert created["total"] == 10 and created["_etag"]
    with pytest.raises(CosmosResourceExistsError):
        container.create_item({"id": "1", "pk": "a", "total": 99})
    assert container.read_item("1", partition_key="a")["total"] == 10

    assert container.replace_item("1", {"id": "1", "pk": "a", "total": 11})["total"] == 11
    assert container.upsert_item({"id": "1", "pk": "a", "total": 12})["total"] == 12
    assert container.upsert_item({"id": "2", "pk": "a", "total": 5})["total"] == 5
    patched = container.patch_item(
        "1", partition_key="a", patch_operations=[{"op": "incr", "path": "/total", "value": 3}]
    )
    assert patched["total"] == 15

    container.delete_item("1", partition_key="a")
    with pytest.raises(CosmosResourceNotFoundError):
        container.read_item("1", partition_key="a")
    with pytest.raises(CosmosResourceNotFoundError):
        container.delete_item("1", partition_key="a")


def test_same_id_in_different_partitions_are_separate_items(container):
    container.create_item({"id": "1", "pk": "a", "total": 1})
    container.create_item({"id": "1", "pk": "b", "total": 2})
    assert container.read_item("1", partition_key="a")["total"] == 1
    assert container.read_item("1", partition_key="b")["total"] == 2


def test_replace_with_stale_etag_fails(container):
    etag = container.create_item({"id": "1", "pk": "a", "total": 1})["_etag"]
    container.replace_item("1", {"id": "1", "pk": "a", "total": 2})
    with pytest.raises(CosmosAccessConditionFailedError):
        container.replace_item(
            "1", {"id": "1", "pk": "a", "total": 3}, etag=etag, match_condition=MatchConditions.IfNotModified
        )
    assert container.read_item("1", partition_key="a")["total"] == 2


def test_queries(container):
    _seed(container)
    in_partition = container.query_items(
        "SELECT * FROM c WHERE c.total > @min", parameters=[{"name": "@min", "value": 10}], partition_key="a"
    )
    assert [d["id"] for d in in_partition] == ["2"]
    everything = container.query_items("SELECT * FROM c", enable_cross_partition_query=True)
    assert sorted(d["id"] for d in everything) == ["1", "2", "3"]
    totals = container.query_items("SELECT VALUE c.total FROM c", partition_key="a")
    assert sorted(totals) == [10, 20]
    assert sorted(d["id"] for d in container.read_all_items()) == ["1", "2", "3"]


def test_patch_operations(container):
    container.create_item({"id": "1", "pk": "a", "total": 10, "old": 1, "tags": ["x"], "from": "m"})
    patched = container.patch_item(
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
        container.patch_item(
            "1",
            partition_key="a",
            patch_operations=[{"op": "set", "path": "/total", "value": 0}],
            filter_predicate="from c where c.total = 999",
        )
    assert container.read_item("1", partition_key="a")["total"] == 20
    matched = container.patch_item(
        "1",
        partition_key="a",
        patch_operations=[{"op": "set", "path": "/total", "value": 30}],
        filter_predicate="from c where c.total = 20",
    )
    assert matched["total"] == 30


def test_transactional_batch(container):
    container.create_item({"id": "1", "pk": "a", "total": 1})
    results = container.execute_item_batch(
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
        container.execute_item_batch(
            [("create", ({"id": "3", "pk": "a"},)), ("create", ({"id": "2", "pk": "a"},))],
            partition_key="a",
        )
    assert error.value.error_index == 1
    with pytest.raises(CosmosResourceNotFoundError):
        container.read_item("3", partition_key="a")


def test_read_items(container):
    _seed(container)
    found = container.read_items([("1", "a"), ("3", "b"), ("missing", "a"), ("2", "b")])
    assert sorted(d["id"] for d in found) == ["1", "3"]


def test_query_pages_and_continuation(container):
    for i in range(5):
        container.create_item({"id": str(i), "pk": "a"})
    query = "SELECT * FROM c ORDER BY c.id"
    pages = container.query_items(query, partition_key="a", max_item_count=2).by_page()
    assert [d["id"] for d in next(pages)] == ["0", "1"]
    token = pages.continuation_token
    assert token

    resumed = container.query_items(query, partition_key="a", max_item_count=2).by_page(token)
    assert [[d["id"] for d in page] for page in resumed] == [["2", "3"], ["4"]]


def test_cross_partition_query_operators(container):
    for i in range(6):
        container.create_item({"id": str(i), "pk": "a" if i < 3 else "b", "n": i})
    ordered = container.query_items("SELECT * FROM c ORDER BY c.n DESC", enable_cross_partition_query=True)
    assert [d["n"] for d in ordered] == [5, 4, 3, 2, 1, 0]
    count = container.query_items("SELECT VALUE COUNT(1) FROM c", enable_cross_partition_query=True)
    assert list(count) == [6]
    window = container.query_items("SELECT * FROM c ORDER BY c.n OFFSET 1 LIMIT 2", enable_cross_partition_query=True)
    assert [d["n"] for d in window] == [1, 2]


def test_replace_container(client):
    database = client.create_database("db")
    container = database.create_container("c", PartitionKey(path="/pk"))
    assert "defaultTtl" not in container.read()
    database.replace_container(container, PartitionKey(path="/pk"), default_ttl=100)
    assert container.read()["defaultTtl"] == 100


def test_delete_all_items_by_partition_key(container):
    _seed(container)
    container.delete_all_items_by_partition_key("a")
    assert [d["id"] for d in container.read_all_items()] == ["3"]


def test_change_feed_for_partition_key(container):
    _seed(container)
    pages = container.query_items_change_feed(partition_key="a", start_time="Beginning").by_page()
    assert sorted(d["id"] for page in pages for d in page) == ["1", "2"]
    token = pages.continuation_token

    container.create_item({"id": "4", "pk": "a"})
    container.create_item({"id": "5", "pk": "b"})
    newer = container.query_items_change_feed(partition_key="a", continuation=token)
    assert [d["id"] for d in newer] == ["4"]


def test_feed_ranges(container):
    _seed(container)
    ranges = list(container.read_feed_ranges())
    assert ranges
    per_range = [d["id"] for r in ranges for d in container.query_items("SELECT * FROM c", feed_range=r)]
    assert sorted(per_range) == ["1", "2", "3"]


def test_hierarchical_partition_key(client):
    database = client.create_database("db")
    container = database.create_container("c", PartitionKey(path=["/tenant", "/user"], kind="MultiHash"))
    container.create_item({"id": "1", "tenant": "t1", "user": "u1"})
    container.create_item({"id": "2", "tenant": "t1", "user": "u2"})
    container.create_item({"id": "3", "tenant": "t2", "user": "u1"})
    assert container.read_item("1", partition_key=["t1", "u1"])["user"] == "u1"
    # A prefix of the key selects every item under that tenant.
    tenant = container.query_items("SELECT * FROM c", partition_key=["t1"])
    assert sorted(d["id"] for d in tenant) == ["1", "2"]
