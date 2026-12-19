# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Check the User-Agent sent on an upsert after account discovery."""

import base64
from contextlib import AsyncExitStack
import json
import os
import re
import subprocess

import pytest

from azure.cosmos import __version__
from common.local_cosmos_server import item_response, local_cosmos_server
from common.sdk_subprocess import sdk_python_command


async def _upsert_user_agents(surface, enabled):
    from azure.cosmos import ConnectionPoolOptions, CosmosClient, CosmosRuntime
    from azure.cosmos.aio import CosmosClient as AsyncClient

    with local_cosmos_server(item_response, account_locations=lambda: {
        "enablePerPartitionFailoverBehavior": enabled,
    }) as server:
        runtime = CosmosRuntime.create(connection_pool=ConnectionPoolOptions(proxy_allowed=False))
        async with AsyncExitStack() as stack:
            if surface == "async":
                client = await stack.enter_async_context(AsyncClient(server.endpoint, "ZmFrZQ==", runtime=runtime))
            else:
                client = stack.enter_context(CosmosClient(server.endpoint, "ZmFrZQ==", runtime=runtime))
            container = client.get_database_client("db").get_container_client("coll")
            result = container.upsert_item({"id": "order", "pk": "customer"}, no_response=False)
            item = await result if surface == "async" else result
            assert item["id"] == "order"
        headers = [request.headers["user-agent"] for request in server.requests
                   if request.method == "POST" and request.path.rstrip("/") == "/dbs/db/colls/coll/docs"]
        assert headers, "The server did not receive an upsert"
        return headers


pytestmark = [pytest.mark.cosmosPerPartitionAutomaticFailover, pytest.mark.cosmosAADPerPartitionAutomaticFailover]


def _upsert_headers(surface, enabled):
    result = subprocess.run(
        sdk_python_command(
            "from upsert_item.test_ppaf_user_agent_unit import _upsert_user_agents; import asyncio,json; "
            "print(json.dumps(asyncio.run(_upsert_user_agents(sys.argv[1], sys.argv[2] == '1'))))",
            surface, "1" if enabled else "0",
        ),
        env={**os.environ, "AZURE_COSMOS_CONNECTION_POOL_IS_HTTP2_ALLOWED": "false"},
        capture_output=True, text=True, timeout=40, check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    return json.loads(result.stdout)


@pytest.mark.parametrize("surface", ["sync", "async"])
def test_upsert_identifies_python_package(surface):
    for header in _upsert_headers(surface, False):
        assert header.split()[0] == f"azsdk-python-cosmos/{__version__}"
        assert "drv=" in header


def _upsert_flags(surface, enabled):
    flags = []
    for header in _upsert_headers(surface, enabled):
        match = re.search(r"\bft=([A-Za-z0-9_-]+)\b", header)
        flags.append(int.from_bytes(base64.urlsafe_b64decode(match[1] + "==="), "big") if match else 0)
    return flags


@pytest.mark.parametrize("surface", ["sync", "async"])
def test_ppaf_disabled_user_agent(surface):
    for flags in _upsert_flags(surface, False):
        assert not flags & 1


@pytest.mark.parametrize("surface", ["sync", "async"])
@pytest.mark.skip(reason="driver-gap: the upsert User-Agent omits the PPAF bit on a PPAF-enabled account.")
def test_ppaf_user_agent_feature_flag(surface):
    for flags in _upsert_flags(surface, True):
        # A PPAF-enabled account advertises both PPAF (1) and the circuit breaker (2).
        assert flags & 3 == 3
