# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Check each read consistency strategy name through both clients on a configured account.

Set ACCOUNT_HOST and ACCOUNT_KEY to run. These tests check acceptance and read
results, not cross-region freshness or the account's replication guarantees.

Account discovery verifies TLS certificates by default. Prefer trusting the
emulator certificate; SSL_CERT_FILE can point to a trusted certificate file.
For a trusted local emulator only, explicitly set
COSMOS_TEST_ALLOW_INSECURE_EMULATOR_TLS=1 to bypass discovery certificate checks.
This exception applies only to HTTPS on localhost or 127.0.0.1.
"""

import os
import uuid

import pytest

from config.account_discovery import read_account

from azure.cosmos import CosmosClient, PartitionKey
from azure.cosmos.aio import CosmosClient as AsyncCosmosClient
from azure.cosmos.exceptions import CosmosHttpResponseError
from common._operation_checks import run_operation, run_operation_async
from common.throughput_fixtures import owned_database

pytestmark = pytest.mark.cosmosEmulator


STRATEGIES = ["Default", "Eventual", "Session", "LatestCommitted", "GlobalStrong"]
SOURCES = ["client", "read"]


def _account_supports_strong_reads(endpoint, key):
    """Read account configuration independently of the SDK under test."""
    account = read_account(endpoint, key)
    return (
        account["userConsistencyPolicy"]["defaultConsistencyLevel"] == "Strong"
        and not account["enableMultipleWriteLocations"]
    )


@pytest.fixture(scope="module")
def consistency_order():
    endpoint, key = os.environ["ACCOUNT_HOST"], os.environ["ACCOUNT_KEY"]
    strong_account = _account_supports_strong_reads(endpoint, key)
    with CosmosClient(endpoint, key) as setup:
        with owned_database(setup, "consistency-review-" + uuid.uuid4().hex) as database:
            container = database.create_container(id="orders", partition_key=PartitionKey(path="/pk"))
            expected = {"id": "order-42", "pk": "customer-17", "value": 1}
            container.create_item(dict(expected))
            yield endpoint, key, database.id, expected, strong_account


def _read_options(source, strategy):
    return {"read_consistency_strategy": strategy} if source == "read" else {}


@pytest.mark.parametrize("strategy", STRATEGIES)
@pytest.mark.parametrize("source", SOURCES)
def test_read_consistency_strategy(consistency_order, source, strategy):
    endpoint, key, database_id, expected, strong_account = consistency_order
    default = strategy if source == "client" else "Session"
    with CosmosClient(endpoint, key, read_consistency_strategy=default) as client:
        container = client.get_database_client(database_id).get_container_client("orders")

        def read(options):
            return run_operation(
                client,
                lambda: container.read_item(expected["id"], partition_key=expected["pk"], **options),
            )

        if strategy == "GlobalStrong" and not strong_account:
            with pytest.raises(
                CosmosHttpResponseError,
                match="only valid against accounts whose default consistency level is Strong",
            ) as caught:
                read(_read_options(source, strategy))
            assert caught.value.status_code == 400
        else:
            actual = read(_read_options(source, strategy))
            assert {field: actual[field] for field in expected} == expected
        if source != "client":
            actual = read({})
            assert {field: actual[field] for field in expected} == expected


@pytest.mark.asyncio
@pytest.mark.parametrize("strategy", STRATEGIES)
@pytest.mark.parametrize("source", SOURCES)
async def test_read_consistency_strategy_async(consistency_order, source, strategy):
    endpoint, key, database_id, expected, strong_account = consistency_order
    default = strategy if source == "client" else "Session"
    async with AsyncCosmosClient(endpoint, key, read_consistency_strategy=default) as client:
        container = client.get_database_client(database_id).get_container_client("orders")

        async def read(options):
            return await run_operation_async(
                client,
                lambda: container.read_item(expected["id"], partition_key=expected["pk"], **options),
            )

        if strategy == "GlobalStrong" and not strong_account:
            with pytest.raises(
                CosmosHttpResponseError,
                match="only valid against accounts whose default consistency level is Strong",
            ) as caught:
                await read(_read_options(source, strategy))
            assert caught.value.status_code == 400
        else:
            actual = await read(_read_options(source, strategy))
            assert {field: actual[field] for field in expected} == expected
        if source != "client":
            actual = await read({})
            assert {field: actual[field] for field in expected} == expected


@pytest.mark.asyncio
@pytest.mark.parametrize("asynchronous", [False, True], ids=["sync", "async"])
async def test_query_strategy_override_survives_later_pages(consistency_order, asynchronous):
    endpoint, key, database_id, _, strong_account = consistency_order
    # On a non-Strong account, inheriting GlobalStrong on any page would fail.
    client_options = {"read_consistency_strategy": "Session" if strong_account else "GlobalStrong"}
    pk = uuid.uuid4().hex
    expected = {f"{pk}-{index}" for index in range(3)}
    with CosmosClient(endpoint, key) as setup:
        container = setup.get_database_client(database_id).get_container_client("orders")
        for item_id in expected:
            container.create_item({"id": item_id, "pk": pk})

    options = dict(query="SELECT VALUE c.id FROM c", partition_key=pk, max_item_count=1,
                   read_consistency_strategy="Default")
    if asynchronous:
        async with AsyncCosmosClient(endpoint, key, **client_options) as client:
            container = client.get_database_client(database_id).get_container_client("orders")
            pages = [[item async for item in page] async for page in container.query_items(**options).by_page()]
    else:
        with CosmosClient(endpoint, key, **client_options) as client:
            container = client.get_database_client(database_id).get_container_client("orders")
            pages = [list(page) for page in container.query_items(**options).by_page()]
    assert sorted(item for page in pages for item in page) == sorted(expected)
    assert sum(bool(page) for page in pages) == len(expected)
