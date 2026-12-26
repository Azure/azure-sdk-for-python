# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Query two populated partitions while the partition serving page one splits."""

import pytest
import pytest_asyncio

from azure.cosmos import CosmosClient, PartitionKey
from azure.cosmos.aio import CosmosClient as AsyncCosmosClient
from azure.cosmos.exceptions import CosmosHttpResponseError
from _fault_evidence import set_rule_enabled
from config.clients import create_test_client
from in_memory_emulator._emulator import ENDPOINT, KEY, create_runtime, requires_emulator

pytestmark = [requires_emulator, pytest.mark.asyncio]


@pytest_asyncio.fixture(params=[False, True], ids=["sync", "async"])
async def orders(request):
    runtime = create_runtime()
    with CosmosClient(ENDPOINT, KEY, runtime=runtime) as setup:
        source = setup.create_database("db").create_container("orders", PartitionKey("/pk"))
        ranges = list(source.read_feed_ranges())
        # Keys d and f fall on opposite sides of the split; b stays in the next partition.
        for key, parent in zip("dfb", [0, 0, 1]):
            assert source.is_feed_range_subset(ranges[parent], source.feed_range_from_partition_key(key))
        for n in range(18):
            source.create_item({"id": str(n), "pk": "dfb"[n % 3], "n": n})

    asynchronous = request.param
    client = create_test_client(
        AsyncCosmosClient if asynchronous else CosmosClient, ENDPOINT, KEY, runtime=runtime,
        fault_rules=[{"id": "fail-page", "operation_type": "QueryItem", "status_code": 400,
                      "sub_status": 32001, "enabled": False}],
    )
    if asynchronous:
        await client.__aenter__()
    try:
        container = client.get_database_client("db").get_container_client("orders")
        yield client, container, runtime, asynchronous
    finally:
        if asynchronous:
            await client.close()
        else:
            client.close()


async def next_page(pages, asynchronous):
    return [row async for row in await anext(pages)] if asynchronous else list(next(pages))


async def refresh_after_split(container, asynchronous):
    ranges = container.read_feed_ranges(force_refresh=True)
    current = [item async for item in ranges] if asynchronous else list(ranges)
    left, right = current[:2]
    for key, child in (("d", left), ("f", right)):
        result = container.feed_range_from_partition_key(key)
        key_range = await result if asynchronous else result
        subset = container.is_feed_range_subset(child, key_range)
        assert (await subset if asynchronous else subset)


@pytest.mark.parametrize("resume", [False, True], ids=["open-pager", "saved-token"])
@pytest.mark.parametrize("sql,expected", [
    ("SELECT * FROM c", None),
    ("SELECT * FROM c ORDER BY c.n", range(18)),
    ("SELECT TOP 8 * FROM c ORDER BY c.n", range(8)),
    ("SELECT * FROM c ORDER BY c.n OFFSET 2 LIMIT 8", range(2, 10)),
])
async def test_query_across_split(orders, sql, expected, resume):
    _, container, runtime, asynchronous = orders
    pages = container.query_items(sql, max_item_count=2).by_page()
    first = await next_page(pages, asynchronous)
    assert any(row["pk"] in ("d", "f") for row in first)
    if resume:
        token = pages.continuation_token
        assert token
    runtime._handle._split_partition("db", "orders", 0)  # pylint: disable=protected-access
    if resume:
        await refresh_after_split(container, asynchronous)
        pages = container.query_items(sql, max_item_count=2).by_page(token)
    if asynchronous:
        remaining = [row async for page in pages async for row in page]
    else:
        remaining = [row for page in pages for row in page]
    ids = [int(row["id"]) for row in first + remaining]
    if expected is None:
        assert sorted(ids) == list(range(18))
    else:
        assert ids == list(expected)


async def test_terminal_error_after_split_preserves_checkpoint(orders):
    client, container, runtime, asynchronous = orders
    sql = "SELECT * FROM c"
    pages = container.query_items(sql, max_item_count=2).by_page()
    first = await next_page(pages, asynchronous)
    token = pages.continuation_token
    assert token and any(row["pk"] in ("d", "f") for row in first)
    runtime._handle._split_partition("db", "orders", 0)  # pylint: disable=protected-access
    set_rule_enabled(client, "fail-page", True)
    try:
        with pytest.raises(CosmosHttpResponseError) as caught:
            await next_page(pages, asynchronous)
    finally:
        set_rule_enabled(client, "fail-page", False)
    error = caught.value
    assert (error.status_code, error.sub_status) == (400, 32001)
    assert error.continuation_token == token
    resumed = container.query_items(sql, max_item_count=2, continuation=error.continuation_token)
    remaining = [row async for row in resumed] if asynchronous else list(resumed)
    assert sorted(int(row["id"]) for row in first + remaining) == list(range(18))
