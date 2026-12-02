# The MIT License (MIT)
# Copyright (c) Microsoft Corporation. All rights reserved.
"""Upsert checks from the original ETag compatibility test."""

import unittest
import uuid

import pytest

from azure.core import MatchConditions
from azure.cosmos import PartitionKey
from azure.cosmos.aio import CosmosClient, DatabaseProxy
from azure.cosmos.exceptions import CosmosResourceNotFoundError
from config import clients
from config.settings import TestSettings, unique_database_id


@pytest.mark.cosmosEmulator
class TestBackwardsCompatibilityAsync(unittest.IsolatedAsyncioTestCase):
    host = TestSettings.host
    masterKey = TestSettings.masterKey

    client: CosmosClient = None
    created_database: DatabaseProxy = None

    async def asyncSetUp(self):
        self._owned_database_ids = []
        self.data_client = None
        # Key-auth client is used for control-plane operations in this test.
        self.client = CosmosClient(self.host, self.masterKey, _backend="rust")
        try:
            self.TEST_DATABASE_ID = self._unique_database_id("backcompat_db")
            self.created_database = await self.client.create_database(self.TEST_DATABASE_ID)
            # AAD (or key) client for data-plane operations
            self.data_client = clients.create_data_client_async(_backend="rust")
            self.data_database = self.data_client.get_database_client(self.TEST_DATABASE_ID)
        except BaseException:
            await self.asyncTearDown()
            raise

    async def asyncTearDown(self):
        try:
            for database_id in self._owned_database_ids:
                try:
                    await self.client.delete_database(database_id)
                except CosmosResourceNotFoundError:
                    pass
        finally:
            try:
                await self.client.close()
            finally:
                if self.data_client is not None:
                    await self.data_client.close()

    def _unique_database_id(self, label):
        database_id = unique_database_id("upsert_item_" + label)
        self._owned_database_ids.append(database_id)
        return database_id

    async def test_etag_match_condition_compatibility_async_rust(self):
        # Source: tests/test_backwards_compatibility_async.py::TestBackwardsCompatibilityAsync.test_etag_match_condition_compatibility_async
        await self.created_database.create_container(id="orders", partition_key=PartitionKey(path="/pk"))
        container = self.data_database.get_container_client("orders")
        for etag, condition in ((str(uuid.uuid4()), MatchConditions.IfNotModified), (None, None)):
            body = {"id": str(uuid.uuid4()), "pk": 0}
            result = await container.upsert_item(body, etag=etag, match_condition=condition)
            self.assertEqual(result["id"], body["id"])


if __name__ == '__main__':
    unittest.main()
