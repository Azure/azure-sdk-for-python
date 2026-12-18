# The MIT License (MIT)
# Copyright (c) Microsoft Corporation. All rights reserved.

"""Tests for the read_timeout option on queries. Queries refuse a per-call
read_timeout."""

import unittest

import pytest
import test_config
from azure.cosmos import CosmosClient


@pytest.mark.cosmosEmulator
@pytest.mark.cosmosAADQuery
class TestReadTimeoutPropagation(unittest.TestCase):
    """Checks that sync queries refuse the per-call ``read_timeout`` option."""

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

    def _build_client(self) -> CosmosClient:
        """Builds a data client."""
        return self.configs.create_data_client()

    def test_per_call_read_timeout_rejected_on_single_partition_query(self):
        client = self._build_client()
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

    def test_per_call_read_timeout_rejected_on_cross_partition_query(self):
        client = self._build_client()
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

    def test_per_call_read_timeout_rejected_on_change_feed(self):
        client = self._build_client()
        try:
            container = (
                client.get_database_client(self.TEST_DATABASE_ID)
                .get_container_client(self.SINGLE_PARTITION_ID)
            )
            with pytest.raises(TypeError, match="read_timeout"):
                list(container.query_items_change_feed(
                    start_time="Beginning",
                    read_timeout=19.0,
                ))
        finally:
            client.close()

    def test_per_call_read_timeout_rejected_on_database_query_containers(self):
        client = self._build_client()
        try:
            db = client.get_database_client(self.TEST_DATABASE_ID)
            with pytest.raises(TypeError, match="read_timeout"):
                list(db.query_containers(
                    query="SELECT * FROM c",
                    read_timeout=20.0,
                ))
        finally:
            client.close()

    def test_per_call_read_timeout_rejected_on_client_query_databases(self):
        client = self._build_client()
        try:
            with pytest.raises(TypeError, match="read_timeout"):
                list(client.query_databases(
                    query="SELECT * FROM c",
                    read_timeout=21.0,
                ))
        finally:
            client.close()


if __name__ == "__main__":
    unittest.main()
