# The MIT License (MIT)
# Copyright (c) Microsoft Corporation. All rights reserved.
"""Check what create_container returns.

By default it returns a ``ContainerProxy``, the object you use to read and
write items. With ``return_properties=True`` it returns a pair: the
``ContainerProxy`` and the container's properties, whose response headers show
how many request units the create used. Code written for one shape breaks if
it gets the other, so both are tested.

Each test creates and deletes its own database.

Run with::

    pytest tests/create_container/sync/test_cosmos_responses.py -v
"""

import unittest
import sys
import uuid
from unittest.mock import MagicMock

import pytest

from azure.cosmos import ContainerProxy
from azure.cosmos.partition_key import PartitionKey
from config.clients import create_setup_client
from create_container._setup import SyncCreationCase


@pytest.mark.cosmosEmulator
@pytest.mark.cosmosAADLong
class TestCosmosResponses(SyncCreationCase):

    def _create_client(self):
        return create_setup_client()

    def test_create_container_headers(self):
        """With ``return_properties=True``, the response headers come back populated.

        The second half of the returned pair is what a customer reads the
        request unit charge from, so it must not be empty.
        """
        first_response = self.test_database.create_container(
            id="responses_test" + str(uuid.uuid4()),
            partition_key=PartitionKey(path="/company"),
            return_properties=True,
        )
        assert len(first_response[1].get_response_headers()) > 0

    def test_create_container_returns_container_proxy(self):
        """Without ``return_properties``, the plain ``ContainerProxy`` comes back.

        This is the default and by far the common case: callers chain straight
        into reading and writing items. Returning the pair here instead would
        break every existing caller.
        """
        first_response = self.test_database.create_container(
            id="responses_test" + str(uuid.uuid4()),
            partition_key=PartitionKey(path="/company"),
        )
        assert isinstance(first_response, ContainerProxy)


@pytest.mark.cosmosEmulator
@pytest.mark.parametrize("assertion_fails", [False, True])
def test_response_resources_cleaned_up(monkeypatch, assertion_fails):
    """The test's database, and the container in it, is deleted even when the header assertion fails."""
    client = MagicMock()
    properties = MagicMock()
    properties.get_response_headers.return_value = {} if assertion_fails else {"header": "value"}
    client.create_database.return_value.create_container.return_value = (MagicMock(), properties)
    monkeypatch.setitem(globals(), "create_setup_client", lambda: client)
    # A mocked client sends no request, so skip the check that one was sent.
    monkeypatch.setattr(sys.modules[SyncCreationCase.__module__], "run_operation", lambda _client, call: call())
    case = TestCosmosResponses("test_create_container_headers")
    result = unittest.TestResult()

    case.run(result)

    assert not result.errors
    assert len(result.failures) == int(assertion_fails)
    client.delete_database.assert_called_once_with(case._database_id)


if __name__ == "__main__":
    unittest.main()
