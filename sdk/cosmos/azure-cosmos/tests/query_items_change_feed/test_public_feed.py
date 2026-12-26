# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Change feed scenarios that run the same steps on the sync and async clients."""

import base64
import inspect
import json
import time
import uuid
from collections import Counter

import pytest
import pytest_asyncio

from _item_routing import assert_regions, record_item_regions
from azure.cosmos import PartitionKey
from azure.cosmos.exceptions import CosmosHttpResponseError, CosmosResourceExistsError, CosmosResourceNotFoundError
from azure.cosmos.http_constants import HttpHeaders
from common.change_feed_samples import load_change_feed_sample
from config.clients import create_data_client, create_data_client_async, create_setup_client
from config.diagnostics import fault_rule_hit_count
from config.resources import wait_for_container_aad_async
from config.settings import TestSettings, unique_database_id
from execute_item_batch._helpers import requires_fault_probes, rule
from query_items.sync.test_excluded_locations import read_item_test_data


@pytest.fixture(scope="module")
def regional_container():
    if not TestSettings.WRITE_LOCATION or not TestSettings.READ_LOCATION:
        pytest.skip(
            "environment-gap: WRITE_LOCATION and READ_LOCATION must identify the account's regions"
        )
    assert TestSettings.WRITE_LOCATION != TestSettings.READ_LOCATION
    with create_setup_client() as client:
        database = client.create_database(unique_database_id("change-feed-regions"))
        try:
            container = database.create_container(
                "items",
                partition_key=PartitionKey(path=["/pk1", "/pk2"], kind="MultiHash"),
                offer_throughput=TestSettings.THROUGHPUT_FOR_5_PARTITIONS,
            )
            container.upsert_item({"id": "doc1", "pk1": "value1", "pk2": "value2"})
            time.sleep(3)
            yield database.id, container.id
        finally:
            client.delete_database(database.id)


async def result(value):
    return await value if inspect.isawaitable(value) else value


@pytest_asyncio.fixture
async def containers(asynchronous):
    with create_setup_client() as setup:
        db = setup.create_database(unique_database_id("change-feed-public"))
        try:
            data = (create_data_client_async if asynchronous else create_data_client)()
            try:
                if asynchronous:
                    await data.__aenter__()

                def create(partition_key=None, *, name="orders", **options):
                    db.create_container(name, partition_key or PartitionKey(path="/pk"), **options)
                    return data.get_database_client(db.id).get_container_client(name)

                yield db, create
            finally:
                await result(data.close())
        finally:
            setup.delete_database(db.id)


async def poll(container, **kwargs):
    feed = container.query_items_change_feed(**kwargs)
    rows = [row async for row in feed] if hasattr(feed, "__aiter__") else list(feed)
    token = feed.get_response_headers()["x-ms-continuation"]
    assert token
    return rows, token


async def create_order(container, item):
    """Create an item, even if the reply to the first attempt is lost.

    The client can then send the create again and get a 409, because the item already
    exists. The unique createId shows whether this call created the stored item.
    """
    item = {**item, "createId": uuid.uuid4().hex}
    try:
        await result(container.create_item(item))
    except CosmosResourceExistsError:
        stored = await result(container.read_item(item["id"], partition_key=item["pk"]))
        if stored.get("createId") != item["createId"]:
            raise


async def delete_order(container, item):
    """Delete an item, even if the reply to the first attempt is lost.

    The client can then send the delete again and get a 404, because the item is
    already gone. A 404 alone does not prove that, so the test must also find
    exactly one delete for the item in the change feed.
    """
    try:
        await result(container.delete_item(item["id"], partition_key=item["pk"]))
    except CosmosResourceNotFoundError:
        pass


