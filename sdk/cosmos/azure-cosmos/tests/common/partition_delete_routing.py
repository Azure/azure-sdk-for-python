# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Check which region receives delete_all_items_by_partition_key when locations are excluded.

Two local fake servers act as the East US and West US regions.
"""

import asyncio
import json
import os
import subprocess

from common.local_cosmos_server import item_response, local_cosmos_server
from common.sdk_subprocess import sdk_python_command


PRIMARY, SECONDARY, OTHER = "East US", "West US", "East US 2"
BOTH = [PRIMARY, SECONDARY]
# Client exclusions, request override (None means omitted), expected multi-write region.
CASES = [
    ([], None, PRIMARY), ([PRIMARY], None, SECONDARY), (BOTH, None, PRIMARY), ([OTHER], None, PRIMARY),
    ([], [PRIMARY], SECONDARY), ([PRIMARY], [PRIMARY], SECONDARY), (BOTH, [PRIMARY], SECONDARY),
    ([PRIMARY], BOTH, PRIMARY), (BOTH, BOTH, PRIMARY), ([PRIMARY], [SECONDARY], PRIMARY),
    (BOTH, [OTHER], PRIMARY), (BOTH, [], PRIMARY),
]


def check_routing(surface, test_data):
    """Run one routing case in a separate process and fail if it fails."""
    result = subprocess.run(
        sdk_python_command("import json; from common.partition_delete_routing import run; "
                           "run(sys.argv[1], *json.loads(sys.argv[2]))", surface, json.dumps(test_data)),
        capture_output=True, text=True, timeout=30, check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr


def run(surface, client_exclusions, request_exclusions, expected):
    """Send the delete with the given exclusions and check which region received it.

    On a multi-write account the delete goes to ``expected``; on a single-write
    account it always goes to the write region.
    """
    os.environ["AZURE_COSMOS_CONNECTION_POOL_IS_HTTP2_ALLOWED"] = "false"
    from azure.cosmos import ConnectionPoolOptions, CosmosClient, CosmosRuntime
    from azure.cosmos.aio import CosmosClient as AsyncClient

    def account():
        locations = [{"name": region, "databaseAccountEndpoint": server.endpoint} for region, server in servers]
        return {"writableLocations": locations if multi_write else locations[:1],
                "readableLocations": locations, "enableMultipleWriteLocations": multi_write}

    def respond(request):
        if request.path.rstrip("/").endswith("/pkranges"):
            headers = {"etag": '"ranges"'}
            if request.headers.get("if-none-match") == headers["etag"]:
                return 304, None, headers
            return (*item_response(request), headers)
        if request.method == "POST" and request.path.rstrip("/").endswith("/operations/partitionkeydelete"):
            return 200, {}
        return item_response(request)

    with local_cosmos_server(respond, account_locations=account) as first, \
            local_cosmos_server(respond, account_locations=account) as second:
        servers = [(PRIMARY, first), (SECONDARY, second)]
        for multi_write in (True, False):
            runtime = CosmosRuntime.create(connection_pool=ConnectionPoolOptions(proxy_allowed=False))
            options = dict(runtime=runtime, preferred_locations=BOTH, excluded_locations=client_exclusions, timeout=5)
            call_options = {} if request_exclusions is None else {"excluded_locations": request_exclusions}
            for _, server in servers:
                server.requests.clear()
            if surface == "async":
                async def delete():
                    async with AsyncClient(first.endpoint, "ZmFrZQ==", **options) as client:
                        container = client.get_database_client("db").get_container_client("coll")
                        await container.delete_all_items_by_partition_key("target", **call_options)
                asyncio.run(delete())
            else:
                with CosmosClient(first.endpoint, "ZmFrZQ==", **options) as client:
                    container = client.get_database_client("db").get_container_client("coll")
                    container.delete_all_items_by_partition_key("target", **call_options)
            received = [region for region, server in servers for r in server.requests
                        if r.method == "POST" and r.path.rstrip("/").endswith("/operations/partitionkeydelete")]
            assert received == [expected if multi_write else PRIMARY], (multi_write, received, expected)
