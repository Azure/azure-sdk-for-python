# Copyright (c) Microsoft Corporation. All rights reserved.

"""Deterministic unit tests for hybrid-search partition recovery."""

import base64
from collections import Counter, deque
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest

from azure.cosmos import exceptions
from azure.cosmos.aio import CosmosClient  # noqa: F401 - resolves circular imports
from azure.cosmos._execution_context import hybrid_search_aggregator as sync_aggregator
from azure.cosmos._execution_context.aio import hybrid_search_aggregator as async_aggregator
from azure.cosmos._execution_context.multi_execution_aggregator import _MultiExecutionContextAggregator
from azure.cosmos.http_constants import StatusCodes, SubStatusCodes


def _gone():
    error = exceptions.CosmosHttpResponseError(
        status_code=StatusCodes.GONE,
        message="Partition key range is gone",
    )
    error.sub_status = SubStatusCodes.PARTITION_KEY_RANGE_GONE
    return error


def _not_a_partition_split():
    error = exceptions.CosmosHttpResponseError(
        status_code=StatusCodes.GONE,
        message="Gone for a reason other than a partition split",
    )
    error.sub_status = 0
    return error


def _rid(document_number):
    prefix = b"\x01" * 8
    return base64.b64encode(
        prefix + document_number.to_bytes(8, "little")
    ).decode("ascii").replace("/", "-")


def _candidate(document_number, score, payload):
    return {
        "_rid": _rid(document_number),
        "payload": {
            "componentScores": score,
            "payload": payload,
        },
    }


class _SyncProducer:
    def __init__(self, row, split=False, target_range=None, continuation=None):
        self._row = row
        self._split = split
        self._cur_item = None
        self._consumed = False
        self._target_range = target_range or {}
        self._continuation = continuation
        self._ex_context = type(
            "_SyncExecutionContext",
            (),
            {
                "_buffer": deque(),
                "_continuation": continuation,
            },
        )()

    def __iter__(self):
        return self

    def peek(self):
        if self._split:
            raise _gone()
        if self._cur_item is None:
            if self._consumed or self._row is None:
                raise StopIteration
            self._cur_item = self._row
        return self._cur_item

    def __next__(self):
        if self._cur_item is None:
            if self._split:
                raise _gone()
            if self._consumed or self._row is None:
                raise StopIteration
            self._cur_item = self._row
        if self._cur_item is not None:
            result = self._cur_item
            self._cur_item = None
            self._consumed = True
            return result
        raise StopIteration

    def get_target_range(self):
        return self._target_range

    def get_continuation(self):
        return self._continuation


class _AsyncProducer:
    def __init__(self, row, split=False, target_range=None, continuation=None):
        self._row = row
        self._split = split
        self._cur_item = None
        self._consumed = False
        self._target_range = target_range or {}
        self._continuation = continuation
        self._ex_context = type(
            "_AsyncExecutionContext",
            (),
            {
                "_buffer": deque(),
                "_continuation": continuation,
            },
        )()

    def __aiter__(self):
        return self

    async def peek(self):
        if self._split:
            raise _gone()
        if self._cur_item is None:
            if self._consumed or self._row is None:
                raise StopAsyncIteration
            self._cur_item = self._row
        return self._cur_item

    async def __anext__(self):
        if self._cur_item is None:
            if self._split:
                raise _gone()
            if self._consumed or self._row is None:
                raise StopAsyncIteration
            self._cur_item = self._row
        if self._cur_item is not None:
            result = self._cur_item
            self._cur_item = None
            self._consumed = True
            return result
        raise StopAsyncIteration

    def get_target_range(self):
        return self._target_range

    def get_continuation(self):
        return self._continuation


class _SyncPageContext:
    def __init__(self, pages, continuation=None):
        self._pages = iter(pages)
        self._buffer = deque()
        self._continuation = continuation
        self._request_continuations = []
        self._is_finished = False

    def __next__(self):
        while not self._buffer:
            if self._is_finished:
                raise StopIteration
            self._request_continuations.append(self._continuation)
            try:
                page_response = next(self._pages)
            except StopIteration:
                self._is_finished = True
                raise
            if isinstance(page_response, BaseException):
                raise page_response
            page, self._continuation = page_response
            self._buffer.extend(page)
            if self._continuation is None:
                self._is_finished = True
            if not self._buffer and self._is_finished:
                raise StopIteration
        return self._buffer.popleft()


class _AsyncPageContext:
    def __init__(self, pages, continuation=None):
        self._pages = iter(pages)
        self._buffer = deque()
        self._continuation = continuation
        self._request_continuations = []
        self._is_finished = False

    async def __anext__(self):
        while not self._buffer:
            if self._is_finished:
                raise StopAsyncIteration
            self._request_continuations.append(self._continuation)
            try:
                page_response = next(self._pages)
            except StopIteration as error:
                self._is_finished = True
                raise StopAsyncIteration from error
            if isinstance(page_response, BaseException):
                raise page_response
            page, self._continuation = page_response
            self._buffer.extend(page)
            if self._continuation is None:
                self._is_finished = True
            if not self._buffer and self._is_finished:
                raise StopAsyncIteration
        return self._buffer.popleft()


class _SyncPagedProducer:
    def __init__(self, pages, target_range=None, continuation=None):
        self._ex_context = _SyncPageContext(pages, continuation)
        self._cur_item = None
        self._target_range = target_range or {
            "id": "A",
            "minInclusive": "00",
            "maxExclusive": "10",
        }

    def peek(self):
        if self._cur_item is None:
            self._cur_item = next(self._ex_context)
        return self._cur_item

    def __next__(self):
        if self._cur_item is not None:
            result = self._cur_item
            self._cur_item = None
            return result
        return next(self._ex_context)

    def get_target_range(self):
        return self._target_range

    def get_continuation(self):
        return self._ex_context._continuation


class _AsyncPagedProducer:
    def __init__(self, pages, target_range=None, continuation=None):
        self._ex_context = _AsyncPageContext(pages, continuation)
        self._cur_item = None
        self._target_range = target_range or {
            "id": "A",
            "minInclusive": "00",
            "maxExclusive": "10",
        }

    async def peek(self):
        if self._cur_item is None:
            self._cur_item = await self._ex_context.__anext__()
        return self._cur_item

    async def __anext__(self):
        if self._cur_item is not None:
            result = self._cur_item
            self._cur_item = None
            return result
        return await self._ex_context.__anext__()

    def get_target_range(self):
        return self._target_range

    def get_continuation(self):
        return self._ex_context._continuation


