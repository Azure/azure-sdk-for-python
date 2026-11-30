# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Live tests that call the compiled extension's functions directly, with a real client
handle, against the local Cosmos DB Emulator.

Some tests also compare results with the old request path (``core-python``).
"""

import asyncio
from copy import deepcopy
from dataclasses import replace
import inspect
import json
import logging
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
from azure.cosmos._helpers._request_item import build_read_item_request
from azure.cosmos._helpers._request_throughput import (
    build_get_throughput_request,
    build_replace_throughput_request,
)
from azure.cosmos.exceptions import CosmosHttpResponseError, CosmosResourceNotFoundError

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

    No other test's resources are used. Provides a client on the old request path, a
    client on the current request path, the created resources and a real client handle.
    """
    endpoint, key = os.environ["ACCOUNT_HOST"], os.environ["ACCOUNT_KEY"]
    assert urlsplit(endpoint).hostname in (
        "localhost",
        "127.0.0.1",
        "::1",
    ), "These tests need the local Cosmos DB Emulator, not a cloud account."
    with CosmosClient(endpoint, key, _backend="core-python") as old_path_client:
        database = old_path_client.create_database("binding_contract_" + uuid.uuid4().hex)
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
            offers = list(old_path_client.client_connection.QueryOffers(offer_query))
            assert len(offers) == 1
            with CosmosClient(endpoint, key, _backend="rust") as client:
                yield SimpleNamespace(
                    old_path_client=old_path_client,
                    client=client,
                    database=database,
                    container=container,
                    item=dict(item),
                    offer=offers[0],
                    offer_query=offer_query,
                    handle=client._adapter._ensure_driver_handle(),
                )
        finally:
            old_path_client.delete_database(database.id)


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
    real client handle, and return its raw result. ``read_all_items`` goes through
    ``fetch_page_with_cursor`` with a cursor.
    """
    uses_cursor = operation == "read_all_items"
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
@pytest.mark.parametrize("attempts", [False, True])
@pytest.mark.parametrize("timeout", [None, 30])
@pytest.mark.parametrize("operation", POINT_OPERATIONS)
def test_binding_point_operations_return_service_results(account, asynchronous, attempts, timeout, operation):
    """Compare created/read resources with reads through the old request path on the same emulator."""
    resource_id = "contract_" + uuid.uuid4().hex
    cleanup = None
    if operation == "delete_database":
        database = account.old_path_client.create_database(resource_id)
        cleanup = lambda: account.old_path_client.delete_database(database.id)
    elif operation == "create_database":
        cleanup = lambda: account.old_path_client.delete_database(resource_id)
    elif operation == "create_container":
        cleanup = lambda: account.database.delete_container(resource_id)
    else:
        resource_id = account.database.id
    try:
        response = invoke(
            account,
            operation,
            prepared_request(account, operation, resource_id),
            asynchronous,
            timeout=timeout,
            attempts=attempts,
        )
        if attempts:
            response, diagnostics = response
            assert diagnostics is not None
        status, _, _, body, _ = response
        expected_status = 201 if operation.startswith("create_") else 204 if operation == "delete_database" else 200
        assert status == expected_status
        if operation == "delete_database":
            cleanup = None
            assert not body
            with pytest.raises(CosmosResourceNotFoundError):
                account.old_path_client.get_database_client(resource_id).read()
        elif operation == "create_database":
            assert json.loads(body) == dict(account.old_path_client.get_database_client(resource_id).read())
        elif operation == "read_database":
            assert json.loads(body) == dict(account.database.read())
        elif operation == "create_container":
            assert json.loads(body) == dict(account.database.get_container_client(resource_id).read())
        elif operation == "read_container":
            assert json.loads(body) == dict(account.container.read())
        elif operation == "get_throughput":
            offers = account.old_path_client.client_connection.QueryOffers(account.offer_query)
            assert json.loads(body)["Offers"] == list(offers)
        else:
            assert json.loads(body)["content"]["offerThroughput"] == 500
            assert account.container.get_throughput().offer_throughput == 500
    finally:
        if cleanup is not None:
            try:
                cleanup()
            except CosmosResourceNotFoundError:
                # A failed create or a completed delete can leave nothing to remove.
                logging.getLogger(__name__).info("Owned resource %s is already absent during cleanup", resource_id)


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


@pytest.mark.parametrize("asynchronous", [False, True], ids=["sync", "async"])
@pytest.mark.parametrize("operation", PAGE_OPERATIONS)
def test_binding_pages_return_service_results(account, asynchronous, operation):
    field = (
        "Databases"
        if operation.endswith("databases")
        else "DocumentCollections" if operation.endswith("containers") else "Documents"
    )
    expected = (
        dict(account.database.read())
        if field == "Databases"
        else dict(account.container.read()) if field == "DocumentCollections" else account.item
    )
    prepared = prepared_request(account, operation)
    cursor = _rust._ItemFeedCursor() if operation == "read_all_items" else None
    seen_tokens = set()
    while True:
        status, _, headers, body, _ = invoke(
            account, operation, prepared, asynchronous, timeout=30, cursor=cursor
        )
        assert status == 200
        values = json.loads(body)[field]
        matches = [value for value in values if value["id"] == expected["id"]]
        if matches:
            assert matches == [expected]
            break
        token = headers.get("x-ms-continuation")
        if cursor is not None:
            assert token is None and not cursor.continuation_supported
            assert cursor.has_more, "Owned resource was missing from the live feed"
            continue
        assert token, "Owned resource was missing from the service feed"
        assert token not in seen_tokens, "Service feed repeated a continuation token"
        seen_tokens.add(token)
        prepared = replace(
            prepared, settings=replace(prepared.settings, query=replace(prepared.settings.query, continuation=token))
        )


@pytest.mark.parametrize("asynchronous", [False, True], ids=["sync", "async"])
def test_binding_metadata_matches_core_python_container(account, asynchronous):
    properties = account.container.read()
    result = invoke(account, "get_container_metadata", account.container.container_link, asynchronous, timeout=30)
    assert result == (
        properties["_rid"],
        tuple(properties["partitionKey"]["paths"]),
        properties["partitionKey"]["kind"],
        None,
    )


@pytest.mark.parametrize("asynchronous", [False, True], ids=["sync", "async"])
@pytest.mark.parametrize("level", [None, "Eventual", "ConsistentPrefix", "Session", "BoundedStaleness", "Strong"])
@pytest.mark.parametrize("raw_header", [False, True])
@pytest.mark.parametrize("saved_address", [False, True])
def test_binding_read_address_and_consistency_match_core_python(account, asynchronous, level, raw_header, saved_address):
    """Compare the same stored document; account restrictions are not successful reads."""
    options = {} if level is None else {"consistencyLevel": level}
    headers = {"x-ms-consistency-level": level} if raw_header and level is not None else {}
    target = {"_self": account.item["_self"]} if saved_address else account.item["id"]
    expected_status = 200
    expected = None
    try:
        expected = account.container.read_item(
            target,
            partition_key="Contoso",
            **({"initial_headers": headers} if raw_header else {"request_options": options}),
        )
    except CosmosHttpResponseError as error:
        # A request cannot strengthen the configured account consistency.
        assert level in ("Strong", "BoundedStaleness")
        assert error.status_code == 400
        expected_status = 400
    prepared = build_read_item_request(
        container_link=account.container.container_link,
        item_id=None if saved_address else account.item["id"],
        item_self_link=account.item["_self"] if saved_address else None,
        partition_key_value="Contoso",
        container_rid=None,
        request_options={} if raw_header else options,
    )
    if raw_header:
        prepared = replace(prepared, headers=headers)
    status, _, _, body, _ = invoke(account, "read_item", prepared, asynchronous, timeout=30)
    assert status == expected_status
    if expected_status == 200:
        assert dict(expected) == account.item
        assert json.loads(body) == account.item
