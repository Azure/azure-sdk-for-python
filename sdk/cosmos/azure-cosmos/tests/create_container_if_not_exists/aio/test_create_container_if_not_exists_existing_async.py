# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for
# license information.
# -------------------------------------------------------------------------
"""Async ``create_container_if_not_exists`` returns an existing container unchanged.

Applications often call this every time they start. When the container already
exists, the call reads it and returns it without changing its settings. The
partition key paths passed in must match the existing ones; other settings that
differ are ignored.
"""
from __future__ import annotations

import os
import uuid

import pytest

from azure.cosmos import CosmosClient, exceptions
from azure.cosmos.aio import CosmosClient as AsyncCosmosClient
from azure.cosmos.partition_key import PartitionKey
from common._operation_checks import run_operation_async

pytestmark = [pytest.mark.asyncio, pytest.mark.cosmosEmulator, pytest.mark.cosmosLong]


def _create_sync_client():
    return CosmosClient(os.environ["ACCOUNT_HOST"], os.environ["ACCOUNT_KEY"])


@pytest.fixture(scope="module")
def database_id():
    """A new database for this module, deleted at the end along with everything in it."""
    name = "create_if_not_exists_async_" + uuid.uuid4().hex[:8]
    with _create_sync_client() as client:
        try:
            client.create_database(id=name)
            yield name
        finally:
            try:
                client.delete_database(name)
            except exceptions.CosmosResourceNotFoundError:
                pass


@pytest.fixture
def existing_container_id(database_id):
    """A container that is already there, with settings the call must not change."""
    name = "existing_" + uuid.uuid4().hex[:8]
    with _create_sync_client() as client:
        client.get_database_client(database_id).create_container(
            id=name,
            partition_key=PartitionKey(path="/original", kind="Hash"),
            indexing_policy={
                "indexingMode": "consistent",
                "includedPaths": [{"path": "/*"}],
                "excludedPaths": [{"path": "/excluded/*"}],
            },
        )
    return name


async def test_existing_container_keeps_original_settings_async(database_id, existing_container_id):
    """A different partition key raises an error. Other different settings are ignored and the originals are kept."""
    async with AsyncCosmosClient(os.environ["ACCOUNT_HOST"], os.environ["ACCOUNT_KEY"]) as client:
        database = client.get_database_client(database_id)
        with pytest.raises(ValueError, match=r"/original.* /different"):
            await run_operation_async(client, lambda: database.create_container_if_not_exists(
                id=existing_container_id, partition_key=PartitionKey("/different"),
            ))

        container = await run_operation_async(client, lambda: database.create_container_if_not_exists(
            id=existing_container_id,
            partition_key=PartitionKey(path="/original", kind="Hash"),
            default_ttl=99,
            indexing_policy={"indexingMode": "none"},
        ))
        properties = await container.read()

    assert container.id == existing_container_id
    assert properties["partitionKey"]["paths"] == ["/original"]
    assert properties["indexingPolicy"]["indexingMode"] == "consistent"
    assert "/excluded/*" in [path["path"] for path in properties["indexingPolicy"]["excludedPaths"]]
    assert "defaultTtl" not in properties
