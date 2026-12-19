# The MIT License (MIT)
# Copyright (c) Microsoft Corporation. All rights reserved.
"""Async autoscale-change check.

Why this file exists: it covers the one combination the other three files in
this operation leave out -- changing an autoscale setting on the async client.
An autoscale change rewrites a ceiling and a growth step that sit in a nested
part of the offer document, and the async client builds and sends that document
through its own code path. Neither the sync autoscale test nor the async
fixed-number test would catch the SDK dropping the new ceiling here.

It creates a database with a 5000 ceiling and 0% step, changes it to a 7000 ceiling and 20%
step, reads it back and checks both new values. It then does the same change on a container,
which is the neighbouring operation that shares the offer document format.

Self-contained: it creates and deletes its own database and container.

Run with::

    pytest --noconftest tests/replace_database_throughput/aio/test_auto_scale.py -v
"""
import os
import unittest
import uuid
from contextlib import AsyncExitStack

import pytest

from azure.cosmos import PartitionKey, ThroughputProperties
from azure.cosmos.aio import CosmosClient
from replace_database_throughput._fixtures import owned_database_async


HOST = os.environ.get("ACCOUNT_HOST", "https://localhost:8081/")
KEY = os.environ.get(
    "ACCOUNT_KEY",
    "C2y6yDjf5/R+ob0N8A7Cgv30VRDJIWEHLM+4QDU5DE2nQ9nDuVTqobD4b8mGGyPMbIZnqyMsEcaGQy67XIw/Jw==",
)


@pytest.mark.cosmosLong
class TestAutoScaleAsync(unittest.IsolatedAsyncioTestCase):

    async def asyncSetUp(self) -> None:
        self.key_client = CosmosClient(HOST, KEY)
        self.addAsyncCleanup(self.key_client.close)
        self._databases = AsyncExitStack()
        self.addAsyncCleanup(self._databases.aclose)
        self._host_db_id = "replace_db_tp_a_" + uuid.uuid4().hex[:8]
        self.created_database = await self._databases.enter_async_context(
            owned_database_async(self.key_client, self._host_db_id)
        )

    async def test_replace_throughput_async(self):
        """Autoscale settings can be changed after creation, on a database and a container.

        Both start at a 5000 request unit ceiling and are moved to 7000 with a
        20 percent increment, then read back.

        The increment is the value worth watching. The database starts at 2
        percent and the container at 0, so a replacement that changed only the
        ceiling and left the increment alone would be caught in both cases.
        Starting the container at 0 also means a dropped increment cannot hide
        behind a falsy default.
        """
        database_id = "replace_db" + str(uuid.uuid4())
        created_database = await self._databases.enter_async_context(owned_database_async(
            self.key_client, database_id, offer_throughput=ThroughputProperties(
                auto_scale_max_throughput=5000, auto_scale_increment_percent=0),
        ))
        poller = await created_database.begin_replace_throughput(
            throughput=ThroughputProperties(auto_scale_max_throughput=7000, auto_scale_increment_percent=20))
        await poller.result()
        created_db_properties = await created_database.get_throughput()
        assert created_db_properties.auto_scale_max_throughput == 7000
        assert created_db_properties.auto_scale_increment_percent == 20
        await self.key_client.delete_database(database_id)

        container_id = "container_with_auto_scale_settings" + str(uuid.uuid4())
        created_container = await self.created_database.create_container(
            id=container_id,
            partition_key=PartitionKey(path="/id"),
            offer_throughput=ThroughputProperties(auto_scale_max_throughput=5000, auto_scale_increment_percent=0))
        poller = await created_container.begin_replace_throughput(
            throughput=ThroughputProperties(auto_scale_max_throughput=7000, auto_scale_increment_percent=20))
        await poller.result()
        created_container_properties = await created_container.get_throughput()
        assert created_container_properties.auto_scale_max_throughput == 7000
        assert created_container_properties.auto_scale_increment_percent == 20


if __name__ == "__main__":
    unittest.main()
