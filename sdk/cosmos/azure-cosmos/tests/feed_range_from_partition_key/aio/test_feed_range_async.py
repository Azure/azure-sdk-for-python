# The MIT License (MIT)
# Copyright (c) Microsoft Corporation. All rights reserved.
"""Check the feed range returned for a partition key on the async client.

Each test creates its own database and container and deletes them afterwards.
"""
import unittest
import uuid

import pytest

from azure.cosmos import PartitionKey
from azure.cosmos._change_feed.feed_range_internal import FeedRangeInternalEpk
from azure.cosmos._routing.routing_range import Range
from azure.cosmos.aio import CosmosClient
from config import settings


@pytest.mark.cosmosEmulator
@pytest.mark.asyncio
class TestFeedRangeAsync(unittest.IsolatedAsyncioTestCase):

    async def asyncSetUp(self):
        self.client = CosmosClient(settings.TestSettings.host, settings.TestSettings.masterKey)
        self.addAsyncCleanup(self.client.close)
        await self.client.__aenter__()
        self._db_id = "feed_range_pk_async_" + uuid.uuid4().hex[:8]
        self.database = await self.client.create_database(self._db_id)
        self.addAsyncCleanup(self.client.delete_database, self._db_id)
        self.container = await self.database.create_container(
            id="c_" + uuid.uuid4().hex[:8],
            partition_key=PartitionKey(path="/id"),
        )

    async def test_partition_key_to_feed_range_async(self):
        """The feed range for the sample key '1' is the expected fixed range.

        Checks the lower bound, the upper bound right after it, and which ends are included.
        """
        feed_range = await self.container.feed_range_from_partition_key("1")
        feed_range_epk = FeedRangeInternalEpk.from_json(feed_range)
        expected_range = Range(
            "3C80B1B7310BB39F29CC4EA05BDD461E",
            "3c80b1b7310bb39f29cc4ea05bdd461f",
            True,
            False,
        )
        self.assertEqual(feed_range_epk.get_normalized_range(), expected_range)

    async def test_empty_partition_key_is_rejected_async(self):
        """An empty list is not a partition key, for one key path or several."""
        hierarchical = await self.database.create_container(
            id="c_" + uuid.uuid4().hex[:8],
            partition_key=PartitionKey(path=["/tenant", "/user"], kind="MultiHash"),
        )
        for container in (self.container, hierarchical):
            with self.assertRaisesRegex(ValueError, "at least one component"):
                await container.feed_range_from_partition_key([])
