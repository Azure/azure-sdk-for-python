# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for
# license information.
# -------------------------------------------------------------------------
"""Async ``delete_container`` removes the container, and deleting a container that doesn't exist raises a 404 error."""

import os
import uuid

import pytest

from azure.cosmos import CosmosClient, exceptions
from azure.cosmos.aio import CosmosClient as AsyncCosmosClient
from azure.cosmos.partition_key import PartitionKey
from common._operation_checks import run_operation_async

pytestmark = [
    pytest.mark.asyncio,
    pytest.mark.cosmosEmulator,
    pytest.mark.cosmosLong,
    pytest.mark.cosmosAADLong,
]


def _client():
    return AsyncCosmosClient(
        os.environ["ACCOUNT_HOST"], os.environ["ACCOUNT_KEY"]
    )


@pytest.fixture(scope="module")
def owned_database():
    name = "delete_container_a_" + uuid.uuid4().hex
    with CosmosClient(
        os.environ["ACCOUNT_HOST"], os.environ["ACCOUNT_KEY"]
    ) as admin:
        try:
            yield admin.create_database(name)
        finally:
            try:
                admin.delete_database(name)
            except exceptions.CosmosResourceNotFoundError:
                pass


def _target(database, name, kind):
    if kind == "mapping":
        return {"id": name}
    if kind == "proxy":
        return database.get_container_client(name)
    return name



@pytest.mark.parametrize("target_kind", ["name", "mapping", "proxy"])
async def test_delete_container_returns_empty_result_and_repeat_delete_raises_not_found_async(
    owned_database, target_kind
):
    """Deleting by name, by a dict with the id, or by a ContainerProxy returns an empty
    result that carries the response headers of the delete. Deleting again raises 404.
    """
    name = "container_" + uuid.uuid4().hex
    owned_database.create_container(name, PartitionKey(path="/id"))

    async with _client() as client:
        database = client.get_database_client(owned_database.id)
        target = _target(database, name, target_kind)
        result = await run_operation_async(
            client, lambda: database.delete_container(target, timeout=30)
        )
        assert result == {}
        headers = result.get_response_headers()
        assert headers["x-ms-activity-id"]
        assert float(headers["x-ms-request-charge"]) > 0
        with pytest.raises(exceptions.CosmosResourceNotFoundError):
            await run_operation_async(
                client, lambda: database.delete_container(target, timeout=30)
            )

    with pytest.raises(exceptions.CosmosResourceNotFoundError):
        owned_database.get_container_client(name).read()


@pytest.mark.parametrize("used", [False, True], ids=["missing", "used"])
async def test_delete_used_or_missing_container_async(
    owned_database, used
):
    """If the client has already written an item to the container, deleting it returns an
    empty result with the delete's response headers. If the container doesn't exist, the
    delete raises 404.
    """
    name = "resolution_" + uuid.uuid4().hex
    if used:
        owned_database.create_container(name, PartitionKey(path="/id"))

    async def delete():
        async with _client() as client:
            database = client.get_database_client(owned_database.id)
            if used:
                # Write an item first, so the client already knows about this container before deleting it.
                item = await database.get_container_client(name).create_item(
                    {"id": "order-1", "value": 42},
                    no_response=False,
                )
                assert item["id"] == "order-1" and item["value"] == 42
            return await run_operation_async(
                client,
                lambda: database.delete_container(name, timeout=30),
            )

    if used:
        result = await delete()
        assert result == {}
        assert result.get_response_headers()["x-ms-activity-id"]
    else:
        with pytest.raises(exceptions.CosmosResourceNotFoundError):
            await delete()
    with pytest.raises(exceptions.CosmosResourceNotFoundError):
        owned_database.get_container_client(name).read()
