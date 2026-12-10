# The MIT License (MIT)
# Copyright (c) Microsoft Corporation. All rights reserved.

import unittest
import uuid

import pytest

import azure.cosmos.cosmos_client as cosmos_client
import azure.cosmos.exceptions as exceptions
import test_config
from azure.cosmos import http_constants, DatabaseProxy
from azure.cosmos.partition_key import PartitionKey

@pytest.mark.cosmosCircuitBreaker
@pytest.mark.cosmosQuery
@pytest.mark.cosmosAADQuery
class TestQuery(unittest.TestCase):
    """Test to ensure escaping of non-ascii characters from partition key"""

    created_db: DatabaseProxy = None
    client: cosmos_client.CosmosClient = None
    key_client: cosmos_client.CosmosClient = None
    key_db: DatabaseProxy = None
    config = test_config.TestConfig
    host = config.host
    connectionPolicy = config.connectionPolicy
    TEST_DATABASE_ID = config.TEST_DATABASE_ID
    is_emulator = config.is_emulator
    credential = config.masterKey

    @classmethod
    def setUpClass(cls):
        cls.key_client = cosmos_client.CosmosClient(cls.host, cls.credential)
        cls.key_db = cls.key_client.get_database_client(cls.TEST_DATABASE_ID)
        cls.client = test_config.TestConfig.create_data_client()
        cls.created_db = cls.client.get_database_client(cls.TEST_DATABASE_ID)

    def _create_container_for_test(self, *args, **kwargs):
        container_ref = self.key_db.create_container(*args, **kwargs)
        return self.created_db.get_container_client(container_ref.id)

    def _delete_container_for_test(self, *args, **kwargs):
        return self.key_db.delete_container(*args, **kwargs)


    def _validate_offset_limit(self, created_collection, query, results):
        query_iterable = created_collection.query_items(
            query=query,
            enable_cross_partition_query=True
        )
        self.assertListEqual(list(map(lambda doc: doc['pk'], list(query_iterable))), results)

    def _validate_distinct_offset_limit(self, created_collection, query, results):
        query_iterable = created_collection.query_items(
            query=query,
            enable_cross_partition_query=True
        )
        self.assertListEqual(list(map(lambda doc: doc["value"], list(query_iterable))), results)


    def _validate_distinct(self, created_collection, query, results, is_select, fields):
        query_iterable = created_collection.query_items(
            query=query,
            enable_cross_partition_query=True
        )
        query_results = list(query_iterable)

        self.assertEqual(len(results), len(query_results))
        query_results_strings = []
        result_strings = []
        for i in range(len(results)):
            query_results_strings.append(self.config._get_query_result_string(query_results[i], fields))
            result_strings.append(str(results[i]))
        if is_select:
            query_results_strings = sorted(query_results_strings)
            result_strings = sorted(result_strings)
        self.assertListEqual(result_strings, query_results_strings)


    def test_read_timeout_rejected_by_queries_and_change_feed(self):
        container = self.created_db.get_container_client(self.config.TEST_MULTI_PARTITION_CONTAINER_ID)
        with pytest.raises(TypeError, match="read_timeout"):
            container.query_items("SELECT * FROM c", partition_key=0, read_timeout=25)
        with pytest.raises(TypeError, match="read_timeout"):
            container.query_items("SELECT * FROM c", read_timeout=25)
        with pytest.raises(TypeError, match="read_timeout"):
            container.read_all_items(read_timeout=25)
        with pytest.raises(TypeError, match="read_timeout"):
            container.query_items_change_feed(start_time="Beginning", read_timeout=25)


if __name__ == "__main__":
    unittest.main()
