# The MIT License (MIT)
# Copyright (c) Microsoft Corporation. All rights reserved.

import unittest
import logging

import pytest

import azure.cosmos._routing.routing_range as routing_range
from azure.cosmos import PartitionKey
from azure.cosmos._routing._routing_map_provider_common import get_smart_overlapping_ranges
from azure.cosmos._routing.feed_range_continuation import _derive_initial_feedranges
from azure.cosmos._routing.collection_routing_map import (
    CollectionRoutingMap,
    _build_routing_map_from_ranges,
    _OverlapDetected,
    _GapDetected,
)


@pytest.mark.parametrize("levels", [2, 3])
@pytest.mark.parametrize("hybrid", [True, False])
def test_hpk_prefix_on_padded_physical_boundaries(levels, hybrid):
    key = PartitionKey(path=["/tenant", "/user", "/item"][:levels], kind="MultiHash")
    prefix = key._get_epk_range_for_prefix_partition_key(["tenant"])
    width = 32 * levels
    lower = prefix.min.ljust(width, "0")
    upper = prefix.max.ljust(width, "0")
    previous = f"{int(prefix.min, 16) - 1:032X}"
    if not hybrid:
        previous = previous.ljust(width, "0")
    bounds = ["", previous, lower, upper, "FF"]
    partitions = [
        {"id": str(i), "minInclusive": start, "maxExclusive": end}
        for i, (start, end) in enumerate(zip(bounds, bounds[1:]))
    ]
    routing_map = CollectionRoutingMap.CompleteRoutingMap([(p, None) for p in partitions], "collection")

    assert routing_map.get_range_by_effective_partition_key(prefix.min) == partitions[2]
    assert routing_map.get_range_by_effective_partition_key(prefix.max) == partitions[3]
    assert routing_map.get_overlapping_ranges(prefix) == [partitions[2]]
    point = routing_range.Range(prefix.min, prefix.min, True, True)
    assert routing_map.get_overlapping_ranges(point) == [partitions[2]]
    inclusive = routing_range.Range(prefix.min, prefix.max, True, True)
    assert routing_map.get_overlapping_ranges(inclusive) == partitions[2:]
    derived = _derive_initial_feedranges(prefix, partitions)
    assert [(r.min, r.max) for r in derived] == [(lower, upper)]


def test_minimum_epk_is_distinct_from_zero_padded_successor():
    first = {"id": "0", "minInclusive": "", "maxExclusive": "00"}
    second = {"id": "1", "minInclusive": "00", "maxExclusive": "FF"}
    routing_map = CollectionRoutingMap.CompleteRoutingMap([(second, None), (first, None)], "collection")
    assert routing_map.get_range_by_effective_partition_key("") == first
    assert routing_map.get_range_by_effective_partition_key("00") == second
    assert routing_map.get_range_by_effective_partition_key("0" * 64) == second
    assert routing_map.get_overlapping_ranges(routing_range.Range("", "00", True, False)) == [first]


def test_mixed_width_neighbors_are_contiguous():
    prefix = "12" * 16
    padded = prefix.ljust(64, "0")
    left = {"id": "0", "minInclusive": "", "maxExclusive": padded}
    right = {"id": "1", "minInclusive": prefix, "maxExclusive": "FF"}
    routing_map = CollectionRoutingMap.CompleteRoutingMap([(left, None), (right, None)], "collection")
    assert routing_map.get_overlapping_ranges(routing_range.Range(padded, "FF", True, False)) == [right]
    assert routing_map.get_range_by_effective_partition_key(prefix + "01") == right

    before = routing_range.Range("", prefix, True, False)
    point = routing_range.Range(prefix, prefix, True, True)
    queries = get_smart_overlapping_ranges([before, point])
    assert next(queries) == before
    assert queries.send([left]) == point
    with pytest.raises(StopIteration) as done:
        queries.send([right])
    assert done.value.value == [left, right]


def test_padded_range_equality_and_inclusivity():
    Range = routing_range.Range
    physical = Range("1200", "3400", True, False)
    requested = Range("12", "34", True, False)
    assert physical == requested
    assert hash(physical) == hash(requested)
    assert requested.is_subset(physical) and physical.is_subset(requested)
    assert physical.contains("12") and not physical.contains("34")
    assert Range("12", "1200", True, False).isEmpty()
    assert Range("12", "1200", True, True).isSingleValue()
    assert physical.intersect(Range("", "12", True, False)) is None
    assert physical.intersect(Range("", "12", True, True)).isSingleValue()
    assert physical.intersect(Range("12", "34", False, True)) == Range("12", "34", False, False)
    assert physical.merge(Range("34", "56", True, False)) == Range("12", "56", True, False)
    assert not physical.can_merge(Range("3401", "56", True, False))


