# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
import asyncio
import time
from contextlib import nullcontext
from threading import Event
from uuid import UUID

import pytest

from _failover_test_gateway import failover_gateway
from azure.core.exceptions import ServiceResponseError
from azure.cosmos import CosmosClient, _rust
from azure.cosmos.aio import CosmosClient as AsyncCosmosClient
from azure.cosmos.exceptions import CosmosClientTimeoutError, CosmosHttpResponseError
from azure.cosmos.partition_key import NonePartitionKeyValue

pytestmark = [pytest.mark.cosmosEmulator, pytest.mark.asyncio]


class QueryReplies:
    def __init__(self):
        self.failure = None
        self.faults = []
        self.started = Event()
        self.release = Event()

    def __call__(self, operation, headers):
        assert operation == "query"
        offset = int(headers.get("x-ms-continuation", 0))
        if self.failure:
            failure, self.failure = self.failure, None
            self.faults.append(offset)
            self.started.set()
            if failure in ("timeout", "cancel"):
                self.release.wait(10)
            if failure == "gone":
                return 410, {"message": "range gone"}, {"x-ms-substatus": "1002"}
            return 429, {"message": "throttled"}, {"x-ms-substatus": "32001", "x-ms-retry-after-ms": "1"}
        size = int(headers.get("x-ms-max-item-count", 76))
        end = min(offset + size, 76) if size > 0 else 76
        rows = [{"id": str(i), "pk": str(i)} for i in range(offset, end)]
        return 200, {"Documents": rows, "_count": len(rows)}, {"x-ms-continuation": str(end)} if end < 76 else {}


async def _enumerate(container, asynchronous):
    pager = container.query_items("SELECT * FROM c", max_item_count=25)
    ids = [row["id"] async for row in pager] if asynchronous else [row["id"] for row in pager]
    assert ids == [str(i) for i in range(76)]


async def _next(pages, asynchronous):
    return [row async for row in await anext(pages)] if asynchronous else list(next(pages))


@pytest.mark.parametrize("asynchronous", [False, True], ids=["sync", "async"])
@pytest.mark.parametrize("paths", [["/pk"], ["/state", "/city"]])
async def test_equivalent_points_query_and_resume_at_the_container_key_width(asynchronous, paths):
    definition = {"paths": paths, "kind": "Hash" if len(paths) == 1 else "MultiHash", "version": 2}
    polls = []

    def reply(operation, headers):
        polls.append((operation, headers["x-ms-start-epk"], headers["x-ms-end-epk"]))
        return 200, {"Documents": [{"id": "order"}], "_count": 1}, {"ETag": '"1"'}

    with failover_gateway(200, regions=("East US",), data_reply=reply,
                          container_properties={"partitionKey": definition}) as (options, _, _):
        client = (AsyncCosmosClient if asynchronous else CosmosClient)(**options)
        if asynchronous:
            await client.__aenter__()
        try:
            container = client.get_database_client("db").get_container_client("coll")
            token = None
            for high in ("10", "1000", "10"):
                point = {"Range": {"min": "10", "max": high}}
                query = container.query_items("SELECT * FROM c", feed_range=point)
                assert await _next(query.by_page(), asynchronous) == [{"id": "order"}]
                feed = container.query_items_change_feed(feed_range=point, continuation=token).by_page()
                assert await _next(feed, asynchronous) == [{"current": {"id": "order"}}]
                token = feed.continuation_token
                assert token
            low = "10".ljust(32 * len(paths), "0")
            high = low[:-1] + "1"
            assert polls == [("query", low, high), ("change_feed", low, high)] * 3
            wider = {"Range": {"min": "10", "max": "11"}}
            pages = container.query_items_change_feed(feed_range=wider).by_page()
            await _next(pages, asynchronous)
            with pytest.raises(ValueError, match="requested scope"):
                resumed = container.query_items_change_feed(feed_range=point, continuation=pages.continuation_token)
                await _next(resumed.by_page(), asynchronous)
            assert len(polls) == 7
        finally:
            if asynchronous:
                await client.close()
            else:
                client.close()


