# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Owned, separately deployed UDF for query invocation tests."""

from contextlib import contextmanager
import os
import uuid

from azure.cosmos import CosmosClient, PartitionKey
from config.account_discovery import create_test_udf


REVIEW_BAND = """function reviewBand(total) {
    if (typeof total !== "number" || !isFinite(total) || total < 0) {
        throw new Error("Order total must be a finite non-negative number.");
    }
    return total >= 500 ? "manual" : "standard";
}"""


@contextmanager
def deployed_review_band():
    database_id = "query_deployed_udf_" + uuid.uuid4().hex
    endpoint, key = os.environ["ACCOUNT_HOST"], os.environ["ACCOUNT_KEY"]
    with CosmosClient(endpoint, key) as setup_client:
        database = setup_client.create_database(database_id)
        try:
            print(f"\nOwned UDF query database: {database_id}")
            container = database.create_container(
                id="orders", partition_key=PartitionKey(path="/customerId"),
            )
            container_link = f"dbs/{database_id}/colls/orders"
            deployed = create_test_udf(endpoint, key, container_link, {"id": "reviewBand", "body": REVIEW_BAND})
            assert deployed["id"] == "reviewBand"
            for item in (
                {"id": "order-42", "customerId": "customer-42", "type": "order", "total": 25},
                {"id": "order-43", "customerId": "customer-42", "type": "order", "total": 750},
                {"id": "order-44", "customerId": "customer-43", "type": "order", "total": 900},
            ):
                container.create_item(item)
            yield database_id
        finally:
            setup_client.delete_database(database_id)
            print(f"Deleted owned UDF query database: {database_id}")
