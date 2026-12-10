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


    def test_execute_item_batch_none_options(self):
        pk_value = "batch-pk"
        id1 = str(uuid.uuid4())
        id2 = str(uuid.uuid4())
        ops = [
            ("create", ({"id": id1, "pk": pk_value},)),
            ("create", ({"id": id2, "pk": pk_value},)),
        ]
        batch_result = self.container.execute_item_batch(ops, partition_key=pk_value,
                                                          session_token=None, priority=None,
                                                          throughput_bucket=None)
        assert [response["resourceBody"]["id"] for response in batch_result] == [id1, id2]
