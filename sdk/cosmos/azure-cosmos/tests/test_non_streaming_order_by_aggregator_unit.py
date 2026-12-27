import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

from azure.cosmos import exceptions
from azure.cosmos.aio import CosmosClient
from azure.cosmos._execution_context import document_producer
from azure.cosmos._execution_context import non_streaming_order_by_aggregator as sync_aggregator
from azure.cosmos._execution_context.aio import non_streaming_order_by_aggregator as async_aggregator
from azure.cosmos._execution_context.aio import document_producer as async_document_producer
from azure.cosmos._execution_context.multi_execution_aggregator import _MultiExecutionContextAggregator
from azure.cosmos._routing.routing_range import Range
from azure.cosmos.http_constants import StatusCodes, SubStatusCodes


def _target(range_id, lower, upper):
    return {"id": range_id, "minInclusive": lower, "maxExclusive": upper}


def _row(item_id, order):
    return {"id": item_id, "orderByItems": [{"item": order}]}


def _split_error():
    error = exceptions.CosmosHttpResponseError(
        status_code=StatusCodes.GONE,
        message="injected partition split",
    )
    error.sub_status = SubStatusCodes.PARTITION_KEY_RANGE_GONE
    return error


def _scope(lower="", upper="FF"):
    return Range(lower, upper, True, False).to_dict()


class _QueryInfo:
    def __init__(self, top=5, limit=None, offset=0, query_range=None):
        self._top = top
        self._limit = limit
        self._offset = offset
        self._query_range = query_range or _scope()

    def get_query_ranges(self):
        return [self._query_range]

    def get_order_by(self):
        return ["Ascending"]

    def get_top(self):
        return self._top

    def get_limit(self):
        return self._limit

    def get_offset(self):
        return self._offset

    def get_rewritten_query(self):
        return None


class _RoutingMap:
    def __init__(self, ranges):
        self.ranges = list(ranges)

    def set_ranges(self, ranges):
        self.ranges = list(ranges)

    def _overlapping(self, ranges):
        result = []
        for target in self.ranges:
            if any(
                target["minInclusive"] < query_range.max
                and query_range.min < target["maxExclusive"]
                for query_range in ranges
            ):
                result.append(dict(target))
        return result

    def get_overlapping_ranges(self, resource_link, ranges, options):
        return self._overlapping(ranges)


class _AsyncRoutingMap(_RoutingMap):
    async def get_overlapping_ranges(self, resource_link, ranges, options):
        return self._overlapping(ranges)


class _SyncProducer:
    def __init__(self, target_range, script):
        self._target_range = dict(target_range)
        self._rows = list(script.get("rows", []))
        self._index = 0
        self._current = None
        self._error = script.get("error")
        self._on_error = script.get("on_error")
        self._error_raised = False
        self._continuation = script.get("checkpoint")

    def get_target_range(self):
        return self._target_range

    def get_continuation(self):
        return self._continuation

    def peek(self):
        if self._current is not None:
            return self._current
        if self._index < len(self._rows):
            self._current = self._rows[self._index]
            self._index += 1
            return self._current
        if self._error is not None:
            if not self._error_raised and self._on_error is not None:
                self._on_error()
            self._error_raised = True
            raise self._error
        raise StopIteration

    def __next__(self):
        if self._current is None:
            self.peek()
        result = self._current
        self._current = None
        return result


class _AsyncProducer:
    def __init__(self, target_range, script):
        self._target_range = dict(target_range)
        self._rows = list(script.get("rows", []))
        self._index = 0
        self._current = None
        self._error = script.get("error")
        self._on_error = script.get("on_error")
        self._error_raised = False
        self._continuation = script.get("checkpoint")

    def get_target_range(self):
        return self._target_range

    def get_continuation(self):
        return self._continuation

    async def peek(self):
        if self._current is not None:
            return self._current
        if self._index < len(self._rows):
            self._current = self._rows[self._index]
            self._index += 1
            return self._current
        if self._error is not None:
            if not self._error_raised and self._on_error is not None:
                self._on_error()
            self._error_raised = True
            raise self._error
        raise StopAsyncIteration

    async def __anext__(self):
        if self._current is None:
            await self.peek()
        result = self._current
        self._current = None
        return result


