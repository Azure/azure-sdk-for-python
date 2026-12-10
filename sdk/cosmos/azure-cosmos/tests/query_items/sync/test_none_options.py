# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
import unittest
import uuid

import pytest

import azure.cosmos.cosmos_client as cosmos_client
import test_config
from _partition_delete import assert_remaining_items, partition_delete_enabled
from azure.cosmos.exceptions import CosmosHttpResponseError


@pytest.mark.cosmosEmulator
class TestNoneOptions(unittest.TestCase):
    configs = test_config.TestConfig
    host = configs.host
    masterKey = configs.masterKey
    connectionPolicy = configs.connectionPolicy

    def setUp(self) -> None:
        # Key-auth client for control-plane operations such as throughput
        self.key_client = cosmos_client.CosmosClient(self.host, self.masterKey)
        self.key_database = self.key_client.get_database_client(self.configs.TEST_DATABASE_ID)
        self.key_container = self.key_database.get_container_client(self.configs.TEST_SINGLE_PARTITION_CONTAINER_ID)

        # AAD (or key, depending on env var) client for data-plane operations
        self.client = test_config.TestConfig.create_data_client()
        self.database = self.client.get_database_client(self.configs.TEST_DATABASE_ID)
        self.container = self.database.get_container_client(self.configs.TEST_SINGLE_PARTITION_CONTAINER_ID)

    def _create_sample_item(self):
        item = {"id": str(uuid.uuid4()), "pk": "pk-value", "value": 42}
        self.container.create_item(item, indexing_directive=None,
                                   enable_automatic_id_generation=False, session_token=None, initial_headers=None,
                                   priority=None, no_response=None, throughput_bucket=None)
        return item


    def test_container_query_items_none_options_partition(self):
        self._create_sample_item()
        pager = self.container.query_items("SELECT * FROM c", continuation_token_limit=None, enable_scan_in_query=None,
                                           initial_headers=None, max_integrated_cache_staleness_in_ms=None, max_item_count=None,
                                           parameters=None, partition_key=None, populate_index_metrics=None,
                                           populate_query_advice=None,
                                           populate_query_metrics=None, priority=None, response_hook=None, session_token=None,
                                           throughput_bucket=None, enable_cross_partition_query=True)
        items = list(pager)
        assert len(items) >= 1


    def test_delete_all_items_by_partition_key_none_options(self):
        pk_value = "delete-pk"
        for _ in range(2):
            item = {"id": str(uuid.uuid4()), "pk": pk_value, "value": 1}
            self.container.create_item(item, indexing_directive=None,
                                       enable_automatic_id_generation=False, session_token=None, initial_headers=None,
                                       priority=None, no_response=None, throughput_bucket=None)
        with partition_delete_enabled():
            self.container.delete_all_items_by_partition_key(pk_value, session_token=None, throughput_bucket=None)
        assert_remaining_items(
            lambda: self.container.query_items("SELECT * FROM c WHERE c.pk = @pk", parameters=[{"name": "@pk", "value": pk_value}],
                                           partition_key=None, continuation_token_limit=None, enable_scan_in_query=None,
                                           initial_headers=None, max_integrated_cache_staleness_in_ms=None, max_item_count=None,
                                           populate_index_metrics=None, populate_query_advice=None, populate_query_metrics=None, priority=None,
                                           response_hook=None, session_token=None, throughput_bucket=None),
            [],
        )