@pytest.mark.cosmosEmulator
class TestCollectionRoutingMap(unittest.TestCase):

    def test_advanced(self):
        partition_key_ranges = [{u'id': u'0', u'minInclusive': u'', u'maxExclusive': u'05C1C9CD673398'},
                                {u'id': u'1', u'minInclusive': u'05C1C9CD673398', u'maxExclusive': u'05C1D9CD673398'},
                                {u'id': u'2', u'minInclusive': u'05C1D9CD673398', u'maxExclusive': u'05C1E399CD6732'},
                                {u'id': u'3', u'minInclusive': u'05C1E399CD6732', u'maxExclusive': u'05C1E9CD673398'},
                                {u'id': u'4', u'minInclusive': u'05C1E9CD673398', u'maxExclusive': u'FF'}]
        partitionRangeWithInfo = [(r, True) for r in partition_key_ranges]

        pkRange = routing_range.Range("", "FF", True, False)
        collection_routing_map = CollectionRoutingMap.CompleteRoutingMap(partitionRangeWithInfo, 'sample collection id')
        overlapping_partition_key_ranges = collection_routing_map.get_overlapping_ranges(pkRange)

        self.assertEqual(len(overlapping_partition_key_ranges), len(partition_key_ranges))
        self.assertEqual(overlapping_partition_key_ranges, partition_key_ranges)

    def test_point_range_mapping(self):
        partition_key_ranges = [{u'id': u'0', u'minInclusive': u'', u'maxExclusive': u'1FFFFFFFFFFFFFFFFFFFFFFFFFFFFFFF'},
                                {u'id': u'1', u'minInclusive': u'1FFFFFFFFFFFFFFFFFFFFFFFFFFFFFFF', u'maxExclusive': u'FF'}]
        partitionRangeWithInfo = [(r, True) for r in partition_key_ranges]
        expected_partition_key_range = routing_range.Range("", "1FFFFFFFFFFFFFFFFFFFFFFFFFFFFFFF", True, False)
        pk_range = routing_range.Range("1EC0C2CBE45DBC919CF2B65D399C2673", "1EC0C2CBE45DBC919CF2B65D399C2673", True, True)
        normalized_pk_range = pk_range.to_normalized_range()

        collection_routing_map = CollectionRoutingMap.CompleteRoutingMap(partitionRangeWithInfo, 'sample collection id')
        overlapping_partition_key_ranges = collection_routing_map.get_overlapping_ranges(normalized_pk_range)

        # a partition key feed range should only map to one physical partition
        self.assertEqual(1, len(overlapping_partition_key_ranges))
        self.assertEqual(expected_partition_key_range, routing_range.Range.PartitionKeyRangeToRange(overlapping_partition_key_ranges[0]))

    def test_collection_routing_map(self):
        Id = 'id'
        MinInclusive = 'minInclusive'
        MaxExclusive = 'maxExclusive'

        partitionKeyRanges = \
            [
                ({Id: "2",
                  MinInclusive: "0000000050",
                  MaxExclusive: "0000000070"},
                 2),
                ({Id: "0",
                  MinInclusive: "",
                  MaxExclusive: "0000000030"},
                 0),
                ({Id: "1",
                  MinInclusive: "0000000030",
                  MaxExclusive: "0000000050"},
                 1),
                ({Id: "3",
                  MinInclusive: "0000000070",
                  MaxExclusive: "FF"},
                 3)
            ]

        crm = CollectionRoutingMap.CompleteRoutingMap(partitionKeyRanges, "")

        self.assertEqual("0", crm._orderedPartitionKeyRanges[0][Id])
        self.assertEqual("1", crm._orderedPartitionKeyRanges[1][Id])
        self.assertEqual("2", crm._orderedPartitionKeyRanges[2][Id])
        self.assertEqual("3", crm._orderedPartitionKeyRanges[3][Id])

        self.assertEqual(0, crm._orderedPartitionInfo[0])
        self.assertEqual(1, crm._orderedPartitionInfo[1])
        self.assertEqual(2, crm._orderedPartitionInfo[2])
        self.assertEqual(3, crm._orderedPartitionInfo[3])

        self.assertEqual("0", crm.get_range_by_effective_partition_key("")[Id])
        self.assertEqual("0", crm.get_range_by_effective_partition_key("0000000000")[Id])
        self.assertEqual("1", crm.get_range_by_effective_partition_key("0000000030")[Id])
        self.assertEqual("1", crm.get_range_by_effective_partition_key("0000000031")[Id])
        self.assertEqual("3", crm.get_range_by_effective_partition_key("0000000071")[Id])

        self.assertEqual("0", crm.get_range_by_partition_key_range_id("0")[Id])
        self.assertEqual("1", crm.get_range_by_partition_key_range_id("1")[Id])

        fullRangeMinToMaxRange = routing_range.Range(CollectionRoutingMap.MinimumInclusiveEffectivePartitionKey,
                                                     CollectionRoutingMap.MaximumExclusiveEffectivePartitionKey, True,
                                                     False)
        overlappingRanges = crm.get_overlapping_ranges([fullRangeMinToMaxRange])
        self.assertEqual(4, len(overlappingRanges))

        onlyPartitionRanges = [item[0] for item in partitionKeyRanges]

        def getKey(r):
            return r['id']

        onlyPartitionRanges.sort(key=getKey)
        self.assertEqual(overlappingRanges, onlyPartitionRanges)

        noPoint = routing_range.Range(CollectionRoutingMap.MinimumInclusiveEffectivePartitionKey,
                                      CollectionRoutingMap.MinimumInclusiveEffectivePartitionKey, False, False)
        self.assertEqual(0, len(crm.get_overlapping_ranges([noPoint])))

        onePoint = routing_range.Range("0000000040", "0000000040", True, True)
        overlappingPartitionKeyRanges = crm.get_overlapping_ranges([onePoint])
        self.assertEqual(1, len(overlappingPartitionKeyRanges))
        self.assertEqual("1", overlappingPartitionKeyRanges[0][Id])

        ranges = [
            routing_range.Range("0000000040", "0000000045", True, True),
            routing_range.Range("0000000045", "0000000046", True, True),
            routing_range.Range("0000000046", "0000000050", True, True)
        ]
        overlappingPartitionKeyRanges = crm.get_overlapping_ranges(ranges)

        self.assertEqual(2, len(overlappingPartitionKeyRanges))
        self.assertEqual("1", overlappingPartitionKeyRanges[0][Id])
        self.assertEqual("2", overlappingPartitionKeyRanges[1][Id])

    def test_invalid_routing_map(self):
        partitionKeyRanges = \
            [
                ({'id': "1", 'minInclusive': "0000000020", 'maxExclusive': "0000000030"}, 2),
                ({'id': "2", 'minInclusive': "0000000025", 'maxExclusive': "0000000035"}, 2),
            ]

        collectionUniqueId = ""

        def createRoutingMap():
            CollectionRoutingMap.CompleteRoutingMap(partitionKeyRanges, collectionUniqueId)

        self.assertRaises(ValueError, createRoutingMap)

    def test_incomplete_routing_map(self):
        crm = CollectionRoutingMap.CompleteRoutingMap(
            [
                ({'id': "2", 'minInclusive': "", 'maxExclusive': "0000000030"}, 2),
                ({'id': "3", 'minInclusive': "0000000031", 'maxExclusive': "FF"}, 2),
            ]
            , "")
        self.assertIsNone(crm)

        crm = CollectionRoutingMap.CompleteRoutingMap(
            [
                ({'id': "2", 'minInclusive': "", 'maxExclusive': "0000000030"}, 2),
                ({'id': "2", 'minInclusive': "0000000030", 'maxExclusive': "FF"}, 2),
            ]
            , "")

        self.assertIsNotNone(crm)

    def test_try_combine_valid_split(self):
        """try_combine correctly merges child ranges from a split into the existing map."""
        initial_ranges = [
            ({'id': '0', 'minInclusive': '', 'maxExclusive': '80'}, True),
            ({'id': '1', 'minInclusive': '80', 'maxExclusive': 'FF'}, True)
        ]
        crm = CollectionRoutingMap.CompleteRoutingMap(initial_ranges, 'coll1', '"etag-1"')
        self.assertIsNotNone(crm)

        # Simulate split: range '0' splits into '2' and '3'
        new_ranges = [
            ({'id': '2', 'minInclusive': '', 'maxExclusive': '40', 'parents': ['0']}, True),
            ({'id': '3', 'minInclusive': '40', 'maxExclusive': '80', 'parents': ['0']}, True)
        ]
        result = crm.try_combine(new_ranges, '"etag-2"')

        self.assertIsNotNone(result, "try_combine should succeed for a valid split")
        ranges = list(result._orderedPartitionKeyRanges)
        self.assertEqual(len(ranges), 3)
        self.assertEqual(ranges[0]['id'], '2')
        self.assertEqual(ranges[1]['id'], '3')
        self.assertEqual(ranges[2]['id'], '1')
        self.assertEqual(result.change_feed_etag, '"etag-2"')

    def test_try_combine_incomplete_range_returns_none(self):
        """try_combine returns None when merged ranges have a gap."""
        initial_ranges = [
            ({'id': '0', 'minInclusive': '', 'maxExclusive': 'FF'}, True)
        ]
        crm = CollectionRoutingMap.CompleteRoutingMap(initial_ranges, 'coll1', '"etag-1"')
        self.assertIsNotNone(crm)

        # Children leave a gap: 40-60 is missing
        gapped_ranges = [
            ({'id': '2', 'minInclusive': '', 'maxExclusive': '40', 'parents': ['0']}, True),
            ({'id': '3', 'minInclusive': '60', 'maxExclusive': 'FF', 'parents': ['0']}, True)
        ]
        result = crm.try_combine(gapped_ranges, '"etag-2"')
        self.assertIsNone(result, "try_combine should return None for incomplete range coverage")

    def test_try_combine_preserves_stable_partitions(self):
        """try_combine keeps unaffected partitions when only some split."""
        initial_ranges = [
            ({'id': '0', 'minInclusive': '', 'maxExclusive': '40'}, 'info_0'),
            ({'id': '1', 'minInclusive': '40', 'maxExclusive': '80'}, 'info_1'),
            ({'id': '2', 'minInclusive': '80', 'maxExclusive': 'FF'}, 'info_2')
        ]
        crm = CollectionRoutingMap.CompleteRoutingMap(initial_ranges, 'coll1', '"etag-1"')
        self.assertIsNotNone(crm)

        # Only range '1' splits into '3' and '4'; range '0' and '2' unchanged but '0' reappears in delta
        delta = [
            ({'id': '0', 'minInclusive': '', 'maxExclusive': '40'}, 'info_0'),  # stable, metadata update
            ({'id': '3', 'minInclusive': '40', 'maxExclusive': '60', 'parents': ['1']}, 'info_1'),
            ({'id': '4', 'minInclusive': '60', 'maxExclusive': '80', 'parents': ['1']}, 'info_1')
        ]
        result = crm.try_combine(delta, '"etag-2"')

        self.assertIsNotNone(result, "try_combine should succeed for a partial split")
        ranges = list(result._orderedPartitionKeyRanges)
        self.assertEqual(len(ranges), 4)
        ids = [r['id'] for r in ranges]
        self.assertEqual(ids, ['0', '3', '4', '2'])

        # Verify stable range '2' preserved its original range_info
        self.assertEqual(result._orderedPartitionInfo[3], 'info_2')

    def test_change_feed_etag_stored_and_accessible(self):
        """CompleteRoutingMap stores the change_feed_etag and makes it accessible."""
        ranges = [
            ({'id': '0', 'minInclusive': '', 'maxExclusive': 'FF'}, True)
        ]
        crm = CollectionRoutingMap.CompleteRoutingMap(ranges, 'coll1', '"my-etag-123"')
        self.assertIsNotNone(crm)
        self.assertEqual(crm.change_feed_etag, '"my-etag-123"')

        # Without etag
        crm_no_etag = CollectionRoutingMap.CompleteRoutingMap(ranges, 'coll1')
        self.assertIsNotNone(crm_no_etag)
        self.assertIsNone(crm_no_etag.change_feed_etag)

    def test_try_combine_valid_merge(self):
        """try_combine correctly handles a merge: two adjacent ranges merge into one.

        Scenario: Range '1' originally split into '1A' and '1B'. The SDK's cache
        has '0', '1A', '1B', '2' (range '1' was evicted when the split was processed).
        Now '1A' and '1B' merge back into range '3'.

        The delta contains: range '3' with parents ['1', '1A', '1B'].
        - '1' is not in the cache (evicted grandparent) -> no-op on removal
        - '1A' and '1B' ARE in the cache -> removed
        - '3' is added
        Result: {0, 3, 2}
        """
        initial_ranges = [
            ({'id': '0', 'minInclusive': '', 'maxExclusive': '40'}, 'info_0'),
            ({'id': '1A', 'minInclusive': '40', 'maxExclusive': '60'}, 'info_1A'),
            ({'id': '1B', 'minInclusive': '60', 'maxExclusive': '80'}, 'info_1B'),
            ({'id': '2', 'minInclusive': '80', 'maxExclusive': 'FF'}, 'info_2')
        ]
        crm = CollectionRoutingMap.CompleteRoutingMap(initial_ranges, 'coll1', '"etag-B"')
        self.assertIsNotNone(crm)

        # Merge: '1A' and '1B' merge into '3', parents includes evicted grandparent '1'
        delta = [
            ({'id': '3', 'minInclusive': '40', 'maxExclusive': '80', 'parents': ['1', '1A', '1B']}, 'info_1A')
        ]
        result = crm.try_combine(delta, '"etag-C"')

        self.assertIsNotNone(result, "try_combine should succeed for a valid merge")
        ranges = list(result._orderedPartitionKeyRanges)
        self.assertEqual(len(ranges), 3)
        ids = [r['id'] for r in ranges]
        self.assertEqual(ids, ['0', '3', '2'])
        self.assertEqual(result.change_feed_etag, '"etag-C"')

        # Verify stable ranges preserved their range_info
        self.assertEqual(result._orderedPartitionInfo[0], 'info_0')
        self.assertEqual(result._orderedPartitionInfo[2], 'info_2')

    def test_try_combine_merge_evicted_grandparent_noop(self):
        """try_combine gracefully handles parents that are not in the cache (already evicted).

        When the parents list includes an ancestor that was already removed from the cache
        in a prior split, try_combine should simply skip removing it (no-op) without error.
        """
        initial_ranges = [
            ({'id': '0', 'minInclusive': '', 'maxExclusive': '40'}, True),
            ({'id': '1A', 'minInclusive': '40', 'maxExclusive': '60'}, True),
            ({'id': '1B', 'minInclusive': '60', 'maxExclusive': '80'}, True),
            ({'id': '2', 'minInclusive': '80', 'maxExclusive': 'FF'}, True)
        ]
        crm = CollectionRoutingMap.CompleteRoutingMap(initial_ranges, 'coll1', '"etag-1"')
        self.assertIsNotNone(crm)

        # '99' is a grandparent that was never in the cache
        delta = [
            ({'id': '3', 'minInclusive': '40', 'maxExclusive': '80', 'parents': ['99', '1A', '1B']}, True)
        ]
        result = crm.try_combine(delta, '"etag-2"')

        self.assertIsNotNone(result, "try_combine should succeed even with evicted grandparent in parents")
        ids = [r['id'] for r in result._orderedPartitionKeyRanges]
        self.assertEqual(ids, ['0', '3', '2'])

    def test_try_combine_accumulates_gone_ranges_across_updates(self):
        """Gone range ids should persist across combines, not just within one delta."""
        initial_ranges = [
            ({'id': '0', 'minInclusive': '', 'maxExclusive': '80'}, True),
            ({'id': '1', 'minInclusive': '80', 'maxExclusive': 'FF'}, True),
        ]
        crm = CollectionRoutingMap.CompleteRoutingMap(initial_ranges, 'coll1', '"etag-1"')

        first_delta = [
            ({'id': '2', 'minInclusive': '', 'maxExclusive': '40', 'parents': ['0']}, True),
            ({'id': '3', 'minInclusive': '40', 'maxExclusive': '80', 'parents': ['0']}, True),
        ]
        after_first = crm.try_combine(first_delta, '"etag-2"')

        self.assertIsNotNone(after_first)
        self.assertIn('0', after_first._goneRangeIds)

        second_delta = [
            ({'id': '4', 'minInclusive': '80', 'maxExclusive': 'C0', 'parents': ['1']}, True),
            ({'id': '5', 'minInclusive': 'C0', 'maxExclusive': 'FF', 'parents': ['1']}, True),
        ]
        after_second = after_first.try_combine(second_delta, '"etag-3"')

        self.assertIsNotNone(after_second)
        self.assertIn('0', after_second._goneRangeIds)
        self.assertIn('1', after_second._goneRangeIds)

    def test_try_combine_ignores_stale_previously_gone_range_in_later_delta(self):
        """A stale previously-gone range in a later delta should be removed by accumulated tombstones."""
        initial_ranges = [
            ({'id': '0', 'minInclusive': '', 'maxExclusive': '80'}, True),
            ({'id': '1', 'minInclusive': '80', 'maxExclusive': 'FF'}, True),
        ]
        crm = CollectionRoutingMap.CompleteRoutingMap(initial_ranges, 'coll1', '"etag-1"')

        split_left = [
            ({'id': '2', 'minInclusive': '', 'maxExclusive': '40', 'parents': ['0']}, True),
            ({'id': '3', 'minInclusive': '40', 'maxExclusive': '80', 'parents': ['0']}, True),
        ]
        after_left_split = crm.try_combine(split_left, '"etag-2"')
        self.assertIsNotNone(after_left_split)

        # Later delta contains a stale copy of previously-gone range '0' plus a valid split of '1'.
        later_delta = [
            ({'id': '0', 'minInclusive': '', 'maxExclusive': '80'}, True),
            ({'id': '4', 'minInclusive': '80', 'maxExclusive': 'C0', 'parents': ['1']}, True),
            ({'id': '5', 'minInclusive': 'C0', 'maxExclusive': 'FF', 'parents': ['1']}, True),
        ]
        result = after_left_split.try_combine(later_delta, '"etag-3"')

        self.assertIsNotNone(result)
        ids = [r['id'] for r in result._orderedPartitionKeyRanges]
        self.assertEqual(ids, ['2', '3', '4', '5'])

    # =========================================================
    # Tests for _build_routing_map_from_ranges parent filtering
    # =========================================================

    def test_build_routing_map_filters_gone_parent_ranges(self):
        """_build_routing_map_from_ranges filters out parent (gone) ranges
        referenced in children's 'parents' lists and builds a complete map
        from only the child ranges."""
        _logger = logging.getLogger("test")
        # Parent '0' split into children '1' and '2'
        ranges = [
            {'id': '0', 'minInclusive': '', 'maxExclusive': 'FF'},          # gone parent
            {'id': '1', 'minInclusive': '', 'maxExclusive': '80', 'parents': ['0']},
            {'id': '2', 'minInclusive': '80', 'maxExclusive': 'FF', 'parents': ['0']},
        ]
        result = _build_routing_map_from_ranges(ranges, 'coll1', '"etag-1"', 'dbs/db/colls/coll1', _logger)

        self.assertIsNotNone(result, "Should build a valid routing map after filtering parent")
        ids = [r['id'] for r in result._orderedPartitionKeyRanges]
        self.assertEqual(ids, ['1', '2'])
        self.assertNotIn('0', ids, "Gone parent '0' should be filtered out")
        self.assertEqual(result.change_feed_etag, '"etag-1"')

    def test_build_routing_map_filters_multiple_parent_levels(self):
        """_build_routing_map_from_ranges filters out all ancestors referenced
        as parents, even when multiple levels of splits are present in a single
        change feed response."""
        _logger = logging.getLogger("test")
        # Grandparent '0' split into '1' and '2', then '1' split into '3' and '4'
        # All appear in the same change feed response
        ranges = [
            {'id': '0', 'minInclusive': '', 'maxExclusive': 'FF'},
            {'id': '1', 'minInclusive': '', 'maxExclusive': '80', 'parents': ['0']},
            {'id': '2', 'minInclusive': '80', 'maxExclusive': 'FF', 'parents': ['0']},
            {'id': '3', 'minInclusive': '', 'maxExclusive': '40', 'parents': ['1']},
            {'id': '4', 'minInclusive': '40', 'maxExclusive': '80', 'parents': ['1']},
        ]
        result = _build_routing_map_from_ranges(ranges, 'coll1', '"etag-2"', 'dbs/db/colls/coll1', _logger)

        self.assertIsNotNone(result, "Should build a valid routing map after multi-level filtering")
        ids = [r['id'] for r in result._orderedPartitionKeyRanges]
        # '0' is gone (parent of '1' and '2'), '1' is gone (parent of '3' and '4')
        self.assertEqual(ids, ['3', '4', '2'])

    def test_build_routing_map_no_parents_passes_through_all(self):
        """_build_routing_map_from_ranges passes through all ranges when none
        have parents (no splits occurred)."""
        _logger = logging.getLogger("test")
        ranges = [
            {'id': '0', 'minInclusive': '', 'maxExclusive': '80'},
            {'id': '1', 'minInclusive': '80', 'maxExclusive': 'FF'},
        ]
        result = _build_routing_map_from_ranges(ranges, 'coll1', '"etag-3"', 'dbs/db/colls/coll1', _logger)

        self.assertIsNotNone(result)
        ids = [r['id'] for r in result._orderedPartitionKeyRanges]
        self.assertEqual(ids, ['0', '1'])

    def test_build_routing_map_raises_gap_detected_for_incomplete_ranges(self):
        """``_build_routing_map_from_ranges`` raises ``_GapDetected`` when
        the filtered ranges have a gap in the partition key space."""
        _logger = logging.getLogger("test")
        ranges = [
            {'id': '0', 'minInclusive': '', 'maxExclusive': '80'},
            # Gap from '80' to 'FF' — incomplete
        ]
        with self.assertRaises(_GapDetected):
            _build_routing_map_from_ranges(
                ranges, 'coll1', '"etag-4"', 'dbs/db/colls/coll1', _logger
            )

    def test_build_routing_map_empty_parents_list_not_treated_as_gone(self):
        """_build_routing_map_from_ranges does NOT filter a range whose 'parents'
        key exists but is an empty list — only non-empty parents trigger filtering."""
        _logger = logging.getLogger("test")
        ranges = [
            {'id': '0', 'minInclusive': '', 'maxExclusive': '80', 'parents': []},
            {'id': '1', 'minInclusive': '80', 'maxExclusive': 'FF', 'parents': []},
        ]
        result = _build_routing_map_from_ranges(ranges, 'coll1', '"etag-5"', 'dbs/db/colls/coll1', _logger)

        self.assertIsNotNone(result, "Empty parents list should not cause filtering")
        ids = [r['id'] for r in result._orderedPartitionKeyRanges]
        self.assertEqual(ids, ['0', '1'])

    def test_build_routing_map_stores_etag(self):
        """_build_routing_map_from_ranges stores the provided ETag on the
        resulting CollectionRoutingMap, and None etag is handled gracefully."""
        _logger = logging.getLogger("test")
        ranges = [{'id': '0', 'minInclusive': '', 'maxExclusive': 'FF'}]

        result_with_etag = _build_routing_map_from_ranges(ranges, 'coll1', '"etag-X"', 'link', _logger)
        self.assertEqual(result_with_etag.change_feed_etag, '"etag-X"')

        result_none_etag = _build_routing_map_from_ranges(ranges, 'coll1', None, 'link', _logger)
        self.assertIsNone(result_none_etag.change_feed_etag)

    # ==========================================================================
    # Regression tests for transient ``/pkranges`` snapshot inconsistencies.
    # The builder must either succeed (after deduping by id) or raise
    # ``_OverlapDetected`` / ``_GapDetected`` -- a bare ``ValueError`` must
    # never reach ``get_overlapping_ranges``.
    # ==========================================================================

    def test_full_load_dedups_duplicate_range_id_across_pages_mode_1(self):
        """A duplicate range id repeated across paginated pages should be
        deduped (last-write-wins) before validation, producing a valid map."""
        _logger = logging.getLogger("test")
        ranges = [
            {'id': '0', 'minInclusive': '',   'maxExclusive': '40'},
            {'id': '1', 'minInclusive': '40', 'maxExclusive': '80'},
            {'id': '1', 'minInclusive': '40', 'maxExclusive': '80'},  # duplicate from next page
            {'id': '2', 'minInclusive': '80', 'maxExclusive': 'C0'},
            {'id': '3', 'minInclusive': 'C0', 'maxExclusive': 'FF'},
        ]
        result = _build_routing_map_from_ranges(ranges, 'coll1', '"etag-dup"', 'dbs/db/colls/coll1', _logger)

        self.assertIsNotNone(
            result,
            "Duplicate range id across pages should be deduped, not crash the builder."
        )
        ids = [r['id'] for r in result._orderedPartitionKeyRanges]
        self.assertEqual(ids, ['0', '1', '2', '3'])

    def test_full_load_raises_overlap_sentinel_for_stale_parent_with_missing_child_refs_mode_2(self):
        """A stale parent alongside children that lack ``parents`` references
        must convert the underlying ``ValueError`` into ``_OverlapDetected``,
        not escape as a bare ``ValueError``."""
        _logger = logging.getLogger("test")
        # Parent '10' was split into '10/0' and '10/1', but the children on
        # this page lost their ``parents': ['10']`` reference. The parent
        # filter cannot remove '10' because no surviving range names it.
        ranges = [
            {'id': 'L',    'minInclusive': '',   'maxExclusive': '80'},
            {'id': '10',   'minInclusive': '80', 'maxExclusive': 'A0'},  # stale parent
            {'id': '10/0', 'minInclusive': '80', 'maxExclusive': '90'},  # missing parents=['10']
            {'id': '10/1', 'minInclusive': '90', 'maxExclusive': 'A0'},  # missing parents=['10']
            {'id': 'R',    'minInclusive': 'A0', 'maxExclusive': 'FF'},
        ]
        with self.assertRaises(_OverlapDetected):
            _build_routing_map_from_ranges(ranges, 'coll1', '"etag-stale-parent"', 'dbs/db/colls/coll1', _logger)

    def test_full_load_raises_overlap_sentinel_for_grandparent_surviving_cascade_split_mode_3(self):
        """A grandparent that survives a cascade split because intermediate
        parents lost their ``parents`` references must raise
        ``_OverlapDetected``."""
        _logger = logging.getLogger("test")
        # '10' split into '10/0' and '10/1'; '10/0' split into '10/0/0' and
        # '10/0/1'. The grandchildren reference '10/0' correctly, but '10/0'
        # and '10/1' both lost their ``parents': ['10']`` reference, so the
        # parent filter only collects {'10/0'} and leaves '10' in place.
        ranges = [
            {'id': 'L',       'minInclusive': '',   'maxExclusive': '80'},
            {'id': '10',      'minInclusive': '80', 'maxExclusive': 'A0'},                           # grandparent
            {'id': '10/0',    'minInclusive': '80', 'maxExclusive': '90'},                           # missing parents=['10']
            {'id': '10/0/0',  'minInclusive': '80', 'maxExclusive': '88', 'parents': ['10/0']},
            {'id': '10/0/1',  'minInclusive': '88', 'maxExclusive': '90', 'parents': ['10/0']},
            {'id': '10/1',    'minInclusive': '90', 'maxExclusive': 'A0'},                           # missing parents=['10']
            {'id': 'R',       'minInclusive': 'A0', 'maxExclusive': 'FF'},
        ]
        with self.assertRaises(_OverlapDetected):
            _build_routing_map_from_ranges(ranges, 'coll1', '"etag-cascade"', 'dbs/db/colls/coll1', _logger)

    def test_full_load_raises_gap_detected_for_hole_in_key_space(self):
        """A snapshot with a hole in the key space must raise
        ``_GapDetected`` so the caller retries."""
        _logger = logging.getLogger("test")
        # Parent '10' covered "80" -> "A0" and was just deleted; its
        # children have not yet propagated to this view.
        ranges = [
            {'id': 'L', 'minInclusive': '',   'maxExclusive': '80'},
            {'id': 'R', 'minInclusive': 'A0', 'maxExclusive': 'FF'},
            # Hole "80" -> "A0" is unclaimed.
        ]
        with self.assertRaises(_GapDetected):
            _build_routing_map_from_ranges(ranges, 'coll1', '"etag-gap"', 'dbs/db/colls/coll1', _logger)

    def test_gap_detected_is_not_a_value_error(self):
        """``_GapDetected`` must not inherit from ``ValueError`` so legacy
        ``except ValueError`` blocks cannot absorb the retry signal."""
        self.assertFalse(
            issubclass(_GapDetected, ValueError),
            "_GapDetected must not inherit from ValueError."
        )
        self.assertTrue(issubclass(_GapDetected, Exception))

    def test_overlap_sentinel_is_not_a_value_error(self):
        """``_OverlapDetected`` must not inherit from ``ValueError`` so legacy
        ``except ValueError`` blocks cannot absorb the retry signal."""
        self.assertFalse(
            issubclass(_OverlapDetected, ValueError),
            "_OverlapDetected must not inherit from ValueError."
        )
        self.assertTrue(issubclass(_OverlapDetected, Exception))

    def test_overlap_error_message_identifies_offending_ranges(self):
        """The ``ValueError`` raised by ``is_complete_set_of_range`` for
        genuinely overlapping input should name the offending ranges and
        start with the ``"Ranges overlap"`` prefix that production guards
        match against."""
        ranges = [
            {'id': 'A', 'minInclusive': '',   'maxExclusive': '80'},
            {'id': 'B', 'minInclusive': '40', 'maxExclusive': 'FF'},  # overlaps with A
        ]
        with self.assertRaises(ValueError) as ctx:
            CollectionRoutingMap.is_complete_set_of_range(ranges)

        msg = str(ctx.exception)
        self.assertTrue(
            msg.startswith("Ranges overlap"),
            "Message must start with the 'Ranges overlap' prefix. Got: {!r}".format(msg),
        )
        self.assertIn('A', msg, "Error message should name the previous range id.")
        self.assertIn('B', msg, "Error message should name the current range id.")
        self.assertIn('80', msg, "Error message should include the previous range's maxExclusive.")
        self.assertIn('40', msg, "Error message should include the current range's minInclusive.")


if __name__ == '__main__':
    unittest.main()
