# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Async replacement-only assertions from the multi-API compatibility tests."""

import uuid

import pytest
from azure.core import MatchConditions
from azure.cosmos import PartitionKey
from azure.cosmos.aio import CosmosClient
from _fault_evidence import operation_count
from replace_container._container_setup import AsyncReplacementCase


@pytest.mark.cosmosEmulator
class TestBackwardsCompatibilityAsync(AsyncReplacementCase):
    def _create_key_client(self):
        return CosmosClient(self.host, self.key)

    async def test_session_token_compatibility_async(self):
        # A session_token is rejected before any request is sent, even when it is None.
        database = self.client.get_database_client(self.database_id)
        before = operation_count()
        for token in (None, str(uuid.uuid4())):
            with pytest.raises(TypeError, match="session_token"):
                await database.replace_container("orders", PartitionKey(path="/pk"), session_token=token)
        assert operation_count() == before

    async def test_if_modified_is_rejected_before_sending_async(self):
        # replace_container supports only If-Match, so IfModified raises TypeError and the container is unchanged.
        # A fresh client for the database, because the shared one also checks that every call reaches the service.
        database = self.client.get_database_client(self.database_id)
        container = await database.create_container(str(uuid.uuid4()), PartitionKey(path="/pk"))
        before = await container.read()
        with pytest.raises(TypeError, match=(
            r"replace_container\(\) does not support If-None-Match conditions\. "
            r"To replace only if the container ETag still matches, pass etag with MatchConditions\.IfNotModified\."
        )):
            await database.replace_container(container, PartitionKey(path="/pk"), default_ttl=30,
                                       etag=str(uuid.uuid4()), match_condition=MatchConditions.IfModified)
        after = await container.read()
        assert "defaultTtl" not in after
        assert after["_etag"] == before["_etag"]
