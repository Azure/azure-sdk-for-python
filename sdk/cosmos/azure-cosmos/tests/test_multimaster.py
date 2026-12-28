# The MIT License (MIT)
# Copyright (c) Microsoft Corporation. All rights reserved.
import unittest
import uuid

import pytest

import azure.cosmos._constants as constants
import azure.cosmos.cosmos_client as cosmos_client
import test_config
from azure.cosmos import _retry_utility
from azure.cosmos.http_constants import HttpHeaders
from _failover_test_gateway import failover_gateway


@pytest.mark.cosmosEmulator
@pytest.mark.parametrize("multi_write", [True, False])
def test_item_tentative_writes_header(multi_write):
    headers, reads = [], []
    with failover_gateway(201, multi_write=multi_write, write_headers=headers, read_headers=reads) as (options, _, item):
        with cosmos_client.CosmosClient(**options) as client:
            container = client.get_database_client("db").get_container_client("coll")
            container.create_item(item)
            assert container.read_item(item["id"], partition_key=item["pk"]) == item
            container.replace_item(item["id"], item)
            container.upsert_item(item)
            container.delete_item(item["id"], partition_key=item["pk"])
    expected = "true" if multi_write else None
    assert [h.get(HttpHeaders.AllowTentativeWrites) for h in reads] == [None]
    assert [h.get(HttpHeaders.AllowTentativeWrites) for h in headers] == [expected] * 4


@pytest.mark.cosmosEmulator
class TestMultiMaster(unittest.TestCase):
    host = test_config.TestConfig.host
    masterKey = test_config.TestConfig.masterKey
    connectionPolicy = test_config.TestConfig.connectionPolicy
    counter = 0
    last_headers = []
    configs = test_config.TestConfig

    def test_tentative_writes_header_present(self):
        self.last_headers = []
        self.EnableMultipleWritableLocations = True
        self._validate_tentative_write_headers()
        TestMultiMaster.connectionPolicy.UseMultipleWriteLocations = False

    def test_tentative_writes_header_not_present(self):
        self.last_headers = []
        self.EnableMultipleWritableLocations = False
        self._validate_tentative_write_headers()
        TestMultiMaster.connectionPolicy.UseMultipleWriteLocations = False

    def _validate_tentative_write_headers(self):
        self.counter = 0  # Reset counter for each test run
        self.OriginalExecuteFunction = _retry_utility.ExecuteFunction
        _retry_utility.ExecuteFunction = self._MockExecuteFunction
        try:
            connectionPolicy = TestMultiMaster.connectionPolicy
            connectionPolicy.UseMultipleWriteLocations = True
            client = cosmos_client.CosmosClient(TestMultiMaster.host, TestMultiMaster.masterKey,
                                                read_consistency_strategy="Session",
                                                connection_policy=connectionPolicy)
            client.client_connection._global_endpoint_manager.force_refresh_on_startup(None)

            created_db = client.get_database_client(self.configs.TEST_DATABASE_ID)

            created_collection = created_db.get_container_client(self.configs.TEST_SINGLE_PARTITION_CONTAINER_ID)

            sproc_definition = {
                'id': 'sample sproc' + str(uuid.uuid4()),
                'serverScript': 'function() {var x = 10;}'
            }
            sproc = created_collection.scripts.create_stored_procedure(body=sproc_definition)

            created_collection.scripts.execute_stored_procedure(
                sproc=sproc['id'],
                partition_key='pk'
            )

            expected = "true" if self.EnableMultipleWritableLocations else None
            self.assertEqual(self.last_headers, [expected, expected])
        finally:
            _retry_utility.ExecuteFunction = self.OriginalExecuteFunction

    def _MockExecuteFunction(self, function, *args, **kwargs):
        self.counter += 1
        if self.counter == 1:
            # Fake account settings. A Session default is included so writes send a valid consistency value.
            return {constants._Constants.EnableMultipleWritableLocations: self.EnableMultipleWritableLocations,
                    constants._Constants.UserConsistencyPolicy: {
                        constants._Constants.DefaultConsistencyLevel: "Session"}}, {}
        else:
            if len(args) > 4 and args[4].method == "POST" and "/sprocs" in args[4].url:
                self.last_headers.append(args[4].headers.get(HttpHeaders.AllowTentativeWrites))
            return self.OriginalExecuteFunction(function, *args, **kwargs)


if __name__ == '__main__':
    unittest.main()
