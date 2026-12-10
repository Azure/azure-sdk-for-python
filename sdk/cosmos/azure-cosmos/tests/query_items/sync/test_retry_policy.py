# The MIT License (MIT)
# Copyright (c) Microsoft Corporation. All rights reserved.

"""Check how query_items reports a service that keeps answering 'too many requests'."""

import unittest
import uuid

import pytest

import azure.cosmos.cosmos_client as cosmos_client
import azure.cosmos.exceptions as exceptions
import test_config
from azure.cosmos import PartitionKey
from azure.cosmos.http_constants import HttpHeaders, StatusCodes


@pytest.mark.cosmosEmulator
class TestRetryPolicy(unittest.TestCase):
    created_database = None
    client = None
    host = test_config.TestConfig.host
    masterKey = test_config.TestConfig.masterKey
    TEST_DATABASE_ID = test_config.TestConfig.TEST_DATABASE_ID
    TEST_CONTAINER_SINGLE_PARTITION_ID = "test-retry-policy-container-" + str(uuid.uuid4())
    retry_after_in_milliseconds = 1000

    @classmethod
    def setUpClass(cls):
        cls.client = cosmos_client.CosmosClient(cls.host, cls.masterKey, read_consistency_strategy="Session")
        cls.created_database = cls.client.get_database_client(cls.TEST_DATABASE_ID)

    @classmethod
    def tearDownClass(cls):
        cls.client.close()

    def setUp(self) -> None:
        self.created_collection = self.created_database.create_container(self.TEST_CONTAINER_SINGLE_PARTITION_ID,
                                                                         partition_key=PartitionKey("/pk"))

    def tearDown(self) -> None:
        try:
            self.created_database.delete_container(self.TEST_CONTAINER_SINGLE_PARTITION_ID)
        except exceptions.CosmosHttpResponseError:
            pass

    @pytest.mark.skip(reason="Queries do not accept a custom transport, "
                             "so this test cannot make the service return 'too many requests'.")
    def test_resource_throttle_retry_policy_query(self):
        document_definition = {'id': str(uuid.uuid4()),
                               'pk': 'pk',
                               'name': 'sample document',
                               'key': 'value'}
        self.created_collection.create_item(body=document_definition)

        with self.assertRaises(exceptions.CosmosHttpResponseError) as caught:
            list(self.created_collection.query_items(
                {
                    'query': 'SELECT * FROM root r WHERE r.id=@id',
                    'parameters': [
                        {'name': '@id', 'value': document_definition['id']}
                    ]
                }))
        self.assertEqual(caught.exception.status_code, StatusCodes.TOO_MANY_REQUESTS)
        headers = self.created_collection.client_connection.last_response_headers
        self.assertEqual(int(headers[HttpHeaders.ThrottleRetryCount]), 5)
        self.assertGreaterEqual(int(headers[HttpHeaders.ThrottleRetryWaitTimeInMs]),
                                5 * self.retry_after_in_milliseconds)


if __name__ == '__main__':
    unittest.main()
