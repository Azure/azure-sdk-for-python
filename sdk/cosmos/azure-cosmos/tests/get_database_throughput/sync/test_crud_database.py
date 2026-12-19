# The MIT License (MIT)
# Copyright (c) Microsoft Corporation. All rights reserved.
"""Database-throughput check.

Why this file exists: a database can own throughput that all of its containers
share. A customer reads that number with ``get_throughput`` and puts it into
cost and capacity dashboards. If the SDK returned a different RU/s here, a
customer would size their database against a wrong figure.

Calling ``create_database_if_not_exists`` with 6000 RU/s must leave an existing
5000 RU/s database unchanged. An explicit throughput change from 1000 to
2000 RU/s must be visible on the next read.

Self-contained: it creates and deletes its own database, so it shares no state with any
other test.

Run with::

    pytest --noconftest tests/get_database_throughput/sync/test_crud_database.py -v
"""
import os
import unittest
import uuid

import pytest

from azure.cosmos import CosmosClient, exceptions
from azure.cosmos.http_constants import StatusCodes
from config import settings


HOST = os.environ.get("ACCOUNT_HOST", "https://localhost:8081/")
KEY = os.environ.get(
    "ACCOUNT_KEY",
    "C2y6yDjf5/R+ob0N8A7Cgv30VRDJIWEHLM+4QDU5DE2nQ9nDuVTqobD4b8mGGyPMbIZnqyMsEcaGQy67XIw/Jw==",
)


class TestCRUDDatabaseOperations(unittest.TestCase):

    def setUp(self) -> None:
        self.key_client = CosmosClient(HOST, KEY)
        self._created_db_ids = []

    def tearDown(self) -> None:
        try:
            for database_id in self._created_db_ids:
                try:
                    self.key_client.delete_database(database_id)
                except exceptions.CosmosResourceNotFoundError:
                    continue
        finally:
            self.key_client.close()

    @pytest.mark.cosmosLong
    def test_database_crud(self):
        """Create, query, read and delete a database, then check its shared throughput."""
        database_id = settings.unique_database_id()
        self._created_db_ids.append(database_id)
        created_db = self.key_client.create_database(database_id)
        self.assertEqual(created_db.id, database_id)
        databases = list(
            self.key_client.query_databases(
                {"query": "SELECT * FROM root r WHERE r.id=@id", "parameters": [{"name": "@id", "value": database_id}]}
            )
        )
        self.assertTrue(databases, "number of results for the query should be > 0")
        self.key_client.get_database_client(created_db.id).read()
        self.key_client.delete_database(created_db.id)
        read_db = self.key_client.get_database_client(created_db.id)
        self.__AssertHTTPFailureWithStatus(StatusCodes.NOT_FOUND, read_db.read)
        database_proxy = self.key_client.create_database_if_not_exists(id=database_id, offer_throughput=5000)
        self.assertEqual(database_id, database_proxy.id)
        self.assertEqual(5000, database_proxy.get_throughput().offer_throughput)
        database_proxy = self.key_client.create_database_if_not_exists(id=database_id, offer_throughput=6000)
        self.assertEqual(database_id, database_proxy.id)
        self.assertEqual(5000, database_proxy.get_throughput().offer_throughput)

        self.key_client.delete_database(database_id)
        self._created_db_ids.remove(database_id)

    def __AssertHTTPFailureWithStatus(self, status_code, func, *args, **kwargs):
        try:
            func(*args, **kwargs)
            self.assertFalse(True, "function should fail.")
        except exceptions.CosmosHttpResponseError as inst:
            self.assertEqual(inst.status_code, status_code)

    @pytest.mark.cosmosLong
    def test_database_level_offer_throughput(self):
        """Read provisioned throughput and check the replacement result.

        Creates a database at 1000 request units, confirms ``get_throughput``
        reports it, raises it to 2000 and confirms the new figure comes back.

        The replacement result is checked here; a separate response-contract
        copy checks a subsequent read of the persisted value.
        """
        # Create a database with throughput
        offer_throughput = 1000
        database_id = str(uuid.uuid4())
        self._created_db_ids.append(database_id)
        created_db = self.key_client.create_database(
            id=database_id,
            offer_throughput=offer_throughput
        )
        self.assertEqual(created_db.id, database_id)

        # Verify offer throughput for database
        offer = created_db.get_throughput()
        self.assertEqual(offer.offer_throughput, offer_throughput)

        # Update database offer throughput
        new_offer_throughput = 2000
        offer = created_db.begin_replace_throughput(new_offer_throughput).result()
        self.assertEqual(offer.offer_throughput, new_offer_throughput)
        self.key_client.delete_database(created_db.id)
        self._created_db_ids.remove(database_id)


if __name__ == "__main__":
    unittest.main()
