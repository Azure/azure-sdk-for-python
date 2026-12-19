# The MIT License (MIT)
# Copyright (c) Microsoft Corporation. All rights reserved.
"""Unit tests for clipping change feed continuation tokens to their original range on a partition split."""
import asyncio
from collections import deque
from unittest.mock import AsyncMock, MagicMock

from azure.cosmos._change_feed.composite_continuation_token import CompositeContinuationToken
from azure.cosmos._change_feed.feed_range_composite_continuation_token import FeedRangeCompositeContinuation
from azure.cosmos._change_feed.feed_range_internal import FeedRangeInternalEpk
from azure.cosmos._routing.routing_range import Range

# A partial hierarchical partition key prefix that lies inside the first child partition ...
PREFIX = Range("05C1D0", "05C1D0FF", True, False)
# ... and the two physical children the parent partition splits into.
CHILDREN = [
    {"id": "1", "minInclusive": "", "maxExclusive": "05C1E0"},
    {"id": "2", "minInclusive": "05C1E0", "maxExclusive": "FF"},
]


def _continuation() -> FeedRangeCompositeContinuation:
    token = CompositeContinuationToken(PREFIX, "etag")
    return FeedRangeCompositeContinuation("rid", FeedRangeInternalEpk(PREFIX), deque([token]))


def _ranges(continuation: FeedRangeCompositeContinuation):
    return [(t.feed_range.min, t.feed_range.max) for t in continuation._continuation]  # pylint: disable=protected-access


def test_split_keeps_the_prefix_range_sync():
    continuation = _continuation()
    provider = MagicMock()
    provider.get_overlapping_ranges.return_value = CHILDREN

    continuation.handle_feed_range_gone(provider, "dbs/db/colls/c")

    # Only the part of each child inside the prefix is kept, never the whole physical partition.
    for range_min, range_max in _ranges(continuation):
        assert PREFIX.min <= range_min and range_max <= PREFIX.max


def test_split_keeps_the_prefix_range_async():
    continuation = _continuation()
    provider = MagicMock()
    provider.get_overlapping_ranges = AsyncMock(return_value=CHILDREN)

    asyncio.run(continuation.handle_feed_range_gone_async(provider, "dbs/db/colls/c"))

    for range_min, range_max in _ranges(continuation):
        assert PREFIX.min <= range_min and range_max <= PREFIX.max


def test_split_of_a_whole_partition_keeps_the_children():
    parent = Range("", "FF", True, False)
    continuation = FeedRangeCompositeContinuation(
        "rid", FeedRangeInternalEpk(parent), deque([CompositeContinuationToken(parent, "etag")]))
    provider = MagicMock()
    provider.get_overlapping_ranges.return_value = CHILDREN

    continuation.handle_feed_range_gone(provider, "dbs/db/colls/c")

    assert _ranges(continuation) == [("", "05C1E0"), ("05C1E0", "FF")]
