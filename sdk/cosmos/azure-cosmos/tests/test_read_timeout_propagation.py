# The MIT License (MIT)
# Copyright (c) Microsoft Corporation. All rights reserved.

"""Timeout contracts for item, change-feed and metadata queries."""

import unittest
from unittest.mock import patch
from typing import Any, Optional

import pytest
from azure.core.pipeline.transport import RequestsTransport

import test_config
from azure.cosmos import CosmosClient, documents


def _is_query_document_fetch(url: str) -> bool:
    """True for query/result fetches against ``/docs``.

    Filters out SDK-internal calls (partition-range fetches, container
    properties reads, account-info probes) as well as non-document query
    surfaces that are asserted separately in dedicated tests.
    """
    stripped = url.rstrip("/")
    return stripped.endswith("/docs")


class _CaptureTransport(RequestsTransport):
    """Forwards every request and records the timeout values used on the wire."""

    def __init__(self):
        super().__init__()
        self.captured: list[dict[str, Any]] = []

    def send(self, request, **kwargs):
        self.captured.append({
            "url": request.url,
            "method": request.method,
            "read_timeout": kwargs.get("read_timeout"),
            "connection_timeout": kwargs.get("connection_timeout"),
        })
        return super().send(request, **kwargs)

    def query_document_fetch_read_timeouts(self) -> list[Optional[float]]:
        return [c["read_timeout"] for c in self.captured if _is_query_document_fetch(c["url"])]