@pytest.mark.parametrize("asynchronous", [False, True], ids=["sync", "async"])
@pytest.mark.parametrize("strategy,expected", [
    pytest.param({"threshold_ms": 120}, (True, 120), id="override-client-threshold"),
    pytest.param(False, (False, None), id="disable-client-hedging"),
])
async def test_query_settings_survive_page_and_resume(monkeypatch, asynchronous, strategy, expected):
    replies = QueryReplies()
    wire_ids = []
    priorities = []
    received = []

    def reply(operation, headers):
        wire_ids.append(headers.get("x-ms-cosmos-correlated-activityid"))
        priorities.append(headers.get("x-ms-cosmos-priority-level"))
        return replies(operation, headers)

    name = "fetch_page_with_cursor_async" if asynchronous else "fetch_page_with_cursor"
    fetch = getattr(_rust, name)

    def observe(handle, prepared, cursor, **kwargs):
        settings = prepared.settings
        hedge = settings.hedging
        received.append((settings.correlated_activity_id, (hedge.enabled, hedge.threshold_ms)))
        return fetch(handle, prepared, cursor, **kwargs)

    monkeypatch.setattr(_rust, name, observe)
    with failover_gateway(200, regions=("East US",), disable_hedging=False, data_reply=reply) as (options, _, _):
        client = (AsyncCosmosClient if asynchronous else CosmosClient)(
            **options, availability_strategy={"threshold_ms": 600}, priority="Low"
        )
        if asynchronous:
            await client.__aenter__()
        try:
            container = client.get_database_client("db").get_container_client("coll")
            query = "SELECT * FROM c"
            pager = container.query_items(
                query, partition_key="a", max_item_count=25, availability_strategy=strategy, priority="High"
            )
            pages = pager.by_page()
            first = await _next(pages, asynchronous)
            token = pages.continuation_token
            assert token
            second = await _next(pages, asynchronous)
            resumed = pager.by_page(continuation_token=token)
            assert await _next(resumed, asynchronous) == second
            third = await _next(resumed, asynchronous)
            assert [page[0]["id"] for page in (first, second, third)] == ["0", "25", "50"]
            correlation_id = wire_ids[0]
            assert str(UUID(correlation_id)) == correlation_id
            assert wire_ids == [correlation_id] * 4
            assert received == [(correlation_id, expected)] * 4

            other = container.query_items(query, partition_key="a", max_item_count=25, availability_strategy=strategy)
            assert await _next(other.by_page(), asynchronous) == first
            assert wire_ids[-1] and wire_ids[-1] != correlation_id
            assert priorities == ["High"] * 4 + ["Low"]
        finally:
            if asynchronous:
                await client.close()
            else:
                client.close()


@pytest.mark.parametrize("asynchronous", [False, True], ids=["sync", "async"])
@pytest.mark.parametrize("path,system", [("/_partitionKey", True), ("/_partitionKey", False), ("/pk", False)])
async def test_query_missing_partition_key(asynchronous, path, system):
    keys = []

    def reply(operation, headers):
        assert operation == "query"
        keys.append(headers.get("x-ms-documentdb-partitionkey"))
        return 200, {"Documents": [{"id": "order"}], "_count": 1}, {}

    definition = {"paths": [path], "kind": "Hash", "version": 2, "systemKey": system}
    with failover_gateway(200, regions=("East US",), data_reply=reply,
                          container_properties={"partitionKey": definition}) as (options, _, _):
        client = (AsyncCosmosClient if asynchronous else CosmosClient)(**options)
        if asynchronous:
            await client.__aenter__()
        try:
            container = client.get_database_client("db").get_container_client("coll")
            pages = container.query_items("SELECT * FROM c", partition_key=NonePartitionKeyValue).by_page()
            if system:
                with pytest.raises(ValueError, match="does not support partitionless containers"):
                    await _next(pages, asynchronous)
                assert not keys
            else:
                assert await _next(pages, asynchronous) == [{"id": "order"}]
                assert keys == ["[{}]"]
        finally:
            if asynchronous:
                await client.close()
            else:
                client.close()