class _ProducerFactory:
    def __init__(self, producer_type, scripts, default=None):
        self._producer_type = producer_type
        self._scripts = scripts
        self._default = default
        self.created = []

    def __call__(self, target_range, *args, **kwargs):
        script = self._scripts.get(target_range["id"], self._default)
        if callable(script):
            script = script(kwargs.get("continuation"), target_range)
        producer = self._producer_type(target_range, script or {})
        self.created.append((dict(target_range), dict(kwargs), producer))
        return producer


def _client(routing, asynchronous=False):
    sleep = AsyncMock() if asynchronous else Mock()
    transport = SimpleNamespace(sleep=sleep)
    pipeline = SimpleNamespace(_transport=transport)
    pipeline_client = SimpleNamespace(_pipeline=pipeline)
    return SimpleNamespace(
        _routing_map_provider=routing,
        pipeline_client=pipeline_client,
    )


def _sync_context(routing, factory, query_info):
    with patch.object(sync_aggregator.document_producer, "_DocumentProducer", factory):
        return sync_aggregator._NonStreamingOrderByContextAggregator(
            _client(routing),
            "dbs/db/colls/container",
            "SELECT * FROM c ORDER BY VectorDistance(c.embedding, @v)",
            {},
            query_info,
            None,
            None,
        )


async def _async_context(routing, factory, query_info):
    context = async_aggregator._NonStreamingOrderByContextAggregator(
        _client(routing, asynchronous=True),
        "dbs/db/colls/container",
        "SELECT * FROM c ORDER BY VectorDistance(c.embedding, @v)",
        {},
        query_info,
        None,
        None,
    )
    with patch.object(async_aggregator.document_producer, "_DocumentProducer", factory):
        await context._configure_partition_ranges()
    return context


def _sync_ids(context):
    return [result._item_result["id"] for result in context]


async def _async_ids(context):
    result_ids = []
    while True:
        try:
            result = await context.__anext__()
        except StopAsyncIteration:
            return result_ids
        result_ids.append(result._item_result["id"])


