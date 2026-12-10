# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
import asyncio

import pytest

from _failover_test_gateway import failover_gateway
from azure.cosmos import CosmosClient
from azure.cosmos.aio import CosmosClient as AsyncCosmosClient

pytestmark = pytest.mark.cosmosEmulator

EAST = "East US"
WEST = "West US"
OTHER = "Central US"


def _read(asynchronous, operation, client_options, options):
    def pages(client):
        container = client.get_database_client("db").get_container_client("coll")
        if operation == "read_all":
            return container.read_all_items(**options)
        scope = {"partition_key": "pk"} if operation == "query_pk" else {"enable_cross_partition_query": True}
        return container.query_items("SELECT * FROM c", **scope, **options)

    async def read_async():
        async with AsyncCosmosClient(**client_options) as client:
            return [item async for item in pages(client)]

    if asynchronous:
        return asyncio.run(read_async())
    with CosmosClient(**client_options) as client:
        return list(pages(client))


@pytest.mark.parametrize("asynchronous", [False, True], ids=["sync", "async"])
@pytest.mark.parametrize("operation", ["query_pk", "query", "read_all"])
@pytest.mark.parametrize("client_exclusions,request_exclusions,expected", [
    ([], None, EAST), ([EAST], None, WEST), ([EAST, WEST], None, EAST), ([OTHER], None, EAST),
    ([], [EAST], WEST), ([EAST], [EAST], WEST), ([EAST, WEST], [EAST], WEST),
    ([EAST], [EAST, WEST], EAST), ([EAST, WEST], [EAST, WEST], EAST), ([EAST], [WEST], EAST),
    ([EAST, WEST], [OTHER], EAST), ([EAST, WEST], [], EAST),
])
def test_feed_contacts_nonexcluded_region(asynchronous, operation, client_exclusions, request_exclusions, expected):
    with failover_gateway(200) as (client_options, requests, item):
        client_options["excluded_locations"] = client_exclusions
        options = {} if request_exclusions is None else {"excluded_locations": request_exclusions}
        assert _read(asynchronous, operation, client_options, options) == [item]
        assert requests == [(expected, 200)]


@pytest.mark.parametrize("asynchronous", [False, True], ids=["sync", "async"])
@pytest.mark.parametrize("operation,client_strategy,request_strategy", [
    (op, client, request)
    for op in ("query", "query_pk", "read_all")
    for client, request in ((True, False), (False, True), (True, True))
    if op != "read_all" or not request
])
def test_fast_feed_contacts_only_preferred_region(asynchronous, operation, client_strategy, request_strategy):
    strategy = {"threshold_ms": 5000}
    with failover_gateway(200, disable_hedging=False) as (client_options, requests, item):
        if client_strategy:
            client_options["availability_strategy"] = strategy
        options = {"availability_strategy": strategy} if request_strategy else {}
        assert _read(asynchronous, operation, client_options, options) == [item]
        assert requests == [(EAST, 200)]
