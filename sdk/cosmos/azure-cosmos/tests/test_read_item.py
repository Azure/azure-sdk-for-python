# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.

import uuid

import pytest

from azure.core import MatchConditions
from azure.cosmos import CosmosClient
from azure.cosmos.aio import CosmosClient as AsyncCosmosClient
from test_config import TestConfig as Config, expect_read_item_session_token


pytestmark = pytest.mark.cosmosEmulator


def _get_container(client):
    database = client.get_database_client(Config.TEST_DATABASE_ID)
    return database.get_container_client(Config.TEST_SINGLE_PARTITION_CONTAINER_ID)


@pytest.fixture
def item():
    with CosmosClient(Config.host, Config.masterKey) as client:
        container = _get_container(client)
        saved_item = container.create_item(
            {"id": uuid.uuid4().hex, Config.TEST_CONTAINER_PARTITION_KEY: "pk-1", "value": "value-1"}
        )
        try:
            yield saved_item
        finally:
            container.delete_item(saved_item["id"], partition_key="pk-1")


def test_conditional_point_read_returns_etag_without_body(item):
    with CosmosClient(Config.host, Config.masterKey) as client:
        result = _get_container(client).read_item(
            item["id"], partition_key="pk-1", etag=item["_etag"], match_condition=MatchConditions.IfModified
        )
        assert not result
        assert result.get_response_headers()["etag"] == item["_etag"]


@pytest.mark.asyncio
async def test_per_request_session_overrides_eventual_client_async():
    async with AsyncCosmosClient(Config.host, Config.masterKey, read_consistency_strategy="Eventual") as client:
        container = _get_container(client)
        item = await container.create_item({"id": uuid.uuid4().hex, Config.TEST_CONTAINER_PARTITION_KEY: "pk-1"})
        try:
            with expect_read_item_session_token(item.get_response_headers()["x-ms-session-token"], asynchronous=True):
                result = await container.read_item(item, partition_key="pk-1", read_consistency_strategy="Session")
            assert result["_etag"] == item["_etag"]
        finally:
            await container.delete_item(item["id"], partition_key="pk-1")