class TestNonStreamingOrderByRecovery(unittest.TestCase):
    def test_same_range_id_with_changed_scope_is_split_not_stale(self):
        routing = _RoutingMap([_target("same", "10", "40")])
        client = _client(routing)
        initial = _SyncProducer(
            _target("same", "00", "40"),
            {"error": _split_error()},
        )
        factory = _ProducerFactory(
            _SyncProducer,
            {
                "same": lambda continuation, target_range: (
                    {"rows": [_row("replacement-result", 1)]}
                    if target_range["minInclusive"] == "10"
                    else {"error": _split_error()}
                ),
            },
        )
        context = object.__new__(sync_aggregator._NonStreamingOrderByContextAggregator)
        context._orderByPQ = _MultiExecutionContextAggregator.PriorityQueue()
        context._client = client
        context._resource_link = "dbs/db/colls/container"
        context._routing_provider = routing
        context._options = {}
        context._partitioned_query_ex_info = _QueryInfo(top=5, query_range=_scope("00", "40"))
        context._query = "SELECT * FROM c"
        context._document_producer_comparator = (
            document_producer._OrderByDocumentProducerComparator(["Ascending"])
        )
        context._response_hook = None
        context._raw_response_hook = None

        with patch.object(sync_aggregator.document_producer, "_DocumentProducer", factory):
            context._collect_producer_results(
                [(initial, {"minInclusive": "00", "maxExclusive": "40"})],
                5,
                ["Ascending"],
            )

        self.assertEqual(
            client.pipeline_client._pipeline._transport.sleep.call_count,
            0,
            "A changed logical scope must consume the split budget, not stale-routing backoff",
        )
        self.assertEqual(_sync_ids(context), ["replacement-result"])

    def test_initial_split_replaces_parent_without_duplicate_unaffected_producer(self):
        routing = _RoutingMap([
            _target("parent", "00", "40"),
            _target("stable", "40", "FF"),
        ])
        routing_after_split = [
            _target("left", "00", "20"),
            _target("right", "20", "40"),
            _target("stable", "40", "FF"),
        ]
        factory = _ProducerFactory(
            _SyncProducer,
            {
                "parent": {
                    "error": _split_error(),
                    "on_error": lambda: routing.set_ranges(routing_after_split),
                },
                "left": {"rows": [_row("left-result", 1)]},
                "right": {"rows": [_row("right-result", 2)]},
                "stable": {"rows": [_row("stable-result", 3)]},
            },
        )

        context = _sync_context(routing, factory, _QueryInfo(top=5))

        self.assertEqual(
            _sync_ids(context),
            ["left-result", "right-result", "stable-result"],
        )

    def test_later_page_split_preserves_candidates_and_passes_checkpoint(self):
        routing = _RoutingMap([
            _target("parent", "00", "40"),
            _target("stable", "40", "FF"),
        ])
        checkpoint = "vector-page-checkpoint"
        routing_after_split = [
            _target("left", "00", "20"),
            _target("right", "20", "40"),
            _target("stable", "40", "FF"),
        ]

        def child_rows(continuation, target_range):
            if continuation == checkpoint:
                return {
                    "rows": [
                        _row(f"{target_range['id']}-new", 2 if target_range["id"] == "left" else 3)
                    ]
                }
            return {"rows": [_row("old-page-replay", 1)]}

        factory = _ProducerFactory(
            _SyncProducer,
            {
                "parent": {
                    "rows": [_row("old-first", 1), _row("old-last", 5)],
                    "checkpoint": checkpoint,
                    "error": _split_error(),
                    "on_error": lambda: routing.set_ranges(routing_after_split),
                },
                "left": child_rows,
                "right": child_rows,
                "stable": {"rows": [_row("stable-result", 4)]},
            },
        )

        context = _sync_context(
            routing,
            factory,
            _QueryInfo(top=None, limit=4, offset=0),
        )

        self.assertEqual(
            _sync_ids(context),
            ["old-first", "left-new", "right-new", "stable-result"],
        )
        child_tokens = [
            kwargs.get("continuation")
            for target, kwargs, _ in factory.created
            if target["id"] in {"left", "right"}
        ]
        self.assertEqual(child_tokens, [checkpoint, checkpoint])

    def test_cascading_split_keeps_pending_sibling_and_returns_exact_results(self):
        routing = _RoutingMap([
            _target("parent", "00", "40"),
            _target("stable", "40", "FF"),
        ])
        after_first_split = [
            _target("left", "00", "20"),
            _target("right", "20", "40"),
            _target("stable", "40", "FF"),
        ]
        after_cascade = [
            _target("left-a", "00", "10"),
            _target("left-b", "10", "20"),
            _target("right", "20", "40"),
            _target("stable", "40", "FF"),
        ]
        factory = _ProducerFactory(
            _SyncProducer,
            {
                "parent": {
                    "error": _split_error(),
                    "on_error": lambda: routing.set_ranges(after_first_split),
                },
                "left": {
                    "error": _split_error(),
                    "on_error": lambda: routing.set_ranges(after_cascade),
                },
                "left-a": {"rows": [_row("left-a-result", 1)]},
                "left-b": {"rows": [_row("left-b-result", 2)]},
                "right": {"rows": [_row("pending-right-result", 3)]},
                "stable": {"rows": [_row("stable-result", 4)]},
            },
        )

        context = _sync_context(routing, factory, _QueryInfo(top=5))

        self.assertEqual(
            _sync_ids(context),
            ["left-a-result", "left-b-result", "pending-right-result", "stable-result"],
        )

    def test_unrelated_errors_and_non_split_410_propagate_unchanged(self):
        errors = [
            RuntimeError("unrelated failure"),
            exceptions.CosmosHttpResponseError(
                status_code=StatusCodes.GONE,
                message="not a partition-range-gone response",
            ),
        ]
        errors[1].sub_status = 0

        for error in errors:
            with self.subTest(error=type(error).__name__):
                routing = _RoutingMap([_target("parent", "00", "FF")])
                factory = _ProducerFactory(
                    _SyncProducer,
                    {"parent": {"error": error}},
                )

                with self.assertRaises(type(error)) as raised:
                    _sync_context(routing, factory, _QueryInfo())

                self.assertIs(raised.exception, error)
                self.assertEqual(len(factory.created), 1)

    def test_replacement_is_clipped_to_original_logical_epk_scope(self):
        routing = _RoutingMap([_target("parent", "00", "40")])
        routing_after_merge = [_target("merged", "00", "40")]
        factory = _ProducerFactory(
            _SyncProducer,
            {
                "parent": {
                    "error": _split_error(),
                    "on_error": lambda: routing.set_ranges(routing_after_merge),
                },
                "merged": {"rows": [_row("in-scope-result", 1)]},
            },
        )

        _sync_context(
            routing,
            factory,
            _QueryInfo(query_range=_scope("10", "30")),
        )

        initial = next(
            entry for entry in factory.created if entry[0]["id"] == "parent"
        )
        self.assertEqual(initial[0]["minInclusive"], "00")
        self.assertEqual(initial[0]["maxExclusive"], "40")
        self.assertEqual(initial[1]["query_range"]["minInclusive"], "10")
        self.assertEqual(initial[1]["query_range"]["maxExclusive"], "30")

        replacement = next(
            entry for entry in factory.created if entry[0]["id"] == "merged"
        )
        target, kwargs, _ = replacement
        self.assertEqual(target["minInclusive"], "00")
        self.assertEqual(target["maxExclusive"], "40")
        self.assertEqual(kwargs["query_range"]["minInclusive"], "10")
        self.assertEqual(kwargs["query_range"]["maxExclusive"], "30")

    def test_single_point_query_range_is_preserved_as_nonempty_scope(self):
        routing = _RoutingMap([_target("physical", "00", "40")])
        factory = _ProducerFactory(_SyncProducer, {})

        _sync_context(
            routing,
            factory,
            _QueryInfo(query_range=Range("10", "10", True, True).to_dict()),
        )

        target, kwargs, _ = factory.created[0]
        self.assertEqual((target["minInclusive"], target["maxExclusive"]), ("00", "40"))
        self.assertEqual(
            kwargs["query_range"],
            {"minInclusive": "10", "maxExclusive": "11"},
        )

    def test_exclusive_and_inclusive_query_endpoints_are_normalized(self):
        routing = _RoutingMap([_target("physical", "00", "40")])
        factory = _ProducerFactory(_SyncProducer, {})

        _sync_context(
            routing,
            factory,
            _QueryInfo(query_range=Range("10", "20", False, True).to_dict()),
        )

        self.assertEqual(
            factory.created[0][1]["query_range"],
            {"minInclusive": "0F", "maxExclusive": "21"},
        )

    def test_empty_endpoint_range_does_not_create_a_producer(self):
        routing = _RoutingMap([_target("physical", "00", "40")])
        factory = _ProducerFactory(_SyncProducer, {})

        _sync_context(
            routing,
            factory,
            _QueryInfo(query_range=Range("10", "10", False, True).to_dict()),
        )

        self.assertEqual(factory.created, [])

    def test_overfull_top_and_limit_offset_keep_exact_order(self):
        rows_by_range = {
            "left": [_row("one", 1), _row("four", 4), _row("seven", 7)],
            "right": [_row("two", 2), _row("three", 3), _row("five", 5)],
        }
        expected = ["one", "two", "three"]

        for query_info in (
            _QueryInfo(top=3),
            _QueryInfo(top=None, limit=2, offset=1),
        ):
            with self.subTest(query_info=query_info._top):
                routing = _RoutingMap([
                    _target("left", "00", "40"),
                    _target("right", "40", "FF"),
                ])
                factory = _ProducerFactory(
                    _SyncProducer,
                    {
                        range_id: {"rows": rows}
                        for range_id, rows in rows_by_range.items()
                    },
                )

                context = _sync_context(routing, factory, query_info)

                self.assertEqual(_sync_ids(context), expected)

    def test_cascading_recovery_stops_at_streaming_split_budget(self):
        routing = _RoutingMap([_target("parent", "00", "FF")])
        next_range = {"parent": "child-0", "child-0": "child-1",
                      "child-1": "child-2", "child-2": "child-3"}

        def always_split(continuation, target_range):
            range_id = target_range["id"]
            next_id = next_range.get(range_id)
            callback = (
                lambda: routing.set_ranges([_target(next_id, "00", "FF")])
                if next_id else None
            )
            return {"error": _split_error(), "on_error": callback}

        factory = _ProducerFactory(_SyncProducer, {}, default=always_split)

        with self.assertRaises(exceptions.CosmosHttpResponseError):
            _sync_context(routing, factory, _QueryInfo())

        self.assertEqual(
            len(factory.created),
            _MultiExecutionContextAggregator._MAX_REBUILD_SPLIT_RETRIES + 1,
        )

    def test_unchanged_stale_routing_is_bounded(self):
        routing = _RoutingMap([_target("stale", "00", "FF")])
        factory = _ProducerFactory(
            _SyncProducer,
            {},
            default=lambda continuation, target_range: {"error": _split_error()},
        )
        client = _client(routing)

        with patch.object(sync_aggregator.document_producer, "_DocumentProducer", factory):
            with self.assertRaises(exceptions.CosmosHttpResponseError):
                sync_aggregator._NonStreamingOrderByContextAggregator(
                    client, "dbs/db/colls/container", "SELECT * FROM c", {},
                    _QueryInfo(), None, None,
                )

        self.assertEqual(
            len(factory.created),
            _MultiExecutionContextAggregator._MAX_STALE_ROUTING_RETRIES + 1,
        )
        self.assertEqual(
            client.pipeline_client._pipeline._transport.sleep.call_count,
            _MultiExecutionContextAggregator._MAX_STALE_ROUTING_RETRIES,
        )


