# The MIT License (MIT)
# Copyright (c) Microsoft Corporation. All rights reserved.
"""Verify the async Rust client passes a throughput bucket with a six-operation patch."""
import importlib
import unittest
from unittest.mock import patch
import uuid

import pytest

from config.clients import create_data_client_async
from config.settings import TestSettings


request_throughput_bucket_number = 3


@pytest.mark.cosmosEmulator
@pytest.mark.cosmosAADLong
class TestHeadersAsync(unittest.IsolatedAsyncioTestCase):

    async def asyncSetUp(self):
        # Like legacy, the data client (AAD in AAD lanes) uses the shared
        # /pk container created at session start.
        self.client = create_data_client_async()
        await self.client.__aenter__()
        self.addAsyncCleanup(self.client.close)
        self.container = self.client.get_database_client(TestSettings.TEST_DATABASE_ID).get_container_client(
            TestSettings.TEST_MULTI_PARTITION_CONTAINER_ID
        )

    async def test_container_patch_item_throughput_bucket_async(self):
        """Verify the operation prepares the requested throughput bucket."""
        pkValue = "patch_item_pk" + str(uuid.uuid4())
        # Create item to patch
        item = {
            "id": "patch_item",
            "pk": pkValue,
            "prop": "prop1",
            "address": {
                "city": "Redmond"
            },
            "company": "Microsoft",
            "number": 3}
        await self.container.create_item(item)
        # Define and run patch operations
        operations = [
            {"op": "add", "path": "/color", "value": "yellow"},
            {"op": "remove", "path": "/prop"},
            {"op": "replace", "path": "/company", "value": "CosmosDB"},
            {"op": "set", "path": "/address/new_city", "value": "Atlanta"},
            {"op": "incr", "path": "/number", "value": 7},
            {"op": "move", "from": "/color", "path": "/favorite_color"}
        ]
        binding = importlib.import_module(type(self.client._adapter).__module__)._rust_module
        with patch.object(binding, "patch_item_async", wraps=binding.patch_item_async) as operation:
            await self.container.patch_item(
                item="patch_item",
                partition_key=pkValue,
                patch_operations=operations,
                throughput_bucket=request_throughput_bucket_number)
        self.assertTrue(operation.called)
        for call in operation.call_args_list:
            self.assertEqual(call.args[1].settings.throughput_bucket, request_throughput_bucket_number)
