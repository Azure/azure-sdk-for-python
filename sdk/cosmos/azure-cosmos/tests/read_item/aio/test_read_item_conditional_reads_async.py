# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for
# license information.
# -------------------------------------------------------------------------
"""Live async conditional (etag + match_condition) ``read_item`` behavior."""

import os
import uuid

import pytest
import pytest_asyncio

from azure.core import MatchConditions
from azure.cosmos import PartitionKey
from azure.cosmos.aio import CosmosClient
from common._operation_checks import run_operation_async

pytestmark = pytest.mark.cosmosEmulator


@pytest_asyncio.fixture
async def container():
    """Yield an async client and a ``/pk`` container in an owned database deleted afterwards."""
    async with CosmosClient(os.environ["ACCOUNT_HOST"], os.environ["ACCOUNT_KEY"]) as client:
        database = await client.create_database("read_conditional_aio_" + uuid.uuid4().hex)
        try:
            yield client, await database.create_container("orders", partition_key=PartitionKey(path="/pk"))
        finally:
            await client.delete_database(database.id)


@pytest.mark.asyncio
async def test_read_with_unchanged_etag_if_modified_returns_empty_not_modified_result_async(container):
    """Async read with the current etag and IfModified returns an empty CosmosDict (304) carrying the etag.

    This is the cache-validation idiom: the item is unchanged, so the call succeeds with no body and
    the response headers expose the still-current etag.
    """
    client, orders = container
    item_id = uuid.uuid4().hex
    current_etag = (await orders.create_item({"id": item_id, "pk": "a", "value": 1})).get_response_headers()["etag"]

    result = await run_operation_async(client, lambda: orders.read_item(
        item_id, partition_key="a", etag=current_etag, match_condition=MatchConditions.IfModified,
    ))

    assert len(result) == 0, dict(result)
    headers = result.get_response_headers()
    assert headers.get("etag") == current_etag, sorted(headers)


@pytest.mark.asyncio
async def test_read_with_if_not_modified_is_rejected_async(container):
    """The service does not check If-Match on an item read, so IfNotModified raises TypeError before sending."""
    _, orders = container
    item_id = uuid.uuid4().hex
    created = await orders.create_item({"id": item_id, "pk": "a", "value": 1}, no_response=False)

    with pytest.raises(TypeError, match=r"read_item\(\) does not support If-Match conditions"):
        await orders.read_item(
            item_id, partition_key="a", etag=created["_etag"], match_condition=MatchConditions.IfNotModified,
        )