class TestNonStreamingOrderByRecoveryAsync(unittest.IsolatedAsyncioTestCase):
    async def test_same_range_id_with_changed_scope_is_split_not_stale_async(self):
        routing = _AsyncRoutingMap([_target("same", "10", "40")])
        client = _client(routing, asynchronous=True)
        initial = _AsyncProducer(
            _target("same", "00", "40"),
            {"error": _split_error()},
        )
        factory = _ProducerFactory(
            _AsyncProducer,
            {
                "same": lambda continuation, target_range: (
                    {"rows": [_row("replacement-result", 1)]}
                    if target_range["minInclusive"] == "10"
                    else {"error": _split_error()}
                ),
            },
        )
        context = object.__new__(async_aggregator._NonStreamingOrderByContextAggregator)
        context._orderByPQ = async_aggregator._MultiExecutionContextAggregator.PriorityQueue()
        context._client = client
        context._resource_link = "dbs/db/colls/container"
        context._routing_provider = routing
        context._options = {}
        context._partitioned_query_ex_info = _QueryInfo(top=5, query_range=_scope("00", "40"))
        context._query = "SELECT * FROM c"
        context._document_producer_comparator = (
            async_document_producer._NonStreamingOrderByComparator(["Ascending"])
        )
        context._response_hook = None
        context._raw_response_hook = None

        with patch.object(async_aggregator.document_producer, "_DocumentProducer", factory):
            await context._collect_producer_results(
                [(initial, {"minInclusive": "00", "maxExclusive": "40"})],
                5,
                ["Ascending"],
            )

        self.assertEqual(
            client.pipeline_client._pipeline._transport.sleep.call_count,
            0,
            "A changed logical scope must consume the split budget, not stale-routing backoff",
        )
        self.assertEqual(await _async_ids(context), ["replacement-result"])

    async def test_initial_split_replaces_parent_without_duplicate_unaffected_producer_async(self):
        routing = _AsyncRoutingMap([
            _target("parent", "00", "40"),
            _target("stable", "40", "FF"),
        ])
        routing_after_split = [
            _target("left", "00", "20"),
            _target("right", "20", "40"),
            _target("stable", "40", "FF"),
        ]
        factory = _ProducerFactory(
            _AsyncProducer,
            {
                "parent": {
                    "error": _split_error(),
                    "on_error": lambda: routing.set_ranges(routing_after_split),
                },
                "left": {"rows": [_row("left-result", 1)]},
                "right": {"rows": [_row("right-result", 2)]},
                "stable": {"rows": [_row("stable-result", 3)]},
            },
        )

        context = await _async_context(routing, factory, _QueryInfo(top=5))

        self.assertEqual(
            await _async_ids(context),
            ["left-result", "right-result", "stable-result"],
        )

    async def test_later_page_split_preserves_candidates_and_passes_checkpoint_async(self):
        routing = _AsyncRoutingMap([
            _target("parent", "00", "40"),
            _target("stable", "40", "FF"),
        ])
        checkpoint = "vector-page-checkpoint"
        routing_after_split = [
            _target("left", "00", "20"),
            _target("right", "20", "40"),
            _target("stable", "40", "FF"),
        ]

        def child_rows(continuation, target_range):
            if continuation == checkpoint:
                return {
                    "rows": [
                        _row(f"{target_range['id']}-new", 2 if target_range["id"] == "left" else 3)
                    ]
                }
            return {"rows": [_row("old-page-replay", 1)]}

        factory = _ProducerFactory(
            _AsyncProducer,
            {
                "parent": {
                    "rows": [_row("old-first", 1), _row("old-last", 5)],
                    "checkpoint": checkpoint,
                    "error": _split_error(),
                    "on_error": lambda: routing.set_ranges(routing_after_split),
                },
                "left": child_rows,
                "right": child_rows,
                "stable": {"rows": [_row("stable-result", 4)]},
            },
        )

        context = await _async_context(
            routing, factory, _QueryInfo(top=None, limit=4, offset=0)
        )

        self.assertEqual(
            await _async_ids(context),
            ["old-first", "left-new", "right-new", "stable-result"],
        )
        child_tokens = [
            kwargs.get("continuation")
            for target, kwargs, _ in factory.created
            if target["id"] in {"left", "right"}
        ]
        self.assertEqual(child_tokens, [checkpoint, checkpoint])

    async def test_cascading_split_keeps_pending_sibling_and_returns_exact_results_async(self):
        routing = _AsyncRoutingMap([
            _target("parent", "00", "40"),
            _target("stable", "40", "FF"),
        ])
        after_first_split = [
            _target("left", "00", "20"),
            _target("right", "20", "40"),
            _target("stable", "40", "FF"),
        ]
        after_cascade = [
            _target("left-a", "00", "10"),
            _target("left-b", "10", "20"),
            _target("right", "20", "40"),
            _target("stable", "40", "FF"),
        ]
        factory = _ProducerFactory(
            _AsyncProducer,
            {
                "parent": {
                    "error": _split_error(),
                    "on_error": lambda: routing.set_ranges(after_first_split),
                },
                "left": {
                    "error": _split_error(),
                    "on_error": lambda: routing.set_ranges(after_cascade),
                },
                "left-a": {"rows": [_row("left-a-result", 1)]},
                "left-b": {"rows": [_row("left-b-result", 2)]},
                "right": {"rows": [_row("pending-right-result", 3)]},
                "stable": {"rows": [_row("stable-result", 4)]},
            },
        )

        context = await _async_context(routing, factory, _QueryInfo(top=5))

        self.assertEqual(
            await _async_ids(context),
            ["left-a-result", "left-b-result", "pending-right-result", "stable-result"],
        )

    async def test_unrelated_errors_and_non_split_410_propagate_unchanged_async(self):
        errors = [
            RuntimeError("unrelated failure"),
            exceptions.CosmosHttpResponseError(
                status_code=StatusCodes.GONE,
                message="not a partition-range-gone response",
            ),
        ]
        errors[1].sub_status = 0

        for error in errors:
            with self.subTest(error=type(error).__name__):
                routing = _AsyncRoutingMap([_target("parent", "00", "FF")])
                factory = _ProducerFactory(
                    _AsyncProducer,
                    {"parent": {"error": error}},
                )

                with self.assertRaises(type(error)) as raised:
                    await _async_context(routing, factory, _QueryInfo())

                self.assertIs(raised.exception, error)
                self.assertEqual(len(factory.created), 1)

    async def test_replacement_is_clipped_to_original_logical_epk_scope_async(self):
        routing = _AsyncRoutingMap([_target("parent", "00", "40")])
        routing_after_merge = [_target("merged", "00", "40")]
        factory = _ProducerFactory(
            _AsyncProducer,
            {
                "parent": {
                    "error": _split_error(),
                    "on_error": lambda: routing.set_ranges(routing_after_merge),
                },
                "merged": {"rows": [_row("in-scope-result", 1)]},
            },
        )

        await _async_context(
            routing,
            factory,
            _QueryInfo(query_range=_scope("10", "30")),
        )

        initial = next(
            entry for entry in factory.created if entry[0]["id"] == "parent"
        )
        self.assertEqual(initial[0]["minInclusive"], "00")
        self.assertEqual(initial[0]["maxExclusive"], "40")
        self.assertEqual(initial[1]["query_range"]["minInclusive"], "10")
        self.assertEqual(initial[1]["query_range"]["maxExclusive"], "30")

        replacement = next(
            entry for entry in factory.created if entry[0]["id"] == "merged"
        )
        target, kwargs, _ = replacement
        self.assertEqual(target["minInclusive"], "00")
        self.assertEqual(target["maxExclusive"], "40")
        self.assertEqual(kwargs["query_range"]["minInclusive"], "10")
        self.assertEqual(kwargs["query_range"]["maxExclusive"], "30")

    async def test_single_point_query_range_is_preserved_as_nonempty_scope_async(self):
        routing = _AsyncRoutingMap([_target("physical", "00", "40")])
        factory = _ProducerFactory(_AsyncProducer, {})

        await _async_context(
            routing,
            factory,
            _QueryInfo(query_range=Range("10", "10", True, True).to_dict()),
        )

        target, kwargs, _ = factory.created[0]
        self.assertEqual((target["minInclusive"], target["maxExclusive"]), ("00", "40"))
        self.assertEqual(
            kwargs["query_range"],
            {"minInclusive": "10", "maxExclusive": "11"},
        )

    async def test_exclusive_and_inclusive_query_endpoints_are_normalized_async(self):
        routing = _AsyncRoutingMap([_target("physical", "00", "40")])
        factory = _ProducerFactory(_AsyncProducer, {})

        await _async_context(
            routing,
            factory,
            _QueryInfo(query_range=Range("10", "20", False, True).to_dict()),
        )

        self.assertEqual(
            factory.created[0][1]["query_range"],
            {"minInclusive": "0F", "maxExclusive": "21"},
        )

    async def test_empty_endpoint_range_does_not_create_a_producer_async(self):
        routing = _AsyncRoutingMap([_target("physical", "00", "40")])
        factory = _ProducerFactory(_AsyncProducer, {})

        await _async_context(
            routing,
            factory,
            _QueryInfo(query_range=Range("10", "10", False, True).to_dict()),
        )

        self.assertEqual(factory.created, [])

    async def test_overfull_top_and_limit_offset_keep_exact_order_async(self):
        rows_by_range = {
            "left": [_row("one", 1), _row("four", 4), _row("seven", 7)],
            "right": [_row("two", 2), _row("three", 3), _row("five", 5)],
        }
        expected = ["one", "two", "three"]

        for query_info in (
            _QueryInfo(top=3),
            _QueryInfo(top=None, limit=2, offset=1),
        ):
            with self.subTest(query_info=query_info._top):
                routing = _AsyncRoutingMap([
                    _target("left", "00", "40"),
                    _target("right", "40", "FF"),
                ])
                factory = _ProducerFactory(
                    _AsyncProducer,
                    {
                        range_id: {"rows": rows}
                        for range_id, rows in rows_by_range.items()
                    },
                )

                context = await _async_context(routing, factory, query_info)

                self.assertEqual(await _async_ids(context), expected)

    async def test_cascading_recovery_stops_at_streaming_split_budget_async(self):
        routing = _AsyncRoutingMap([_target("parent", "00", "FF")])
        next_range = {"parent": "child-0", "child-0": "child-1",
                      "child-1": "child-2", "child-2": "child-3"}

        def always_split(continuation, target_range):
            range_id = target_range["id"]
            next_id = next_range.get(range_id)
            callback = (
                lambda: routing.set_ranges([_target(next_id, "00", "FF")])
                if next_id else None
            )
            return {"error": _split_error(), "on_error": callback}

        factory = _ProducerFactory(_AsyncProducer, {}, default=always_split)

        with self.assertRaises(exceptions.CosmosHttpResponseError):
            await _async_context(routing, factory, _QueryInfo())

        self.assertEqual(
            len(factory.created),
            _MultiExecutionContextAggregator._MAX_REBUILD_SPLIT_RETRIES + 1,
        )

    async def test_unchanged_stale_routing_is_bounded_async(self):
        routing = _AsyncRoutingMap([_target("stale", "00", "FF")])
        factory = _ProducerFactory(
            _AsyncProducer,
            {},
            default=lambda continuation, target_range: {"error": _split_error()},
        )
        client = _client(routing, asynchronous=True)
        context = async_aggregator._NonStreamingOrderByContextAggregator(
            client, "dbs/db/colls/container", "SELECT * FROM c", {},
            _QueryInfo(), None, None,
        )

        with patch.object(async_aggregator.document_producer, "_DocumentProducer", factory):
            with self.assertRaises(exceptions.CosmosHttpResponseError):
                await context._configure_partition_ranges()

        self.assertEqual(
            len(factory.created),
            _MultiExecutionContextAggregator._MAX_STALE_ROUTING_RETRIES + 1,
        )
        self.assertEqual(
            client.pipeline_client._pipeline._transport.sleep.await_count,
            _MultiExecutionContextAggregator._MAX_STALE_ROUTING_RETRIES,
        )