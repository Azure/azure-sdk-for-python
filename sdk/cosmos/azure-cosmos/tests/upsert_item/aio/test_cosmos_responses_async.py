# The MIT License (MIT)
# Copyright (c) Microsoft Corporation. All rights reserved.
"""Async point-operation header test that upserts an item.

A key-authenticated setup client owns a uniquely named database (deleted afterwards)
and a data client runs the item operations.
"""

import unittest
import uuid

import pytest

from azure.cosmos import PartitionKey
from config import clients, resources
from config.settings import unique_database_id


@pytest.mark.cosmosEmulator
@pytest.mark.cosmosAADLong
class TestCosmosResponsesAsync(unittest.IsolatedAsyncioTestCase):
    """Python Cosmos Responses Tests.
    """

    async def asyncSetUp(self):
        self.TEST_DATABASE_ID = unique_database_id("upsert_item_responses_async")
        self.client = clients.create_setup_client_async()
        self.addAsyncCleanup(self.client.close)
        await self.client.__aenter__()
        self.addAsyncCleanup(resources.try_delete_database_with_id_async, self.client, self.TEST_DATABASE_ID)
        self.test_database = await self.client.create_database(self.TEST_DATABASE_ID)
        self.data_client = clients.create_data_client_async()
        self.addAsyncCleanup(self.data_client.close)
        await self.data_client.__aenter__()
        self.data_test_database = self.data_client.get_database_client(self.TEST_DATABASE_ID)

    async def test_point_operation_headers_async(self):
        # The key client creates the container; the data client runs the item operations.
        container_id = "responses_test" + str(uuid.uuid4())
        await self.test_database.create_container(id=container_id,
                                                  partition_key=PartitionKey(path="/company"))
        container = self.data_test_database.get_container_client(container_id)
        first_response = await container.upsert_item({"id": str(uuid.uuid4()), "company": "Microsoft"})
        lsn = first_response.get_response_headers()['lsn']

        create_response = await container.create_item({"id": str(uuid.uuid4()), "company": "Microsoft"}, no_response=False)
        assert len(create_response.get_response_headers()) > 0
        assert int(lsn) + 1 == int(create_response.get_response_headers()['lsn'])
        lsn = create_response.get_response_headers()['lsn']

        read_response = await container.read_item(create_response['id'], create_response['company'])
        assert len(read_response.get_response_headers()) > 0

        upsert_response = await container.upsert_item({"id": str(uuid.uuid4()), "company": "Microsoft"}, no_response=False)
        assert len(upsert_response.get_response_headers()) > 0
        assert int(lsn) + 1 == int(upsert_response.get_response_headers()['lsn'])
        lsn = upsert_response.get_response_headers()['lsn']

        upsert_response['replace'] = True
        replace_response = await container.replace_item(upsert_response['id'], upsert_response, no_response=False)
        assert replace_response['replace'] is not None
        assert len(replace_response.get_response_headers()) > 0
        assert int(lsn) + 1 == int(replace_response.get_response_headers()['lsn'])

        batch = []
        for i in range(50):
            batch.append(("create", ({"id": "item" + str(i), "company": "Microsoft"},)))
        batch_response = await container.execute_item_batch(batch_operations=batch, partition_key="Microsoft")
        assert len(batch_response.get_response_headers()) > 0
        assert int(lsn) + 1 < int(batch_response.get_response_headers()['lsn'])


if __name__ == '__main__':
    unittest.main()
