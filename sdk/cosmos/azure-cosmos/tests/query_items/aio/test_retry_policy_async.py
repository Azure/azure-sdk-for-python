# The MIT License (MIT)
# Copyright (c) Microsoft Corporation. All rights reserved.

"""Check how async query_items reports a service that keeps answering 'too many requests'."""

import unittest
import uuid

import pytest

import azure.cosmos.exceptions as exceptions
import test_config
from azure.cosmos.aio import CosmosClient
from azure.cosmos.http_constants import HttpHeaders, StatusCodes


@pytest.mark.cosmosEmulator
class TestRetryPolicyAsync(unittest.IsolatedAsyncioTestCase):
    host = test_config.TestConfig.host
    masterKey = test_config.TestConfig.masterKey
    retry_after_in_milliseconds = 1000

    @pytest.mark.skip(reason="Queries do not accept a custom transport, "
                             "so this test cannot make the service return 'too many requests'.")
    async def test_resource_throttle_retry_policy_query_async(self):
        document_definition = {'id': str(uuid.uuid4()),
                               'pk': 'pk',
                               'name': 'sample document',
                               'key': 'value'}
        async with CosmosClient(self.host, self.masterKey) as client:
            database = client.get_database_client(test_config.TestConfig.TEST_DATABASE_ID)
            container = database.get_container_client(test_config.TestConfig.TEST_SINGLE_PARTITION_CONTAINER_ID)
            await container.create_item(body=document_definition)

            with self.assertRaises(exceptions.CosmosHttpResponseError) as caught:
                query_results = container.query_items(
                    {
                        'query': 'SELECT * FROM root r WHERE r.id=@id',
                        'parameters': [
                            {'name': '@id', 'value': document_definition['id']}
                        ]
                    })
                async for _ in query_results:
                    pass
            self.assertEqual(caught.exception.status_code, StatusCodes.TOO_MANY_REQUESTS)
            headers = container.client_connection.last_response_headers
            self.assertEqual(int(headers[HttpHeaders.ThrottleRetryCount]), 5)
            self.assertGreaterEqual(int(headers[HttpHeaders.ThrottleRetryWaitTimeInMs]),
                                    5 * self.retry_after_in_milliseconds)


if __name__ == '__main__':
    unittest.main()
