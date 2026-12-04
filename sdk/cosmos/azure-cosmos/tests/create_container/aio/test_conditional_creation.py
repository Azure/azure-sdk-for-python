# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""create_container does not support conditions, so match_condition=IfMissing raises
TypeError before anything is sent, and no container is created.
"""

import uuid

import pytest
from azure.core import MatchConditions
from azure.cosmos import PartitionKey
from azure.cosmos.exceptions import CosmosResourceNotFoundError
from create_container._setup import AsyncCreationCase


@pytest.mark.cosmosLong
class TestConditionalCreationAsync(AsyncCreationCase):
    async def test_if_missing_is_rejected_before_sending_async_rust(self):
        container_id = "conditional_" + uuid.uuid4().hex
        hook_calls = []
        # A fresh client for the database, because the shared one also checks that every call reaches the service.
        database = self.client.get_database_client(self._database_id)
        with pytest.raises(TypeError, match=r"create_container\(\) does not support If-None-Match conditions"):
            await database.create_container(
                container_id,
                PartitionKey("/pk"),
                match_condition=MatchConditions.IfMissing,
                response_hook=lambda headers, body: hook_calls.append(body),
            )
        assert hook_calls == []
        with pytest.raises(CosmosResourceNotFoundError):
            await database.get_container_client(container_id).read()
