# The MIT License (MIT)
# Copyright (c) Microsoft Corporation. All rights reserved.
"""Live ``create_item`` tests for throughput bucket and priority: a request-level
throughput bucket, client-level priority and throughput bucket, and a request-level
value replacing the client-level one.

The class creates its own database and container with the account key and deletes
them afterwards. Item calls use the configured key or Azure AD sign-in.

Run with::

    pytest --noconftest tests/create_item/sync/test_headers.py -v
"""
import os
import unittest
import uuid

import pytest

from azure.cosmos import CosmosClient, PartitionKey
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


def _create_settings(client, db_id, container_id, **kwargs):
    container = client.get_database_client(db_id).get_container_client(container_id)
    rust_module = importlib.import_module(type(client._adapter).__module__)._rust_module
    with patch.object(rust_module, "create_item", wraps=rust_module.create_item) as operation:
        created = container.create_item(body={'id': str(uuid.uuid4()), 'pk': 'mypk'}, **kwargs)
    operation.assert_called_once()
    prepared = operation.call_args.args[1]
    assert created["id"] == prepared.item_id
    return prepared.settings


@pytest.mark.cosmosEmulator
@pytest.mark.cosmosAADLong
class TestHeaders(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.key_client = CosmosClient(HOST, KEY, _backend="rust")
        cls.addClassCleanup(cls.key_client.close)
        cls._db_id = "create_headers_" + uuid.uuid4().hex[:8]
        cls._container_id = "c_" + uuid.uuid4().hex[:8]
        key_database = cls.key_client.create_database(cls._db_id)
        cls.addClassCleanup(cls.key_client.delete_database, cls._db_id)
        key_database.create_container(
            id=cls._container_id, partition_key=PartitionKey(path="/pk"),
        )
        cls.client = clients.create_data_client(_backend="rust")
        cls.addClassCleanup(cls.client.close)
        cls.database = cls.client.get_database_client(cls._db_id)
        cls.container = cls.database.get_container_client(cls._container_id)

    def test_container_create_item_throughput_bucket_rust(self):
        # Source: tests/test_headers.py::TestHeaders.test_container_create_item_throughput_bucket
        rust_module = importlib.import_module(type(self.client._adapter).__module__)._rust_module
        with patch.object(rust_module, "create_item", wraps=rust_module.create_item) as operation:
            created = self.container.create_item(
                body={'id': '1' + str(uuid.uuid4()), 'pk': 'mypk'},
                throughput_bucket=request_throughput_bucket_number)
        operation.assert_called_once()
        prepared = operation.call_args.args[1]
        self.assertEqual(prepared.settings.throughput_bucket, request_throughput_bucket_number)
        self.assertEqual(prepared.op, "create_item")
        self.assertEqual(created["id"], prepared.item_id)

    def test_client_level_throughput_bucket_rust(self):
        # Source: tests/test_headers.py::TestHeaders.test_client_level_throughput_bucket
        with clients.create_data_client(throughput_bucket=client_throughput_bucket_number) as client:
            settings = _create_settings(client, self._db_id, self._container_id)
        self.assertEqual(settings.throughput_bucket, client_throughput_bucket_number)

    def test_request_precedence_throughput_bucket_rust(self):
        # Source: tests/test_headers.py::TestHeaders.test_request_precedence_throughput_bucket
        with clients.create_data_client(throughput_bucket=client_throughput_bucket_number) as client:
            settings = _create_settings(client, self._db_id, self._container_id,
                                        throughput_bucket=request_throughput_bucket_number)
        self.assertEqual(settings.throughput_bucket, request_throughput_bucket_number)

    def test_client_level_priority_rust(self):
        # Source: tests/test_headers.py::TestHeaders.test_client_level_priority
        with clients.create_data_client(priority=client_priority) as client:
            settings = _create_settings(client, self._db_id, self._container_id)
        self.assertEqual(settings.priority, client_priority)

    def test_request_precedence_priority_rust(self):
        # Source: tests/test_headers.py::TestHeaders.test_request_precedence_priority
        with clients.create_data_client(priority=client_priority) as client:
            settings = _create_settings(client, self._db_id, self._container_id, priority=request_priority)
        self.assertEqual(settings.priority, request_priority)
