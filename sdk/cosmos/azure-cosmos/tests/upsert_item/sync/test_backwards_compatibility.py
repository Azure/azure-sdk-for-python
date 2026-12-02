# The MIT License (MIT)
# Copyright (c) Microsoft Corporation. All rights reserved.
"""Upsert checks from the original ETag compatibility test."""

import unittest
import uuid

import pytest

from azure.core import MatchConditions
from azure.cosmos import CosmosClient, DatabaseProxy, ContainerProxy, PartitionKey
from azure.cosmos.exceptions import CosmosResourceNotFoundError
from config import clients
from config.settings import TestSettings, unique_database_id


@pytest.mark.cosmosEmulator
class TestBackwardsCompatibility(unittest.TestCase):
    databaseForTest: DatabaseProxy = None
    client: CosmosClient = None
    containerForTest: ContainerProxy = None
    host = TestSettings.host
    masterKey = TestSettings.masterKey

    populate_true = True

    def setUp(self):
        self._owned_database_ids = []
        self.client = CosmosClient(self.host, self.masterKey, _backend="rust")
        self.addCleanup(self.client.close)
        self.addCleanup(self._delete_owned_databases)
        self.TEST_DATABASE_ID = self._unique_database_id("backcompat_db")
        self.databaseForTest = self.client.create_database(self.TEST_DATABASE_ID)
        self.data_client = clients.create_data_client(_backend="rust")
        self.addCleanup(self.data_client.close)
        self.data_database = self.data_client.get_database_client(self.TEST_DATABASE_ID)

    def _unique_database_id(self, label):
        database_id = unique_database_id("upsert_item_" + label)
        self._owned_database_ids.append(database_id)
        return database_id

    def _delete_owned_databases(self):
        for database_id in self._owned_database_ids:
            try:
                self.client.delete_database(database_id)
            except CosmosResourceNotFoundError:
                pass

    def test_etag_match_condition_compatibility_rust(self):
        # Source: tests/test_backwards_compatibility.py::TestBackwardsCompatibility.test_etag_match_condition_compatibility
        self.databaseForTest.create_container(id="orders", partition_key=PartitionKey(path="/pk"))
        container = self.data_database.get_container_client("orders")
        for etag, condition in ((str(uuid.uuid4()), MatchConditions.IfNotModified), (None, None)):
            body = {"id": str(uuid.uuid4()), "pk": 0}
            result = container.upsert_item(body, etag=etag, match_condition=condition)
            self.assertEqual(result["id"], body["id"])


if __name__ == "__main__":
    unittest.main()
