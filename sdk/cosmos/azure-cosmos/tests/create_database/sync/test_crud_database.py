# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for
# license information.
# -------------------------------------------------------------------------
"""Check database throughput and the rules for database ids."""
import os
import unittest
import uuid

import pytest

from azure.cosmos import CosmosClient
from config.settings import unique_database_id

HOST = os.environ.get("ACCOUNT_HOST", "https://localhost:8081/")
KEY = os.environ.get(
    "ACCOUNT_KEY",
    "C2y6yDjf5/R+ob0N8A7Cgv30VRDJIWEHLM+4QDU5DE2nQ9nDuVTqobD4b8mGGyPMbIZnqyMsEcaGQy67XIw/Jw==",
)


@pytest.mark.cosmosLong
class TestCRUDDatabaseOperations(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.key_client = CosmosClient(HOST, KEY, _backend="rust")

    @classmethod
    def tearDownClass(cls):
        cls.key_client.close()

    def test_database_level_offer_throughput_rust(self):
        """Throughput set at the database level can be read back and then changed.

        Creates a database with 1000 request units, confirms ``get_throughput``
        reports that figure, then raises it to 2000 through
        ``replace_throughput`` and confirms the new value comes back.

        The replace must return the new value, not the value the database was created with.
        """
        # Source: tests/test_crud_database.py::TestCRUDDatabaseOperations.test_database_level_offer_throughput
        offer_throughput = 1000
        database_id = str(uuid.uuid4())
        created_db = self.key_client.create_database(
            id=database_id,
            offer_throughput=offer_throughput
        )
        self.assertEqual(created_db.id, database_id)

        offer = created_db.get_throughput()
        self.assertEqual(offer.offer_throughput, offer_throughput)

        new_offer_throughput = 2000
        offer = created_db.replace_throughput(new_offer_throughput)
        self.assertEqual(offer.offer_throughput, new_offer_throughput)
        self.key_client.delete_database(created_db.id)


@pytest.mark.cosmosLong
class TestDatabaseIdValidation(unittest.TestCase):
    def setUp(self):
        self.key_client = CosmosClient(HOST, KEY, _backend="rust")
        self.addCleanup(self.key_client.close)

    def test_id_validation_rust(self):
        """Database ids that end with a space or contain ``/``, ``\\``, ``?`` or ``#`` are rejected
        with a ``ValueError``. An id that starts with a space is accepted.
        """
        # Source: tests/test_crud_database.py::TestCRUDDatabaseOperations.test_id_validation
        try:
            self.key_client.create_database(id="id_with_space ")
            self.assertFalse(True)
        except ValueError as e:
            self.assertEqual("Id ends with a space or newline.", e.args[0])

        try:
            self.key_client.create_database(id="id_with_illegal/_char")
            self.assertFalse(True)
        except ValueError as e:
            self.assertEqual("Id contains illegal chars.", e.args[0])

        try:
            self.key_client.create_database(id="id_with_illegal\\_char")
            self.assertFalse(True)
        except ValueError as e:
            self.assertEqual("Id contains illegal chars.", e.args[0])

        try:
            self.key_client.create_database(id="id_with_illegal?_char")
            self.assertFalse(True)
        except ValueError as e:
            self.assertEqual("Id contains illegal chars.", e.args[0])

        try:
            self.key_client.create_database(id="id_with_illegal#_char")
            self.assertFalse(True)
        except ValueError as e:
            self.assertEqual("Id contains illegal chars.", e.args[0])

        # Id can begin with space
        db = self.key_client.create_database(id=" " + unique_database_id("id-begin-space"))
        self.addCleanup(self.key_client.delete_database, db.id)
        self.assertTrue(True)
