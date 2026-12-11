# The MIT License (MIT)
# Copyright (c) Microsoft Corporation. All rights reserved.

import asyncio
import unittest
import uuid

import pytest

import azure.cosmos.cosmos_client as cosmos_client
from azure.cosmos import http_constants, exceptions, PartitionKey
from azure.cosmos.documents import ConnectionPolicy
from azure.cosmos.aio import CosmosClient as AsyncCosmosClient
import test_config
from test_config import TestConfig

_CONSISTENCY_LEVEL_SKIP = ("The client no longer accepts consistency_level, so this test cannot set a "
                          "client-wide Eventual or Strong level.")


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

    @pytest.mark.cosmosEmulator
    def test_enable_endpoint_discovery(self):
        for client in (cosmos_client.CosmosClient, AsyncCosmosClient):
            for value in (True, False, None):
                with self.subTest(client=client, value=value):
                    with self.assertRaisesRegex(TypeError, "enable_endpoint_discovery is not supported"):
                        client(TestConfig.host, TestConfig.masterKey, enable_endpoint_discovery=value)
                    policy = ConnectionPolicy()
                    with self.assertRaisesRegex(TypeError, r"connection_policy\.EnableEndpointDiscovery is not supported"):
                        policy.EnableEndpointDiscovery = value

    @pytest.mark.cosmosEmulator
    def test_endpoint_discovery_cannot_be_disabled_after_construction(self):
        def verify(policy, client):
            with self.assertRaisesRegex(TypeError, r"connection_policy\.EnableEndpointDiscovery is not supported"):
                policy.EnableEndpointDiscovery = False
            self.assertIs(client.client_connection.connection_policy.EnableEndpointDiscovery, True)

        policy = ConnectionPolicy()
        with cosmos_client.CosmosClient(TestConfig.host, TestConfig.masterKey, connection_policy=policy) as client:
            verify(policy, client)

        async def verify_async():
            async_policy = ConnectionPolicy()
            async with AsyncCosmosClient(TestConfig.host, TestConfig.masterKey, connection_policy=async_policy) as client:
                verify(async_policy, client)

        asyncio.run(verify_async())

    def test_authentication_error(self):
        try:
            # Creating a client sends no request, so the wrong key is reported by the first request
            cosmos_client.CosmosClient(url=TestConfig.host, credential="wrong_key").get_database_account()
        except exceptions.CosmosHttpResponseError as e:
            self.assertEqual(e.status_code, http_constants.StatusCodes.UNAUTHORIZED)

    def test_default_account_consistency(self):
        database_id = test_config.unique_database_id("user-config")
        container_id = "PythonSDKTestContainer-" + str(uuid.uuid4())
        database_account = self.key_client.get_database_account()
        account_consistency_level = database_account.ConsistencyPolicy["defaultConsistencyLevel"]
        self.assertEqual(account_consistency_level, "Session")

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

    @pytest.mark.skip(reason=_CONSISTENCY_LEVEL_SKIP)
    def test_client_consistency_level_overrides_account(self):
        """A client-wide consistency level replaces the account level, and cannot be stronger than it."""
        database_id = test_config.unique_database_id("user-config")

        # Now testing a user-defined consistency level as opposed to using the account one
        custom_level = "Eventual"
        eventual_consistency_client = cosmos_client.CosmosClient(url=TestConfig.host,
                                                                 credential=TestConfig.masterKey,
                                                                 consistency_level=custom_level)
        database_account = eventual_consistency_client.get_database_account()
        account_consistency_level = database_account.ConsistencyPolicy["defaultConsistencyLevel"]
        # Here they're not equal, since the headers being used make the client use a different level of consistency
        self.assertNotEqual(
            eventual_consistency_client
            .client_connection.default_headers[http_constants.HttpHeaders.ConsistencyLevel],
            account_consistency_level)

        # Test for failure when trying to set consistency to higher level than account level
        custom_level = "Strong"
        strong_consistency_client = cosmos_client.CosmosClient(url=TestConfig.host,
                                                               credential=TestConfig.masterKey,
                                                               consistency_level=custom_level)
        try:
            strong_consistency_client.create_database(database_id)
        except exceptions.CosmosHttpResponseError as e:
            self.assertEqual(e.status_code, http_constants.StatusCodes.BAD_REQUEST)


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
