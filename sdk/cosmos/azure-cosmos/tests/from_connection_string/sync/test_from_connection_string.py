# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Rust connection-string scenarios, including an intentional User-Agent contract change."""

import unittest
from unittest import mock

import pytest

from config import settings
import azure.cosmos
from azure.cosmos import CosmosClient, cosmos_client
from azure.cosmos.exceptions import CosmosResourceNotFoundError


@pytest.mark.cosmosEmulator
class TestsUtils(unittest.TestCase):
    def _delete_owned_database(self, client, database_id):
        try:
            client.delete_database(database_id)
        except CosmosResourceNotFoundError:
            pass

    def test_connection_string_rust(self):
        client: CosmosClient = (azure.cosmos.CosmosClient
                                .from_connection_string(settings.TestSettings.connection_str,
                                                        read_consistency_strategy="Session"))
        self.addCleanup(client.close)
        database_id = settings.unique_database_id("connection-string")
        self.addCleanup(self._delete_owned_database, client, database_id)
        db = client.create_database(database_id)
        self.assertTrue(db is not None)
        client.delete_database(db.id)


@pytest.mark.cosmosEmulator
class TestClientOptionWiring(unittest.IsolatedAsyncioTestCase):
    def test_sync_connection_string_forwards_option_rust(self):
        """The option survives the from_connection_string entry point."""
        with mock.patch.object(cosmos_client.CosmosClient, "__init__", return_value=None) as init:
            cosmos_client.CosmosClient.from_connection_string(
                "AccountEndpoint=https://example.test;AccountKey=credential;",
                enable_compact_utf8_item_writes=True,
            )

        self.assertTrue(init.call_args.kwargs["enable_compact_utf8_item_writes"])


@pytest.mark.cosmosEmulator
@pytest.mark.cosmosAADLong
class TestUserAgentOverwriteRegression(unittest.TestCase):
    connection_str = settings.TestSettings.connection_str

    def test_overwrite_via_from_connection_string_rust(self):
        """accepted-vnext-change: User-Agent rejection.

        This verifies the intentional exclusion, not legacy header parity.
        """
        with self.assertRaisesRegex(TypeError, "user_agent is not supported by this SDK"):
            CosmosClient.from_connection_string(
                self.connection_str,
                user_agent="MyApp/1.0",
                user_agent_overwrite=True,
            )
