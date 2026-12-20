# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Live test: without a consistency setting on the client, the account's default (Session) is used."""

import unittest
import uuid

import pytest

from config.account_discovery import read_account

from common._operation_checks import run_operation
from config import clients
from config.settings import TestSettings, unique_database_id

from azure.cosmos import CosmosClient, exceptions, http_constants, PartitionKey
from azure.cosmos.aio import CosmosClient as AsyncCosmosClient


def get_test_item():
    item = {
        "id": "Async_" + str(uuid.uuid4()),
        "test_object": True,
        "lastName": "Smith",
    }
    return item


@pytest.mark.cosmosLong
@pytest.mark.cosmosAADLong
class TestUserConfigs(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.key_client = clients.create_setup_client()
        cls.addClassCleanup(cls.key_client.close)
        cls.data_client = clients.create_data_client()
        cls.addClassCleanup(cls.data_client.close)

    def test_default_account_consistency(self):
        """Check that the account's default consistency (Session) is used.

        Each create returns a new session token, and a read returns the latest one. A client
        that asks for ``Eventual`` still reads the item. A client that asks for ``GlobalStrong``,
        which is stronger than the account's level, gets a 400 error.
        """
        database_id = unique_database_id("user-config")
        container_id = "PythonSDKTestContainer-" + str(uuid.uuid4())
        database_account = read_account(TestSettings.host, TestSettings.masterKey)
        account_consistency_level = database_account["userConsistencyPolicy"]["defaultConsistencyLevel"]
        self.assertEqual(account_consistency_level, "Session")

        database = self.key_client.create_database(database_id)
        self.addCleanup(self.key_client.delete_database, database_id)
        database.create_container(id=container_id, partition_key=PartitionKey(path="/id"))
        container = self.data_client.get_database_client(database_id).get_container_client(container_id)
        create_response = run_operation(self.data_client, lambda: container.create_item(body=get_test_item()))
        session_token = create_response.get_response_headers()[http_constants.CookieHeaders.SessionToken]
        item2 = get_test_item()
        create_response = run_operation(self.data_client, lambda: container.create_item(body=item2))
        session_token2 = create_response.get_response_headers()[http_constants.CookieHeaders.SessionToken]
        self.assertNotEqual(session_token, session_token2)

        read_response = run_operation(
            self.data_client,
            lambda: container.read_item(item=item2.get("id"), partition_key=item2.get("id")),
        )
        read_session_token = read_response.get_response_headers()[http_constants.CookieHeaders.SessionToken]
        self.assertEqual(session_token2, read_session_token)

        with clients.create_setup_client(read_consistency_strategy="Eventual") as eventual_client:
            database_account = read_account(TestSettings.host, TestSettings.masterKey)
            self.assertEqual(
                database_account["userConsistencyPolicy"]["defaultConsistencyLevel"], account_consistency_level,
            )
            eventual_container = eventual_client.get_database_client(database_id).get_container_client(container_id)
            actual = run_operation(
                eventual_client, lambda: eventual_container.read_item(item2["id"], partition_key=item2["id"]),
            )
            self.assertEqual(actual["id"], item2["id"])

        with clients.create_setup_client(read_consistency_strategy="GlobalStrong") as strong_client:
            strong_container = strong_client.get_database_client(database_id).get_container_client(container_id)
            with self.assertRaises(exceptions.CosmosHttpResponseError) as caught:
                run_operation(
                    strong_client, lambda: strong_container.read_item(item2["id"], partition_key=item2["id"]),
                )
            self.assertEqual(caught.exception.status_code, http_constants.StatusCodes.BAD_REQUEST)


@pytest.mark.cosmosEmulator
@pytest.mark.parametrize("client_type", [CosmosClient, AsyncCosmosClient])
def test_invalid_client_read_consistency_strategy(client_type):
    """The client refuses a read consistency strategy value it does not support."""
    with pytest.raises(ValueError, match="read_consistency_strategy"):
        client_type.from_connection_string(TestSettings.connection_str, read_consistency_strategy="Strong")
