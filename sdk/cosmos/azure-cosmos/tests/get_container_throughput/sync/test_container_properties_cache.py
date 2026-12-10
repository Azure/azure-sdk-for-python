# -*- coding: utf-8 -*-
# The MIT License (MIT)
# Copyright (c) Microsoft Corporation. All rights reserved.

"""End-to-end test.
"""
import copy
import unittest
import uuid

import pytest

import azure.cosmos.cosmos_client as cosmos_client
import azure.cosmos.exceptions as exceptions
import test_config
from azure.cosmos.partition_key import PartitionKey


@pytest.mark.cosmosLong
@pytest.mark.cosmosAADLong
class TestContainerPropertiesCache(unittest.TestCase):
    """Python CRUD Tests.
        """

    configs = test_config.TestConfig
    host = configs.host
    masterKey = configs.masterKey
    connectionPolicy = configs.connectionPolicy
    client: cosmos_client.CosmosClient = None
    key_client: cosmos_client.CosmosClient = None


    @classmethod
    def setUpClass(cls):
        if (cls.masterKey == '[YOUR_KEY_HERE]' or
                cls.host == '[YOUR_ENDPOINT_HERE]'):
            raise Exception(
                "You must specify your Azure Cosmos account values for "
                "'masterKey' and 'host' at the top of this class to run the "
                "tests.")
        cls.key_client = cosmos_client.CosmosClient(cls.host, cls.masterKey)
        cls.key_databaseForTest = cls.key_client.create_database_if_not_exists(cls.configs.TEST_DATABASE_ID)
        cls.client = test_config.TestConfig.create_data_client()
        cls.databaseForTest = cls.client.get_database_client(cls.configs.TEST_DATABASE_ID)

    def _create_container_for_test(self, *args, **kwargs):
        container_ref = self.key_databaseForTest.create_container(*args, **kwargs)
        return self.databaseForTest.get_container_client(container_ref.id)

    def _delete_container_for_test(self, *args, **kwargs):
        return self.key_databaseForTest.delete_container(*args, **kwargs)

    def _skip_if_aad_mode(self, reason: str):
        if self.configs.data_auth_mode == 'aad':
            self.skipTest(reason)


    def test_offer_throughput_container_recreate(self):
        self._skip_if_aad_mode("get_throughput/replace_throughput require key auth (control-plane).")
        client = self.client
        created_db = self.databaseForTest
        container_name = str(uuid.uuid4())
        container_pk = "PK"
        container2_pk = "partkey"
        # Create The Container
        try:
            created_container = self._create_container_for_test(id=container_name, partition_key=PartitionKey(
                path="/" + container_pk), offer_throughput=600)
        except exceptions.CosmosResourceExistsError:
            self.fail("Container Should not Already Exist.")

        # This Simulates a container recreate. We save the old cache and then create
        # a new container with different container properties
        old_cache = copy.deepcopy(client.client_connection._CosmosClientConnection__container_properties_cache)
        self._delete_container_for_test(created_container)
        try:
            created_container = self._create_container_for_test(id=container_name, partition_key=PartitionKey(
                path="/" + container2_pk), offer_throughput=800)
        except exceptions.CosmosResourceExistsError:
            self.fail("Container Should not Already Exist.")
        # let's test offer throughput by replacing current container properties cache with old one
        # Check to make sure it equals the new created container's throughput.
        client.client_connection._CosmosClientConnection__container_properties_cache = copy.deepcopy(old_cache)
        try:
            offer = created_container.get_throughput()
            self.assertEqual(offer.offer_throughput, 800)
        except exceptions.CosmosHttpResponseError as e:
            self.fail("{}".format(e.http_error_message))

        # Now check for replace throughput
        client.client_connection._CosmosClientConnection__container_properties_cache = copy.deepcopy(old_cache)
        new_throughput = 900
        try:
            new_offer = created_container.replace_throughput(new_throughput)
            self.assertEqual(new_offer.offer_throughput, new_throughput)
        except exceptions.CosmosHttpResponseError as e:
            self.fail("{}".format(e.http_error_message))
        self._delete_container_for_test(container_name)

    def test_offer_throughput_container_recreate_sub_partition(self):
        self._skip_if_aad_mode("get_throughput/replace_throughput require key auth (control-plane).")
        client = self.client
        created_db = self.databaseForTest
        container_name = str(uuid.uuid4())
        container_pk = ["/country", "/state"]
        container2_pk = ["/county", "/city"]
        # Create The Container
        try:
            created_container = self._create_container_for_test(id=container_name, partition_key=PartitionKey(
                path=container_pk), offer_throughput=600)
        except exceptions.CosmosResourceExistsError:
            self.fail("Container Should not Already Exist.")

        # This Simulates a container recreate. We save the old cache and then create
        # a new container with different container properties
        old_cache = copy.deepcopy(client.client_connection._CosmosClientConnection__container_properties_cache)
        self._delete_container_for_test(created_container)
        try:
            created_container = self._create_container_for_test(id=container_name, partition_key=PartitionKey(
                path=container2_pk), offer_throughput=800)
        except exceptions.CosmosResourceExistsError:
            self.fail("Container Should not Already Exist.")
        # let's test offer throughput by replacing current container properties cache with old one
        # Check to make sure it equals the new created container's throughput.
        client.client_connection._CosmosClientConnection__container_properties_cache = copy.deepcopy(old_cache)
        try:
            offer = created_container.get_throughput()
            self.assertEqual(offer.offer_throughput, 800)
        except exceptions.CosmosHttpResponseError as e:
            self.fail("{}".format(e.http_error_message))

        # Now check for replace throughput
        client.client_connection._CosmosClientConnection__container_properties_cache = copy.deepcopy(old_cache)
        new_throughput = 900
        try:
            new_offer = created_container.replace_throughput(new_throughput)
            self.assertEqual(new_offer.offer_throughput, new_throughput)
        except exceptions.CosmosHttpResponseError as e:
            self.fail("{}".format(e.http_error_message))
        self._delete_container_for_test(container_name)


if __name__ == '__main__':
    try:
        unittest.main()
    except SystemExit as inst:
        if inst.args[0] is True:  # raised by sys.exit(True) when tests failed
            raise
