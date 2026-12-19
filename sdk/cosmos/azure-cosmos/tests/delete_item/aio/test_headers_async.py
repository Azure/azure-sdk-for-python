# The MIT License (MIT)
# Copyright (c) Microsoft Corporation. All rights reserved.
"""Async ``test_container_delete_item_throughput_bucket_async``: a request-level
throughput bucket reaches the delete call. The test checks the value passed to
azure.cosmos._rust delete_item_async.

Self-contained: builds its own database + container through a key client in
``asyncSetUp`` and deletes them on cleanup; the tested operations run on the
data client (key or Microsoft Entra ID sign-in).
"""
import unittest
import uuid
from unittest.mock import patch

import pytest

from config.clients import create_data_client_async, create_setup_client_async

from azure.cosmos import PartitionKey, _rust

request_throughput_bucket_number = 3


def assert_request_throughput_bucket(prepared):
    assert prepared.settings.throughput_bucket == request_throughput_bucket_number


@pytest.mark.cosmosEmulator
@pytest.mark.cosmosAADLong
class TestHeadersAsync(unittest.IsolatedAsyncioTestCase):

    async def asyncSetUp(self):
        # The key client creates the database and container; the data client
        # (key or Microsoft Entra ID sign-in) runs the tested operations.
        self.key_client = create_setup_client_async()
        await self.key_client.__aenter__()
        self.addAsyncCleanup(self.key_client.close)
        self.client = create_data_client_async()
        await self.client.__aenter__()
        self.addAsyncCleanup(self.client.close)
        self._db_id = "delete_headers_async_" + uuid.uuid4().hex[:8]
        self._container_id = "c_" + uuid.uuid4().hex[:8]
        self.database = await self.key_client.create_database(self._db_id)
        self.addAsyncCleanup(self._delete_owned_database)
        self.container = await self.database.create_container(
            id=self._container_id,
            partition_key=PartitionKey(path="/pk"),
        )
        self.data_database = self.client.get_database_client(self._db_id)
        self.data_container = self.data_database.get_container_client(self._container_id)

    async def _delete_owned_database(self):
        try:
            await self.key_client.delete_database(self._db_id)
        except Exception:  # pylint: disable=broad-except
            pass

    async def test_container_delete_item_throughput_bucket_async(self):
        created_item = await self.data_container.create_item(body={'id': '1' + str(uuid.uuid4()), 'pk': 'mypk'}, no_response=False)

        with patch.object(_rust, "delete_item_async", wraps=_rust.delete_item_async) as operation:
            await self.data_container.delete_item(
                created_item['id'],
                partition_key='mypk',
                throughput_bucket=request_throughput_bucket_number)
        operation.assert_called_once()
        requests = [operation.call_args.args[1]]
        assert requests[0].op == "delete_item"
        assert requests[0].item_id == created_item['id']
        # This checks the value passed to the delete call, not the HTTP header.
        for request in requests:
            assert_request_throughput_bucket(request)