@pytest.mark.parametrize("asynchronous", [False, True], ids=["sync", "async"])
@pytest.mark.parametrize("system", [True, False], ids=["system", "customer"])
async def test_partition_scoped_operations_distinguish_system_and_customer_keys(asynchronous, system):
    def expectation():
        return pytest.raises(ValueError, match="does not support partitionless containers") if system else nullcontext()

    definition = {"paths": ["/_partitionKey"], "kind": "Hash", "version": 2, "systemKey": system}
    with failover_gateway(200, regions=("East US",),
                          container_properties={"partitionKey": definition}) as (options, requests, item):
        client = (AsyncCosmosClient if asynchronous else CosmosClient)(**options)
        if asynchronous:
            await client.__aenter__()
        try:
            container = client.get_database_client("db").get_container_client("coll")
            with expectation():
                rows = container.read_items([("item", NonePartitionKeyValue)])
                assert (await rows if asynchronous else rows) == [item]
            with expectation():
                batch = container.execute_item_batch([("read", ("item",))], partition_key=NonePartitionKeyValue)
                assert len(await batch if asynchronous else batch) == 1
            with expectation():
                scope = container.feed_range_from_partition_key(NonePartitionKeyValue)
                assert (await scope if asynchronous else scope)["Range"]["min"]
            with expectation():
                pages = container.query_items_change_feed(
                    partition_key=NonePartitionKeyValue, start_time="Beginning"
                ).by_page()
                assert await _next(pages, asynchronous) == [{"current": item}]
            assert len(requests) == (0 if system else 3)
        finally:
            if asynchronous:
                await client.close()
            else:
                client.close()


@pytest.mark.parametrize("asynchronous", [False, True], ids=["sync", "async"])
async def test_only_fresh_partition_query_can_follow_recreated_container(asynchronous):
    properties = {"partitionKey": {"paths": ["/_partitionKey"], "kind": "Hash", "version": 2}}
    with failover_gateway(200, regions=("East US",), data_reply=QueryReplies(),
                          container_properties=properties) as (options, requests, _):
        client = (AsyncCosmosClient if asynchronous else CosmosClient)(**options)
        if asynchronous:
            await client.__aenter__()
        try:
            container = client.get_database_client("db").get_container_client("coll")
            pager = container.query_items("SELECT * FROM c", partition_key="A", max_item_count=1)
            pages = pager.by_page()
            first = await _next(pages, asynchronous)
            token = pages.continuation_token
            assert token
            properties.update({
                "_rid": "k6ZZAAIAAAA=", "_self": "dbs/k6ZZAA==/colls/k6ZZAAIAAAA=/",
                "partitionKey": {"paths": ["/new"], "kind": "Hash", "version": 2},
            })
            with pytest.raises(ValueError, match="Container changed"):
                await _next(pager.by_page(continuation_token=token), asynchronous)
            assert len(requests) == 1
            assert await _next(pager.by_page(), asynchronous) == first
            assert len(requests) == 2
        finally:
            if asynchronous:
                await client.close()
            else:
                client.close()


@pytest.mark.parametrize("asynchronous", [False, True], ids=["sync", "async"])
@pytest.mark.parametrize("scope", ["disjoint", "matching", "invalid-plan"])
async def test_query_plan_intersection_with_worker_range(asynchronous, scope):
    query_ranges = []
    with failover_gateway(200, regions=("East US",), query_ranges=query_ranges) as (options, requests, item):
        client = (AsyncCosmosClient if asynchronous else CosmosClient)(**options)
        if asynchronous:
            await client.__aenter__()
        try:
            container = client.get_database_client("db").get_container_client("coll")
            target = container.feed_range_from_partition_key(item["pk"])
            target = await target if asynchronous else target
            if scope != "invalid-plan":
                query_ranges.append(target["Range"])
            if scope == "disjoint":
                other = container.feed_range_from_partition_key("other")
                target = await other if asynchronous else other
            pages = container.query_items(
                "SELECT * FROM c WHERE c.pk = 'pk'", feed_range=target, query_plan_mode="GatewayOnly"
            ).by_page()
            if scope == "invalid-plan":
                with pytest.raises(ServiceResponseError, match="500/20302"):
                    await _next(pages, asynchronous)
            else:
                if scope == "matching":
                    assert await _next(pages, asynchronous) == [item]
                assert (await anext(pages, None) if asynchronous else next(pages, None)) is None
            assert len(requests) == (1 if scope == "matching" else 0)
        finally:
            if asynchronous:
                await client.close()
            else:
                client.close()


