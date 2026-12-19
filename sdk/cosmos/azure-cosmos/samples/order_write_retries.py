# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Replay one increment and read the updated order in a transactional batch.

Set ACCOUNT_URI and ACCOUNT_KEY for a test account with a sales database and
an orders container partitioned by /customerId. This sample creates and
removes one order in a new, randomly named customer partition.

Run `python order_write_retries.py`. Add `--delete-partition` to request
background deletion of the sample partition instead of deleting the item.
This option requires the delete-by-partition-key feature on the account.
"""

import argparse
import os
import uuid

from azure.cosmos import CosmosClient


def run_sample(orders, *, delete_partition: bool = False) -> None:
    if orders.read()["partitionKey"]["paths"] != ["/customerId"]:
        raise ValueError("Use a test container partitioned by /customerId.")
    customer_id = f"sample-{uuid.uuid4()}"
    order_id = "order-42"
    orders.create_item({"id": order_id, "customerId": customer_id, "quantity": 1})
    try:
        # Simulate losing the first response. Reuse the ID only for the same increment.
        tracking_id = str(uuid.uuid4())
        for _ in range(2):
            orders.patch_item(
                order_id,
                partition_key=customer_id,
                patch_operations=[{"op": "incr", "path": "/quantity", "value": 1}],
                patch_tracking_id=tracking_id,
            )

        # Keep the tracking field and use the version we read for the conditional replacement.
        order = orders.read_item(order_id, partition_key=customer_id)
        print("Quantity after replay (expected 2):", order["quantity"])
        order["status"] = "confirmed"
        results = orders.execute_item_batch(
            batch_operations=[
                ("replace", (order_id, order), {"if_match_etag": order["_etag"]}),
                ("read", (order_id,)),
            ],
            partition_key=customer_id,
            no_response=False,
        )
        print("Updated status:", results[1]["resourceBody"]["status"])
    finally:
        if delete_partition:
            orders.delete_all_items_by_partition_key(partition_key=customer_id)
            print("Requested background deletion of partition:", customer_id)
        else:
            orders.delete_item(order_id, partition_key=customer_id)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--delete-partition", action="store_true")
    args = parser.parse_args()
    with CosmosClient(os.environ["ACCOUNT_URI"], os.environ["ACCOUNT_KEY"]) as client:
        container = client.get_database_client("sales").get_container_client("orders")
        run_sample(container, delete_partition=args.delete_partition)
