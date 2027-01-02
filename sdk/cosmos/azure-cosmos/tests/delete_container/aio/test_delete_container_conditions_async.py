# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for
# license information.
# -------------------------------------------------------------------------
"""Async ``delete_container`` with ``etag`` and ``match_condition``: a condition that isn't met raises 412 and keeps the container; a condition that is met deletes it.
If-None-Match is not supported, so ``IfMissing`` and ``IfModified`` raise ``TypeError`` before anything is sent."""

import os
import uuid

import pytest
from azure.core import MatchConditions

from azure.cosmos import CosmosClient, exceptions
from azure.cosmos.aio import CosmosClient as AsyncCosmosClient
from azure.cosmos.partition_key import PartitionKey
from common._operation_checks import run_operation_async

pytestmark = [pytest.mark.asyncio, pytest.mark.cosmosEmulator]


@pytest.fixture(scope="module")
def owned_database():
    name = "delete_container_cond_a_" + uuid.uuid4().hex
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


async def _delete(database_id, name, **options):
    async with AsyncCosmosClient(
        os.environ["ACCOUNT_HOST"], os.environ["ACCOUNT_KEY"]
    ) as client:
        database = client.get_database_client(database_id)
        return await run_operation_async(
            client, lambda: database.delete_container(name, timeout=30, **options)
        )


@pytest.mark.cosmosLong
async def test_delete_container_with_stale_etag_raises_precondition_failed_async(
    owned_database,
):
    # Rejected conditional deletion preserves the container.
    """A delete with an etag the container no longer has and ``IfNotModified`` fails with 412, and the container is kept."""
    name = "conditional_" + uuid.uuid4().hex
    owned_database.create_container(name, PartitionKey(path="/id"))

    with pytest.raises(exceptions.CosmosHttpResponseError) as raised:
        await _delete(
            owned_database.id,
            name,
            etag='"deliberately-stale"',
            match_condition=MatchConditions.IfNotModified,
        )

    assert raised.value.status_code == 412
    assert owned_database.get_container_client(name).read()["id"] == name


@pytest.mark.cosmosLong
@pytest.mark.skip(
    reason="After the service rejects a container delete with 412, later item reads "
    "on the same client fail with 503 even though the item still exists. Re-enable once this is fixed."
)
async def test_item_read_after_rejected_container_delete_preserves_session_async(
    owned_database,
):
    """A rejected container delete must not break later reads of an existing item."""
    async with AsyncCosmosClient(
        os.environ["ACCOUNT_HOST"],
        os.environ["ACCOUNT_KEY"],
        read_consistency_strategy="Session",
    ) as client:
        database = client.get_database_client(owned_database.id)
        container = await database.create_container(
            "session_" + uuid.uuid4().hex, PartitionKey(path="/id")
        )
        item = await container.create_item({"id": "order-42", "total": 149.50}, no_response=False)
        assert await container.read_item(item["id"], partition_key=item["id"]) == item

        with pytest.raises(exceptions.CosmosHttpResponseError) as raised:
            await run_operation_async(
                client,
                lambda: database.delete_container(
                    container.id,
                    etag='"deliberately-stale"',
                    match_condition=MatchConditions.IfNotModified,
                    timeout=30,
                ),
            )

        assert raised.value.status_code == 412
        assert (
            await container.read_item(item["id"], partition_key=item["id"], timeout=45)
            == item
        )


@pytest.mark.parametrize("options", [
    {"match_condition": MatchConditions.IfMissing},
    {"etag": '"other-version"', "match_condition": MatchConditions.IfModified},
], ids=["IfMissing", "IfModified"])
async def test_delete_container_with_if_none_match_condition_is_rejected_async(owned_database, options):
    """A delete with ``IfMissing`` or ``IfModified`` raises ``TypeError`` before sending, and the container is kept."""
    name = "conditional_" + uuid.uuid4().hex
    owned_database.create_container(name, PartitionKey(path="/id"))

    async with AsyncCosmosClient(os.environ["ACCOUNT_HOST"], os.environ["ACCOUNT_KEY"]) as client:
        with pytest.raises(TypeError, match=(
            r"delete_container\(\) does not support If-None-Match conditions\. "
            r"To delete only if the container ETag still matches, pass etag with MatchConditions\.IfNotModified\."
        )):
            await client.get_database_client(owned_database.id).delete_container(name, **options)

    assert owned_database.get_container_client(name).read()["id"] == name
