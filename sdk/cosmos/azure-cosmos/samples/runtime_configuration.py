# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Create a runtime with custom connection settings and share it between clients.

Set ACCOUNT_URI and ACCOUNT_KEY. Database sales and container orders must
already contain order-42 with partition key customer-17. This sample only reads.
Run `python runtime_configuration.py` (sync) or add `--async`.
"""

import argparse
import asyncio
import os

from azure.cosmos import ConnectionPoolOptions, CosmosClient, CosmosRuntime
from azure.cosmos.aio import CosmosClient as AsyncCosmosClient


OPTIONS = ConnectionPoolOptions(
    connection_timeout=2,
    data_http_request_timeout=6,
    metadata_http_request_timeout=20,
    idle_connection_timeout=300,
    max_idle_connections_per_endpoint=100,
)


def run_sync(endpoint: str, key: str) -> None:
    """Share one custom runtime between clients with different default time limits."""
    runtime = CosmosRuntime.create(connection_pool=OPTIONS)
    with CosmosClient(endpoint, key, runtime=runtime, timeout=30) as first:
        with CosmosClient(endpoint, key, runtime=runtime, timeout=10) as second:
            orders = second.get_database_client("sales").get_container_client("orders")
            # The first request also sets up the connection to the account. Make it before a call with a short timeout.
            orders.read_item("order-42", partition_key="customer-17")
            print(orders.read_item("order-42", partition_key="customer-17", timeout=2)["id"])
        # Closing the second client does not affect the first client; both use the same runtime.
        orders = first.get_database_client("sales").get_container_client("orders")
        print(orders.read_item("order-42", partition_key="customer-17")["id"])


async def run_async(endpoint: str, key: str) -> None:
    """Create the runtime without blocking the event loop, then share it."""
    runtime = await CosmosRuntime.create_async(connection_pool=OPTIONS)
    async with AsyncCosmosClient(endpoint, key, runtime=runtime, timeout=30) as first:
        async with AsyncCosmosClient(endpoint, key, runtime=runtime, timeout=10) as second:
            orders = second.get_database_client("sales").get_container_client("orders")
            # The first request also sets up the connection to the account. Make it before a call with a short timeout.
            await orders.read_item("order-42", partition_key="customer-17")
            order = await orders.read_item("order-42", partition_key="customer-17", timeout=2)
            print(order["id"])
        orders = first.get_database_client("sales").get_container_client("orders")
        order = await orders.read_item("order-42", partition_key="customer-17")
        print(order["id"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--async", dest="asynchronous", action="store_true")
    args = parser.parse_args()
    if args.asynchronous:
        asyncio.run(run_async(os.environ["ACCOUNT_URI"], os.environ["ACCOUNT_KEY"]))
    else:
        run_sync(os.environ["ACCOUNT_URI"], os.environ["ACCOUNT_KEY"])
