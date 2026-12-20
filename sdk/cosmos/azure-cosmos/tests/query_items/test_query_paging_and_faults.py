# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Live query_items tests: paging over a whole container, injected faults and cancellation."""

import asyncio
import inspect
import time
import uuid
from types import SimpleNamespace

import pytest

from azure.cosmos import CosmosClient, PartitionKey, _rust
from azure.cosmos.aio import CosmosClient as AsyncCosmosClient
from azure.cosmos.exceptions import CosmosClientTimeoutError, CosmosHttpResponseError
from azure.cosmos.partition_key import NonePartitionKeyValue
from config.clients import create_test_client
from config.settings import TestSettings
from config.diagnostics import _client_handle, fault_rule_hit_count, fault_rule_hit_count_async
from fault_injection._async_cancellation import wait_for_evidence
from read_items._items_database import items_database, key_identity

pytestmark = [pytest.mark.cosmosEmulator, pytest.mark.cosmosSdkFaultInjection]


@pytest.fixture(scope="module")
def read_database():
    with items_database() as database:
        yield database


async def collect(container, asynchronous, **kwargs):
    pager = container.query_items("SELECT * FROM c", **kwargs)
    return [row async for row in pager] if asynchronous else list(pager)


@pytest.mark.asyncio
@pytest.mark.parametrize("asynchronous", [False, True])
async def test_feed_fan_out_is_checked_before_returning_items(read_database, asynchronous):
    source = read_database.create_container(
        id="fan-out-" + uuid.uuid4().hex, partition_key=PartitionKey(path="/pk"), offer_throughput=11000,
    )
    source.create_item({"id": "order", "pk": "customer"})
    width = len(list(source.read_feed_ranges()))
    assert width > 1
    client = (AsyncCosmosClient if asynchronous else CosmosClient)(TestSettings.host, TestSettings.masterKey)
    if asynchronous:
        await client.__aenter__()
    try:
        container = client.get_database_client(read_database.id).get_container_client(source.id)
        pager = container.query_items("SELECT * FROM c", max_fan_out=1)
        with pytest.raises(CosmosHttpResponseError, match=r"query_items\(max_fan_out") as exc:
            if asynchronous:
                await anext(pager.__aiter__())
            else:
                next(iter(pager))
        assert (exc.value.status_code, exc.value.sub_status) == (400, 20118)
        pager = container.query_items("SELECT * FROM c", max_fan_out=width, max_item_count=1)
        ids = [row["id"] async for row in pager] if asynchronous else [row["id"] for row in pager]
        assert ids == ["order"]
        pager = container.query_items("SELECT * FROM c", partition_key="customer", max_fan_out=1)
        ids = [row["id"] async for row in pager] if asynchronous else [row["id"] for row in pager]
        assert ids == ["order"]
    finally:
        closed = client.close()
        if inspect.isawaitable(closed):
            await closed


@pytest.mark.asyncio
@pytest.mark.parametrize("asynchronous", [False, True])
async def test_full_container_paging_and_empty_container(read_database, asynchronous, monkeypatch):
    client = (AsyncCosmosClient if asynchronous else CosmosClient)(
        TestSettings.host, TestSettings.masterKey, timeout=30
    )
    if asynchronous:
        await client.__aenter__()
    try:
        container = client.get_database_client(read_database.id).get_container_client("items")
        captured, page_headers = [], []
        name = "fetch_page_with_cursor_async" if asynchronous else "fetch_page_with_cursor"
        original = getattr(_rust, name)

        def page(cursor, result):
            captured.append(SimpleNamespace(
                has_more=cursor.has_more, headers=result[2],
            ))
            return result

        def execute(handle, prepared, cursor, **kwargs):
            assert prepared.op == "query_items"
            return page(cursor, original(handle, prepared, cursor, **kwargs))

        async def execute_async(handle, prepared, cursor, **kwargs):
            assert prepared.op == "query_items"
            return page(cursor, await original(handle, prepared, cursor, **kwargs))

        monkeypatch.setattr(_rust, name, execute_async if asynchronous else execute)

        pager = container.query_items("SELECT * FROM c", max_item_count=4)
        rows = []
        if asynchronous:
            async for items in pager.by_page():
                rows.extend([row async for row in items])
                page_headers.append(pager.get_response_headers())
        else:
            for items in pager.by_page():
                rows.extend(items)
                page_headers.append(pager.get_response_headers())
        identities = {(row["id"], key_identity(row.get("pk", NonePartitionKeyValue))) for row in rows}
        assert len(rows) == len(identities) == 76
        assert len(captured) > 2 and captured[-1].has_more is False
        # When the last response is empty, it produces no page, but its headers are still
        # available after the last page. Count them too.
        final_headers = pager.get_response_headers()
        if final_headers.get("x-ms-activity-id") != page_headers[-1].get("x-ms-activity-id"):
            page_headers.append(final_headers)
        # Each page's request charge includes every response used to build it, so the totals match.
        assert sum(float(h.get("x-ms-request-charge", 0)) for h in page_headers) == pytest.approx(
            sum(float((p.headers or {}).get("x-ms-request-charge", 0)) for p in captured)
        )
        monkeypatch.undo()
        empty = read_database.create_container(id="empty-" + uuid.uuid4().hex, partition_key=PartitionKey(path="/pk"))
        empty_proxy = client.get_database_client(read_database.id).get_container_client(empty.id)
        assert await collect(empty_proxy, asynchronous) == []
    finally:
        closed = client.close()
        if inspect.isawaitable(closed):
            await closed


