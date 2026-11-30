# The MIT License (MIT)
# Copyright (c) Microsoft Corporation. All rights reserved.
"""Check what the async client's create_container_if_not_exists returns with ``return_properties=True``.

It returns a pair: the ``ContainerProxy`` and the container's properties, whose
response headers show how many request units the call used. The first test
creates a new container. The second calls twice with the same id, so the second
call finds the container already there and reads it. Both must return non-empty
headers.

Each test creates and deletes its own database.

Run with::

    pytest tests/create_container_if_not_exists/aio/test_cosmos_responses.py -v
"""
import os
import unittest
import uuid

import pytest

from azure.cosmos.aio import CosmosClient
from azure.cosmos.partition_key import PartitionKey


HOST = os.environ.get("ACCOUNT_HOST", "https://localhost:8081/")
KEY = os.environ.get(
    "ACCOUNT_KEY",
    "C2y6yDjf5/R+ob0N8A7Cgv30VRDJIWEHLM+4QDU5DE2nQ9nDuVTqobD4b8mGGyPMbIZnqyMsEcaGQy67XIw/Jw==",
)


@pytest.mark.cosmosEmulator
@pytest.mark.cosmosAADLong
class TestCosmosResponsesAsync(unittest.IsolatedAsyncioTestCase):

    async def asyncSetUp(self) -> None:
        self.client = CosmosClient(HOST, KEY, _backend="rust")
        self._database_id = "cc_if_not_exists_responses_async_" + str(uuid.uuid4())
        self.test_database = await self.client.create_database(self._database_id)

    async def asyncTearDown(self) -> None:
        try:
            await self.client.delete_database(self._database_id)
        except Exception:  # pylint: disable=broad-except
            pass
        await self.client.close()

    async def test_create_container_if_not_exists_headers_async_rust(self):
        """First call creates the container and returns populated headers.

        This is the create branch: nothing exists yet, so the call really does
        create. The headers carry the request unit charge.
        """
        # Source: tests/test_cosmos_responses_async.py::TestCosmosResponsesAsync.test_create_container_if_not_exists_headers_async
        first_response = await self.test_database.create_container_if_not_exists(
            id="responses_test" + str(uuid.uuid4()),
            partition_key=PartitionKey(path="/company"), return_properties=True)
        assert len(first_response[1].get_response_headers()) > 0

    async def test_create_container_if_not_exists_headers_negative_async_rust(self):
        """Second call finds the container already there and still returns headers.

        Despite the name, nothing fails here. "Negative" means the create was
        skipped: the same id is requested twice, so the second call takes the
        already-exists branch and reads the container instead of creating it.

        That call reads the container instead of creating it, so its headers
        come from a different response. A customer reading the request unit
        charge must get a value either way.
        """
        # Source: tests/test_cosmos_responses_async.py::TestCosmosResponsesAsync.test_create_container_if_not_exists_headers_negative_async
        await self.test_database.create_container_if_not_exists(
            id="responses_test1",
            partition_key=PartitionKey(path="/company"), return_properties=True)
        second_response = await self.test_database.create_container_if_not_exists(
            id="responses_test1",
            partition_key=PartitionKey(path="/company"), return_properties=True)
        assert len(second_response[1].get_response_headers()) > 0


if __name__ == "__main__":
    unittest.main()
