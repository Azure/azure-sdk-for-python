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


    def test_container_execute_item_batch_throughput_bucket(self):
        # Control-plane container creation.
        created_collection_ref = self.database.create_container(
            id='test_execute_item ' + str(uuid.uuid4()),
            partition_key=PartitionKey(path='/company'))
        data_collection = self.data_database.get_container_client(created_collection_ref.id)
        batch = []
        for i in range(100):
            batch.append(("create", ({"id": "item" + str(i), "company": "Microsoft"},)))

        with expect_write_settings("execute_item_batch", throughput_bucket=request_throughput_bucket_number):
            data_collection.execute_item_batch(
                batch_operations=batch, partition_key="Microsoft", throughput_bucket=request_throughput_bucket_number)

        self.database.delete_container(created_collection_ref.id)


if __name__ == "__main__":
    unittest.main()
