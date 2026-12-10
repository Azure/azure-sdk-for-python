# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Verify service-issued response tokens on a single-write account."""

import uuid

import pytest

from azure.cosmos import PartitionKey
from azure.cosmos.aio import CosmosClient
from azure.cosmos.http_constants import HttpHeaders
from config.clients import create_data_client_async
from config.settings import TestSettings


@pytest.mark.cosmosEmulator
@pytest.mark.cosmosAADLong
class TestSessionAsync:
    @pytest.mark.asyncio
    async def test_session_response_tokens(self):
        async with CosmosClient(TestSettings.host, TestSettings.masterKey) as setup, create_data_client_async() as client:
            db = await setup.create_database("replace_item_session_async_" + uuid.uuid4().hex)
            try:
                await db.create_container("orders", PartitionKey("/pk"))
                orders = client.get_database_client(db.id).get_container_client("orders")
                item = {"id": "order", "pk": "customer"}
                await orders.upsert_item(item)
                await orders.replace_item("order", dict(item, status="approved"))
                created = await orders.create_item(dict(item, id="second"))
                token = created.get_response_headers()[HttpHeaders.SessionToken]
                assert token
                for _ in range(2):
                    read = await orders.read_item("second", "customer")
                    assert read.get_response_headers()[HttpHeaders.SessionToken] == token

                batch = await orders.execute_item_batch([
                    ("create", (dict(item, id="third"),)),
                    ("replace", ("second", dict(item, id="second", status="approved"))),
                    ("read", ("order",)),
                    ("upsert", (dict(item, id="fourth"),)),
                ], "customer")
                batch_token = batch.get_response_headers()[HttpHeaders.SessionToken]
                assert batch_token and batch_token != token
                await orders.delete_item("order", "customer")
                delete_token = orders.client_connection.last_response_headers[HttpHeaders.SessionToken]
                assert delete_token and delete_token != batch_token
            finally:
                await setup.delete_database(db.id)
