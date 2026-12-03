# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Check that ``create_container_if_not_exists`` still accepts ``etag`` and ``match_condition``,
and that the container it creates can be read back.
"""

import uuid

import pytest
from azure.core import MatchConditions
from azure.cosmos import PartitionKey
from config.clients import create_setup_client_async
from create_container._setup import AsyncCreationCase


@pytest.mark.cosmosEmulator
class TestBackwardsCompatibilityAsync(AsyncCreationCase):
    def _create_client(self):
        return create_setup_client_async()

    async def test_etag_match_condition_compatibility_async_rust(self):
        container = await self.test_db.create_container_if_not_exists(
            str(uuid.uuid4()),
            PartitionKey(path="/pk"),
            etag=str(uuid.uuid4()),
            match_condition=MatchConditions.IfNotModified,
        )
        assert container is not None
        container_properties = await container.read()
        assert container_properties is not None
