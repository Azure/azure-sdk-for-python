# The MIT License (MIT)
# Copyright (c) Microsoft Corporation. All rights reserved.
"""Live ``create_item`` tests for throughput bucket and priority: a request-level
throughput bucket, client-level priority and throughput bucket, and a request-level
value replacing the client-level one. Async version.

The class creates its own database and container with the account key and deletes
them afterwards. Item calls use the configured key or Azure AD sign-in.

Run with::

    pytest --noconftest tests/create_item/aio/test_headers.py -v
"""
import os
import unittest
import uuid

import pytest

from azure.cosmos import PartitionKey
from azure.cosmos.aio import CosmosClient
import importlib
from unittest.mock import patch
from config import clients


HOST = os.environ.get("ACCOUNT_HOST", "https://localhost:8081/")
KEY = os.environ.get(
    "ACCOUNT_KEY",
    "C2y6yDjf5/R+ob0N8A7Cgv30VRDJIWEHLM+4QDU5DE2nQ9nDuVTqobD4b8mGGyPMbIZnqyMsEcaGQy67XIw/Jw==",
)


# The tests check the values passed to azure.cosmos._rust create_item.
client_throughput_bucket_number = 2
request_throughput_bucket_number = 3
client_priority = "Low"
request_priority = "High"


async def _create_settings(client_kwargs, db_id, container_id, **kwargs):
    async with clients.create_data_client_async(**client_kwargs) as client:
        container = client.get_database_client(db_id).get_container_client(container_id)
        rust_module = importlib.import_module(type(client._adapter).__module__)._rust_module
        with patch.object(rust_module, "create_item_async", wraps=rust_module.create_item_async) as operation:
            created = await container.create_item(body={'id': str(uuid.uuid4()), 'pk': 'mypk'}, **kwargs)
    operation.assert_called_once()
    prepared = operation.call_args.args[1]
    assert created["id"] == prepared.item_id
    return prepared.settings


@pytest.mark.cosmosEmulator
@pytest.mark.cosmosAADLong
class TestHeadersAsync(unittest.IsolatedAsyncioTestCase):

    async def asyncSetUp(self):
        self.key_client = CosmosClient(HOST, KEY, _backend="rust")
        self.addAsyncCleanup(self.key_client.close)
        await self.key_client.__aenter__()
        self._db_id = "create_headers_async_" + uuid.uuid4().hex[:8]
        self._container_id = "c_" + uuid.uuid4().hex[:8]
        key_database = await self.key_client.create_database(self._db_id)
        self.addAsyncCleanup(self.key_client.delete_database, self._db_id)
        await key_database.create_container(
            id=self._container_id, partition_key=PartitionKey(path="/pk"),
        )
        self.client = clients.create_data_client_async(_backend="rust")
        self.addAsyncCleanup(self.client.close)
        await self.client.__aenter__()
        self.database = self.client.get_database_client(self._db_id)
        self.container = self.database.get_container_client(self._container_id)

    async def test_container_create_item_throughput_bucket_async_rust(self):
        # Source: tests/test_headers_async.py::TestHeadersAsync.test_container_create_item_throughput_bucket_async
        rust_module = importlib.import_module(type(self.client._adapter).__module__)._rust_module
        with patch.object(rust_module, "create_item_async", wraps=rust_module.create_item_async) as operation:
            created = await self.container.create_item(
                body={'id': '1' + str(uuid.uuid4()), 'pk': 'mypk'},
                throughput_bucket=request_throughput_bucket_number)
        operation.assert_called_once()
        prepared = operation.call_args.args[1]
        self.assertEqual(prepared.settings.throughput_bucket, request_throughput_bucket_number)
        self.assertEqual(prepared.op, "create_item")
        self.assertEqual(created["id"], prepared.item_id)

    async def test_client_level_throughput_bucket_async_rust(self):
        # Source: tests/test_headers_async.py::TestHeadersAsync.test_client_level_throughput_bucket_async
        settings = await _create_settings(
            {"throughput_bucket": client_throughput_bucket_number}, self._db_id, self._container_id)
        self.assertEqual(settings.throughput_bucket, client_throughput_bucket_number)

    async def test_request_precedence_throughput_bucket_async_rust(self):
        # Source: tests/test_headers_async.py::TestHeadersAsync.test_request_precedence_throughput_bucket_async
        settings = await _create_settings(
            {"throughput_bucket": client_throughput_bucket_number}, self._db_id, self._container_id,
            throughput_bucket=request_throughput_bucket_number)
        self.assertEqual(settings.throughput_bucket, request_throughput_bucket_number)

    async def test_client_level_priority_async_rust(self):
        # Source: tests/test_headers_async.py::TestHeadersAsync.test_client_level_priority_async
        settings = await _create_settings({"priority": client_priority}, self._db_id, self._container_id)
        self.assertEqual(settings.priority, client_priority)

    async def test_request_precedence_priority_async_rust(self):
        # Source: tests/test_headers_async.py::TestHeadersAsync.test_request_precedence_priority_async
        settings = await _create_settings(
            {"priority": client_priority}, self._db_id, self._container_id, priority=request_priority)
        self.assertEqual(settings.priority, request_priority)