def test_sync_global_stats_split_preserves_unaffected_ranges():
    parent_ranges = [
        {"id": "A", "minInclusive": "00", "maxExclusive": "05"},
        {"id": "B", "minInclusive": "05", "maxExclusive": "10"},
        {"id": "C", "minInclusive": "10", "maxExclusive": "20"},
    ]
    child_ranges = [
        {"id": "A", "minInclusive": "00", "maxExclusive": "05"},
        {"id": "B1", "minInclusive": "05", "maxExclusive": "07"},
        {"id": "B2", "minInclusive": "07", "maxExclusive": "10"},
        {"id": "C", "minInclusive": "10", "maxExclusive": "20"},
    ]

    info = {
        "requiresGlobalStatistics": True,
        "globalStatisticsQuery": "global-stats",
        "componentQueryInfos": [],
        "skip": 0,
        "take": 0,
    }

    split_pending = {"B": True}

    def create_producer(target_range, _client, _link, query, *args, **kwargs):
        if query != "global-stats":
            raise AssertionError("Expected the global statistics query")

        range_id = target_range["id"]
        if range_id == "B" and split_pending["B"]:
            split_pending["B"] = False
            return _SyncProducer(
                None,
                split=True,
                target_range=target_range,
                continuation="checkpoint-B",
            )

        counts = {
            "A": 1,
            "B1": 1,
            "B2": 1,
            "C": 3,
        }
        count = counts[range_id]
        return _SyncProducer(
            {
                "documentCount": count,
                "fullTextStatistics": [
                    {
                        "totalWordCount": count * 10,
                        "hitCounts": [count],
                    }
                ],
            },
            target_range=target_range,
            continuation="checkpoint-%s" % range_id,
        )

    client = type(
        "_SyncClient",
        (),
        {
            "_routing_map_provider": type(
                "_Routing",
                (),
                {
                    "get_overlapping_ranges": Mock(return_value=child_ranges),
                },
            )(),
        },
    )()

    context = sync_aggregator._HybridSearchContextAggregator(
        client,
        "dbs/db/colls/c",
        {},
        None,
        info,
        None,
        None,
    )
    context._get_target_partition_key_range = Mock(
        side_effect=[parent_ranges, child_ranges, []]
    )

    from azure.cosmos._execution_context import document_producer
    with pytest.MonkeyPatch.context() as monkeypatch:
        factory = Mock(side_effect=create_producer)
        monkeypatch.setattr(document_producer, "_DocumentProducer", factory)
        context._run_hybrid_search()

    assert context._aggregated_global_statistics["documentCount"] == 6
    assert context._aggregated_global_statistics["fullTextStatistics"] == [
        {"totalWordCount": 60, "hitCounts": [6]}
    ]

    created_ranges = Counter(
        call.args[0]["id"]
        for call in factory.call_args_list
        if call.args[3] == "global-stats"
    )
    assert created_ranges == Counter({
        "A": 1,
        "B": 1,
        "B1": 1,
        "B2": 1,
        "C": 1,
    })


@pytest.mark.asyncio
async def test_async_global_stats_split_preserves_unaffected_ranges():
    parent_ranges = [
        {"id": "A", "minInclusive": "00", "maxExclusive": "05"},
        {"id": "B", "minInclusive": "05", "maxExclusive": "10"},
        {"id": "C", "minInclusive": "10", "maxExclusive": "20"},
    ]
    child_ranges = [
        {"id": "A", "minInclusive": "00", "maxExclusive": "05"},
        {"id": "B1", "minInclusive": "05", "maxExclusive": "07"},
        {"id": "B2", "minInclusive": "07", "maxExclusive": "10"},
        {"id": "C", "minInclusive": "10", "maxExclusive": "20"},
    ]

    info = {
        "requiresGlobalStatistics": True,
        "globalStatisticsQuery": "global-stats",
        "componentQueryInfos": [],
        "skip": 0,
        "take": 0,
    }

    split_pending = {"B": True}

    def create_producer(target_range, _client, _link, query, *args, **kwargs):
        if query != "global-stats":
            raise AssertionError("Expected the global statistics query")

        range_id = target_range["id"]
        if range_id == "B" and split_pending["B"]:
            split_pending["B"] = False
            return _AsyncProducer(
                None,
                split=True,
                target_range=target_range,
                continuation="checkpoint-B",
            )

        counts = {
            "A": 1,
            "B1": 1,
            "B2": 1,
            "C": 3,
        }
        count = counts[range_id]
        return _AsyncProducer(
            {
                "documentCount": count,
                "fullTextStatistics": [
                    {
                        "totalWordCount": count * 10,
                        "hitCounts": [count],
                    }
                ],
            },
            target_range=target_range,
            continuation="checkpoint-%s" % range_id,
        )

    class _AsyncRouting:
        async def get_overlapping_ranges(self, resource_link, ranges, options):
            return child_ranges

    client = type(
        "_AsyncClient",
        (),
        {
            "_routing_map_provider": _AsyncRouting(),
        },
    )

    context = async_aggregator._HybridSearchContextAggregator(
        client,
        "dbs/db/colls/c",
        {},
        None,
        info,
        None,
        None,
    )
    context._get_target_partition_key_range = AsyncMock(
        side_effect=[parent_ranges, child_ranges, []]
    )

    from azure.cosmos._execution_context.aio import document_producer
    with pytest.MonkeyPatch.context() as monkeypatch:
        factory = Mock(side_effect=create_producer)
        monkeypatch.setattr(document_producer, "_DocumentProducer", factory)
        await context._run_hybrid_search()

    assert context._aggregated_global_statistics["documentCount"] == 6
    assert context._aggregated_global_statistics["fullTextStatistics"] == [
        {"totalWordCount": 60, "hitCounts": [6]}
    ]

    created_ranges = Counter(
        call.args[0]["id"]
        for call in factory.call_args_list
        if call.args[3] == "global-stats"
    )
    assert created_ranges == Counter({
        "A": 1,
        "B": 1,
        "B1": 1,
        "B2": 1,
        "C": 1,
    })


@pytest.mark.parametrize(
    "module",
    [sync_aggregator, async_aggregator],
    ids=["sync", "async"],
)
@pytest.mark.asyncio
async def test_statistics_split_after_empty_page_aggregates_replacements_once(module, monkeypatch):
    is_async = module is async_aggregator
    parent_ranges = [
        {"id": "A", "minInclusive": "00", "maxExclusive": "05"},
        {"id": "B", "minInclusive": "05", "maxExclusive": "10"},
        {"id": "C", "minInclusive": "10", "maxExclusive": "20"},
    ]
    child_ranges = [
        {"id": "B1", "minInclusive": "05", "maxExclusive": "07"},
        {"id": "B2", "minInclusive": "07", "maxExclusive": "10"},
    ]
    info = {
        "requiresGlobalStatistics": True,
        "globalStatisticsQuery": "global-stats",
        "componentQueryInfos": [],
        "skip": 0,
        "take": 0,
    }
    failed_producers = {}
    counts = {"A": 1, "B1": 2, "B2": 3, "C": 4}

    def create_producer(target_range, _client, _link, query, *args, **kwargs):
        if query != "global-stats":
            raise AssertionError("Expected the global statistics query")
        range_id = target_range["id"]
        if range_id == "B":
            producer_type = _AsyncPagedProducer if is_async else _SyncPagedProducer
            producer = producer_type(
                [([], "after-empty-page"), _gone()],
                target_range=target_range,
                continuation=kwargs.get("continuation"),
            )
            failed_producers[range_id] = producer
            return producer

        count = counts[range_id]
        row = {
            "documentCount": count,
            "fullTextStatistics": [
                {
                    "totalWordCount": count * 10,
                    "hitCounts": [count, count * 2],
                }
            ],
        }
        producer_type = _AsyncPagedProducer if is_async else _SyncPagedProducer
        return producer_type(
            [([row], None)],
            target_range=target_range,
            continuation=kwargs.get("continuation"),
        )

    routing = SimpleNamespace(
        get_overlapping_ranges=(
            AsyncMock(return_value=child_ranges)
            if is_async
            else Mock(return_value=child_ranges)
        )
    )
    client = SimpleNamespace(_routing_map_provider=routing)
    context = module._HybridSearchContextAggregator(
        client, "dbs/db/colls/c", {}, None, info, None, None
    )
    context._get_target_partition_key_range = (
        AsyncMock(side_effect=[parent_ranges, []])
        if is_async
        else Mock(side_effect=[parent_ranges, []])
    )

    from azure.cosmos._execution_context import document_producer as sync_document_producer
    from azure.cosmos._execution_context.aio import document_producer as async_document_producer
    producer_module = (
        async_document_producer if is_async else sync_document_producer
    )
    factory = Mock(side_effect=create_producer)
    monkeypatch.setattr(producer_module, "_DocumentProducer", factory)

    if is_async:
        await context._run_hybrid_search()
    else:
        context._run_hybrid_search()

    assert context._aggregated_global_statistics == {
        "documentCount": 10,
        "fullTextStatistics": [
            {"totalWordCount": 100, "hitCounts": [10, 20]}
        ],
    }
    assert Counter(
        call.args[0]["id"]
        for call in factory.call_args_list
        if call.args[3] == "global-stats"
    ) == Counter({"A": 1, "B": 1, "B1": 1, "B2": 1, "C": 1})
    assert failed_producers["B"].get_continuation() == "after-empty-page"
    assert failed_producers["B"]._ex_context._request_continuations == [
        None,
        "after-empty-page",
    ]


