# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Public resource operations against the configured Cosmos account."""

from contextlib import AsyncExitStack
import inspect

import pytest

from azure.cosmos import CosmosClient, PartitionKey
from azure.cosmos.aio import CosmosClient as AsyncCosmosClient
from azure.cosmos.exceptions import CosmosResourceExistsError, CosmosResourceNotFoundError
from test_config import TestConfig, unique_database_id


pytestmark = pytest.mark.cosmosEmulator


async def _result(value):
    return await value if inspect.isawaitable(value) else value


async def _ids(rows):
    if hasattr(rows, "__aiter__"):
        return [row["id"] async for row in rows]
    return [row["id"] for row in rows]


async def _check_query_resume(feed, expected_ids):
    async def next_ids(pages):
        page = await anext(pages) if hasattr(pages, "__anext__") else next(pages)
        return await _ids(page)

    pages = feed.by_page()
    first = await next_ids(pages)
    token = pages.continuation_token
    assert token and len(first) == 1
    second = await next_ids(pages)
    assert len(second) == 1 and sorted(first + second) == sorted(expected_ids)
    assert await next_ids(feed.by_page(continuation_token=token)) == second


@pytest.mark.asyncio
@pytest.mark.parametrize("asynchronous", [False, True], ids=["sync", "async"])
async def test_resource_lifecycle(asynchronous):
    async with AsyncExitStack() as stack:
        args = (TestConfig.host, TestConfig.masterKey)
        if asynchronous:
            client = await stack.enter_async_context(AsyncCosmosClient(*args))
        else:
            client = stack.enter_context(CosmosClient(*args))

        name = unique_database_id("resources")
        db, created = await _result(client.create_database(name, return_properties=True))

        async def cleanup(database_id):
            try:
                await _result(client.delete_database(database_id))
            except CosmosResourceNotFoundError:
                pass

        stack.push_async_callback(cleanup, name)
        assert created.diagnostics.operation_name == "create_database"
        assert created.diagnostics.status_code == 201
        sql = "SELECT * FROM r WHERE r.id = @id"

        def by_id(value):
            return [{"name": "@id", "value": value}]

        assert (await _result(client.get_database_client(name).read()))["id"] == name
        with pytest.raises(CosmosResourceExistsError):
            await _result(client.create_database(name))
        assert (await _result(client.create_database_if_not_exists(name))).id == name
        assert name in await _ids(client.list_databases())
        assert await _ids(client.query_databases(sql, parameters=by_id(name))) == [name]
        second_name = unique_database_id("paging")
        await _result(client.create_database(second_name))
        stack.push_async_callback(cleanup, second_name)
        await _check_query_resume(client.query_databases(
            "SELECT * FROM r WHERE r.id IN (@id, @other)",
            parameters=by_id(name) + [{"name": "@other", "value": second_name}], max_item_count=1,
        ), [name, second_name])

        pk = PartitionKey("/pk")
        indexing = {
            "indexingMode": "consistent", "automatic": True,
            "includedPaths": [{"path": "/*"}], "excludedPaths": [{"path": "/excluded/*"}],
        }
        unique_keys = {"uniqueKeys": [{"paths": ["/code"]}]}
        orders = await _result(db.create_container(
            "orders", pk, indexing_policy=indexing, offer_throughput=400,
        ))
        properties = await _result(orders.read())
        assert properties.diagnostics.operation_name == "read_container"
        assert properties["partitionKey"]["paths"] == ["/pk"] and "defaultTtl" not in properties
        assert properties["partitionKey"]["kind"] == "Hash"
        policy = properties["indexingPolicy"]
        assert policy["indexingMode"] == "consistent" and policy["automatic"] is True
        assert [p["path"] for p in policy["includedPaths"]] == ["/*"]
        assert "/excluded/*" in [p["path"] for p in policy["excludedPaths"]]
        with pytest.raises(CosmosResourceExistsError):
            await _result(db.create_container("orders", pk))
        existing = await _result(db.create_container_if_not_exists("orders", pk, default_ttl=90))
        unchanged = await _result(existing.read())
        assert unchanged["_rid"] == properties["_rid"] and "defaultTtl" not in unchanged
        throughput = await _result(orders.get_throughput())
        assert throughput.offer_throughput == 400
        assert throughput.diagnostics.operation_name == "get_throughput"
        poller = await _result(orders.begin_replace_throughput(500))
        assert (await _result(poller.result())).offer_throughput == 500
        assert (await _result(orders.get_throughput())).offer_throughput == 500
        await _result(db.replace_container(orders, pk, default_ttl=100))
        assert (await _result(orders.read()))["defaultTtl"] == 100

        other = await _result(db.create_container("other", pk, unique_key_policy=unique_keys))
        assert (await _result(other.read()))["uniqueKeyPolicy"] == unique_keys
        assert sorted(await _ids(db.list_containers(max_item_count=1))) == ["orders", "other"]
        assert await _ids(db.query_containers(sql, parameters=by_id("orders"))) == ["orders"]
        await _check_query_resume(db.query_containers("SELECT * FROM r", max_item_count=1), ["orders", "other"])
        deleted = await _result(db.delete_container(orders))
        assert deleted == {}
        assert deleted.get_response_headers()["x-ms-activity-id"]
        assert deleted.diagnostics.activity_id == deleted.get_response_headers()["x-ms-activity-id"]
        with pytest.raises(CosmosResourceNotFoundError):
            await _result(orders.read())
        with pytest.raises(CosmosResourceNotFoundError):
            await _result(db.delete_container(orders))
        assert await _ids(db.list_containers()) == ["other"]
        await _result(client.delete_database(name))
        with pytest.raises(CosmosResourceNotFoundError):
            await _result(db.read())
        assert await _ids(client.query_databases(sql, parameters=by_id(name))) == []
