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
