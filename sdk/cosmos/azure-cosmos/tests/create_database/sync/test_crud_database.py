# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for
# license information.
# -------------------------------------------------------------------------
"""Check database throughput and the rules for database ids."""
import unittest
import uuid

import pytest

from config.clients import create_setup_client
from config.settings import unique_database_id


@pytest.mark.cosmosLong
class TestCRUDDatabaseOperations(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.key_client = create_setup_client()

    @classmethod
    def tearDownClass(cls):
        cls.key_client.close()

    def test_database_level_offer_throughput(self):
        """Throughput set at the database level can be read back and then changed.

        Creates a database with 1000 request units, confirms ``get_throughput``
        reports that figure, then raises it to 2000 through
        ``begin_replace_throughput`` and confirms the new value comes back.

        The replace must return the new value, not the value the database was created with.
        """
        offer_throughput = 1000
        database_id = str(uuid.uuid4())
        created_db = self.key_client.create_database(
            id=database_id,
            offer_throughput=offer_throughput
        )
        self.addCleanup(self.key_client.delete_database, database_id)
        self.assertEqual(created_db.id, database_id)

        offer = created_db.get_throughput()
        self.assertEqual(offer.offer_throughput, offer_throughput)

        new_offer_throughput = 2000
        offer = created_db.begin_replace_throughput(new_offer_throughput).result()
        self.assertEqual(offer.offer_throughput, new_offer_throughput)


@pytest.mark.cosmosLong
class TestDatabaseIdValidation(unittest.TestCase):
    def setUp(self):
        self.key_client = create_setup_client()
        self.addCleanup(self.key_client.close)

    def test_id_validation(self):
        """Database ids that end with a space or contain ``/``, ``\\``, ``?`` or ``#`` are rejected
        with a ``ValueError``. An id that starts with a space is accepted.
        """
        try:
            self.key_client.create_database(id="id_with_space ")
            self.assertFalse(True)
        except ValueError as e:
            self.assertEqual("The database ID is not valid because it ends with a space.", e.args[0])

        try:
            self.key_client.create_database(id="id_with_illegal/_char")
            self.assertFalse(True)
        except ValueError as e:
            self.assertEqual("The database ID is not valid because it contains '/'.", e.args[0])

        try:
            self.key_client.create_database(id="id_with_illegal\\_char")
            self.assertFalse(True)
        except ValueError as e:
            self.assertEqual(r"The database ID is not valid because it contains '\\'.", e.args[0])

        try:
            self.key_client.create_database(id="id_with_illegal?_char")
            self.assertFalse(True)
        except ValueError as e:
            self.assertEqual("The database ID is not valid because it contains '?'.", e.args[0])

        try:
            self.key_client.create_database(id="id_with_illegal#_char")
            self.assertFalse(True)
        except ValueError as e:
            self.assertEqual("The database ID is not valid because it contains '#'.", e.args[0])

        # Id can begin with space
        db = self.key_client.create_database(id=" " + unique_database_id("id-begin-space"))
        self.addCleanup(self.key_client.delete_database, db.id)
        self.assertTrue(True)
