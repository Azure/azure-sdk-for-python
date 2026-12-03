# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Async Rust connection-string scenarios, including an intentional User-Agent contract change."""

import unittest
from unittest import mock

import pytest

from config import settings
from azure.cosmos.aio import CosmosClient, _cosmos_client


@pytest.mark.cosmosEmulator
class TestClientOptionWiring(unittest.IsolatedAsyncioTestCase):
    def test_async_connection_string_forwards_option_rust(self):
        """Async twin of the from_connection_string check."""
        with mock.patch.object(_cosmos_client.CosmosClient, "__init__", return_value=None) as init:
            _cosmos_client.CosmosClient.from_connection_string(
                "AccountEndpoint=https://example.test;AccountKey=credential;",
                enable_compact_utf8_item_writes=True,
            )

        self.assertTrue(init.call_args.kwargs["enable_compact_utf8_item_writes"])


@pytest.mark.cosmosEmulator
@pytest.mark.cosmosAADLong
class TestUserAgentOverwriteRegressionAsync(unittest.IsolatedAsyncioTestCase):
    connection_str = settings.TestSettings.connection_str

    async def test_overwrite_via_from_connection_string_async_rust(self):
        """accepted-vnext-change: User-Agent rejection.

        This verifies the intentional exclusion, not legacy header parity.
        """
        with self.assertRaisesRegex(TypeError, "user_agent is not supported by this SDK"):
            CosmosClient.from_connection_string(
                self.connection_str,
                user_agent="MyApp/1.0",
                user_agent_overwrite=True,
            )