def test_sync_drain_fetches_later_pages():
    rows = [
        _candidate(1, [1.0, 0.1], {"id": "RID-1"}),
        _candidate(2, [0.9, 0.2], {"id": "RID-2"}),
        _candidate(3, [0.8, 0.3], {"id": "RID-3"}),
    ]
    producer = _SyncPagedProducer([
        (rows[:2], "after-page-1"),
        (rows[2:], None),
    ])

    results, is_singleton = sync_aggregator._drain_and_coalesce_results([producer])

    assert is_singleton is True
    assert [row["_rid"] for row in results] == [row["_rid"] for row in rows]
    assert producer.get_continuation() is None


@pytest.mark.asyncio
async def test_async_drain_fetches_later_pages():
    rows = [
        _candidate(1, [1.0, 0.1], {"id": "RID-1"}),
        _candidate(2, [0.9, 0.2], {"id": "RID-2"}),
        _candidate(3, [0.8, 0.3], {"id": "RID-3"}),
    ]
    producer = _AsyncPagedProducer([
        (rows[:2], "after-page-1"),
        (rows[2:], None),
    ])

    results, is_singleton = await async_aggregator._drain_and_coalesce_results(
        [producer]
    )

    assert is_singleton is True
    assert [row["_rid"] for row in results] == [row["_rid"] for row in rows]
    assert producer.get_continuation() is None


@pytest.mark.parametrize(
    "module",
    [sync_aggregator, async_aggregator],
    ids=["sync", "async"],
)
@pytest.mark.asyncio
async def test_paged_producer_peek_consumption_and_continuation_lifecycle(module):
    rows = [
        _candidate(1, [1.0], {"id": "RID-1"}),
        _candidate(2, [0.9], {"id": "RID-2"}),
        _candidate(3, [0.8], {"id": "RID-3"}),
    ]
    producer = (
        _AsyncPagedProducer([(rows[:2], "after-page-1"), (rows[2:], None)])
        if module is async_aggregator
        else _SyncPagedProducer([(rows[:2], "after-page-1"), (rows[2:], None)])
    )

    if module is async_aggregator:
        assert await producer.peek() is rows[0]
        assert await producer.peek() is rows[0]
        assert producer.get_continuation() == "after-page-1"
        assert await producer.__anext__() is rows[0]
        assert await producer.__anext__() is rows[1]
        assert producer.get_continuation() == "after-page-1"
        assert await producer.peek() is rows[2]
        assert producer.get_continuation() is None
        assert await producer.__anext__() is rows[2]
        with pytest.raises(StopAsyncIteration):
            await producer.peek()
    else:
        assert producer.peek() is rows[0]
        assert producer.peek() is rows[0]
        assert producer.get_continuation() == "after-page-1"
        assert next(producer) is rows[0]
        assert next(producer) is rows[1]
        assert producer.get_continuation() == "after-page-1"
        assert producer.peek() is rows[2]
        assert producer.get_continuation() is None
        assert next(producer) is rows[2]
        with pytest.raises(StopIteration):
            producer.peek()

    assert producer._ex_context._request_continuations == [None, "after-page-1"]


@pytest.mark.parametrize(
    "module",
    [sync_aggregator, async_aggregator],
    ids=["sync", "async"],
)
@pytest.mark.asyncio
async def test_pending_sibling_producers_are_preserved(module, monkeypatch):
    is_async = module is async_aggregator
    original_ranges = [
        {"id": "A", "minInclusive": "00", "maxExclusive": "05"},
        {"id": "B", "minInclusive": "05", "maxExclusive": "10"},
        {"id": "C", "minInclusive": "10", "maxExclusive": "20"},
    ]
    child_ranges = [
        {"id": "B1", "minInclusive": "05", "maxExclusive": "07"},
        {"id": "B2", "minInclusive": "07", "maxExclusive": "10"},
    ]
    info = {
        "requiresGlobalStatistics": False,
        "componentQueryInfos": [
            {"orderBy": ["Descending"], "rewrittenQuery": "only"},
        ],
        "skip": 0,
        "take": 5,
    }

    range_call_count = 0

    def get_ranges(target_all_ranges=False):
        nonlocal range_call_count
        if target_all_ranges:
            return []
        range_call_count += 1
        return original_ranges if range_call_count == 1 else child_ranges

    def create_producer(target_range, _client, _link, query, *args, **kwargs):
        range_id = target_range["id"]
        if range_id == "B":
            return (
                _AsyncProducer(None, split=True, target_range=target_range)
                if is_async
                else _SyncProducer(None, split=True, target_range=target_range)
            )
        document_number = {
            "A": 1,
            "B1": 2,
            "B2": 3,
            "C": 4,
        }[range_id]
        row = _candidate(
            document_number,
            [1.0 - (document_number - 1) * 0.1],
            {"id": "RID-%d" % document_number},
        )
        return (
            _AsyncProducer(row, target_range=target_range)
            if is_async
            else _SyncProducer(row, target_range=target_range)
        )

    client = type(
        "_Client",
        (),
        {
            "_routing_map_provider": type(
                "_Routing",
                (),
                {
                    "get_overlapping_ranges": (
                        Mock(return_value=child_ranges)
                        if not is_async
                        else None
                    ),
                },
            )(),
        },
    )()

    if is_async:
        class _AsyncRouting:
            async def get_overlapping_ranges(self, resource_link, ranges, options):
                return child_ranges

        client._routing_map_provider = _AsyncRouting()

    context = module._HybridSearchContextAggregator(
        client,
        "dbs/db/colls/c",
        {},
        None,
        info,
        None,
        None,
    )
    context._get_target_partition_key_range = (
        AsyncMock(side_effect=get_ranges)
        if is_async
        else Mock(side_effect=get_ranges)
    )

    from azure.cosmos._execution_context import document_producer as sync_document_producer
    from azure.cosmos._execution_context.aio import document_producer as async_document_producer
    producer_module = (
        async_document_producer if is_async else sync_document_producer
    )

    factory = Mock(side_effect=create_producer)
    monkeypatch.setattr(producer_module, "_DocumentProducer", factory)

    if is_async:
        await context._run_hybrid_search()
        actual = [item async for item in context]
    else:
        context._run_hybrid_search()
        actual = list(context)

    assert {item["id"] for item in actual} == {
        "RID-1",
        "RID-2",
        "RID-3",
        "RID-4",
    }

    created = Counter(
        call.args[0]["id"]
        for call in factory.call_args_list
    )
    assert created["A"] == 1
    assert created["C"] == 1
    assert created["B"] == 1
    assert created["B1"] == 1
    assert created["B2"] == 1


