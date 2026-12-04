# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Live tests that call the compiled extension's functions directly, with a real client
handle, against the local Cosmos DB Emulator.
"""

import asyncio
from copy import deepcopy
import inspect
import json
import os
from types import SimpleNamespace
from urllib.parse import urlsplit
import uuid

import pytest

from azure.cosmos import CosmosClient, PartitionKey, _rust
from azure.cosmos._backend.binding_adapter import build_binding_request_from_page
from azure.cosmos._backend.contracts import PreparedPageRequest
from azure.cosmos._helpers._request_container import (
    build_create_container_prepared,
    build_read_container_prepared,
)
from azure.cosmos._helpers._request_database import (
    build_create_database_prepared,
    build_delete_database_prepared,
    build_read_database_prepared,
)
from azure.cosmos._helpers._request_throughput import (
    build_get_throughput_request,
    build_replace_throughput_request,
)

pytestmark = [pytest.mark.cosmosEmulator]

PAGE_OPERATIONS = (
    "query_items",
    "read_all_items",
    "list_databases",
    "query_databases",
    "list_containers",
    "query_containers",
)
POINT_OPERATIONS = (
    "create_database",
    "read_database",
    "delete_database",
    "create_container",
    "read_container",
    "get_throughput",
    "replace_throughput",
)


@pytest.fixture(scope="module")
def account():
    """Create one database for this file, with one container (``orders``), one item and
    the container's throughput offer, and delete the database afterwards.

    No other test's resources are used. Provides the created resources, a real client handle, and
    public proxies for checking persisted resources.
    """
    endpoint, key = os.environ["ACCOUNT_HOST"], os.environ["ACCOUNT_KEY"]
    assert urlsplit(endpoint).hostname in (
        "localhost",
        "127.0.0.1",
        "::1",
    ), "These tests need the local Cosmos DB Emulator, not a cloud account."
    with CosmosClient(endpoint, key) as client:
        database = client.create_database("binding_contract_" + uuid.uuid4().hex)
        try:
            container = database.create_container(
                "orders", partition_key=PartitionKey(path="/pk"), offer_throughput=400
            )
            item = container.create_item({"id": "order-42", "pk": "Contoso", "amount": 25})
            properties = container.read()
            offer_query = {
                "query": "SELECT * FROM root r WHERE r.resource=@link",
                "parameters": [{"name": "@link", "value": properties["_self"]}],
            }
            offer = container.get_throughput().properties
            assert offer["resource"] == properties["_self"]
            yield SimpleNamespace(
                client=client,
                database=database,
                container=container,
                item=dict(item),
                offer=dict(offer),
                offer_query=offer_query,
                handle=client._adapter._ensure_driver_handle(),
            )
        finally:
            client.delete_database(database.id)


def prepared_request(account, operation, resource_id=None):
    """Build the prepared request for one operation with the SDK's own request builders,
    using this file's database and container. ``resource_id`` names the database or
    container to create, read or delete.
    """
    database_link = "dbs/" + account.database.id
    container_link = database_link + "/colls/orders"
    resource_id = resource_id or account.database.id
    if operation == "create_database":
        return build_create_database_prepared({"id": resource_id}, {})
    if operation == "read_database":
        return build_read_database_prepared(resource_id, {})
    if operation == "delete_database":
        return build_delete_database_prepared("dbs/" + resource_id, {})
    if operation == "create_container":
        return build_create_container_prepared(
            database_link,
            {
                "id": resource_id,
                "partitionKey": {"paths": ["/pk"], "kind": "Hash"},
            },
            {"offerThroughput": 400},
        )
    if operation == "read_container":
        return build_read_container_prepared(container_link, {})
    if operation in ("get_throughput", "replace_throughput"):
        common = {"resource_link": container_link, "request_options": {}, "default_headers": {}}
        if operation == "get_throughput":
            return build_get_throughput_request(offer_query=account.offer_query, **common)
        offer = deepcopy(account.offer)
        offer["content"]["offerThroughput"] = 500
        return build_replace_throughput_request(offer_body=offer, **common)
    link = (
        "" if operation.endswith("databases") else database_link if operation.endswith("containers") else container_link
    )
    return build_binding_request_from_page(
        PreparedPageRequest(
            op=operation,
            container_link=link,
            query="SELECT * FROM c",
        )
    )


def invoke(account, operation, prepared, asynchronous, timeout=None, attempts=False, cursor=None):
    """Call the compiled extension's sync or async function for one operation with the
    real client handle, and return its raw result. Item queries and item feeds
    use a cursor to track the next page.
    """
    uses_cursor = operation in ("read_all_items", "query_items")
    name = "fetch_page_with_cursor" if uses_cursor else operation
    function = getattr(_rust, name + ("_async" if asynchronous else ""))
    args = (account.handle, prepared)
    if uses_cursor:
        args += (cursor if cursor is not None else _rust._ItemFeedCursor(),)
    kwargs = {"timeout_seconds": timeout}
    if "include_attempts" in inspect.signature(function).parameters:
        kwargs["include_attempts"] = attempts

    async def run():
        return await function(*args, **kwargs)

    return asyncio.run(run()) if asynchronous else function(*args, **kwargs)


@pytest.mark.parametrize("asynchronous", [False, True], ids=["sync", "async"])
@pytest.mark.parametrize("operation", POINT_OPERATIONS + PAGE_OPERATIONS + ("get_container_metadata",))
@pytest.mark.parametrize("seconds", [0, -1, float("inf"), float("nan"), 2**64])
def test_invalid_time_limit_is_rejected_with_real_client_handle_rust(account, asynchronous, operation, seconds):
    """An invalid time limit (zero, negative, infinite, not a number, or too large) is
    rejected with a ValueError that names timeout_seconds. The test uses a real client
    handle, so the error cannot come from a missing handle.
    """
    resource_id = (
        "must_not_delete_" + uuid.uuid4().hex
        if operation == "delete_database"
        else "orders" if operation == "create_container" else account.database.id
    )
    prepared = (
        account.container.container_link
        if operation == "get_container_metadata"
        else prepared_request(account, operation, resource_id)
    )
    with pytest.raises(ValueError, match="timeout_seconds"):
        invoke(account, operation, prepared, asynchronous, timeout=seconds)


@pytest.mark.parametrize("asynchronous", [False, True], ids=["sync", "async"])
@pytest.mark.parametrize("seconds", [None, 30.25, 30])
def test_listing_databases_accepts_time_limits_rust(account, asynchronous, seconds):
    """Listing databases works with no time limit, with a fractional number of seconds
    (30.25) and with whole seconds (30), in both the sync and async calls, and returns a
    normal page of databases. The time limits are long so that requests to the emulator
    have time to finish.
    """
    prepared = prepared_request(account, "list_databases")
    status, _, headers, body, _ = invoke(
        account, "list_databases", prepared, asynchronous, timeout=seconds
    )
    assert status == 200
    assert headers["x-ms-activity-id"]
    rows = json.loads(body)["Databases"]
    assert isinstance(rows, list) and rows
    assert all({"id", "_rid", "_etag", "_ts", "_self"}.issubset(row) for row in rows)
