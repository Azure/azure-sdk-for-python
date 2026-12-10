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


    def test_container_read_item_rejects_options_for_other_operations(self):
        """Point reads reject options that only apply to writes or triggers, even when set to None."""
        with pytest.raises(TypeError, match="post_trigger_include"):
            self.container.read_item("missing", partition_key="missing", post_trigger_include=None)
        for name in ("connection_timeout", "retry_write"):
            with pytest.raises(TypeError, match=name):
                self.container.read_item("missing", partition_key="missing", **{name: None})
            with pytest.raises(TypeError, match=name):
                self.container.read_item("missing", partition_key="missing", request_options={name: None})

    def test_container_read_item_none_options(self):
        item = self._create_sample_item()
        read_back = self.container.read_item(item["id"], partition_key=item["pk"],
                                             session_token=None, initial_headers=None,
                                             max_integrated_cache_staleness_in_ms=None, priority=None,
                                             throughput_bucket=None)
        assert read_back["id"] == item["id"]
