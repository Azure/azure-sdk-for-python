# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for
# license information.
# -------------------------------------------------------------------------
# Rust behavior test
"""Live test (async client): a session token passed to ``create_item`` reaches the compiled
part of the SDK (azure.cosmos._rust) unchanged.
"""

import os
import uuid

import pytest

from azure.cosmos import CosmosClient as SyncCosmosClient, PartitionKey
from azure.cosmos.aio import CosmosClient
from azure.cosmos.aio._backend import binding_adapter
from azure.cosmos.exceptions import CosmosResourceNotFoundError
from common._rust_checks import run_on_rust_async

pytestmark = pytest.mark.cosmosEmulator


@pytest.fixture
def container_ids():
    """Own a database with one ``/pk`` container and delete it afterwards."""
    with SyncCosmosClient(os.environ["ACCOUNT_HOST"], os.environ["ACCOUNT_KEY"], _backend="rust") as client:
        database = client.create_database("create_session_aio_" + uuid.uuid4().hex)
        try:
            database.create_container("orders", partition_key=PartitionKey(path="/pk"))
            yield database.id, "orders"
        finally:
            client.delete_database(database.id)
            with pytest.raises(CosmosResourceNotFoundError):
                database.read()


@pytest.mark.asyncio
async def test_create_forwards_service_issued_session_token_unchanged_async_rust(container_ids, monkeypatch):
    """A session token from the service reaches azure.cosmos._rust unchanged.

    One async client creates an item and keeps the session token from the response. A second
    async client creates another item with that token. The create succeeds, and the one call to
    azure.cosmos._rust ``create_item`` carried the same token.
    """
    database_id, container_id = container_ids
    async with CosmosClient(os.environ["ACCOUNT_HOST"], os.environ["ACCOUNT_KEY"], _backend="rust") as seeder:
        container = seeder.get_database_client(database_id).get_container_client(container_id)
        seed_body = {"id": uuid.uuid4().hex, "pk": "a"}
        seed = await container.create_item(body=seed_body)
        assert seed["id"] == seed_body["id"] and seed["pk"] == "a"
        token = seed.get_response_headers()["x-ms-session-token"]
    assert token, "Seed create must return a service-issued token"

    select = binding_adapter._binding_function_for_op
    real_create = select("create_item")
    sent_ids = []

    async def capture(handle, prepared, **kwargs):
        assert prepared.settings.session_token == token, "azure.cosmos._rust must receive the token unchanged"
        sent_ids.append(prepared.item_id)
        return await real_create(handle, prepared, **kwargs)

    monkeypatch.setattr(
        binding_adapter, "_binding_function_for_op",
        lambda operation: capture if operation == "create_item" else select(operation),
    )
    body = {"id": uuid.uuid4().hex, "pk": "a"}
    async with CosmosClient(os.environ["ACCOUNT_HOST"], os.environ["ACCOUNT_KEY"], _backend="rust") as client:
        container = client.get_database_client(database_id).get_container_client(container_id)
        created = await run_on_rust_async(
            client, lambda: container.create_item(body=dict(body), session_token=token),
        )

    assert created["id"] == body["id"]
    assert created["pk"] == "a"
    assert sent_ids == [body["id"]], "Expected exactly one create call"