@pytest.mark.parametrize(
    "module",
    [sync_aggregator, async_aggregator],
    ids=["sync", "async"],
)
@pytest.mark.asyncio
async def test_cascading_split_preserves_sibling_results(module, monkeypatch):
    is_async = module is async_aggregator
    parent_range = {"id": "A", "minInclusive": "00", "maxExclusive": "10"}
    sibling_range = {"id": "S", "minInclusive": "10", "maxExclusive": "20"}
    first_children = [
        {"id": "A1", "minInclusive": "00", "maxExclusive": "05"},
        {"id": "A2", "minInclusive": "05", "maxExclusive": "10"},
    ]
    grandchildren = [
        {"id": "A1A", "minInclusive": "00", "maxExclusive": "03"},
        {"id": "A1B", "minInclusive": "03", "maxExclusive": "05"},
    ]

    info = {
        "requiresGlobalStatistics": False,
        "componentQueryInfos": [
            {"orderBy": ["Descending"], "rewrittenQuery": "only"},
        ],
        "skip": 0,
        "take": 4,
    }

    def get_replacements(_resource_link, ranges, _options):
        if ranges[0].min == "00" and ranges[0].max == "10":
            return first_children
        if ranges[0].min == "00" and ranges[0].max == "05":
            return grandchildren
        raise AssertionError("Unexpected failed logical range")

    def create_producer(target_range, _client, _link, query, *args, **kwargs):
        range_id = target_range["id"]
        if range_id in {"A", "A1"}:
            return (
                _AsyncProducer(
                    None,
                    split=True,
                    target_range=target_range,
                    continuation="checkpoint-%s" % range_id,
                )
                if is_async
                else _SyncProducer(
                    None,
                    split=True,
                    target_range=target_range,
                    continuation="checkpoint-%s" % range_id,
                )
            )

        document_number = {
            "A2": 2,
            "A1A": 3,
            "A1B": 4,
            "S": 5,
        }[range_id]
        row = _candidate(
            document_number,
            [1.0 - (document_number - 1) * 0.1],
            {"id": "RID-%d" % document_number},
        )
        return (
            _AsyncProducer(row, target_range=target_range)
            if is_async
            else _SyncProducer(row, target_range=target_range)
        )

    routing = SimpleNamespace(
        get_overlapping_ranges=(
            AsyncMock(side_effect=get_replacements)
            if is_async
            else Mock(side_effect=get_replacements)
        )
    )
    client = SimpleNamespace(_routing_map_provider=routing)

    context = module._HybridSearchContextAggregator(
        client,
        "dbs/db/colls/c",
        {},
        None,
        info,
        None,
        None,
    )
    initial_ranges = [parent_range, sibling_range]
    context._get_target_partition_key_range = (
        AsyncMock(return_value=initial_ranges)
        if is_async
        else Mock(return_value=initial_ranges)
    )

    from azure.cosmos._execution_context import document_producer as sync_document_producer
    from azure.cosmos._execution_context.aio import document_producer as async_document_producer
    producer_module = (
        async_document_producer if is_async else sync_document_producer
    )

    factory = Mock(side_effect=create_producer)
    monkeypatch.setattr(producer_module, "_DocumentProducer", factory)

    if is_async:
        await context._run_hybrid_search()
        actual = [item async for item in context]
    else:
        context._run_hybrid_search()
        actual = list(context)

    assert Counter(item["id"] for item in actual) == Counter(
        ["RID-2", "RID-3", "RID-4", "RID-5"]
    )
    assert routing.get_overlapping_ranges.call_count == 2
    child_continuations = {
        call.args[0]["id"]: call.kwargs.get("continuation")
        for call in factory.call_args_list
        if call.args[0]["id"] in {"A1A", "A1B"}
    }
    assert child_continuations == {
        "A1A": "checkpoint-A1",
        "A1B": "checkpoint-A1",
    }


@pytest.mark.parametrize(
    "module",
    [sync_aggregator, async_aggregator],
    ids=["sync", "async"],
)
@pytest.mark.asyncio
async def test_cascading_split_retry_exhaustion_is_bounded(module, monkeypatch):
    is_async = module is async_aggregator
    initial_range = {"id": "A", "minInclusive": "00", "maxExclusive": "10"}
    routing_calls = []
    producer_instances = []

    def get_replacements(_resource_link, ranges, _options):
        routing_calls.append((ranges[0].min, ranges[0].max))
        return [{
            "id": "A%d" % len(routing_calls),
            "minInclusive": "00",
            "maxExclusive": "10",
        }]

    def create_producer(target_range, *_args, **kwargs):
        producer_type = _AsyncPagedProducer if is_async else _SyncPagedProducer
        producer = producer_type(
            [
                ([_candidate(99, [1.0], {"id": "RID-99"})], "after-" + target_range["id"]),
                _gone(),
            ],
            target_range=target_range,
            continuation=kwargs.get("continuation"),
        )
        producer_instances.append(producer)
        return producer

    routing = SimpleNamespace(
        get_overlapping_ranges=(
            AsyncMock(side_effect=get_replacements)
            if is_async
            else Mock(side_effect=get_replacements)
        )
    )
    client = SimpleNamespace(_routing_map_provider=routing)
    info = {
        "requiresGlobalStatistics": False,
        "componentQueryInfos": [
            {"orderBy": ["Descending"], "rewrittenQuery": "only"},
        ],
        "skip": 0,
        "take": 1,
    }
    context = module._HybridSearchContextAggregator(
        client, "dbs/db/colls/c", {}, None, info, None, None
    )
    context._get_target_partition_key_range = (
        AsyncMock(return_value=[initial_range])
        if is_async
        else Mock(return_value=[initial_range])
    )

    from azure.cosmos._execution_context import document_producer as sync_document_producer
    from azure.cosmos._execution_context.aio import document_producer as async_document_producer
    producer_module = (
        async_document_producer if is_async else sync_document_producer
    )
    factory = Mock(side_effect=create_producer)
    monkeypatch.setattr(producer_module, "_DocumentProducer", factory)

    with pytest.raises(exceptions.CosmosHttpResponseError) as raised:
        if is_async:
            await context._run_hybrid_search()
        else:
            context._run_hybrid_search()

    assert raised.value.sub_status == SubStatusCodes.PARTITION_KEY_RANGE_GONE
    assert factory.call_count == _MultiExecutionContextAggregator._MAX_REBUILD_SPLIT_RETRIES + 1
    assert routing.get_overlapping_ranges.call_count == _MultiExecutionContextAggregator._MAX_REBUILD_SPLIT_RETRIES + 1
    assert len(producer_instances) == factory.call_count
    assert all(
        len(producer._ex_context._request_continuations) == 2
        and producer._ex_context._request_continuations[-1]
        == "after-" + producer.get_target_range()["id"]
        for producer in producer_instances
    )