async def check_all_versions_and_deletes(container):
    """Create and delete four items, and check that the feed lists each change exactly once."""
    mode = "AllVersionsAndDeletes"
    try:
        empty, start = await poll(container, mode=mode)
    except CosmosHttpResponseError as error:
        if error.status_code != 400 or "All Versions and Deletes" not in str(error) or "must be enabled" not in str(error):
            raise
        pytest.skip("environment-gap: this account does not have All Versions and Deletes enabled")
    assert empty == []
    _, scoped = await poll(container, mode=mode, partition_key="pk1")
    items = [{"id": f"doc{i}", "pk": f"pk{i}"} for i in range(4)]
    for item in items:
        await create_order(container, item)
    creates, after_create = await poll(container, mode=mode, continuation=start)
    expected = sorted(i["id"] for i in items)
    assert sorted((r["metadata"]["operationType"], r["current"]["id"]) for r in creates) == [
        ("create", item_id) for item_id in expected
    ]
    scoped_rows, _ = await poll(container, mode=mode, partition_key="pk1", continuation=scoped)
    assert [r["current"]["id"] for r in scoped_rows] == ["doc1"]
    for item in items:
        await delete_order(container, item)
    deletes, _ = await poll(container, mode=mode, continuation=after_create)
    assert sorted((r["metadata"]["operationType"], r["metadata"].get("id") or r["previous"]["id"])
                  for r in deletes) == [("delete", item_id) for item_id in expected]
    replay, _ = await poll(container, mode=mode, continuation=start)
    assert Counter((r["metadata"]["operationType"], r["current"].get("id") or r["metadata"].get("id")
                    or r["previous"]["id"]) for r in replay) == Counter(
        (op, item_id) for op in ("create", "delete") for item_id in expected
    )


@pytest.mark.cosmosEmulator
@pytest.mark.cosmosAADLong
@pytest.mark.asyncio
@pytest.mark.parametrize("asynchronous", [False, True], ids=["sync", "async"])
async def test_feed_range_sample_resumes_after_empty_page(containers, asynchronous, monkeypatch, capsys):
    # The shipped feed-range sample resumes with the page bookmark, not the service ETag.
    sample = load_change_feed_sample(asynchronous, monkeypatch, "feed_range_management")
    _, create = containers
    container = create(PartitionKey(path="/city"))
    await result(container.create_item({"id": "existing", "city": sample.PARTITION_KEY_VALUES[0]}))
    await result(container.create_item({"id": "other", "city": sample.PARTITION_KEY_VALUES[1]}))
    await result(sample.resumable_change_feed_with_continuation(container))
    output = capsys.readouterr().out
    assert "Processed 3 new changes (skipped the 1 already-processed items)" in output
    assert output.count("New change: resume-demo-") == 3


@pytest.mark.cosmosEmulator
@pytest.mark.asyncio
@pytest.mark.parametrize("asynchronous", [False, True], ids=["sync", "async"])
@pytest.mark.parametrize("feed", ["partition-query", "unrestricted-query", "change-feed"])
async def test_page_checkpoint_survives_competing_failure(containers, asynchronous, feed):
    _, create = containers
    orders = create()
    for order_id in ("1", "2", "3"):
        await result(orders.create_item({"id": order_id, "pk": "customer"}))

    def make_pager(continuation=None):
        if feed == "change-feed":
            start = {"start_time": "Beginning"} if continuation is None else {"continuation": continuation}
            return orders.query_items_change_feed(partition_key="customer", max_item_count=1, **start)
        scope = {"partition_key": "customer"} if feed == "partition-query" else {}
        return orders.query_items("SELECT * FROM c", max_item_count=1, continuation=continuation, **scope)

    pager = make_pager()
    pages = pager.by_page()
    first = [row async for row in await anext(pages)] if asynchronous else list(next(pages))
    assert len(first) == 1
    before = pager.get_response_headers()
    activity_id = before[HttpHeaders.ActivityId]
    charge = before[HttpHeaders.RequestCharge]
    assert activity_id and float(charge) > 0

    # Replace the shared headers before asking the page iterator for its checkpoint.
    with pytest.raises(CosmosResourceNotFoundError) as caught:
        await result(orders.read_item("missing", partition_key="customer"))
    failed_id = caught.value.headers[HttpHeaders.ActivityId]
    assert failed_id and failed_id != activity_id
    assert orders.client_connection.last_response_headers[HttpHeaders.ActivityId] == failed_id

    token = pages.continuation_token
    assert token
    after = pager.get_response_headers()
    assert after[HttpHeaders.ActivityId] == activity_id
    assert after[HttpHeaders.RequestCharge] == charge
    assert after[HttpHeaders.Continuation] == token
    assert orders.client_connection.last_response_headers[HttpHeaders.ActivityId] == failed_id

    resumed = make_pager(token)
    remaining = [row async for row in resumed] if asynchronous else list(resumed)
    rows = first + remaining
    if feed == "change-feed":
        rows = [row["current"] for row in rows]
    assert sorted(row["id"] for row in rows) == ["1", "2", "3"]


