# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for
# license information.
# -------------------------------------------------------------------------
"""Live async ``patch_item(no_response=True)`` behavior on the Rust backend."""

import os
import uuid

import pytest
import pytest_asyncio

from azure.cosmos.aio import CosmosClient
from config.settings import TestSettings
from patch_item._native import assert_native_patch

pytestmark = pytest.mark.cosmosEmulator


@pytest_asyncio.fixture
async def container():
    """Yield an async Rust client and, like legacy, the shared ``/pk`` container created at session start."""
    async with CosmosClient(os.environ["ACCOUNT_HOST"], os.environ["ACCOUNT_KEY"]) as client:
        yield client, client.get_database_client(TestSettings.TEST_DATABASE_ID).get_container_client(
            TestSettings.TEST_MULTI_PARTITION_CONTAINER_ID
        )


@pytest.mark.asyncio
async def test_patch_with_no_response_returns_empty_dict_and_applies_patch_async(container):
    """Async patch_item(no_response=True) returns an empty dict while the patch is still applied on the service."""
    _, orders = container
    item_id = uuid.uuid4().hex
    await orders.create_item({"id": item_id, "pk": "customerA", "n": 1, "label": "before"})

    with assert_native_patch(asynchronous=True):
        result = await orders.patch_item(
            item=item_id, partition_key="customerA",
            patch_operations=[{"op": "set", "path": "/n", "value": 2}],
            no_response=True,
        )

    assert dict(result) == {}
    stored = await orders.read_item(item_id, partition_key="customerA")
    assert stored["n"] == 2
    assert stored["label"] == "before"