@pytest.mark.parametrize("asynchronous", [False, True], ids=["sync", "async"])
@pytest.mark.parametrize("failure", ["retry", "gone", "failure", "later-page", "timeout"])
async def test_query_fault_and_fresh_enumeration(asynchronous, failure):
    replies = QueryReplies()
    with failover_gateway(200, regions=("East US",), data_reply=replies) as (options, requests, _):
        client = (AsyncCosmosClient if asynchronous else CosmosClient)(
            **options, retry_throttle_total=2 if failure == "retry" else 0)
        if asynchronous:
            await client.__aenter__()
        try:
            container = client.get_database_client("db").get_container_client("coll")
            if failure == "timeout":
                await _enumerate(container, asynchronous)
            pages = container.query_items(
                "SELECT * FROM c",
                max_item_count=1, timeout=1 if failure == "timeout" else 10).by_page()
            if failure == "later-page":
                assert await _next(pages, asynchronous) == [{"id": "0", "pk": "0"}]
            replies.failure = failure
            if failure in ("retry", "gone"):
                assert await _next(pages, asynchronous) == [{"id": "0", "pk": "0"}]
                assert [status for _, status in requests] == [410 if failure == "gone" else 429, 200]
            else:
                if failure == "timeout":
                    started = time.monotonic()
                    with pytest.raises(CosmosClientTimeoutError):
                        await _next(pages, asynchronous)
                    assert time.monotonic() - started < 3
                else:
                    with pytest.raises(CosmosHttpResponseError) as caught:
                        await _next(pages, asynchronous)
                    assert caught.value.status_code == 429
                    assert caught.value.headers["x-ms-substatus"] == "32001"
                with pytest.raises(RuntimeError, match="pager failed"):
                    await _next(pages, asynchronous)
            assert replies.faults == [1 if failure == "later-page" else 0]
            await _enumerate(container, asynchronous)
        finally:
            replies.release.set()
            if asynchronous:
                await client.close()
            else:
                client.close()


class MergingPartitions:
    """Serve six orders from two partitions that merge into one when ``merge`` is called.

    With ``publish=False``, the old partitions stop answering but the partition list never changes.
    """

    def __init__(self, ordered):
        self.ordered = ordered
        self.merged = False
        self.replies_after_merge = []
        self.ranges = [{"id": "1", "minInclusive": "", "maxExclusive": "80"},
                       {"id": "2", "minInclusive": "80", "maxExclusive": "FF"}]

    def merge(self, publish=True):
        self.merged = True
        if publish:
            self.ranges[:] = [{"id": "3", "minInclusive": "", "maxExclusive": "FF", "parents": ["1", "2"]}]

    def __call__(self, operation, headers):
        assert operation == "query"
        partition = headers["x-ms-documentdb-partitionkeyrangeid"]
        gone = self.merged and partition != "3"
        if self.merged:
            self.replies_after_merge.append((partition, 410 if gone else 200))
        if gone:
            return 410, {"message": "partition gone"}, {"x-ms-substatus": "1002"}
        # After the merge, one partition holds both halves, so the request says which half to read.
        start, end = headers.get("x-ms-start-epk"), headers.get("x-ms-end-epk")
        if partition == "1" or end == "80":
            numbers = [1, 3, 5]
        elif partition == "2" or start == "80":
            numbers = [2, 4, 6]
        else:
            numbers = list(range(1, 7))
        offset = int(headers.get("x-ms-continuation", 0))
        order = {"id": str(numbers[offset]), "number": numbers[offset]}
        if self.ordered:
            order = {"_rid": order["id"], "orderByItems": [{"item": order["number"]}], "payload": order}
        reply = {"x-ms-documentdb-partitionkeyrangeid": partition}
        if offset + 1 < len(numbers):
            reply["x-ms-continuation"] = str(offset + 1)
        return 200, {"Documents": [order], "_count": 1}, reply


ORDER_BY_NUMBER = {
    "orderBy": ["Ascending"], "orderByExpressions": ["c.number"],
    "rewrittenQuery": 'SELECT c._rid, [{"item": c.number}] AS orderByItems, c AS payload FROM c '
                      "WHERE ({documentdb-formattableorderbyquery-filter}) ORDER BY c.number",
}


async def _remaining_ids(pages, asynchronous):
    if asynchronous:
        return [row["id"] async for page in pages async for row in page]
    return await asyncio.to_thread(lambda: [row["id"] for page in pages for row in page])


