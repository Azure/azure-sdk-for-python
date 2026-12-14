# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
import asyncio
import time
from threading import Event

import pytest

from _failover_test_gateway import failover_gateway
from azure.cosmos import CosmosClient
from azure.cosmos.aio import CosmosClient as AsyncCosmosClient
from azure.cosmos.exceptions import CosmosClientTimeoutError, CosmosHttpResponseError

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
