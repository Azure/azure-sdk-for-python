# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for
# license information.
# -------------------------------------------------------------------------
"""Async ``create_container`` stores the settings the caller asked for.

A partition key cannot be changed after creation, so the stored settings must
be exactly what was requested.
"""

from __future__ import annotations

import os
import uuid

import pytest

from azure.cosmos import CosmosClient, exceptions
from azure.cosmos.aio import CosmosClient as AsyncCosmosClient
from azure.cosmos.partition_key import PartitionKey
from common._operation_checks import run_operation_async

pytestmark = [pytest.mark.asyncio, pytest.mark.cosmosLong]


def _create_client():
    return AsyncCosmosClient(
        os.environ["ACCOUNT_HOST"], os.environ["ACCOUNT_KEY"]
    )


@pytest.fixture(scope="module")
def database_id():
    """A new database shared by the tests in this file.

    It is deleted, with everything in it, after they finish.
    """
    name = "create_container_a_" + uuid.uuid4().hex[:8]
    with CosmosClient(
        os.environ["ACCOUNT_HOST"], os.environ["ACCOUNT_KEY"]
    ) as client:
        try:
            client.create_database(id=name)
            yield name
        finally:
            try:
                client.delete_database(name)
            except exceptions.CosmosResourceNotFoundError:
                pass


@pytest.mark.parametrize("version", [1, 2])
async def test_create_container_stores_explicit_partition_key_and_indexing_policy_async(
    database_id, version,
):
    """A container created with an explicit partition key and indexing policy keeps both."""
    async with _create_client() as client:
        database = client.get_database_client(database_id)
        container = await run_operation_async(
            client,
            lambda: database.create_container(
                id="explicit_" + uuid.uuid4().hex[:8],
                partition_key=PartitionKey(path="/pk", kind="Hash", version=version),
                indexing_policy={
                    "indexingMode": "consistent",
                    "automatic": True,
                    "includedPaths": [{"path": "/*"}],
                    "excludedPaths": [{"path": "/excluded/*"}],
                },
            ),
        )
        properties = await container.read()

    assert properties["partitionKey"]["paths"] == ["/pk"]
    assert properties["partitionKey"]["kind"] == "Hash"
    assert properties["partitionKey"]["version"] == version
    policy = properties["indexingPolicy"]
    assert policy["indexingMode"] == "consistent"
    assert policy["automatic"] is True
    assert [path["path"] for path in policy["includedPaths"]] == ["/*"]
    assert "/excluded/*" in [path["path"] for path in policy["excludedPaths"]]


async def test_create_container_persists_ttl_and_unique_keys_and_returns_headers_async(
    database_id,
):
    """default_ttl and unique_key_policy are stored, and the returned
    properties carry the response headers of the create request.
    """
    async with _create_client() as client:
        database = client.get_database_client(database_id)

        container, properties = await run_operation_async(
            client,
            lambda: database.create_container(
                "options_" + uuid.uuid4().hex[:8],
                PartitionKey(path="/tenant"),
                default_ttl=3600,
                unique_key_policy={"uniqueKeys": [{"paths": ["/code"]}]},
                timeout=10,
                initial_headers={"x-my-app": "provisioner"},
                return_properties=True,
            ),
        )

        headers = properties.get_response_headers()
        assert float(headers["x-ms-request-charge"]) > 0
        assert headers["x-ms-activity-id"]
        headers["x-ms-request-charge"] = "changed"
        assert properties.get_response_headers()["x-ms-request-charge"] != "changed"
        assert container.id == properties["id"]
        assert properties["defaultTtl"] == 3600
        assert properties["uniqueKeyPolicy"] == {"uniqueKeys": [{"paths": ["/code"]}]}

        stored = await container.read()
        assert stored["defaultTtl"] == 3600
        assert stored["uniqueKeyPolicy"] == {"uniqueKeys": [{"paths": ["/code"]}]}
