# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Read request charges and diagnostics with or without operation logging.

Set ACCOUNT_URI and ACCOUNT_KEY. Use an existing sales database and orders
container with order-42 in partition customer-17. This sample only reads.
Run `python operation_diagnostics.py` or add `--async`.
"""

import argparse
import asyncio
import logging
import os

from azure.cosmos import CosmosClient
from azure.cosmos.aio import CosmosClient as AsyncCosmosClient
from azure.cosmos.exceptions import CosmosHttpResponseError


def print_summary(result):
    print("Request charge:", result.get_response_headers().get("x-ms-request-charge"))
    if result.diagnostics is not None:
        print("Duration (ms):", result.diagnostics.duration_ms)


def run_sync(endpoint: str, key: str) -> None:
    with CosmosClient(
        endpoint, key, logger=logging.getLogger("orders.cosmos"), enable_diagnostics_logging=True
    ) as client:
        orders = client.get_database_client("sales").get_container_client("orders")
        order = orders.read_item("order-42", partition_key="customer-17", enable_diagnostics_logging=False)
        print_summary(order)

        results = orders.query_items("SELECT c.id FROM c", partition_key="customer-17", max_item_count=10)
        for page in results.by_page():
            print("Order IDs:", [item["id"] for item in page])
            print_summary(results)


async def run_async(endpoint: str, key: str) -> None:
    async with AsyncCosmosClient(
        endpoint, key, logger=logging.getLogger("orders.cosmos"), enable_diagnostics_logging=True
    ) as client:
        orders = client.get_database_client("sales").get_container_client("orders")
        order = await orders.read_item("order-42", partition_key="customer-17", enable_diagnostics_logging=False)
        print_summary(order)

        results = orders.query_items("SELECT c.id FROM c", partition_key="customer-17", max_item_count=10)
        async for page in results.by_page():
            print("Order IDs:", [item["id"] async for item in page])
            print_summary(results)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--async", dest="asynchronous", action="store_true")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    try:
        if args.asynchronous:
            asyncio.run(run_async(os.environ["ACCOUNT_URI"], os.environ["ACCOUNT_KEY"]))
        else:
            run_sync(os.environ["ACCOUNT_URI"], os.environ["ACCOUNT_KEY"])
    except CosmosHttpResponseError as error:
        print("HTTP status:", error.status_code, "Substatus:", error.sub_status)
        if error.diagnostics is not None:
            print("Failed operation duration (ms):", error.diagnostics.duration_ms)
        raise