@pytest.mark.asyncio
@pytest.mark.parametrize("asynchronous", [False, True])
@pytest.mark.parametrize("failure", ["retry", "gone", "failure", "later-page", "timeout"])
async def test_query_faults_and_fresh_enumeration(read_database, asynchronous, failure):
    identifier = uuid.uuid4().hex
    rule = {
        "id": identifier, "operation_type": "QueryItem", "container_id": "items",
        "status_code": 410 if failure == "gone" else 429,
        "sub_status": 1002 if failure == "gone" else 32001,
        "probability": 1.0, "hit_limit": 1, "delay_ms": 5000 if failure == "timeout" else 0,
        "enabled": failure not in ("later-page", "timeout"),
    }
    client = create_test_client(
        AsyncCosmosClient if asynchronous else CosmosClient,
        TestSettings.host, TestSettings.masterKey, timeout=20,
        retry_throttle_total=2 if failure == "retry" else 0, fault_rules=[rule],
    )
    if asynchronous:
        await client.__aenter__()
    try:
        container = client.get_database_client(read_database.id).get_container_client("items")
        if failure == "timeout":
            # Warm the query path before measuring the injected page delay.
            assert len(await collect(container, asynchronous)) == 76
            _rust._debug_set_fault_injection_rule_enabled(_client_handle(client), identifier, True)
        pages = container.query_items(
            "SELECT * FROM c",
            max_item_count=1, timeout=1 if failure == "timeout" else 10
        ).by_page()

        async def take_page():
            return [row async for row in await pages.__anext__()] if asynchronous else list(next(pages))

        if failure == "later-page":
            assert len(await take_page()) == 1
            _rust._debug_set_fault_injection_rule_enabled(_client_handle(client), identifier, True)
        started = time.monotonic()
        if failure in ("failure", "later-page", "timeout"):
            expected = CosmosClientTimeoutError if failure == "timeout" else CosmosHttpResponseError
            with pytest.raises(expected) as caught:
                await take_page()
            if failure == "timeout":
                assert time.monotonic() - started < 3
            else:
                assert caught.value.status_code == 429
                assert caught.value.headers["x-ms-substatus"] == "32001"
            with pytest.raises(RuntimeError, match="pager failed"):
                await take_page()
        else:
            assert len(await take_page()) == 1
        counter = fault_rule_hit_count_async if asynchronous else fault_rule_hit_count
        hits = counter(client, identifier)
        assert (await hits if asynchronous else hits) == 1
        assert len(await collect(container, asynchronous)) == 76
    finally:
        closed = client.close()
        if inspect.isawaitable(closed):
            await closed


@pytest.mark.asyncio
async def test_query_cancellation_releases_cursor(read_database):
    identifier = uuid.uuid4().hex
    rule = {
        "id": identifier, "operation_type": "QueryItem", "container_id": "items",
        "status_code": 429, "probability": 1.0, "hit_limit": 1, "delay_ms": 5000,
    }
    async with create_test_client(
        AsyncCosmosClient,
        TestSettings.host, TestSettings.masterKey, timeout=20,
        fault_rules=[rule],
    ) as client:
        container = client.get_database_client(read_database.id).get_container_client("items")
        pages = container.query_items("SELECT * FROM c").by_page()
        pending = asyncio.create_task(pages.__anext__())
        try:
            async def started():
                try:
                    return await fault_rule_hit_count_async(client, identifier) == 1
                except (AssertionError, AttributeError):
                    # The client is still connecting.
                    return False

            await wait_for_evidence(started, 5, "The query fault was not reached.")
            prepared, cursor = pages.state.config.prepared, pages.state.cursor
            pending.cancel()
            with pytest.raises(asyncio.CancelledError):
                await asyncio.wait_for(pending, 1)
            with pytest.raises(RuntimeError, match="pager failed"):
                await pages.__anext__()

            async def cursor_stopped():
                try:
                    await _rust.fetch_page_with_cursor_async(_client_handle(client), prepared, cursor)
                except RuntimeError as error:
                    if "Concurrent use of a retained feed cursor" in str(error):
                        return False
                    if "Feed cursor failed" in str(error):
                        return True
                    raise
                pytest.fail("The cancelled cursor remained reusable.")

            await wait_for_evidence(cursor_stopped, 1, "The cancelled cursor was not released.")
            assert len(await collect(container, True)) == 76
        finally:
            if not pending.done():
                pending.cancel()
            await asyncio.gather(pending, return_exceptions=True)
