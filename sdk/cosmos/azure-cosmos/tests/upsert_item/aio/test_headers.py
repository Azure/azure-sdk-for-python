# The MIT License (MIT)
# Copyright (c) Microsoft Corporation. All rights reserved.
"""Async ``test_container_upsert_item_throughput_bucket_async`` on the
Rust path.

Builds its own database + container through a key client; the tested operations run on the
data client (AAD in the cosmosAAD* lanes).

Run: ``pytest --noconftest tests/upsert_item/aio/test_headers.py -v``
"""
import importlib
import unittest
from unittest.mock import patch
import uuid

import pytest

from config.clients import create_data_client_async, create_setup_client_async

from azure.cosmos import PartitionKey, exceptions


# Same value as the source, so the wire bytes match the legacy path.
request_throughput_bucket_number = 3


@pytest.mark.cosmosEmulator
@pytest.mark.cosmosAADLong
class TestHeadersAsync(unittest.IsolatedAsyncioTestCase):

    async def asyncSetUp(self):
        # The key client provisions, the data
        # client (AAD in the cosmosAAD* lanes) runs the tested operations.
        self.key_client = create_setup_client_async()
        await self.key_client.__aenter__()
        self.addAsyncCleanup(self.key_client.close)
        self.client = create_data_client_async()
        await self.client.__aenter__()
        self.addAsyncCleanup(self.client.close)
        self._db_id = "legacy_ui_headers_" + uuid.uuid4().hex[:8]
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

    async def test_container_upsert_item_throughput_bucket_async_rust(self):
        """Verify the operation prepares the requested throughput bucket."""
        binding = importlib.import_module(type(self.client._adapter).__module__)._rust_module
        with patch.object(binding, "upsert_item_async", wraps=binding.upsert_item_async) as operation:
            await self.data_container.upsert_item(
                body={'id': '1' + str(uuid.uuid4()), 'pk': 'mypk'},
                throughput_bucket=request_throughput_bucket_number,
            )
        self.assertTrue(operation.called)
        for call in operation.call_args_list:
            self.assertEqual(call.args[1].settings.throughput_bucket, request_throughput_bucket_number)

    async def test_container_delete_all_items_by_partition_key_throughput_bucket_async_rust(self):
        # Control-plane container creation.
        created_collection_ref = await self.database.create_container(
            id='test_delete_all_items_by_partition_key_' + str(uuid.uuid4()),
            partition_key=PartitionKey(path='/pk', kind='Hash'))
        data_collection = self.data_database.get_container_client(created_collection_ref.id)

        # Create two partition keys
        partition_key1 = "{}-{}".format("Partition Key 1", str(uuid.uuid4()))
        partition_key2 = "{}-{}".format("Partition Key 2", str(uuid.uuid4()))

        # add items for partition key 1
        for i in range(1, 3):
            await data_collection.upsert_item(
                dict(id="item{}".format(i), pk=partition_key1))

        # add items for partition key 2
        await data_collection.upsert_item(dict(id="item{}".format(3), pk=partition_key2))

        try:
            # delete all items for partition key 1
            binding = importlib.import_module(type(self.client._adapter).__module__)._rust_module
            with patch.object(binding, "delete_all_items_by_partition_key_async",
                              wraps=binding.delete_all_items_by_partition_key_async) as operation:
                await data_collection.delete_all_items_by_partition_key(
                    partition_key1,
                    throughput_bucket=request_throughput_bucket_number)
            self.assertEqual(operation.call_args.args[1].settings.throughput_bucket, request_throughput_bucket_number)
        except exceptions.CosmosHttpResponseError as e:
            error_text = " ".join(
                message for message in (getattr(e, "http_error_message", None), str(e))
                if message
            ).lower()
            if e.status_code == 400 and "partition key delete feature is disabled" in error_text:
                pytest.skip("environment-gap: partition-key deletion is disabled on this account.")
            raise
        finally:
            await self.database.delete_container(created_collection_ref.id)
