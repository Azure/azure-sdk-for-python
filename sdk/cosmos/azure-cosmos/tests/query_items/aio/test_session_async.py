# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
import uuid

import pytest

from azure.cosmos import PartitionKey
from azure.cosmos.http_constants import HttpHeaders
from config.clients import create_data_client_async, create_setup_client_async


@pytest.mark.cosmosEmulator
@pytest.mark.cosmosAADLong
@pytest.mark.asyncio
async def test_session_token_with_space_in_container_name_async_rust():
    async with create_setup_client_async() as setup, create_data_client_async() as client:
        db = await setup.create_database("query_items_session_async_" + uuid.uuid4().hex)
        try:
            await db.create_container("Container with space", PartitionKey("/pk"))
            container = client.get_database_client(db.id).get_container_client("Container with space")
            created = await container.create_item({"id": "order", "pk": "customer"})
            token = created.get_response_headers()[HttpHeaders.SessionToken]
            assert token
            read = await container.read_item("order", "customer")
            assert read.get_response_headers()[HttpHeaders.SessionToken] == token
            rows = container.query_items("SELECT * FROM c WHERE c.id = 'order'", partition_key="customer")
            assert [row["id"] async for row in rows] == ["order"]
        finally:
            await setup.delete_database(db.id)
