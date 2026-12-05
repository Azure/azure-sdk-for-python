# The MIT License (MIT)
# Copyright (c) Microsoft Corporation. All rights reserved.

import unittest
import uuid

import pytest

import azure.cosmos.cosmos_client as cosmos_client
from azure.cosmos import http_constants, exceptions, PartitionKey
from azure.cosmos.aio import CosmosClient as AsyncCosmosClient
import test_config
from test_config import TestConfig


# This test class serves to test user-configurable options and verify they are
# properly set and saved into the different object instances that use these
# user-configurable settings.


def get_test_item():
    item = {
        'id': 'Async_' + str(uuid.uuid4()),
        'test_object': True,
        'lastName': 'Smith'
    }
    return item


@pytest.mark.cosmosLong
@pytest.mark.cosmosAADLong
class TestUserConfigs(unittest.TestCase):
    key_client = None
    data_client = None

    @classmethod
    def setUpClass(cls):
        cls.key_client = cosmos_client.CosmosClient(url=TestConfig.host, credential=TestConfig.masterKey)
        cls.data_client = TestConfig.create_data_client()

    def test_invalid_connection_retry_configuration(self):
        try:
            cosmos_client.CosmosClient(url=TestConfig.host, credential=TestConfig.masterKey,
                                       read_consistency_strategy="Session", connection_retry_policy="Invalid Policy")
        except TypeError as e:
            self.assertTrue(str(e).startswith('Unsupported retry policy'))

    def test_enable_endpoint_discovery(self):
        client_false = cosmos_client.CosmosClient(url=TestConfig.host, credential=TestConfig.masterKey,
                                                  read_consistency_strategy="Session", enable_endpoint_discovery=False)
        client_default = cosmos_client.CosmosClient(url=TestConfig.host, credential=TestConfig.masterKey,
                                                    read_consistency_strategy="Session")
        client_true = cosmos_client.CosmosClient(url=TestConfig.host, credential=TestConfig.masterKey,
                                                 read_consistency_strategy="Session", enable_endpoint_discovery=True)

        self.assertFalse(client_false.client_connection.connection_policy.EnableEndpointDiscovery)
        self.assertTrue(client_default.client_connection.connection_policy.EnableEndpointDiscovery)
        self.assertTrue(client_true.client_connection.connection_policy.EnableEndpointDiscovery)

    def test_authentication_error(self):
        try:
            cosmos_client.CosmosClient(url=TestConfig.host, credential="wrong_key")
        except exceptions.CosmosHttpResponseError as e:
            self.assertEqual(e.status_code, http_constants.StatusCodes.UNAUTHORIZED)

    def test_default_account_consistency(self):
        database_id = test_config.unique_database_id("user-config")
        container_id = "PythonSDKTestContainer-" + str(uuid.uuid4())
        database_account = self.key_client.get_database_account()
        account_consistency_level = database_account.ConsistencyPolicy["defaultConsistencyLevel"]
        self.assertEqual(self.data_client.client_connection.session is not None, account_consistency_level == "Session")

        # Testing the session token logic works without user passing in Session explicitly
        database = self.key_client.create_database(database_id)
        self.addCleanup(TestConfig.try_delete_database_with_id, self.key_client, database_id)
        database.create_container(id=container_id, partition_key=PartitionKey(path="/id"))
        container = self.data_client.get_database_client(database_id).get_container_client(container_id)
        create_response = container.create_item(body=get_test_item())
        session_token = create_response.get_response_headers()[http_constants.CookieHeaders.SessionToken]
        item2 = get_test_item()
        create_response = container.create_item(body=item2)
        session_token2 = create_response.get_response_headers()[http_constants.CookieHeaders.SessionToken]

        # Check Session token is being updated to reflect new item created
        self.assertNotEqual(session_token, session_token2)

        read_response = container.read_item(item=item2.get("id"), partition_key=item2.get("id"))
        read_session_token = read_response.get_response_headers()[http_constants.CookieHeaders.SessionToken]

        # Check Session token remains the same for read operation as with previous create item operation
        self.assertEqual(session_token2, read_session_token)
        self.key_client.delete_database(database_id)


@pytest.mark.cosmosEmulator
def test_eventual_client_read_does_not_send_cached_session_token():
    with cosmos_client.CosmosClient(
        TestConfig.host, TestConfig.masterKey, read_consistency_strategy="Eventual"
    ) as client:
        container = client.get_database_client(TestConfig.TEST_DATABASE_ID).get_container_client(
            TestConfig.TEST_SINGLE_PARTITION_CONTAINER_ID
        )
        item = container.create_item({"id": uuid.uuid4().hex, TestConfig.TEST_CONTAINER_PARTITION_KEY: "pk-1"})
        try:
            with test_config.expect_read_item_session_token(None):
                result = container.read_item(item["id"], partition_key="pk-1")
            assert result["_etag"] == item["_etag"]
            with test_config.expect_read_item_session_token(item.get_response_headers()["x-ms-session-token"]):
                container.read_item(item["id"], partition_key="pk-1", read_consistency_strategy="Session")
        finally:
            container.delete_item(item["id"], partition_key="pk-1")


@pytest.mark.cosmosEmulator
@pytest.mark.parametrize("client_type", [cosmos_client.CosmosClient, AsyncCosmosClient])
@pytest.mark.parametrize("value", [None, "Session"])
def test_client_rejects_consistency_level(client_type, value):
    with pytest.raises(TypeError, match="consistency_level.*read_consistency_strategy"):
        client_type(TestConfig.host, TestConfig.masterKey, consistency_level=value)
    with pytest.raises(TypeError, match="consistency_level.*read_consistency_strategy"):
        client_type.from_connection_string(TestConfig.connection_str, consistency_level=value)
    with pytest.raises(TypeError, match="positional"):
        client_type(TestConfig.host, TestConfig.masterKey, value)
    with pytest.raises(TypeError, match="positional"):
        client_type.from_connection_string(TestConfig.connection_str, None, value)


@pytest.mark.cosmosEmulator
@pytest.mark.parametrize("client_type", [cosmos_client.CosmosClient, AsyncCosmosClient])
def test_invalid_client_read_consistency_strategy(client_type):
    with pytest.raises(ValueError, match="read_consistency_strategy"):
        client_type.from_connection_string(TestConfig.connection_str, read_consistency_strategy="Strong")


if __name__ == "__main__":
    unittest.main()
