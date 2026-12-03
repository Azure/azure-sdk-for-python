# The MIT License (MIT)
# Copyright (c) Microsoft Corporation. All rights reserved.

import unittest
from unittest.mock import Mock, patch

from azure.cosmos import exceptions
from azure.cosmos._execution_context.multi_execution_aggregator import _MultiExecutionContextAggregator
from azure.cosmos._execution_context.endpoint_component import _QueryExecutionTopEndpointComponent
from azure.cosmos._execution_context.query_execution_info import _PartitionedQueryExecutionInfo
from azure.cosmos.http_constants import HttpHeaders, StatusCodes, SubStatusCodes


class _DummySyncQueue:
    def __init__(self, producer):
        self._producer = producer
        self._size = 1

    def size(self):
        return self._size

    def pop(self):
        self._size = 0
        return self._producer

    def push(self, item):
        self._producer = item
        self._size += 1


class _SplitOnPeekProducer:
    def __init__(self, item):
        self.item = item
        self.next_calls = 0

    def __next__(self):
        self.next_calls += 1
        return self.item

    def peek(self):
        error = exceptions.CosmosHttpResponseError(status_code=StatusCodes.GONE, message="split")
        error.sub_status = SubStatusCodes.PARTITION_KEY_RANGE_GONE
        raise error


class _ReplayAwareProducer:
    def __init__(self, name, target_range, items, split_on_peek=False):
        self.name = name
        self._target_range = target_range
        self._items = list(items)
        self._index = 0
        self._cur_item = None
        self._split_on_peek = split_on_peek
        self._split_raised = False
        self._next_calls = 0

    def __lt__(self, other):
        return self.peek()["order"] < other.peek()["order"]

    def __next__(self):
        self._next_calls += 1
        if self._cur_item is not None:
            result = self._cur_item
            self._cur_item = None
            return result
        if self._index >= len(self._items):
            raise StopIteration
        result = self._items[self._index]
        self._index += 1
        return result

    def peek(self):
        if self._split_on_peek and self._next_calls > 0 and not self._split_raised:
            self._split_raised = True
            error = exceptions.CosmosHttpResponseError(status_code=StatusCodes.GONE, message="split")
            error.sub_status = SubStatusCodes.PARTITION_KEY_RANGE_GONE
            raise error
        if self._cur_item is None:
            if self._index >= len(self._items):
                raise StopIteration
            self._cur_item = self._items[self._index]
            self._index += 1
        return self._cur_item

    def get_target_range(self):
        return self._target_range

    def get_continuation(self):
        return None


