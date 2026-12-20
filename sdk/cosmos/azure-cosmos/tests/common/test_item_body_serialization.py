# The MIT License (MIT)
# Copyright (c) Microsoft Corporation. All rights reserved.

"""Tests for the opt-in compact UTF-8 setting for item write bodies."""

import unittest
from unittest import mock

import pytest

from azure.cosmos import cosmos_client
from azure.cosmos.aio import _cosmos_client


@pytest.mark.cosmosEmulator
class TestClientOptionWiring(unittest.IsolatedAsyncioTestCase):
    """Check that the setting reaches the client, including through a connection string."""

    def test_sync_connection_string_forwards_option(self):
        """The option survives the from_connection_string entry point."""
        with mock.patch.object(cosmos_client.CosmosClient, "__init__", return_value=None) as init:
            cosmos_client.CosmosClient.from_connection_string(
                "AccountEndpoint=https://example.test;AccountKey=credential;",
                enable_compact_utf8_item_writes=True,
            )

        self.assertTrue(init.call_args.kwargs["enable_compact_utf8_item_writes"])

    def test_sync_real_client_stores_option(self):
        """A real connection retains the compact encoding setting."""
        client = cosmos_client.CosmosClient(
            "https://example.test",
            "credential",
            enable_compact_utf8_item_writes=True,
        )

        try:
            self.assertTrue(
                client.client_connection._enable_compact_utf8_item_writes
            )
        finally:
            client.close()

    def test_async_connection_string_forwards_option(self):
        """Async twin of the from_connection_string check."""
        with mock.patch.object(_cosmos_client.CosmosClient, "__init__", return_value=None) as init:
            _cosmos_client.CosmosClient.from_connection_string(
                "AccountEndpoint=https://example.test;AccountKey=credential;",
                enable_compact_utf8_item_writes=True,
            )

        self.assertTrue(init.call_args.kwargs["enable_compact_utf8_item_writes"])

    async def test_async_real_client_stores_option(self):
        """An async connection retains the compact encoding setting."""
        client = _cosmos_client.CosmosClient(
            "https://example.test",
            "credential",
            enable_compact_utf8_item_writes=True,
        )

        try:
            self.assertTrue(
                client.client_connection._enable_compact_utf8_item_writes
            )
        finally:
            await client.close()

    def test_sync_client_consumes_and_forwards_option(self):
        """The keyword is forwarded to the client connection and is not leaked
        into the connection policy kwargs, where it would be an unknown option."""
        with (
            mock.patch.object(
                cosmos_client,
                "_build_connection_policy",
                return_value=object(),
            ) as build_policy,
            mock.patch.object(cosmos_client, "CosmosClientConnection") as connection,
        ):
            cosmos_client.CosmosClient(
                "https://example.test",
                "credential",
                enable_compact_utf8_item_writes=True,
            )

        self.assertNotIn(
            "enable_compact_utf8_item_writes",
            build_policy.call_args.args[0],
        )
        self.assertTrue(connection.call_args.kwargs["enable_compact_utf8_item_writes"])

    def test_sync_client_rejects_non_boolean_option(self):
        """A string such as "true" is rejected with a TypeError at client
        construction rather than being silently coerced. Guards against a
        config-sourced "false" evaluating truthy and enabling the feature."""
        with self.assertRaisesRegex(
            TypeError,
            "enable_compact_utf8_item_writes must be a bool",
        ):
            cosmos_client.CosmosClient(
                "https://example.test",
                "credential",
                enable_compact_utf8_item_writes="true",
            )

    def test_sync_connection_rejects_non_boolean_option(self):
        """The same strict bool check applies at the connection layer, for
        ints, strings, and None."""
        for invalid_value in (0, "false", None):
            with self.subTest(invalid_value=invalid_value):
                with self.assertRaisesRegex(
                    TypeError,
                    "enable_compact_utf8_item_writes must be a bool",
                ):
                    cosmos_client.CosmosClientConnection(
                        "https://example.test",
                        {"masterKey": "credential"},
                        item_client=None,
                        enable_compact_utf8_item_writes=invalid_value,
                    )

    def test_async_client_consumes_and_forwards_option(self):
        """Async twin of the forwarding check."""
        with (
            mock.patch.object(
                _cosmos_client,
                "_build_connection_policy",
                return_value=object(),
            ) as build_policy,
            mock.patch.object(_cosmos_client, "CosmosClientConnection") as connection,
        ):
            _cosmos_client.CosmosClient(
                "https://example.test",
                "credential",
                enable_compact_utf8_item_writes=True,
            )

        self.assertNotIn(
            "enable_compact_utf8_item_writes",
            build_policy.call_args.args[0],
        )
        self.assertTrue(connection.call_args.kwargs["enable_compact_utf8_item_writes"])

    def test_async_client_rejects_non_boolean_option(self):
        """Async twin of the string-rejection check."""
        with self.assertRaisesRegex(
            TypeError,
            "enable_compact_utf8_item_writes must be a bool",
        ):
            _cosmos_client.CosmosClient(
                "https://example.test",
                "credential",
                enable_compact_utf8_item_writes="true",
            )

    def test_async_connection_rejects_non_boolean_option(self):
        """Async twin of the connection-layer validation check."""
        for invalid_value in (0, "false", None):
            with self.subTest(invalid_value=invalid_value):
                with self.assertRaisesRegex(
                    TypeError,
                    "enable_compact_utf8_item_writes must be a bool",
                ):
                    _cosmos_client.CosmosClientConnection(
                        "https://example.test",
                        {"masterKey": "credential"},
                        item_client=None,
                        enable_compact_utf8_item_writes=invalid_value,
                    )


if __name__ == "__main__":
    unittest.main()
