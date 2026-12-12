# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Check which consistency headers the client sends on reads and writes."""

import os
import subprocess

from common.local_cosmos_server import item_response, local_cosmos_server
from common.sdk_subprocess import sdk_python_command


def test_read_strategy_precedence_on_wire():
    """A per-request read consistency strategy overrides the client setting, "Default" sends
    none, and writes never send one.
    """
    result = subprocess.run(
        sdk_python_command("from read_item.test_read_strategy_wire_unit import _exercise; _exercise()"),
        env={**os.environ, "AZURE_COSMOS_CONNECTION_POOL_IS_HTTP2_ALLOWED": "false"},
        capture_output=True, text=True, timeout=30, check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr


def _exercise():
    from azure.cosmos import ConnectionPoolOptions, CosmosClient, CosmosRuntime

    order = {"id": "order", "pk": "customer"}

    def respond(request):
        if request.method == "GET" and request.path.rstrip("/").endswith("/docs/order"):
            return 200, order
        return item_response(request)

    runtime = CosmosRuntime.create(connection_pool=ConnectionPoolOptions(proxy_allowed=False))
    def eventual_account():
        return {"userConsistencyPolicy": {
            "defaultConsistencyLevel": "Eventual", "maxStalenessPrefix": 100, "maxIntervalInSeconds": 5,
        }}

    with local_cosmos_server(respond, account_locations=eventual_account) as server:
        with CosmosClient(server.endpoint, "ZmFrZQ==", runtime=runtime, timeout=5,
                          read_consistency_strategy="LatestCommitted") as client:
            container = client.get_database_client("db").get_container_client("coll")
            for options in ({}, {"read_consistency_strategy": "Default"}, {"read_consistency_strategy": "Eventual"}, {}):
                assert container.read_item("order", "customer", **options)["id"] == "order"
            assert container.create_item(order, no_response=False)["id"] == "order"
        with CosmosClient(server.endpoint, "ZmFrZQ==", runtime=runtime, timeout=5) as client:
            container = client.get_database_client("db").get_container_client("coll")
            assert container.read_item("order", "customer")["id"] == "order"
        item_requests = [r for r in server.requests if "/docs" in r.path]
        assert [r.headers.get("x-ms-cosmos-read-consistency-strategy") for r in item_requests] == [
            "LatestCommitted", None, "Eventual", "LatestCommitted", None, None,
        ]
        assert all("x-ms-consistency-level" not in r.headers for r in item_requests)
