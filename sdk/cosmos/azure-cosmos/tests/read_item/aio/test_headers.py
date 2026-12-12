# The MIT License (MIT)
# Copyright (c) Microsoft Corporation. All rights reserved.
"""Async read_item header tests: throughput bucket and client ID.

There is no async ``test_negative_max_integrated_cache_staleness_async`` test, so
the negative-validation test is sync-only. The client ID test reads from a local test
server that records the request headers.

Self-contained: builds its own database + container in ``asyncSetUp``
and registers deletion and client closure immediately, including on setup failure. Reads ``ACCOUNT_HOST`` and
``ACCOUNT_KEY`` from the environment, defaulting to the local emulator when unset.

Run with::

    pytest --noconftest tests/read_item/aio/test_headers.py -v
"""
import unittest
from unittest.mock import patch
import uuid

import pytest

from azure.cosmos import PartitionKey, _rust, http_constants
from azure.cosmos.aio import CosmosClient
from _failover_test_gateway import failover_gateway
from config.clients import create_data_client_async, create_setup_client_async


# The throughput bucket each read asks for.
request_throughput_bucket_number = 3


@pytest.mark.cosmosEmulator
@pytest.mark.cosmosAADLong
class TestHeadersAsync(unittest.IsolatedAsyncioTestCase):

    async def asyncSetUp(self):
        # The key client owns the database and container; the data client (which
        # uses Microsoft Entra ID when the tests are set up for it) does item work.
        self.key_client = create_setup_client_async()
        self.addAsyncCleanup(self.key_client.close)
        await self.key_client.__aenter__()
        self.client = create_data_client_async()
        self.addAsyncCleanup(self.client.close)
        await self.client.__aenter__()
        self._db_id = "ri_headers_" + uuid.uuid4().hex[:8]
        self._container_id = "c_" + uuid.uuid4().hex[:8]
        key_database = await self.key_client.create_database(self._db_id)
        self.addAsyncCleanup(self.key_client.delete_database, self._db_id)
        print(f"\nOwned read-test database: {self._db_id}")
        await key_database.create_container(
            id=self._container_id,
            partition_key=PartitionKey(path="/pk"),
        )
        self.container = self.client.get_database_client(self._db_id).get_container_client(self._container_id)

    async def test_container_read_item_throughput_bucket_async(self):
        """Verify the operation prepares the requested throughput bucket."""
        created_document = await self.container.create_item(
            body={'id': '1' + str(uuid.uuid4()), 'pk': 'mypk'},
            no_response=False,
        )
        with patch.object(_rust, "read_item_async", wraps=_rust.read_item_async) as operation:
            await self.container.read_item(
                item=created_document['id'],
                partition_key="mypk",
                throughput_bucket=request_throughput_bucket_number,
            )
        self.assertTrue(operation.called)
        for call in operation.call_args_list:
            self.assertEqual(call.args[1].settings.throughput_bucket, request_throughput_bucket_number)

    async def test_client_id(self):
        """The client ID is sent on every request, including retries.

        The local test server fails the first read with 503 so the read is retried, and
        keeps the headers of both attempts.
        """
        headers = []
        with failover_gateway(503, read_headers=headers) as (options, _, item):
            async with CosmosClient(**options) as client:
                container = client.get_database_client("db").get_container_client("coll")
                assert await container.read_item(item["id"], item["pk"]) == item
        client_ids = [h.get(http_constants.HttpHeaders.ClientId) for h in headers]
        assert len(client_ids) == 2
        assert all(client_ids)
        # Both attempts come from the same client, so they carry the same ID.
        assert client_ids[0] == client_ids[1]