@pytest.mark.parametrize(
    "module",
    [sync_aggregator, async_aggregator],
    ids=["sync", "async"],
)
@pytest.mark.asyncio
async def test_stale_routing_recovery_is_bounded(module, monkeypatch):
    is_async = module is async_aggregator
    range_a = {
        "id": "A",
        "minInclusive": "00",
        "maxExclusive": "10",
    }
    info = {
        "requiresGlobalStatistics": False,
        "componentQueryInfos": [
            {"orderBy": ["Descending"], "rewrittenQuery": "only"},
        ],
    }

    routing = SimpleNamespace(
        get_overlapping_ranges=(
            AsyncMock(return_value=[range_a])
            if is_async
            else Mock(return_value=[range_a])
        )
    )
    sleep = AsyncMock() if is_async else Mock()
    transport = SimpleNamespace(sleep=sleep)
    client = SimpleNamespace(
        _routing_map_provider=routing,
        pipeline_client=SimpleNamespace(
            _pipeline=SimpleNamespace(_transport=transport)
        ),
    )

    def create_producer(target_range, *_args, **_kwargs):
        return (
            _AsyncProducer(None, split=True, target_range=target_range)
            if is_async
            else _SyncProducer(None, split=True, target_range=target_range)
        )

    context = module._HybridSearchContextAggregator(
        client,
        "dbs/db/colls/c",
        {},
        None,
        info,
        None,
        None,
    )
    context._get_target_partition_key_range = (
        AsyncMock(return_value=[range_a])
        if is_async
        else Mock(return_value=[range_a])
    )

    from azure.cosmos._execution_context import document_producer as sync_document_producer
    from azure.cosmos._execution_context.aio import document_producer as async_document_producer
    producer_module = (
        async_document_producer if is_async else sync_document_producer
    )

    factory = Mock(side_effect=create_producer)
    monkeypatch.setattr(producer_module, "_DocumentProducer", factory)

    if is_async:
        with pytest.raises(exceptions.CosmosHttpResponseError):
            await context._run_hybrid_search()
    else:
        with pytest.raises(exceptions.CosmosHttpResponseError):
            context._run_hybrid_search()

    retry_count = _MultiExecutionContextAggregator._MAX_STALE_ROUTING_RETRIES
    assert factory.call_count == retry_count + 1
    assert routing.get_overlapping_ranges.call_count == retry_count + 1
    assert sleep.call_count == retry_count


@pytest.mark.parametrize(
    "module",
    [sync_aggregator, async_aggregator],
    ids=["sync", "async"],
)
@pytest.mark.asyncio
async def test_recovery_preserves_checkpoint_and_logical_epk_scope(module, monkeypatch):
    is_async = module is async_aggregator
    target_range = {
        "id": "parent",
        "minInclusive": "00",
        "maxExclusive": "20",
    }
    children = [
        {"id": "left", "minInclusive": "00", "maxExclusive": "10"},
        {"id": "right", "minInclusive": "10", "maxExclusive": "20"},
        {"id": "outside", "minInclusive": "20", "maxExclusive": "30"},
    ]

    class _QueryInfo:
        def get_query_ranges(self):
            return [{
                "min": "05",
                "max": "15",
                "isMinInclusive": True,
                "isMaxInclusive": False,
            }]

    def get_replacements(_resource_link, ranges, _options):
        assert (ranges[0].min, ranges[0].max) == ("05", "15")
        return children

    def create_producer(target, _client, _link, _query, *args, **kwargs):
        if target["id"] == "parent":
            return (
                _AsyncProducer(
                    None, split=True, target_range=target,
                    continuation="checkpoint-parent",
                )
                if is_async
                else _SyncProducer(
                    None, split=True, target_range=target,
                    continuation="checkpoint-parent",
                )
            )
        number = {"left": 1, "right": 2}[target["id"]]
        row = _candidate(number, [1.0 - number * 0.1], {"id": "RID-%d" % number})
        return (
            _AsyncProducer(row, target_range=target)
            if is_async
            else _SyncProducer(row, target_range=target)
        )

    routing = SimpleNamespace(
        get_overlapping_ranges=(
            AsyncMock(side_effect=get_replacements)
            if is_async
            else Mock(side_effect=get_replacements)
        )
    )
    client = SimpleNamespace(_routing_map_provider=routing)
    info = {
        "requiresGlobalStatistics": False,
        "componentQueryInfos": [
            {"orderBy": ["Descending"], "rewrittenQuery": "only"},
        ],
        "skip": 0,
        "take": 2,
    }
    context = module._HybridSearchContextAggregator(
        client, "dbs/db/colls/c", {}, _QueryInfo(), info, None, None
    )
    context._get_target_partition_key_range = (
        AsyncMock(return_value=[target_range])
        if is_async
        else Mock(return_value=[target_range])
    )

    from azure.cosmos._execution_context import document_producer as sync_document_producer
    from azure.cosmos._execution_context.aio import document_producer as async_document_producer
    producer_module = (
        async_document_producer if is_async else sync_document_producer
    )
    factory = Mock(side_effect=create_producer)
    monkeypatch.setattr(producer_module, "_DocumentProducer", factory)

    if is_async:
        await context._run_hybrid_search()
        actual = [item async for item in context]
    else:
        context._run_hybrid_search()
        actual = list(context)

    assert Counter(item["id"] for item in actual) == Counter(["RID-1", "RID-2"])
    replacement_calls = {
        call.args[0]["id"]: call
        for call in factory.call_args_list
        if call.args[0]["id"] in {"left", "right"}
    }
    assert set(replacement_calls) == {"left", "right"}
    assert replacement_calls["left"].kwargs["continuation"] == "checkpoint-parent"
    assert replacement_calls["right"].kwargs["continuation"] == "checkpoint-parent"
    assert replacement_calls["left"].kwargs["query_range"] == {
        "minInclusive": "05",
        "maxExclusive": "10",
    }
    assert replacement_calls["right"].kwargs["query_range"] == {
        "minInclusive": "10",
        "maxExclusive": "15",
    }
    assert "outside" not in replacement_calls