@pytest.mark.cosmosEmulator
@pytest.mark.asyncio
@pytest.mark.parametrize("asynchronous", [False, True], ids=["sync", "async"])
async def test_change_feed_rejects_checkpoint_from_another_container(containers, asynchronous):
    _, create = containers
    orders = create()
    other = create(name="other")
    await result(orders.create_item({"id": "first", "pk": "a"}))
    rows, token = await poll(orders, start_time="Beginning")
    assert [row["current"]["id"] for row in rows] == ["first"]

    for pages in (
        other.query_items_change_feed(continuation=token).by_page(),
        other.query_items_change_feed().by_page(token),
    ):
        with pytest.raises(CosmosHttpResponseError, match="different container") as caught:
            if asynchronous:
                await pages.__anext__()
            else:
                next(pages)
        assert caught.value.status_code == 400

    await result(orders.create_item({"id": "second", "pk": "a"}))
    resumed, _ = await poll(orders, continuation=token)
    assert [row["current"]["id"] for row in resumed] == ["second"]


@pytest.mark.cosmosEmulator
@pytest.mark.asyncio
@pytest.mark.parametrize("asynchronous", [False, True], ids=["sync", "async"])
async def test_query_items_change_feed_none_options(containers, asynchronous):
    _, create = containers
    container = create()
    for key in (None, "other"):
        await result(container.create_item({"id": str(key), "pk": key}))
    rows, _ = await poll(container, max_item_count=None, start_time="Beginning", partition_key=None,
                         priority=None, mode=None)
    assert [row["current"]["pk"] for row in rows] == [None]


@pytest.mark.cosmosAADLong
@pytest.mark.cosmosEmulator
@pytest.mark.asyncio
@pytest.mark.parametrize("asynchronous", [False, True], ids=["sync", "async"])
async def test_partition_key_version_1_properties(containers, asynchronous):
    _, create = containers
    container = create(PartitionKey(path="/pk", version=1))
    properties = await result(container.read())
    assert properties["partitionKey"]["version"] == 1
    for value in ("one", "two", "three"):
        await result(container.create_item({"id": value, "pk": value}))
        assert await result(container.feed_range_from_partition_key(value))
    rows, _ = await poll(container, start_time="Beginning")
    assert [r["current"]["id"] for r in rows] == ["one", "two", "three"]


@pytest.mark.cosmosAADLong
@pytest.mark.cosmosLong
@pytest.mark.asyncio
@pytest.mark.parametrize("asynchronous", [False, True], ids=["sync", "async"])
async def test_container_recreate_change_feed(containers, asynchronous):
    db, create = containers
    reader = create()
    await result(reader.create_item({"id": "old", "pk": "a"}))
    rows, _ = await poll(reader, start_time="Beginning")
    assert [r["current"]["id"] for r in rows] == ["old"]
    db.delete_container("orders")
    writer = db.create_container("orders", PartitionKey(path="/pk"))
    for key in ("a", "b"):
        writer.create_item({"id": key, "pk": key})
    rows, _ = await poll(reader, start_time="Beginning")
    assert sorted((r["current"]["id"], r["current"]["pk"]) for r in rows) == [("a", "a"), ("b", "b")]


@pytest.mark.cosmosEmulator
@pytest.mark.cosmosAADLong
@pytest.mark.asyncio
@pytest.mark.parametrize("asynchronous", [pytest.param(False, marks=pytest.mark.unittest), True], ids=["sync", "async"])
async def test_query_change_feed_all_versions_and_deletes(containers, asynchronous):
    _, create = containers
    container = create(**({"change_feed_policy": {"retentionDuration": 10}} if TestSettings.is_emulator else {}))
    await check_all_versions_and_deletes(container)


