# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Check that an app can read an order it just wrote when the write moved to another region."""

import asyncio
import os
import subprocess

import pytest

from common.local_cosmos_server import item_response, local_cosmos_server
from common.sdk_subprocess import sdk_python_command

SESSION_TOKEN = "x-ms-session-token"
ORDERS = "/dbs/db/colls/coll/docs"
ORDER = {"id": "order-42", "pk": "customer-17"}


@pytest.mark.parametrize("surface", ["sync", "async"])
@pytest.mark.parametrize("moved", ["account", "partition"])
def test_read_retries_in_the_region_that_accepted_the_write(surface, moved):
    """East US rejects a write, so West US saves the order. East US doesn't have the order yet, so
    the read must try West US and return it.

    With "account", all writes move to West US. With "partition", only this order's partition moves
    and the account still lists East US as its write region.
    """
    result = subprocess.run(
        sdk_python_command(
            "from read_item.test_read_after_failover_wire_unit import _main; _main(*sys.argv[1:])", surface, moved,
        ),
        env={**os.environ, "AZURE_COSMOS_CONNECTION_POOL_IS_HTTP2_ALLOWED": "false"},
        capture_output=True, text=True, timeout=40, check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr


def _main(surface, moved):
    asyncio.run(_write_then_read(surface, moved))


async def _write_then_read(surface, moved):
    from contextlib import AsyncExitStack
    from azure.cosmos import ConnectionPoolOptions, CosmosClient, CosmosRuntime
    from azure.cosmos.aio import CosmosClient as AsyncClient

    writes, reads = [], []

    def region(name):
        def respond(request):
            path = request.path.rstrip("/")
            if not path.startswith(ORDERS):
                return item_response(request)
            saved = {SESSION_TOKEN: "0:-1#9", "x-ms-documentdb-partitionkeyrangeid": "0"}
            if request.method == "POST":
                writes.append(name)
                if name == "East US":
                    return 403, {"message": "Writes moved."}, {"x-ms-substatus": "3"}
                return 201, ORDER, saved
            reads.append((name, request.headers.get(SESSION_TOKEN)))
            if name == "East US":
                return 404, {"message": "This region hasn't caught up."}, {"x-ms-substatus": "1002"}
            return 200, ORDER, saved
        return respond

    def account():
        locations = [{"name": name, "databaseAccountEndpoint": server.endpoint}
                     for name, server in (("East US", east), ("West US", west))]
        writer = locations[1] if moved == "account" and writes else locations[0]
        return {"writableLocations": [writer], "readableLocations": locations,
                "enablePerPartitionFailoverBehavior": moved == "partition"}

    with local_cosmos_server(region("East US"), account_locations=account) as east, \
            local_cosmos_server(region("West US"), account_locations=account) as west:
        runtime = CosmosRuntime.create(connection_pool=ConnectionPoolOptions(proxy_allowed=False))
        options = {"runtime": runtime, "timeout": 10, "availability_strategy": False,
                   "read_consistency_strategy": "Session", "preferred_locations": ["East US", "West US"]}
        async with AsyncExitStack() as stack:
            if surface == "async":
                client = await stack.enter_async_context(AsyncClient(east.endpoint, "ZmFrZQ==", **options))
            else:
                client = stack.enter_context(CosmosClient(east.endpoint, "ZmFrZQ==", **options))
            container = client.get_database_client("db").get_container_client("coll")
            created = container.create_item(ORDER)
            if surface == "async":
                await created
            order = container.read_item("order-42", "customer-17")
            assert (await order if surface == "async" else order)["id"] == "order-42"
    assert writes == ["East US", "West US"]
    assert reads == [("East US", "0:-1#9"), ("West US", "0:-1#9")]