@pytest.mark.parametrize("asynchronous", [False, True], ids=["sync", "async"])
@pytest.mark.parametrize("ordered", [False, True], ids=["unordered", "order-by"])
@pytest.mark.parametrize("queries", [1, 4], ids=["one-query", "concurrent-queries"])
async def test_query_returns_every_order_once_when_partitions_merge(asynchronous, ordered, queries):
    """Partitions merge after page one. Each open query still returns every order once.

    With ORDER BY, the orders also stay sorted. Without it, they can arrive in any order.
    """
    orders = MergingPartitions(ordered)
    with failover_gateway(200, regions=("East US",), partition_ranges=orders.ranges, data_reply=orders,
                          query_info=ORDER_BY_NUMBER if ordered else None) as (options, _, _):
        client = (AsyncCosmosClient if asynchronous else CosmosClient)(**options)
        if asynchronous:
            await client.__aenter__()
        try:
            container = client.get_database_client("db").get_container_client("coll")
            query = "SELECT * FROM c ORDER BY c.number" if ordered else "SELECT * FROM c"
            open_queries = [container.query_items(query, max_item_count=1).by_page() for _ in range(queries)]
            first = [[row["id"] for row in await _next(pages, asynchronous)] for pages in open_queries]
            assert all(len(page) == 1 for page in first)
            if ordered:
                assert first == [["1"]] * queries
            orders.merge()
            rest = await asyncio.gather(*(_remaining_ids(pages, asynchronous) for pages in open_queries))
            for ids in (page + remaining for page, remaining in zip(first, rest)):
                assert (ids if ordered else sorted(ids)) == ["1", "2", "3", "4", "5", "6"]
            # An old partition must turn a request away before the merged partition answers one.
            replies = orders.replies_after_merge
            rejected = [index for index, (_, status) in enumerate(replies) if status == 410]
            assert rejected, "No request reached an old partition after the merge."
            assert ("3", 200) in replies[rejected[0] + 1:]
        finally:
            if asynchronous:
                await client.close()
            else:
                client.close()


@pytest.mark.parametrize("asynchronous", [False, True], ids=["sync", "async"])
@pytest.mark.parametrize("ordered", [False, True], ids=["unordered", "order-by"])
async def test_query_stops_retrying_when_partition_information_stays_outdated(asynchronous, ordered):
    """The query fails after a limited number of retries instead of running until its timeout."""
    orders = MergingPartitions(ordered)
    with failover_gateway(200, regions=("East US",), partition_ranges=orders.ranges, data_reply=orders,
                          query_info=ORDER_BY_NUMBER if ordered else None) as (options, _, _):
        client = (AsyncCosmosClient if asynchronous else CosmosClient)(**options)
        if asynchronous:
            await client.__aenter__()
        try:
            container = client.get_database_client("db").get_container_client("coll")
            query = "SELECT * FROM c ORDER BY c.number" if ordered else "SELECT * FROM c"
            pages = container.query_items(query, max_item_count=1, timeout=30).by_page()
            first = [row["id"] for row in await _next(pages, asynchronous)]
            assert len(first) == 1
            if ordered:
                assert first == ["1"]
            orders.merge(publish=False)
            with pytest.raises(ServiceResponseError, match="500/20206") as stopped:
                await _next(pages, asynchronous)
            assert not isinstance(stopped.value, CosmosClientTimeoutError)
            assert 1 < len(orders.replies_after_merge) <= 20
        finally:
            if asynchronous:
                await client.close()
            else:
                client.close()


async def test_cancel_in_flight_query_then_enumerate():
    replies = QueryReplies()
    replies.failure = "cancel"
    with failover_gateway(200, regions=("East US",), data_reply=replies) as (options, _, _):
        async with AsyncCosmosClient(**options) as client:
            container = client.get_database_client("db").get_container_client("coll")
            pages = container.query_items("SELECT * FROM c").by_page()
            pending = asyncio.create_task(anext(pages))
            try:
                assert await asyncio.to_thread(replies.started.wait, 5)
                pending.cancel()
                with pytest.raises(asyncio.CancelledError):
                    await asyncio.wait_for(pending, 1)
                with pytest.raises(RuntimeError, match="pager failed"):
                    await anext(pages)
                assert replies.faults == [0]
                await asyncio.wait_for(_enumerate(container, True), 3)
            finally:
                replies.release.set()
                pending.cancel()
                await asyncio.gather(pending, return_exceptions=True)
