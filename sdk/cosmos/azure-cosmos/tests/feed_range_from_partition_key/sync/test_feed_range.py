# The MIT License (MIT)
# Copyright (c) Microsoft Corporation. All rights reserved.
"""Check the feed range returned for a partition key.

Each test creates its own database and container and deletes them afterwards.
"""
import unittest
import uuid

import pytest

from azure.cosmos import CosmosClient, PartitionKey
from azure.cosmos._routing.routing_range import Range
from config import settings


test_overlaps_ranges = [(Range("", "FF", True, False), Range("3F", "7F", True, False), True),
                        (Range("3F", "7F", True, False), Range("", "FF", True, False), True),
                        (Range("3F", "7F", True, False), Range("", "5F", True, False), True),
                        (Range("3F", "7F", True, False), Range("3F", "7F", True, False), True),
                        (Range("3F", "7F", True, False), Range("", "2F", True, False), False),
                        (Range("3F", "7F", True, False), Range("6F", "FF", True, False), True),
                        (Range("AA", "BB", True, False), Range("CC", "FF", True, False), False)]


@pytest.mark.cosmosEmulator
@pytest.mark.unittest
class TestFeedRange(unittest.TestCase):

    def setUp(self) -> None:
        self.client = CosmosClient(settings.TestSettings.host, settings.TestSettings.masterKey)
        self.addCleanup(self.client.close)
        self._db_id = "feed_range_pk_sync_" + uuid.uuid4().hex[:8]
        self.database = self.client.create_database(self._db_id)
        self.addCleanup(self.client.delete_database, self._db_id)
        self.container = self.database.create_container(
            id="c_" + uuid.uuid4().hex[:8],
            partition_key=PartitionKey(path="/id"),
        )

    def test_partition_key_to_feed_range(self):
        """The feed range for the sample key '1' is the expected fixed range.

        A point range includes both ends of the same key.
        """
        feed_range = self.container.feed_range_from_partition_key("1")
        key = "3C80B1B7310BB39F29CC4EA05BDD461E"
        self.assertEqual(feed_range, {
            "Range": {"min": key, "max": key, "isMinInclusive": True, "isMaxInclusive": True}
        })

    def test_empty_partition_key_is_rejected(self):
        """An empty list is not a partition key, for one key path or several."""
        hierarchical = self.database.create_container(
            id="c_" + uuid.uuid4().hex[:8],
            partition_key=PartitionKey(path=["/tenant", "/user"], kind="MultiHash"),
        )
        for container in (self.container, hierarchical):
            with self.assertRaisesRegex(ValueError, "at least one component"):
                container.feed_range_from_partition_key([])


@pytest.mark.cosmosEmulator
@pytest.mark.parametrize("range1, range2, overlaps", test_overlaps_ranges)
def test_overlaps(range1, range2, overlaps):
    """Two ranges overlap when they share at least one value."""
    assert Range.overlaps(range1, range2) == overlaps