@pytest.mark.cosmosEmulator
@pytest.mark.cosmosSdkFaultInjection
@requires_fault_probes
@pytest.mark.asyncio
@pytest.mark.parametrize("asynchronous", [False, True], ids=["sync", "async"])
async def test_all_versions_and_deletes_after_lost_replies(containers, asynchronous):
    # The service saves the first create and the first delete, but both replies are lost.
    db, create = containers
    orders = create(**({"change_feed_policy": {"retentionDuration": 10}} if TestSettings.is_emulator else {}))
    faults = [rule(orders, operation, error_type="ResponseTimeoutAfterService", hit_limit=1)
              for operation in ("CreateItem", "DeleteItem")]
    client = (create_data_client_async if asynchronous else create_data_client)(fault_rules=faults)
    try:
        if asynchronous:
            await client.__aenter__()
        await check_all_versions_and_deletes(client.get_database_client(db.id).get_container_client(orders.id))
        assert [fault_rule_hit_count(client, fault["id"]) for fault in faults] == [1, 1]
    finally:
        await result(client.close())


@pytest.mark.cosmosEmulator
@pytest.mark.asyncio
@pytest.mark.parametrize("asynchronous", [False, True], ids=["sync", "async"])
async def test_create_order_keeps_a_real_conflict(containers, asynchronous):
    _, create = containers
    orders = create()
    await result(orders.create_item({"id": "doc0", "pk": "pk0"}))
    with pytest.raises(CosmosResourceExistsError):
        await create_order(orders, {"id": "doc0", "pk": "pk0"})


@pytest.mark.cosmosEmulator
@pytest.mark.cosmosAADLong
@pytest.mark.asyncio
@pytest.mark.parametrize("asynchronous", [pytest.param(False, marks=pytest.mark.unittest), True], ids=["sync", "async"])
async def test_query_change_feed_all_versions_and_deletes_errors(containers, asynchronous):
    _, create = containers
    container = create()
    for options in ({"mode": "invalid"}, {"start_time": "invalid"},
                    {"partition_key_range_id": "0", "mode": "AllVersionsAndDeletes"},
                    {"is_start_from_beginning": True, "mode": "AllVersionsAndDeletes"},
                    {"is_start_from_beginning": True, "start_time": "Now"},
                    {"start_time": "Beginning", "mode": "AllVersionsAndDeletes"}):
        with pytest.raises(ValueError):
            container.query_items_change_feed(**options)
    with pytest.raises(TypeError, match="start_time"):
        container.query_items_change_feed(start_time=1.2)
    with pytest.raises(TypeError):
        container.query_items_change_feed(is_start_from_beginning="Now")
    with pytest.raises(TypeError):
        container.query_items_change_feed("0", False, "token", 10)

    # A saved checkpoint in an older format, without a mode, is rejected with a
    # message that asks for a token returned by query_items_change_feed.
    bounds = {"isMaxInclusive": False, "isMinInclusive": True, "min": "", "max": "FF"}
    split = "1FFFFFFFFFFFFFFFFFFFFFFFFFFFFFFF"
    saved = {
        "containerRid": "",
        "startFrom": {"Type": "Now"},
        "continuation": {
            "Range": bounds,
            "continuation": [
                {"range": dict(bounds, max=split), "token": '"1"'},
                {"range": dict(bounds, min=split), "token": '"1"'},
            ],
            "rid": "ksMfAMrReEg=",
            "v": "v2",
        },
    }
    token = base64.b64encode(json.dumps(saved).encode()).decode()
    with pytest.raises(ValueError, match="Use a token returned by the change feed"):
        await poll(container, continuation=token)


@pytest.mark.cosmosQuery
@pytest.mark.cosmosCircuitBreaker
@pytest.mark.cosmosAADCircuitBreaker
@pytest.mark.asyncio
@pytest.mark.parametrize("asynchronous", [False, True], ids=["sync", "async"])
async def test_query_change_feed_with_multi_partition(containers, asynchronous):
    db, create = containers
    container = create(offer_throughput=11000)
    await wait_for_container_aad_async(db.id, container.id, multi_partition_change_feed=True)
    for i, key in enumerate(("pk", "pk2", "pk3", "pk4"), 1):
        await result(container.create_item({"id": f"doc{i}", "pk": key}))
    rows, token = await poll(container, start_time="Beginning")
    assert sorted(row["current"]["id"] for row in rows) == ["doc1", "doc2", "doc3", "doc4"]
    await result(container.create_item({"id": "doc5", "pk": "pk2"}))
    rows, _ = await poll(container, continuation=token)
    assert [row["current"]["id"] for row in rows] == ["doc5"]


