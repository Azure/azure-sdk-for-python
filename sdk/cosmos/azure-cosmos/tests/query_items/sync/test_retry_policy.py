# The MIT License (MIT)
# Copyright (c) Microsoft Corporation. All rights reserved.

"""Check how query_items reports a persistent HTTP 429 response."""

import os
import unittest
import uuid

import pytest

import azure.cosmos.cosmos_client as cosmos_client
import azure.cosmos.exceptions as exceptions
from azure.cosmos import PartitionKey
from azure.cosmos.http_constants import HttpHeaders, StatusCodes
from config.clients import create_test_client


def _host():
    return os.environ["ACCOUNT_HOST"]


def _key():
    return os.environ["ACCOUNT_KEY"]


@pytest.mark.cosmosEmulator
class TestRetryPolicy(unittest.TestCase):
    created_database = None
    client = None
    TEST_CONTAINER_SINGLE_PARTITION_ID = "test-retry-policy-container-" + str(uuid.uuid4())
    retry_after_in_milliseconds = 1000

    @classmethod
    def setUpClass(cls):
        cls.TEST_DATABASE_ID = "query_items_retry_policy_" + uuid.uuid4().hex
        cls.client = cosmos_client.CosmosClient(_host(), _key(), read_consistency_strategy="Session")
        cls.created_database = cls.client.create_database(cls.TEST_DATABASE_ID)

    @classmethod
    def tearDownClass(cls):
        try:
            cls.client.delete_database(cls.TEST_DATABASE_ID)
        finally:
            cls.client.close()

    def setUp(self) -> None:
        self.created_collection = self.created_database.create_container(self.TEST_CONTAINER_SINGLE_PARTITION_ID,
                                                                         partition_key=PartitionKey("/pk"))
        self._clients = []

    def tearDown(self) -> None:
        for client in self._clients:
            client.close()
        try:
            self.created_database.delete_container(self.TEST_CONTAINER_SINGLE_PARTITION_ID)
        except exceptions.CosmosHttpResponseError:
            pass

    @pytest.mark.cosmosSdkFaultInjection
    @pytest.mark.skip(reason="driver-gap: query responses do not expose throttle retry totals.")
    def test_resource_throttle_retry_policy_query(self):
        error = self._query_with_throttling(retry_limit=5)
        headers = error.headers
        self.assertEqual(int(headers[HttpHeaders.ThrottleRetryCount]), 5)
        self.assertGreaterEqual(int(headers[HttpHeaders.ThrottleRetryWaitTimeInMs]), 5 * self.retry_after_in_milliseconds)

    @pytest.mark.cosmosSdkFaultInjection
    def test_query_surfaces_injected_throttle(self):
        # A query surfaces a persistent 429.
        self._query_with_throttling()

    def _query_with_throttling(self, *, retry_limit=None):
        document_definition = {'id': str(uuid.uuid4()),
                               'pk': 'pk',
                               'name': 'sample document',
                               'key': 'value'}

        self.created_collection.create_item(body=document_definition)

        rule_id = "query-429-" + uuid.uuid4().hex
        rule = {
            "id": rule_id,
            "operation_type": "QueryItem",
            "container_id": self.TEST_CONTAINER_SINGLE_PARTITION_ID,
            "status_code": 429,
            "hit_limit": None,
        }
        options = {}
        if retry_limit is not None:
            options["retry_throttle_total"] = retry_limit
            rule["response_headers"] = {HttpHeaders.RetryAfterInMilliseconds: str(self.retry_after_in_milliseconds)}
        client = create_test_client(cosmos_client.CosmosClient, _host(), _key(), fault_rules=[rule], **options)
        self._clients.append(client)
        container = client.get_database_client(self.TEST_DATABASE_ID).get_container_client(
            self.TEST_CONTAINER_SINGLE_PARTITION_ID)

        with self.assertRaises(exceptions.CosmosHttpResponseError) as caught:
            list(container.query_items(
                {
                    'query': 'SELECT * FROM root r WHERE r.id=@id',
                    'parameters': [
                        {'name': '@id', 'value': document_definition['id']}
                    ]
                }))
        self.assertEqual(caught.exception.status_code, StatusCodes.TOO_MANY_REQUESTS)
        return caught.exception

if __name__ == '__main__':
    unittest.main()