@pytest.mark.parametrize(
    "module",
    [sync_aggregator, async_aggregator],
    ids=["sync", "async"],
)
@pytest.mark.parametrize(
    "query_range, expected_scopes",
    [
        pytest.param(
            {
                "min": "05",
                "max": "05",
                "isMinInclusive": True,
                "isMaxInclusive": True,
            },
            [("B", {"minInclusive": "05", "maxExclusive": "06"})],
            id="single-point",
        ),
        pytest.param(
            {
                "min": "00",
                "max": "05",
                "isMinInclusive": True,
                "isMaxInclusive": False,
            },
            [("A", None)],
            id="exclusive-endpoint",
        ),
        pytest.param(
            {
                "min": "20",
                "max": "30",
                "isMinInclusive": True,
                "isMaxInclusive": False,
            },
            [],
            id="empty-intersection",
        ),
    ],
)
@pytest.mark.asyncio
async def test_logical_epk_boundaries_create_only_intersecting_producers(
    module, query_range, expected_scopes, monkeypatch
):
    is_async = module is async_aggregator
    physical_ranges = [
        {"id": "A", "minInclusive": "00", "maxExclusive": "05"},
        {"id": "B", "minInclusive": "05", "maxExclusive": "0A"},
        {"id": "C", "minInclusive": "0A", "maxExclusive": "0F"},
    ]
    query_info = SimpleNamespace(
        get_query_ranges=Mock(return_value=[query_range])
    )
    info = {
        "requiresGlobalStatistics": False,
        "componentQueryInfos": [
            {"orderBy": ["Descending"], "rewrittenQuery": "only"},
        ],
        "skip": 0,
        "take": 10,
    }

    def create_producer(target_range, _client, _link, _query, *args, **kwargs):
        row = _candidate(
            {"A": 1, "B": 2, "C": 3}[target_range["id"]],
            [1.0],
            {"id": "RID-" + target_range["id"]},
        )
        producer_type = _AsyncPagedProducer if is_async else _SyncPagedProducer
        return producer_type(
            [([row], None)],
            target_range=target_range,
            continuation=kwargs.get("continuation"),
        )

    context = module._HybridSearchContextAggregator(
        SimpleNamespace(_routing_map_provider=None),
        "dbs/db/colls/c",
        {},
        query_info,
        info,
        None,
        None,
    )
    context._get_target_partition_key_range = (
        AsyncMock(return_value=physical_ranges)
        if is_async
        else Mock(return_value=physical_ranges)
    )

    from azure.cosmos._execution_context import document_producer as sync_document_producer
    from azure.cosmos._execution_context.aio import document_producer as async_document_producer
    producer_module = (
        async_document_producer if is_async else sync_document_producer
    )
    factory = Mock(side_effect=create_producer)
    monkeypatch.setattr(producer_module, "_DocumentProducer", factory)

    if is_async:
        await context._run_hybrid_search()
        actual = [item async for item in context]
    else:
        context._run_hybrid_search()
        actual = list(context)

    created_scopes = [
        (call.args[0]["id"], call.kwargs["query_range"])
        for call in factory.call_args_list
    ]
    assert created_scopes == expected_scopes
    assert {item["id"] for item in actual} == {
        "RID-" + range_id for range_id, _ in expected_scopes
    }


def test_unrelated_exception_propagates_sync():
    info = {
        "requiresGlobalStatistics": False,
        "componentQueryInfos": [
            {"orderBy": ["Descending"], "rewrittenQuery": "first"},
        ],
    }

    client = type(
        "_Client",
        (),
        {"_routing_map_provider": None},
    )()

    context = sync_aggregator._HybridSearchContextAggregator(
        client,
        "dbs/db/colls/c",
        {},
        None,
        info,
        None,
        None,
    )
    context._get_target_partition_key_range = Mock(
        return_value=[{"id": "A"}]
    )

    from azure.cosmos._execution_context import document_producer
    for error in (RuntimeError("unrelated"), _not_a_partition_split()):
        class _BrokenProducer:
            def peek(self):
                raise error

        with pytest.MonkeyPatch.context() as monkeypatch:
            monkeypatch.setattr(
                document_producer,
                "_DocumentProducer",
                Mock(return_value=_BrokenProducer()),
            )
            with pytest.raises(type(error)) as raised:
                context._run_hybrid_search()
        assert raised.value is error


@pytest.mark.asyncio
async def test_unrelated_exception_propagates_async():
    info = {
        "requiresGlobalStatistics": False,
        "componentQueryInfos": [
            {"orderBy": ["Descending"], "rewrittenQuery": "first"},
        ],
    }

    client = type(
        "_Client",
        (),
        {"_routing_map_provider": None},
    )()

    context = async_aggregator._HybridSearchContextAggregator(
        client,
        "dbs/db/colls/c",
        {},
        None,
        info,
        None,
        None,
    )
    context._get_target_partition_key_range = AsyncMock(
        return_value=[{"id": "A"}]
    )

    from azure.cosmos._execution_context.aio import document_producer
    for error in (RuntimeError("unrelated"), _not_a_partition_split()):
        class _BrokenProducer:
            async def peek(self):
                raise error

        with pytest.MonkeyPatch.context() as monkeypatch:
            monkeypatch.setattr(
                document_producer,
                "_DocumentProducer",
                Mock(return_value=_BrokenProducer()),
            )
            with pytest.raises(type(error)) as raised:
                await context._run_hybrid_search()
        assert raised.value is error


@pytest.mark.parametrize(
    "module",
    [sync_aggregator, async_aggregator],
    ids=["sync", "async"],
)
@pytest.mark.parametrize(
    "error_kind",
    ["runtime", "non-split-410"],
)
@pytest.mark.asyncio
async def test_unrelated_exception_during_later_page_propagates(module, error_kind, monkeypatch):
    is_async = module is async_aggregator
    target_range = {"id": "A", "minInclusive": "00", "maxExclusive": "10"}
    error = (
        RuntimeError("unrelated later-page failure")
        if error_kind == "runtime"
        else _not_a_partition_split()
    )
    info = {
        "requiresGlobalStatistics": False,
        "componentQueryInfos": [
            {"orderBy": ["Descending"], "rewrittenQuery": "only"},
        ],
        "skip": 0,
        "take": 1,
    }
    client = SimpleNamespace(_routing_map_provider=Mock())
    context = module._HybridSearchContextAggregator(
        client, "dbs/db/colls/c", {}, None, info, None, None
    )
    context._get_target_partition_key_range = (
        AsyncMock(return_value=[target_range])
        if is_async
        else Mock(return_value=[target_range])
    )
    row = _candidate(1, [1.0], {"id": "RID-1"})
    producer_type = _AsyncPagedProducer if is_async else _SyncPagedProducer
    producer = producer_type(
        [([row], "after-page-1"), error],
        target_range=target_range,
    )

    from azure.cosmos._execution_context import document_producer as sync_document_producer
    from azure.cosmos._execution_context.aio import document_producer as async_document_producer
    producer_module = (
        async_document_producer if is_async else sync_document_producer
    )
    factory = Mock(return_value=producer)
    monkeypatch.setattr(producer_module, "_DocumentProducer", factory)

    with pytest.raises(type(error)) as raised:
        if is_async:
            await context._run_hybrid_search()
        else:
            context._run_hybrid_search()

    assert raised.value is error
    assert producer._ex_context._request_continuations == [None, "after-page-1"]
    assert client._routing_map_provider.get_overlapping_ranges.call_count == 0
    assert factory.call_count == 1


