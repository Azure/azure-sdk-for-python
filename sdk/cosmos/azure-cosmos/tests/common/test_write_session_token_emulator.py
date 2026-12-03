# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Check that a read with a session token from the future fails, on the
single-write-region localhost emulator.

Set ACCOUNT_KEY (or COSMOS_EMULATOR_KEY), then run:
python -m pytest --confcutdir=tests/common tests/common/test_write_session_token_emulator.py -q -s

Only uniquely named test resources are created and deleted. This does not test
multi-region replication, failover, or tokens from a recreated container.
"""

import asyncio
import os
import uuid

import pytest

from config.account_discovery import read_account

from azure.cosmos import CosmosClient, PartitionKey, exceptions
from azure.cosmos.aio import CosmosClient as AsyncCosmosClient


HOST = "https://localhost:8081"
CUSTOMER = "customer-17"
SESSION_HEADER = "x-ms-session-token"


@pytest.fixture(scope="module")
def orders():
    key = os.environ.get("COSMOS_EMULATOR_KEY") or os.environ["ACCOUNT_KEY"]
    with CosmosClient(HOST, key, read_consistency_strategy="Session") as setup:
        account = read_account(HOST, key)
        assert not account["enableMultipleWriteLocations"]
        assert len(account["writableLocations"]) <= 1
        database_id = "write-token-review-" + uuid.uuid4().hex
        database = setup.create_database(database_id)
        try:
            container = database.create_container(
                id="orders", partition_key=PartitionKey(path="/customerId"),
            )
            first = container.create_item(
                {"id": "first-order", "customerId": CUSTOMER, "status": "approved"},
            )
            older_token = first.get_response_headers()[SESSION_HEADER]
            assert older_token
            yield key, database_id, container, older_token
        finally:
            setup.delete_database(database_id)
            with pytest.raises(exceptions.CosmosResourceNotFoundError):
                setup.get_database_client(database_id).read()


def _future_token(token):
    partition, vector = token.split(":", 1)
    parts = vector.split("#")
    assert len(parts) >= 2, f"Unexpected emulator session-token format: {token!r}"
    parts[1] = str(int(parts[1]) + 1_000_000)
    return partition + ":" + "#".join(parts)


@pytest.mark.cosmosEmulator
@pytest.mark.parametrize("asynchronous", [False, True], ids=["sync", "async"])
def test_future_token_is_enforced_on_a_read_rust(orders, asynchronous):
    """A read that sends a session token far ahead of the service's current session
    fails instead of returning the item.
    """
    key, database_id, setup, _ = orders
    read = setup.read_item("first-order", partition_key=CUSTOMER)
    token = _future_token(read.get_response_headers()[SESSION_HEADER])
    expected_status = (503, 20310)
    with pytest.raises(exceptions.CosmosHttpResponseError) as failure:
        if asynchronous:
            async def run():
                async with AsyncCosmosClient(HOST, key, read_consistency_strategy="Session") as client:
                    container = client.get_database_client(database_id).get_container_client("orders")
                    await container.read_item("first-order", partition_key=CUSTOMER, session_token=token)

            asyncio.run(run())
        else:
            with CosmosClient(HOST, key, read_consistency_strategy="Session") as client:
                container = client.get_database_client(database_id).get_container_client("orders")
                container.read_item("first-order", partition_key=CUSTOMER, session_token=token)
    assert (failure.value.status_code, failure.value.sub_status) == expected_status
