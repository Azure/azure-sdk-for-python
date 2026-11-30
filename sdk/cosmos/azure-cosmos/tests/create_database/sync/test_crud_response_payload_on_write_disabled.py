# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for
# license information.
# -------------------------------------------------------------------------
"""Check the rules for database ids on a client created with ``no_response_on_write=True``."""

import unittest

import pytest

from config import clients
from config.settings import unique_database_id


@pytest.mark.cosmosLong
@pytest.mark.cosmosAADLong
class TestCRUDOperationsResponsePayloadOnWriteDisabled(unittest.TestCase):
    def setUp(self):
        self.key_client = clients.create_setup_client(_backend="rust", no_response_on_write=True)
        self.addCleanup(self.key_client.close)

    def test_id_validation_rust(self):
        """Database ids that end with a space or contain ``/``, ``\\``, ``?`` or ``#`` are rejected
        with a ``ValueError``. An id that starts with a space is accepted.
        ``no_response_on_write`` only affects item writes, so these checks must behave the same.
        """
        # Source: tests/test_crud_response_payload_on_write_disabled.py::TestCRUDOperationsResponsePayloadOnWriteDisabled.test_id_validation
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
