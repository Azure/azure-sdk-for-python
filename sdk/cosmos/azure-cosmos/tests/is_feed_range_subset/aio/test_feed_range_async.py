# The MIT License (MIT)
# Copyright (c) Microsoft Corporation. All rights reserved.
"""Async ``is_feed_range_subset`` test against the ``_backend="rust"`` path.

Self-contained: builds its own database + container in ``asyncSetUp`` and deletes
them during cleanup. The class name and method name match the source (apart from
the method's ``_rust`` suffix) at
``tests/test_feed_range_async.py`` so test IDs differ by path and method suffix.

The parity suite only proves the two backends agree with each other; if both
drifted the same way they would still pass while the answer is wrong. This test
pins the async subset answer for a known feed-range pair, so an absolute
regression is caught even when the backends match.

Run with::

    pytest --noconftest tests/is_feed_range_subset/aio/test_feed_range_async.py -v
"""
import unittest
import uuid

import pytest

from azure.cosmos import PartitionKey
from azure.cosmos._change_feed.feed_range_internal import FeedRangeInternalEpk
from azure.cosmos._routing.routing_range import Range
from config.clients import create_data_client_async, create_setup_client_async


@pytest.mark.cosmosEmulator
@pytest.mark.cosmosAADLong
@pytest.mark.asyncio
class TestFeedRangeAsync(unittest.IsolatedAsyncioTestCase):

    async def asyncSetUp(self):
        admin = create_setup_client_async()
        self.addAsyncCleanup(admin.close)
        await admin.__aenter__()
        db = await admin.create_database("subset_async_" + uuid.uuid4().hex)
        self.addAsyncCleanup(admin.delete_database, db.id)
        container = await db.create_container("orders", PartitionKey(path="/id"))
        data = create_data_client_async(_backend="rust")
        self.addAsyncCleanup(data.close)
        await data.__aenter__()
        self.container = data.get_database_client(db.id).get_container_client(container.id)

    async def test_feed_range_is_subset_from_pk_async_rust(self):
        """A range built from a partition key sits inside the full range.

        The full range covers everything from empty to ``FF``, so any single
        key must fall within it.

        The child range is produced at runtime rather than written out by hand,
        so this also confirms a freshly built range is in a shape the
        comparison understands.
        """
        # Source: tests/test_feed_range_async.py::TestFeedRangeAsync.test_feed_range_is_subset_from_pk_async
        parent_feed_range = FeedRangeInternalEpk(Range("", "FF", True, False)).to_dict()
        child_feed_range = await self.container.feed_range_from_partition_key("1")
        self.assertTrue(await self.container.is_feed_range_subset(parent_feed_range, child_feed_range))
