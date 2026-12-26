# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for
# license information.
# -------------------------------------------------------------------------
"""Check what create_database returns, with and without ``return_properties=True``."""
import unittest
import uuid
from unittest.mock import MagicMock

import pytest

from azure.cosmos.database import DatabaseProxy
from config.clients import create_setup_client


@pytest.mark.cosmosEmulator
@pytest.mark.cosmosAADLong
class TestCosmosResponses(unittest.TestCase):

    def setUp(self):
        self.client = create_setup_client()
        self.addCleanup(self.client.close)

    def test_create_database_headers(self):
        """With ``return_properties=True``, the response headers come back populated.

        The second half of the returned pair is what a customer reads the
        request unit charge from, so it must not be empty.
        """
        database_id = "responses_test" + str(uuid.uuid4())
        self.addCleanup(self.client.delete_database, database_id)
        first_response = self.client.create_database(id=database_id, return_properties=True)

        assert len(first_response[1].get_response_headers()) > 0

    def test_create_database_returns_database_proxy(self):
        """Without ``return_properties``, the plain ``DatabaseProxy`` comes back.

        This is the default and by far the common case: callers chain straight
        into creating containers. Returning the pair here instead would break
        every existing caller.
        """
        database_id = "responses_test" + str(uuid.uuid4())
        self.addCleanup(self.client.delete_database, database_id)
        database = self.client.create_database(id=database_id)
        assert isinstance(database, DatabaseProxy)


@pytest.mark.cosmosEmulator
@pytest.mark.parametrize("assertion_fails", [False, True])
def test_response_resources_cleaned_up(monkeypatch, assertion_fails):
    """The created database is deleted even when the header assertion fails."""
    client = MagicMock()
    properties = MagicMock()
    properties.get_response_headers.return_value = {} if assertion_fails else {"header": "value"}
    client.create_database.return_value = (MagicMock(), properties)
    monkeypatch.setitem(globals(), "create_setup_client", lambda: client)
    result = unittest.TestResult()

    TestCosmosResponses("test_create_database_headers").run(result)

    assert not result.errors
    assert len(result.failures) == int(assertion_fails)
    client.delete_database.assert_called_once_with(client.create_database.call_args.kwargs["id"])