class TestMultiExecutionAggregatorUnit(unittest.TestCase):
    def _setup_aggregator(self, ordered, replacements, rows, error=None, pages=None):
        ranges = {
            "A": {"id": "A", "minInclusive": "", "maxExclusive": "40"},
            "B": {"id": "B", "minInclusive": "40", "maxExclusive": "80"},
            "C": {"id": "C", "minInclusive": "80", "maxExclusive": "FF"},
        }
        client = Mock()
        client.query_requests = []

        def overlapping(_resource_link, requested, _options):
            return sorted(
                (
                    target
                    for target in ranges.values()
                    if any(target["minInclusive"] < r.max and r.min < target["maxExclusive"] for r in requested)
                ),
                key=lambda target: target["minInclusive"],
            )

        def fetch(_path, _collection_id, _query, _options, range_id, **_kwargs):
            token = _options.get("continuation")
            client.query_requests.append((range_id, token))
            if pages is not None and (range_id, token) in pages:
                items, continuation = pages[range_id, token]
                return [{"id": item, "payload": {"id": item}, "orderByItems": [{"item": item}]} for item in items], {
                    HttpHeaders.Continuation: continuation
                }
            if range_id in replacements:
                ranges.pop(range_id, None)
                ranges.update({child["id"]: child for child in replacements[range_id]})
                split = exceptions.CosmosHttpResponseError(status_code=StatusCodes.GONE, message="split")
                split.sub_status = SubStatusCodes.PARTITION_KEY_RANGE_GONE
                raise split
            if error is not None:
                raise error
            return [
                {"id": item, "payload": {"id": item}, "orderByItems": [{"item": item}]}
                for item in rows.get(range_id, [range_id])
            ], {}

        client._routing_map_provider.get_overlapping_ranges.side_effect = overlapping
        client.QueryFeed.side_effect = fetch
        info = _PartitionedQueryExecutionInfo(
            {
                "queryInfo": {"orderBy": ["Ascending"] if ordered else []},
                "queryRanges": [{"min": "", "max": "FF", "isMinInclusive": True, "isMaxInclusive": False}],
            }
        )
        aggregator = _MultiExecutionContextAggregator(client, "dbs/db/colls/c", "SELECT * FROM c", {}, info, None, None)
        aggregator._createTargetPartitionQueryExecutionContext = Mock(
            wraps=aggregator._createTargetPartitionQueryExecutionContext
        )
        retry_patch = patch(
            "azure.cosmos._execution_context.base_execution_context._retry_utility.Execute",
            side_effect=lambda client, manager, callback, **kwargs: callback(),
        )
        retry_patch.start()
        self.addCleanup(retry_patch.stop)
        return aggregator, client

    def test_setup_split_does_not_restart_unaffected_ranges(self):
        for ordered in (False, True):
            for failed, lower, middle, upper in (
                ("A", "", "20", "40"),
                ("B", "40", "60", "80"),
                ("C", "80", "A0", "FF"),
            ):
                with self.subTest(ordered=ordered, failed=failed):
                    children = [
                        {"id": failed + "a", "minInclusive": lower, "maxExclusive": middle},
                        {"id": failed + "b", "minInclusive": middle, "maxExclusive": upper},
                    ]
                    rows = {
                        "A": ["3"],
                        "B": ["1"],
                        "C": ["2"],
                        failed + "a": [],
                        failed + "b": [{"A": "3", "B": "1", "C": "2"}[failed]],
                    }
                    aggregator, client = self._setup_aggregator(ordered, {failed: children}, rows)
                    aggregator._configure_partition_ranges()
                    result = [item["id"] for item in aggregator]
                    self.assertEqual(result, ["1", "2", "3"] if ordered else ["3", "1", "2"])
                    created = [
                        call.args[0]["id"]
                        for call in aggregator._createTargetPartitionQueryExecutionContext.call_args_list
                    ]
                    self.assertCountEqual(created, ["A", "B", "C", failed + "a", failed + "b"])
                    for unaffected in {"A", "B", "C"} - {failed}:
                        self.assertEqual(sum(call.args[4] == unaffected for call in client.QueryFeed.call_args_list), 1)

    def test_setup_repeated_split_preserves_pending_siblings(self):
        replacements = {
            "B": [
                {"id": "Ba", "minInclusive": "40", "maxExclusive": "60"},
                {"id": "Bb", "minInclusive": "60", "maxExclusive": "80"},
            ],
            "Ba": [
                {"id": "Baa", "minInclusive": "40", "maxExclusive": "50"},
                {"id": "Bab", "minInclusive": "50", "maxExclusive": "60"},
            ],
        }
        for ordered in (False, True):
            with self.subTest(ordered=ordered):
                aggregator, _ = self._setup_aggregator(ordered, replacements, {})
                aggregator._configure_partition_ranges()
                self.assertEqual([item["id"] for item in aggregator], ["A", "Baa", "Bab", "Bb", "C"])

    def test_setup_propagates_unrelated_errors(self):
        for status in (StatusCodes.BAD_REQUEST, StatusCodes.GONE):
            with self.subTest(status=status):
                error = exceptions.CosmosHttpResponseError(status_code=status, message="not a partition split")
                aggregator, client = self._setup_aggregator(False, {}, {}, error)
                with self.assertRaises(exceptions.CosmosHttpResponseError) as raised:
                    aggregator._configure_partition_ranges()
                self.assertIs(raised.exception, error)
                client.refresh_routing_map_provider.assert_not_called()

    def test_consumed_page_split_preserves_continuation(self):
        for ordered in (False, True):
            for top in (None, 3):
                for cascading in (False, True):
                    with self.subTest(ordered=ordered, top=top, cascading=cascading):
                        replacements = {
                            "A": [
                                {"id": "Aa", "minInclusive": "", "maxExclusive": "20"},
                                {"id": "Ab", "minInclusive": "20", "maxExclusive": "40"},
                            ],
                        }
                        pages = {
                            ("A", None): (["A1", "A2"], "page-1"),
                            ("A", "page-1"): ([], "page-2"),
                            ("Aa", "page-2"): ([], None),
                            ("Ab", "page-2"): (["A3", "A4"], None),
                        }
                        rows = {"Aa": ["A1", "A2"], "Ab": ["A3", "A4"], "B": ["B1"], "C": ["C1"]}
                        if cascading:
                            replacements["Aa"] = [
                                {"id": "Aaa", "minInclusive": "", "maxExclusive": "10"},
                                {"id": "Aab", "minInclusive": "10", "maxExclusive": "20"},
                            ]
                            pages["Aa", "page-2"] = (["A3"], "page-3")
                            pages["Aaa", "page-3"] = ([], None)
                            pages["Aab", "page-3"] = (["A4"], None)
                            pages["Ab", "page-2"] = (["A5"], None)
                            rows.update({"Aaa": ["A1"], "Aab": ["A2", "A3", "A4"]})
                        aggregator, client = self._setup_aggregator(ordered, replacements, rows, pages=pages)
                        aggregator._configure_partition_ranges()
                        endpoint = _QueryExecutionTopEndpointComponent(aggregator, top) if top else aggregator
                        expected = ["A1", "A2", "A3", "A4"] + (["A5"] if cascading else []) + ["B1", "C1"]
                        self.assertEqual([item["id"] for item in endpoint], expected[:top])
                        requests = [
                            ("A", None),
                            ("B", None),
                            ("C", None),
                            ("A", "page-1"),
                            ("A", "page-2"),
                            ("Aa", "page-2"),
                            ("Ab", "page-2"),
                        ]
                        if cascading:
                            requests.extend([("Aa", "page-3"), ("Aaa", "page-3"), ("Aab", "page-3")])
                        self.assertEqual(client.query_requests, requests)
                        self.assertNotIn("continuation", aggregator._options)

    def test_setup_limits_repeated_split_repairs(self):
        same_range = {"id": "A", "minInclusive": "", "maxExclusive": "40"}
        aggregator, _ = self._setup_aggregator(False, {"A": [same_range]}, {})
        with self.assertRaises(exceptions.CosmosHttpResponseError) as raised:
            aggregator._configure_partition_ranges()
        self.assertEqual(raised.exception.sub_status, SubStatusCodes.PARTITION_KEY_RANGE_GONE)
        self.assertEqual(
            aggregator._createTargetPartitionQueryExecutionContext.call_count,
            3 + aggregator._MAX_REBUILD_SPLIT_RETRIES,
        )

    def test_returns_fetched_item_when_peek_hits_partition_split(self):
        producer = _SplitOnPeekProducer({"id": "doc-1"})
        queue = _DummySyncQueue(producer)

        aggregator = object.__new__(_MultiExecutionContextAggregator)
        aggregator._orderByPQ = queue
        aggregator._document_producer_comparator = None

        repair_calls = {"count": 0}

        def _repair(*args, **kwargs):
            repair_calls["count"] += 1

        aggregator._repair_document_producer = _repair

        result = aggregator.__next__()

        self.assertEqual(result["id"], "doc-1")
        self.assertEqual(producer.next_calls, 1)
        self.assertEqual(repair_calls["count"], 1)

    def test_split_repair_preserves_unaffected_producers(self):
        unaffected = _ReplayAwareProducer(
            "unaffected",
            {"id": "0", "minInclusive": "10", "maxExclusive": "20"},
            [{"id": "A2", "order": 20}],
            split_on_peek=False,
        )
        split_producer = _ReplayAwareProducer(
            "split",
            {"id": "1", "minInclusive": "00", "maxExclusive": "10"},
            [{"id": "B1", "order": 10}],
            split_on_peek=True,
        )

        aggregator = object.__new__(_MultiExecutionContextAggregator)
        aggregator._orderByPQ = _MultiExecutionContextAggregator.PriorityQueue()
        aggregator._orderByPQ.push(unaffected)
        aggregator._orderByPQ.push(split_producer)
        aggregator._document_producer_comparator = None
        aggregator._resource_link = "dbs/db/colls/c"
        aggregator._options = {}

        child1 = _ReplayAwareProducer(
            "child1",
            {"id": "1a", "minInclusive": "00", "maxExclusive": "05"},
            [{"id": "C1", "order": 11}],
        )
        child2 = _ReplayAwareProducer(
            "child2",
            {"id": "1b", "minInclusive": "05", "maxExclusive": "10"},
            [{"id": "C2", "order": 12}],
        )

        class _RoutingProvider:
            def get_overlapping_ranges(self, resource_link, ranges, options):
                return [
                    {"id": "1a", "minInclusive": "00", "maxExclusive": "05"},
                    {"id": "1b", "minInclusive": "05", "maxExclusive": "10"},
                ]

        aggregator._client = type("_Client", (), {"_routing_map_provider": _RoutingProvider()})()
        aggregator._routing_provider = aggregator._client._routing_map_provider

        created = {"count": 0}

        def _create(range_dict, **_kwargs):
            created["count"] += 1
            return child1 if range_dict["id"] == "1a" else child2

        aggregator._createTargetPartitionQueryExecutionContext = _create

        first = aggregator.__next__()

        self.assertEqual(first["id"], "B1")
        self.assertEqual(created["count"], 2)

        # Unaffected producer should remain the same object and keep its advanced position.
        self.assertIn(unaffected, aggregator._orderByPQ._heap)
        self.assertEqual(unaffected.peek()["id"], "A2")

        # Split producer should be replaced by child producers.
        ids_in_heap = {p.name for p in aggregator._orderByPQ._heap}
        self.assertNotIn("split", ids_in_heap)
        self.assertIn("child1", ids_in_heap)
        self.assertIn("child2", ids_in_heap)

    def test_rebuild_priority_queue_repairs_on_partition_gone(self):
        aggregator = object.__new__(_MultiExecutionContextAggregator)
        aggregator._orderByPQ = _MultiExecutionContextAggregator.PriorityQueue()
        aggregator._MAX_REBUILD_SPLIT_RETRIES = 3

        aggregator._get_replacement_producers = Mock(return_value=[])

        producer = _SplitOnPeekProducer({"id": "doc-1"})
        aggregator._rebuild_priority_queue([producer], split_retry_count=0)

        aggregator._get_replacement_producers.assert_called_once_with(producer)


if __name__ == "__main__":
    unittest.main()