@pytest.mark.parametrize("module", [sync_aggregator, async_aggregator], ids=["sync", "async"])
@pytest.mark.asyncio
async def test_one_component_split_skips_rrf_and_preserves_candidates(module, monkeypatch):
    is_async = module is async_aggregator
    ranges = [
        {"id": "A", "minInclusive": "00", "maxExclusive": "05"},
        {"id": "B", "minInclusive": "05", "maxExclusive": "10"},
        {"id": "C", "minInclusive": "10", "maxExclusive": "20"},
    ]
    children = [
        {"id": "B1", "minInclusive": "05", "maxExclusive": "07"},
        {"id": "B2", "minInclusive": "07", "maxExclusive": "10"},
    ]
    info = {
        "requiresGlobalStatistics": False,
        "componentQueryInfos": [
            {"orderBy": ["Descending"], "rewrittenQuery": "single"},
        ],
        "skip": 0,
        "take": 5,
    }

    def get_replacements(_resource_link, failed_ranges, _options):
        failed_range = (failed_ranges[0].min, failed_ranges[0].max)
        if failed_range == ("05", "10"):
            return children
        raise AssertionError("Unexpected failed logical range: %r" % (failed_range,))

    def create_producer(target_range, _client, _link, query, *args, **kwargs):
        range_id = target_range["id"]
        producer_type = _AsyncPagedProducer if is_async else _SyncPagedProducer
        if range_id == "B":
            pages = [([_candidate(2, [0.8], {"id": "RID-2"})], "parent-page"), _gone()]
        elif range_id == "B1":
            pages = [([_candidate(3, [0.7], {"id": "RID-3"})], None)]
        elif range_id == "B2":
            pages = [([_candidate(4, [0.6], {"id": "RID-4"})], None)]
        elif range_id == "A":
            pages = [([_candidate(1, [0.9], {"id": "RID-1"})], None)]
        elif range_id == "C":
            pages = [([_candidate(5, [0.5], {"id": "RID-5"})], None)]
        else:
            raise AssertionError("Unexpected range: %s" % range_id)
        return producer_type(
            pages,
            target_range=target_range,
            continuation=kwargs.get("continuation"),
        )

    class _SyncRouting:
        def get_overlapping_ranges(self, resource_link, failed_ranges, options):
            return get_replacements(resource_link, failed_ranges, options)

    class _AsyncRouting:
        async def get_overlapping_ranges(self, resource_link, failed_ranges, options):
            return get_replacements(resource_link, failed_ranges, options)

    client = SimpleNamespace(
        _routing_map_provider=_AsyncRouting() if is_async else _SyncRouting()
    )
    context = module._HybridSearchContextAggregator(
        client, "dbs/db/colls/c", {}, None, info, None, None
    )
    context._get_target_partition_key_range = (
        AsyncMock(return_value=ranges) if is_async else Mock(return_value=ranges)
    )

    from azure.cosmos._execution_context import document_producer as sync_document_producer
    from azure.cosmos._execution_context.aio import document_producer as async_document_producer
    producer_module = async_document_producer if is_async else sync_document_producer
    monkeypatch.setattr(producer_module, "_DocumentProducer", Mock(side_effect=create_producer))

    rank_calls = []
    monkeypatch.setattr(
        module,
        "_rank_results",
        lambda results, query_info: rank_calls.append(results),
    )

    if is_async:
        await context._run_hybrid_search()
        actual = [item async for item in context]
    else:
        context._run_hybrid_search()
        actual = list(context)

    assert rank_calls == []
    assert actual == [
        {"id": "RID-1"},
        {"id": "RID-2"},
        {"id": "RID-3"},
        {"id": "RID-4"},
        {"id": "RID-5"},
    ]


def test_weighted_rrf_control_exact_scores():
    results = [
        _candidate(1, [0.9, 0.3], {"id": "RID-1"}),
        _candidate(2, [0.8, 0.2], {"id": "RID-2"}),
        _candidate(3, [0.7, 0.1], {"id": "RID-3"}),
    ]

    info = {
        "componentQueryInfos": [
            {"orderBy": ["Descending"]},
            {"orderBy": ["Ascending"]},
        ],
        "componentWeights": [1, 2],
    }

    sync_aggregator._rank_results(results, info)

    scores = {
        result["payload"]["payload"]["id"]: result["Score"]
        for result in results
    }
    assert scores["RID-1"] == pytest.approx(1 / 61 + 2 / 63)
    assert scores["RID-2"] == pytest.approx(1 / 62 + 2 / 62)
    assert scores["RID-3"] == pytest.approx(1 / 63 + 2 / 61)
    assert [
        result["payload"]["payload"]["id"] for result in results
    ] == ["RID-3", "RID-2", "RID-1"]


@pytest.mark.parametrize(
    "module",
    [sync_aggregator, async_aggregator],
    ids=["sync", "async"],
)
@pytest.mark.asyncio
async def test_component_split_preserves_unaffected_producers(module, monkeypatch):
    is_async = module is async_aggregator
    original_ranges = [
        {"id": "A", "minInclusive": "00", "maxExclusive": "05"},
        {"id": "B", "minInclusive": "05", "maxExclusive": "10"},
        {"id": "C", "minInclusive": "10", "maxExclusive": "20"},
    ]
    child_ranges = [
        {"id": "B1", "minInclusive": "05", "maxExclusive": "07"},
        {"id": "B2", "minInclusive": "07", "maxExclusive": "10"},
    ]
    info = {
        "requiresGlobalStatistics": False,
        "componentQueryInfos": [
            {"orderBy": ["Descending"], "rewrittenQuery": "first"},
            {"orderBy": ["Ascending"], "rewrittenQuery": "second"},
        ],
        "skip": 0,
        "take": 4,
    }

    range_call_count = 0

    def get_ranges(target_all_ranges=False):
        nonlocal range_call_count
        if target_all_ranges:
            return []
        range_call_count += 1
        return original_ranges if range_call_count == 1 else child_ranges

    def create_producer(target_range, _client, _link, query, *args, **kwargs):
        range_id = target_range["id"]

        if range_id == "B" and query == "first":
            return (
                _AsyncProducer(
                    None,
                    split=True,
                    target_range=target_range,
                    continuation="checkpoint-B",
                )
                if is_async
                else _SyncProducer(
                    None,
                    split=True,
                    target_range=target_range,
                    continuation="checkpoint-B",
                )
            )

        document_number = {
            "A": 1,
            "B": 2,
            "B1": 2,
            "B2": 3,
            "C": 4,
        }[range_id]
        row = _candidate(
            document_number,
            [0.9 - (document_number - 1) * 0.1,
             0.1 + (document_number - 1) * 0.1],
            {"id": "RID-%d" % document_number},
        )
        return (
            _AsyncProducer(
                row,
                target_range=target_range,
                continuation="checkpoint-%s" % range_id,
            )
            if is_async
            else _SyncProducer(
                row,
                target_range=target_range,
                continuation="checkpoint-%s" % range_id,
            )
        )

    class _Routing:
        def get_overlapping_ranges(self, resource_link, ranges, options):
            return child_ranges

    class _AsyncRouting:
        async def get_overlapping_ranges(self, resource_link, ranges, options):
            return child_ranges

    client = type(
        "_Client",
        (),
        {
            "_routing_map_provider": (
                _AsyncRouting() if is_async else _Routing()
            ),
        },
    )()

    context = module._HybridSearchContextAggregator(
        client,
        "dbs/db/colls/c",
        {},
        None,
        info,
        None,
        None,
    )
    context._get_target_partition_key_range = (
        AsyncMock(side_effect=get_ranges)
        if is_async
        else Mock(side_effect=get_ranges)
    )

    from azure.cosmos._execution_context import document_producer as sync_document_producer
    from azure.cosmos._execution_context.aio import document_producer as async_document_producer
    producer_module = (
        async_document_producer if is_async else sync_document_producer
    )

    factory = Mock(side_effect=create_producer)
    monkeypatch.setattr(producer_module, "_DocumentProducer", factory)

    if is_async:
        await context._run_hybrid_search()
        actual = [item async for item in context]
    else:
        context._run_hybrid_search()
        actual = list(context)

    assert [item["id"] for item in actual] == [
        "RID-1",
        "RID-2",
        "RID-3",
        "RID-4",
    ]

    created = Counter(
        (call.args[3], call.args[0]["id"])
        for call in factory.call_args_list
    )
    expected = Counter({
        ("first", "A"): 1,
        ("first", "B"): 1,
        ("first", "B1"): 1,
        ("first", "B2"): 1,
        ("first", "C"): 1,
        ("second", "A"): 1,
        ("second", "B"): 1,
        ("second", "C"): 1,
    })
    assert created == expected
    replacement_continuations = {
        (call.args[3], call.args[0]["id"]): call.kwargs.get("continuation")
        for call in factory.call_args_list
        if call.args[3] == "first" and call.args[0]["id"] in {"B1", "B2"}
    }
    assert replacement_continuations == {
        ("first", "B1"): "checkpoint-B",
        ("first", "B2"): "checkpoint-B",
    }


