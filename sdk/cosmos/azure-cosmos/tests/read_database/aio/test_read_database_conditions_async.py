# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for
# license information.
# -------------------------------------------------------------------------
"""Async ``DatabaseProxy.read`` does not support If-Match, so it raises ``TypeError`` before anything is sent."""
from __future__ import annotations

import os
import uuid

import pytest
from azure.core import MatchConditions

from azure.cosmos import CosmosClient
from azure.cosmos.aio import CosmosClient as AsyncCosmosClient
from azure.cosmos.exceptions import CosmosResourceNotFoundError


@pytest.fixture(scope="module")
def readable_database_id():
    database_id = "rust_read_db_async_" + uuid.uuid4().hex[:12]
    with CosmosClient(os.environ["ACCOUNT_HOST"], os.environ["ACCOUNT_KEY"]) as client:
        try:
            client.create_database(database_id)
            yield database_id
        finally:
            try:
                client.delete_database(database_id)
            except CosmosResourceNotFoundError:
                pass


@pytest.mark.cosmosLong
@pytest.mark.asyncio
async def test_read_database_with_if_match_is_rejected_async_rust(readable_database_id):
    """The service does not check If-Match on a database read, so the SDK rejects it instead of ignoring it."""
    async with AsyncCosmosClient(os.environ["ACCOUNT_HOST"], os.environ["ACCOUNT_KEY"]) as client:
        database = client.get_database_client(readable_database_id)
        with pytest.raises(TypeError, match=r"read\(\) does not support If-Match conditions"):
            await database.read(etag='"stale-version"', match_condition=MatchConditions.IfNotModified)
        assert (await database.read())["id"] == readable_database_id
