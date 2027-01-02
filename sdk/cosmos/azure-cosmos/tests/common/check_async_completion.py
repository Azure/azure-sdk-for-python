# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Check the installed wheel's delivery path in a fresh Python process per mode."""

import asyncio
import base64
import sys
from pathlib import Path

from azure.cosmos import _rust
from azure.cosmos.aio import CosmosClient

# Isolated Python imports the installed wheel before we expose the local server helper.
sys.path.insert(0, str(Path(__file__).resolve().parent))
from local_cosmos_server import item_response, local_cosmos_server


def respond(request):
    if request.method == "GET" and request.path.rstrip("/") == "/dbs/db/colls/coll/docs/order-42":
        return 200, {"id": "order-42", "pk": "A"}
    return item_response(request)


async def check(expected):
    with local_cosmos_server(respond) as server:
        async with CosmosClient(server.endpoint, credential=base64.b64encode(bytes(64)).decode()) as client:
            container = client.get_database_client("db").get_container_client("coll")
            assert _rust._async_completion_path() == "unobserved"
            item = await asyncio.wait_for(container.read_item("order-42", partition_key="A"), timeout=10)
            assert item["id"] == "order-42"
            actual = _rust._async_completion_path()
            assert actual == expected, (actual, expected)


if __name__ == "__main__":
    asyncio.run(check(sys.argv[1]))