@pytest.mark.cosmosQuery
@pytest.mark.cosmosCircuitBreaker
@pytest.mark.cosmosAADQuery
@pytest.mark.asyncio
@pytest.mark.parametrize("asynchronous", [False, True], ids=["sync", "async"])
async def test_query_change_feed_with_pk(containers, asynchronous):
    _, create = containers
    container = create(offer_throughput=TestSettings.THROUGHPUT_FOR_2_PARTITIONS)
    rows, start = await poll(container, partition_key="pk", start_time="Beginning")
    assert rows == []
    await result(container.create_item({"id": "doc1", "pk": "pk"}))
    rows, saved = await poll(container, partition_key="pk", continuation=start)
    assert [r["current"]["id"] for r in rows] == ["doc1"]
    assert saved != start
    for doc, key in (("doc2", "pk"), ("doc3", "pk"), ("outside", "other")):
        await result(container.create_item({"id": doc, "pk": key}))
    for size in (1, 100):
        rows, end = await poll(container, partition_key="pk", continuation=saved, max_item_count=size)
        assert [r["current"]["id"] for r in rows] == ["doc2", "doc3"]
        rows, _ = await poll(container, partition_key="pk", continuation=end)
        assert rows == []
    rows, _ = await poll(container, partition_key="pk", start_time="Beginning")
    assert [r["current"]["id"] for r in rows] == ["doc1", "doc2", "doc3"]


@pytest.mark.cosmosEmulator
@pytest.mark.asyncio
@pytest.mark.parametrize("asynchronous", [False, True], ids=["sync", "async"])
async def test_pkrange_in_change_feed(containers, asynchronous):
    _, create = containers
    container = create()
    for key in ("first", "other"):
        await result(container.create_item({"id": key, "pk": key}))
    scoped, _ = await poll(container, start_time="Beginning", partition_key="first")
    whole, _ = await poll(container, start_time="Beginning")
    assert [r["current"]["id"] for r in scoped] == ["first"]
    assert sorted(r["current"]["id"] for r in whole) == ["first", "other"]


@pytest.mark.cosmosEmulator
@pytest.mark.cosmosAADQuery
@pytest.mark.asyncio
@pytest.mark.parametrize("asynchronous", [False, True], ids=["sync", "async"])
async def test_change_feed_read_timeout_replacement(containers, asynchronous):
    _, create = containers
    container = create()
    with pytest.raises(TypeError, match="read_timeout"):
        container.query_items_change_feed(read_timeout=19)
    await result(container.create_item({"id": "one", "pk": "first"}))
    rows, _ = await poll(container, start_time="Beginning", timeout=19)
    assert [r["current"]["id"] for r in rows] == ["one"]


@pytest.mark.cosmosCircuitBreaker
@pytest.mark.cosmosMultiRegion
@pytest.mark.cosmosAADCircuitBreaker
@pytest.mark.asyncio
@pytest.mark.parametrize("test_data", read_item_test_data())
@pytest.mark.parametrize("asynchronous", [False, True], ids=["sync", "async"])
async def test_query_items_change_feed_excluded_locations(regional_container, test_data, asynchronous):
    preferred, client_excluded, per_call, expected = test_data
    client = (create_data_client_async if asynchronous else create_data_client)(
        preferred_locations=preferred, excluded_locations=client_excluded
    )
    try:
        if asynchronous:
            await client.__aenter__()
        database, name = regional_container
        container = client.get_database_client(database).get_container_client(name)
        # A complete key keeps the region check independent of multi-partition polling.
        options = {} if per_call is None else {"excluded_locations": per_call}
        method = "fetch_page_with_cursor_async" if asynchronous else "fetch_page_with_cursor"
        with record_item_regions(method) as regions:
            rows, _ = await poll(container, partition_key=["value1", "value2"], start_time="Beginning", **options)
        assert [r["current"]["id"] for r in rows] == ["doc1"]
        assert_regions(regions, expected)
    finally:
        await result(client.close())