@pytest.mark.cosmosEmulator
@pytest.mark.cosmosAADQuery
class TestReadTimeoutPropagation(unittest.TestCase):
    """``read_timeout`` propagation tests for the sync query surface."""

    configs = test_config.TestConfig
    host = configs.host
    masterKey = configs.masterKey
    TEST_DATABASE_ID = configs.TEST_DATABASE_ID
    SINGLE_PARTITION_ID = configs.TEST_SINGLE_PARTITION_CONTAINER_ID
    MULTI_PARTITION_ID = configs.TEST_MULTI_PARTITION_CONTAINER_ID

    @classmethod
    def setUpClass(cls):
        if cls.masterKey == "[YOUR_KEY_HERE]" or cls.host == "[YOUR_ENDPOINT_HERE]":
            raise Exception(
                "You must specify your Azure Cosmos account values for "
                "'masterKey' and 'host' to run the tests.")
        # Seed a few items with the master key so the queries below have
        # something to return regardless of test ordering or auth mode.
        cls._seed_client = CosmosClient(cls.host, cls.masterKey)
        db = cls._seed_client.get_database_client(cls.TEST_DATABASE_ID)
        for cid in (cls.SINGLE_PARTITION_ID, cls.MULTI_PARTITION_ID):
            c = db.get_container_client(cid)
            seeded_count = 0
            seed_failures = []
            for i in range(3):
                try:
                    c.upsert_item({"id": f"read_timeout_seed_{cid}_{i}",
                                   "pk": f"pk{i}"})
                    seeded_count += 1
                except Exception as exc:
                    seed_failures.append(f"{type(exc).__name__}: {exc}")
            if seeded_count == 0:
                raise RuntimeError(
                    f"Failed to seed any items into {cid}. "
                    f"Seed errors: {seed_failures}"
                )

    @classmethod
    def tearDownClass(cls):
        try:
            cls._seed_client.close()
        except Exception:
            pass

    def _build_client(self, capture: _CaptureTransport, **kw) -> CosmosClient:
        """Builds a client routed through the capturing transport."""
        return self.configs.create_data_client(transport=capture, **kw)

    def test_per_call_read_timeout_rejected_on_single_partition_query(self):
        capture = _CaptureTransport()
        client = self._build_client(capture)
        try:
            container = (
                client.get_database_client(self.TEST_DATABASE_ID)
                .get_container_client(self.SINGLE_PARTITION_ID)
            )
            with pytest.raises(TypeError, match="read_timeout"):
                list(container.query_items(
                    query="SELECT * FROM c",
                    partition_key="pk0",
                    read_timeout=17.0,
                ))
        finally:
            client.close()
        assert not capture.query_document_fetch_read_timeouts()

    def test_per_call_read_timeout_rejected_on_cross_partition_query(self):
        capture = _CaptureTransport()
        client = self._build_client(capture)
        try:
            container = (
                client.get_database_client(self.TEST_DATABASE_ID)
                .get_container_client(self.MULTI_PARTITION_ID)
            )
            with pytest.raises(TypeError, match="read_timeout"):
                list(container.query_items(
                    query="SELECT * FROM c",
                    enable_cross_partition_query=True,
                    read_timeout=18.0,
                ))
        finally:
            client.close()
        assert not capture.query_document_fetch_read_timeouts()

    def test_per_call_read_timeout_propagates_to_change_feed(self):
        """Per-call ``read_timeout`` reaches the wire for change-feed reads."""
        with self.configs.create_data_client() as client:
            container = client.get_database_client(self.TEST_DATABASE_ID).get_container_client(self.SINGLE_PARTITION_ID)
            transport = client.client_connection.pipeline_client._pipeline._transport
            for state in ("cold", "warm"):
                with self.subTest(cache=state), patch.object(transport, "send", wraps=transport.send) as send:
                    list(container.query_items_change_feed(start_time="Beginning", read_timeout=19.0))
                    observed = [call.kwargs.get("read_timeout") for call in send.call_args_list
                                if _is_query_document_fetch(call.args[0].url)]
                    assert observed and all(timeout == 19.0 for timeout in observed)

    def test_per_call_read_timeout_rejected_on_database_query_containers(self):
        with self.configs.create_data_client() as client:
            db = client.get_database_client(self.TEST_DATABASE_ID)
            with pytest.raises(TypeError, match="read_timeout"):
                list(db.query_containers(query="SELECT * FROM c", read_timeout=20.0))

    def test_per_call_read_timeout_rejected_on_client_query_databases(self):
        with self.configs.create_data_client() as client:
            with pytest.raises(TypeError, match="read_timeout"):
                list(client.query_databases(query="SELECT * FROM c", read_timeout=21.0))

    def test_per_call_read_timeout_is_rejected_even_with_client_default(self):
        capture = _CaptureTransport()
        client = self._build_client(capture, read_timeout=33.0)
        try:
            container = (
                client.get_database_client(self.TEST_DATABASE_ID)
                .get_container_client(self.SINGLE_PARTITION_ID)
            )
            with pytest.raises(TypeError, match="read_timeout"):
                list(container.query_items(
                    query="SELECT * FROM c",
                    partition_key="pk0",
                    read_timeout=5.0,
                ))
        finally:
            client.close()
        assert not capture.query_document_fetch_read_timeouts()

    def test_client_timeout_does_not_enable_custom_query_transport(self):
        capture = _CaptureTransport()
        client = self._build_client(capture, read_timeout=22.0)
        try:
            assert client.client_connection.connection_policy.ReadTimeout == 22.0
            container = (
                client.get_database_client(self.TEST_DATABASE_ID)
                .get_container_client(self.SINGLE_PARTITION_ID)
            )
            with pytest.raises(TypeError, match="transport"):
                list(container.query_items(
                    query="SELECT * FROM c",
                    partition_key="pk0",
                ))
        finally:
            client.close()
        assert not capture.query_document_fetch_read_timeouts()

    def test_connection_policy_timeout_does_not_enable_custom_query_transport(self):
        cp = documents.ConnectionPolicy()
        cp.DisableSSLVerification = self.configs.is_emulator
        cp.ReadTimeout = 23.0
        capture = _CaptureTransport()
        client = self._build_client(capture, connection_policy=cp)
        try:
            container = (
                client.get_database_client(self.TEST_DATABASE_ID)
                .get_container_client(self.SINGLE_PARTITION_ID)
            )
            with pytest.raises(TypeError, match="transport"):
                list(container.query_items(
                    query="SELECT * FROM c",
                    partition_key="pk0",
                ))
        finally:
            client.close()
        assert not capture.query_document_fetch_read_timeouts()


if __name__ == "__main__":
    unittest.main()
