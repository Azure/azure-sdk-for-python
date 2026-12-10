# The MIT License (MIT)
# Copyright (c) Microsoft Corporation. All rights reserved.

import unittest
from unittest.mock import patch

import pytest
import uuid

import azure.cosmos.cosmos_client as cosmos_client
import test_config
from _write_settings_assertions import expect_write_settings
import azure.cosmos.exceptions as exceptions
from azure.cosmos import _rust
from azure.cosmos import http_constants, DatabaseProxy
from azure.cosmos.partition_key import PartitionKey

client_throughput_bucket_number = 2
request_throughput_bucket_number = 3
client_priority = "Low"

@pytest.mark.cosmosEmulator
@pytest.mark.cosmosAADLong
class TestHeaders(unittest.TestCase):
    database: DatabaseProxy = None
    key_client: cosmos_client.CosmosClient = None
    client: cosmos_client.CosmosClient = None
    configs = test_config.TestConfig
    host = configs.host
    masterKey = configs.masterKey

    dedicated_gateway_max_age_thousand = 1000
    dedicated_gateway_max_age_million = 1000000
    dedicated_gateway_max_age_negative = -1

    @classmethod
    def setUpClass(cls):
        # Key-auth client is used for control-plane operations in this test class.
        cls.key_client = cosmos_client.CosmosClient(cls.host, cls.masterKey)
        cls.database = cls.key_client.get_database_client(cls.configs.TEST_DATABASE_ID)
        cls.container = cls.database.get_container_client(cls.configs.TEST_MULTI_PARTITION_CONTAINER_ID)
        # AAD (or key) client for data-plane operations
        cls.client = test_config.TestConfig.create_data_client()
        cls.data_database = cls.client.get_database_client(cls.configs.TEST_DATABASE_ID)
        cls.data_container = cls.data_database.get_container_client(cls.configs.TEST_MULTI_PARTITION_CONTAINER_ID)

    def side_effect_client_id(self, *args, **kwargs):
        # Extract request headers from args
        assert args[2][http_constants.HttpHeaders.ClientId]
        raise StopIteration

    def test_correlated_activity_id(self):
        query = 'SELECT * from c ORDER BY c._ts'

        # Every page of one query carries the same correlated activity ID.
        with patch.object(_rust, "fetch_page_with_cursor", wraps=_rust.fetch_page_with_cursor) as fetch:
            list(self.data_container.query_items(query=query, partition_key="pk-1"))
        self.assertTrue(fetch.called)
        ids = {call.args[1].settings.correlated_activity_id for call in fetch.call_args_list}
        self.assertEqual(len(ids), 1)
        self.assertIsNotNone(uuid.UUID(ids.pop()))


    def test_container_query_items_throughput_bucket(self):
        doc_id = 'MyId' + str(uuid.uuid4())
        document_definition = {'pk': 'pk', 'id': doc_id}
        self.data_container.create_item(body=document_definition)

        query = 'SELECT * from c'
        # Check the throughput bucket that each query page sends.
        with patch.object(_rust, "fetch_page_with_cursor", wraps=_rust.fetch_page_with_cursor) as fetch:
            list(self.data_container.query_items(
                query=query,
                partition_key='pk',
                throughput_bucket=request_throughput_bucket_number))
        self.assertTrue(fetch.called)
        for call in fetch.call_args_list:
            self.assertEqual(call.args[1].settings.throughput_bucket, request_throughput_bucket_number)


    # TODO Re-enable once Throughput Bucket Validation Changes are rolled out
    """
    def test_container_read_item_negative_throughput_bucket(self):
        # Creates an item and then tries to read item with an invalid throughput bucket
        created_document = self.container.create_item(body={'id': '1' + str(uuid.uuid4()), 'pk': 'mypk'})
        try:
            self.container.read_item(
                 item=created_document['id'],
                 partition_key="mypk",
                 throughput_bucket=256)
            pytest.fail("Read Item should have failed invalid throughput bucket.")
        except exceptions.CosmosHttpResponseError as e:
            assert e.status_code == 400
            assert "specified for the header 'x-ms-cosmos-throughput-bucket' is invalid." in e.http_error_message

    """


if __name__ == "__main__":
    unittest.main()