@pytest.mark.parametrize(
    "module",
    [sync_aggregator, async_aggregator],
    ids=["sync", "async"],
)
@pytest.mark.asyncio
async def test_component_cascading_splits_after_pages_preserve_candidates_and_window(module, monkeypatch):
    is_async = module is async_aggregator
    ranges = [
        {"id": "A", "minInclusive": "00", "maxExclusive": "05"},
        {"id": "B", "minInclusive": "05", "maxExclusive": "10"},
        {"id": "C", "minInclusive": "10", "maxExclusive": "20"},
    ]
    children = [
        {"id": "B1", "minInclusive": "05", "maxExclusive": "07"},
        {"id": "B2", "minInclusive": "07", "maxExclusive": "10"},
    ]
    grandchildren = [
        {"id": "B1A", "minInclusive": "05", "maxExclusive": "06"},
        {"id": "B1B", "minInclusive": "06", "maxExclusive": "07"},
    ]
    info = {
        "requiresGlobalStatistics": False,
        "componentQueryInfos": [
            {"orderBy": ["Descending"], "rewrittenQuery": "first"},
            {"orderBy": ["Ascending"], "rewrittenQuery": "second"},
        ],
        "componentWeights": [1, 2],
        "skip": 1,
        "take": 3,
    }

    def candidate(number):
        return _candidate(
            number,
            [1.0 - number * 0.1, 0.8 - number * 0.1],
            {"id": "RID-%d" % number},
        )

    def get_replacements(_resource_link, failed_ranges, _options):
        failed_range = (failed_ranges[0].min, failed_ranges[0].max)
        if failed_range == ("05", "10"):
            return children
        if failed_range == ("05", "07"):
            return grandchildren
        raise AssertionError("Unexpected failed logical range: %r" % (failed_range,))

    producer_instances = {}

    def create_producer(target_range, _client, _link, query, *args, **kwargs):
        range_id = target_range["id"]
        producer_type = _AsyncPagedProducer if is_async else _SyncPagedProducer

        if query == "first" and range_id == "B":
            pages = [([candidate(2)], "parent-page"), _gone()]
        elif query == "first" and range_id == "B1":
            pages = [([candidate(3)], "child-page"), _gone()]
        elif query == "first":
            first_rows = {
                "A": [candidate(1)],
                "B2": [candidate(4)],
                "B1A": [candidate(5)],
                "B1B": [candidate(6)],
                "C": [candidate(7)],
            }
            pages = [(first_rows[range_id], None)]
        else:
            second_rows = {
                "A": [candidate(1)],
                "B": [candidate(number) for number in range(2, 7)],
                "C": [candidate(7)],
            }
            pages = [(second_rows[range_id], None)]

        producer = producer_type(
            pages,
            target_range=target_range,
            continuation=kwargs.get("continuation"),
        )
        producer_instances[(query, range_id)] = producer
        return producer

    class _SyncRouting:
        def get_overlapping_ranges(self, resource_link, failed_ranges, options):
            return get_replacements(resource_link, failed_ranges, options)

    class _AsyncRouting:
        async def get_overlapping_ranges(self, resource_link, failed_ranges, options):
            return get_replacements(resource_link, failed_ranges, options)

    client = SimpleNamespace(
        _routing_map_provider=_AsyncRouting() if is_async else _SyncRouting()
    )
    context = module._HybridSearchContextAggregator(
        client, "dbs/db/colls/c", {}, None, info, None, None
    )
    context._get_target_partition_key_range = (
        AsyncMock(return_value=ranges) if is_async else Mock(return_value=ranges)
    )

    from azure.cosmos._execution_context import document_producer as sync_document_producer
    from azure.cosmos._execution_context.aio import document_producer as async_document_producer
    producer_module = (
        async_document_producer if is_async else sync_document_producer
    )
    factory = Mock(side_effect=create_producer)
    monkeypatch.setattr(producer_module, "_DocumentProducer", factory)

    ranked_results = []
    original_rank = module._rank_results

    def capture_ranked_results(results, query_info):
        original_rank(results, query_info)
        ranked_results.extend(results)

    monkeypatch.setattr(module, "_rank_results", capture_ranked_results)

    if is_async:
        await context._run_hybrid_search()
        actual = [item async for item in context]
    else:
        context._run_hybrid_search()
        actual = list(context)

    # These scripted replacements return post-checkpoint rows independently of
    # the continuation argument; this verifies local recovery, not service token compatibility.
    assert producer_instances[("first", "B")]._ex_context._request_continuations == [
        None,
        "parent-page",
    ]
    assert len(
        producer_instances[("first", "B1")]._ex_context._request_continuations
    ) == 2
    assert (
        producer_instances[("first", "B1")]._ex_context._request_continuations[-1]
        == "child-page"
    )

    expected_ranked_ids = ["RID-%d" % number for number in range(7, 0, -1)]
    assert [row["payload"]["payload"]["id"] for row in ranked_results] == expected_ranked_ids
    assert len(ranked_results) == 7
    expected_scores = {
        "RID-%d" % number: 1 / (60 + number) + 2 / (60 + 8 - number)
        for number in range(1, 8)
    }
    for row in ranked_results:
        row_id = row["payload"]["payload"]["id"]
        assert row["Score"] == pytest.approx(expected_scores[row_id])

    assert [row["id"] for row in actual] == ["RID-6", "RID-5", "RID-4"]

    created = Counter(
        (call.args[3], call.args[0]["id"])
        for call in factory.call_args_list
    )
    assert created == Counter({
        ("first", "A"): 1,
        ("first", "B"): 1,
        ("first", "B1"): 1,
        ("first", "B2"): 1,
        ("first", "B1A"): 1,
        ("first", "B1B"): 1,
        ("first", "C"): 1,
        ("second", "A"): 1,
        ("second", "B"): 1,
        ("second", "C"): 1,
    })