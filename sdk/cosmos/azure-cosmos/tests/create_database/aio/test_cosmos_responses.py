# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for
# license information.
# -------------------------------------------------------------------------
"""Check what the async client's create_database returns, with and without ``return_properties=True``."""
import os
import unittest
import uuid
from unittest.mock import AsyncMock, MagicMock

import pytest

from azure.cosmos.aio import CosmosClient
from azure.cosmos.aio._database import DatabaseProxy


HOST = os.environ.get("ACCOUNT_HOST", "https://localhost:8081/")
KEY = os.environ.get(
    "ACCOUNT_KEY",
    "C2y6yDjf5/R+ob0N8A7Cgv30VRDJIWEHLM+4QDU5DE2nQ9nDuVTqobD4b8mGGyPMbIZnqyMsEcaGQy67XIw/Jw==",
)


@pytest.mark.cosmosEmulator
@pytest.mark.cosmosAADLong
class TestCosmosResponsesAsync(unittest.IsolatedAsyncioTestCase):

    async def asyncSetUp(self):
        self.client = CosmosClient(HOST, KEY)
        self.addAsyncCleanup(self.client.close)

    async def test_create_database_headers_async(self):
        """With ``return_properties=True``, the response headers come back populated.

        The second half of the returned pair is what a customer reads the
        request unit charge from, so it must not be empty.
        """
        database_id = "responses_test" + str(uuid.uuid4())
        self.addAsyncCleanup(self.client.delete_database, database_id)
        first_response = await self.client.create_database(id=database_id, return_properties=True)

        assert len(first_response[1].get_response_headers()) > 0

    async def test_create_database_returns_database_proxy_async(self):
        """Without ``return_properties``, the plain ``DatabaseProxy`` comes back.

        This is the default and by far the common case: callers chain straight
        into creating containers. Returning the pair here instead would break
        every existing caller.
        """
        database_id = "responses_test" + str(uuid.uuid4())
        self.addAsyncCleanup(self.client.delete_database, database_id)
        database = await self.client.create_database(id=database_id)
        assert isinstance(database, DatabaseProxy)


@pytest.mark.cosmosEmulator
@pytest.mark.parametrize("assertion_fails", [False, True])
def test_response_resources_cleaned_up_before_clients_close(monkeypatch, assertion_fails):
    """The created database is deleted, before the client closes, even when the header assertion fails."""
    events = []
    client = MagicMock()
    client.close = AsyncMock(side_effect=lambda: events.append("close"))
    client.delete_database = AsyncMock(side_effect=lambda *args: events.append("delete"))
    properties = MagicMock()
    properties.get_response_headers.return_value = {} if assertion_fails else {"header": "value"}
    client.create_database = AsyncMock(return_value=(MagicMock(), properties))
    monkeypatch.setitem(globals(), "CosmosClient", lambda *args: client)
    result = unittest.TestResult()

    TestCosmosResponsesAsync("test_create_database_headers_async").run(result)

    assert not result.errors
    assert len(result.failures) == int(assertion_fails)
    client.delete_database.assert_awaited_once_with(client.create_database.call_args.kwargs["id"])
    assert events == ["delete", "close"]
