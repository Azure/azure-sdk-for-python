# The MIT License (MIT)
# Copyright (c) Microsoft Corporation. All rights reserved.

import unittest
import uuid

import pytest

import azure.cosmos.exceptions as exceptions
import test_config
from azure.cosmos import CosmosClient, cosmos_client
from azure.cosmos import ThroughputProperties, PartitionKey

@pytest.mark.cosmosLong
class TestAutoScale(unittest.TestCase):
    key_client: CosmosClient = None
    host = test_config.TestConfig.host
    masterKey = test_config.TestConfig.masterKey
    connectionPolicy = test_config.TestConfig.connectionPolicy

    @classmethod
    def setUpClass(cls):
        if (cls.masterKey == '[YOUR_KEY_HERE]' or
                cls.host == '[YOUR_ENDPOINT_HERE]'):
            raise Exception(
                "You must specify your Azure Cosmos account values for "
                "'masterKey' and 'host' at the top of this class to run the "
                "tests.")

        cls.key_client = cosmos_client.CosmosClient(cls.host, cls.masterKey)
        cls.created_database = cls.key_client.get_database_client(test_config.TestConfig.TEST_DATABASE_ID)

    def test_autoscale_create_container(self):
        container_id = None
        try:
            container_id = 'auto_scale'
            created_container = self.created_database.create_container(
                id=container_id,
                partition_key=PartitionKey(path="/id"),
                offer_throughput=ThroughputProperties(auto_scale_max_throughput=7000, auto_scale_increment_percent=0)

            )
            created_container_properties = created_container.get_throughput()
            # Testing the input value of the max_throughput
            assert created_container_properties.auto_scale_max_throughput == 7000
            assert created_container_properties.auto_scale_increment_percent == 0
            assert created_container_properties.offer_throughput is None

            self.created_database.delete_container(created_container)

            # Testing the incorrect passing of an input value of the max_throughput to verify negative behavior
            with self.assertRaises(exceptions.CosmosHttpResponseError) as e:
                self.created_database.create_container(
                    id='container_with_wrong_auto_scale_settings',
                    partition_key=PartitionKey(path="/id"),
                    offer_throughput=ThroughputProperties(auto_scale_max_throughput=-200, auto_scale_increment_percent=0))
            assert "Requested throughput -200 is less than required minimum throughput 1000" in str(e.exception)

            # Testing auto_scale_settings for the create_container_if_not_exists method
            container_id = 'auto_scale_2'
            created_container = self.created_database.create_container_if_not_exists(
                id=container_id,
                partition_key=PartitionKey(path="/id"),
                offer_throughput=ThroughputProperties(auto_scale_max_throughput=1000, auto_scale_increment_percent=3)
            )
            created_container_properties = created_container.get_throughput()
            # Testing the input value of the max_throughput
            assert created_container_properties.auto_scale_max_throughput == 1000
            # Testing the input value of the increment_percentage
            assert created_container_properties.auto_scale_increment_percent == 3
        finally:
            self.created_database.delete_container(container_id)


if __name__ == '__main__':
    unittest.main()
