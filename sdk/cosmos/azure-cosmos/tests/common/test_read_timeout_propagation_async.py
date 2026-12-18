# The MIT License (MIT)
# Copyright (c) Microsoft Corporation. All rights reserved.

"""Tests for the read_timeout option on queries. Queries refuse a per-call
read_timeout."""

import unittest

import pytest
import test_config
from azure.cosmos.aio import CosmosClient


@pytest.mark.cosmosEmulator
@pytest.mark.cosmosAADQuery
class TestReadTimeoutPropagationAsync(unittest.IsolatedAsyncioTestCase):
    """Checks that async queries refuse the per-call ``read_timeout`` option."""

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

    async def asyncSetUp(self):
        """Seeds a few items once per class with the master key."""
        if getattr(self.__class__, "_seeded", False):
            return
        async with CosmosClient(self.host, self.masterKey) as seed:
            db = seed.get_database_client(self.TEST_DATABASE_ID)
            for cid in (self.SINGLE_PARTITION_ID, self.MULTI_PARTITION_ID):
                c = db.get_container_client(cid)
                seeded_count = 0
                seed_failures = []
                for i in range(3):
                    try:
                        await c.upsert_item({
                            "id": f"read_timeout_seed_{cid}_{i}_async",
                            "pk": f"pk{i}",
                        })
                        seeded_count += 1
                    except Exception as exc:
                        seed_failures.append(f"{type(exc).__name__}: {exc}")
                if seeded_count == 0:
                    raise RuntimeError(
                        f"Failed to seed any items into {cid}. "
                        f"Seed errors: {seed_failures}"
                    )
        self.__class__._seeded = True

    def _build_client(self) -> CosmosClient:
        """Builds a data client."""
        return self.configs.create_data_client_async()

    async def test_per_call_read_timeout_rejected_on_single_partition_query_async(self):
        client = self._build_client()
        try:
            container = (
                client.get_database_client(self.TEST_DATABASE_ID)
                .get_container_client(self.SINGLE_PARTITION_ID)
            )
            with pytest.raises(TypeError, match="read_timeout"):
                _ = [item async for item in container.query_items(
                    query="SELECT * FROM c",
                    partition_key="pk0",
                    read_timeout=17.0,
                )]
        finally:
            await client.close()

    async def test_per_call_read_timeout_rejected_on_cross_partition_query_async(self):
        client = self._build_client()
        try:
            container = (
                client.get_database_client(self.TEST_DATABASE_ID)
                .get_container_client(self.MULTI_PARTITION_ID)
            )
            with pytest.raises(TypeError, match="read_timeout"):
                _ = [item async for item in container.query_items(
                    query="SELECT * FROM c",
                    read_timeout=18.0,
                )]
        finally:
            await client.close()

    async def test_per_call_read_timeout_rejected_on_change_feed_async(self):
        client = self._build_client()
        try:
            container = (
                client.get_database_client(self.TEST_DATABASE_ID)
                .get_container_client(self.SINGLE_PARTITION_ID)
            )
            with pytest.raises(TypeError, match="read_timeout"):
                _ = [item async for item in container.query_items_change_feed(
                    start_time="Beginning",
                    read_timeout=19.0,
                )]
        finally:
            await client.close()

    async def test_per_call_read_timeout_rejected_on_database_query_containers_async(self):
        client = self._build_client()
        try:
            db = client.get_database_client(self.TEST_DATABASE_ID)
            with pytest.raises(TypeError, match="read_timeout"):
                _ = [c async for c in db.query_containers(
                    query="SELECT * FROM c",
                    read_timeout=20.0,
                )]
        finally:
            await client.close()

    async def test_per_call_read_timeout_rejected_on_client_query_databases_async(self):
        client = self._build_client()
        try:
            with pytest.raises(TypeError, match="read_timeout"):
                _ = [d async for d in client.query_databases(
                    query="SELECT * FROM c",
                    read_timeout=21.0,
                )]
        finally:
            await client.close()


if __name__ == "__main__":
    unittest.main()
