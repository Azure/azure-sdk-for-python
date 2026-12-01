# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Public change-feed scenarios on the configured Rust data client."""

import inspect
from collections import Counter
from dataclasses import replace

import pytest
import pytest_asyncio

from azure.cosmos import PartitionKey, _telemetry
from azure.cosmos.exceptions import CosmosHttpResponseError
from azure.cosmos.partition_key import _get_partition_key_from_partition_key_definition
from common.change_feed_samples import load_change_feed_sample
from config.clients import create_data_client, create_data_client_async, create_setup_client
from config.settings import TestSettings, unique_database_id
from query_items.sync.test_excluded_locations import read_item_test_data
from read_all_items.test_excluded_locations import assert_serving_regions, regional_container


async def result(value):
    return await value if inspect.isawaitable(value) else value


@pytest_asyncio.fixture
async def containers(asynchronous):
    with create_setup_client(_backend="rust") as setup:
        db = setup.create_database(unique_database_id("change-feed-public"))
        try:
            data = (create_data_client_async if asynchronous else create_data_client)(_backend="rust")
            try:
                if asynchronous:
                    await data.__aenter__()

                def create(partition_key=None, **options):
                    db.create_container("orders", partition_key or PartitionKey(path="/pk"), **options)
                    return data.get_database_client(db.id).get_container_client("orders")

                yield db, create
            finally:
                await result(data.close())
        finally:
            setup.delete_database(db.id)


async def poll(container, **kwargs):
    pages = container.query_items_change_feed(**kwargs).by_page()
    if hasattr(pages, "__aiter__"):
        rows = [row async for page in pages async for row in page]
    else:
        rows = [row for page in pages for row in page]
    assert pages.continuation_token
    return rows, pages.continuation_token


@pytest.mark.cosmosEmulator
@pytest.mark.cosmosAADLong
@pytest.mark.asyncio
@pytest.mark.parametrize("asynchronous", [False, True], ids=["sync", "async"])
async def test_feed_range_sample_resumes_after_empty_page_rust(containers, asynchronous, monkeypatch, capsys):
    # Source: (new) The shipped feed-range sample resumes with the page bookmark, not the service ETag.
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
async def test_query_items_change_feed_none_options_rust(containers, asynchronous):
    # Source: tests/test_none_options.py::TestNoneOptions.test_query_items_change_feed_none_options
    # Source: tests/test_none_options_async.py::TestNoneOptionsAsync.test_query_items_change_feed_none_options_async
    _, create = containers
    container = create()
    for key in (None, "other"):
        await result(container.create_item({"id": str(key), "pk": key}))
    rows, _ = await poll(container, max_item_count=None, start_time="Beginning", partition_key=None,
                         priority=None, mode=None, response_hook=None)
    assert [row["pk"] for row in rows] == [None]


@pytest.mark.cosmosAADLong
@pytest.mark.cosmosEmulator
@pytest.mark.asyncio
@pytest.mark.parametrize("asynchronous", [False, True], ids=["sync", "async"])
async def test_partition_key_version_1_properties_rust(containers, asynchronous):
    # Source: tests/test_changefeed_partition_key_variation.py::TestChangeFeedPKVariation.test_partition_key_version_1_properties
    # Source: tests/test_changefeed_partition_key_variation_async.py::TestChangeFeedPKVariationAsync.test_partition_key_version_1_properties_async
    _, create = containers
    container = create(PartitionKey(path="/pk", version=1))
    properties = await result(container.read())
    definition = dict(properties["partitionKey"])
    definition.pop("version", None)
    key = _get_partition_key_from_partition_key_definition(definition)
    assert key.kind == "Hash" and key.version == 1
    for value in ("one", "two", "three"):
        await result(container.create_item({"id": value, "pk": value}))
        assert await result(container.feed_range_from_partition_key(value))
    rows, _ = await poll(container, start_time="Beginning")
    assert [r["id"] for r in rows] == ["one", "two", "three"]


@pytest.mark.cosmosAADLong
@pytest.mark.cosmosLong
@pytest.mark.asyncio
@pytest.mark.parametrize("asynchronous", [False, True], ids=["sync", "async"])
async def test_container_recreate_change_feed_rust(containers, asynchronous):
    # Source: tests/test_container_properties_cache.py::TestContainerPropertiesCache.test_container_recreate_change_feed
    # Source: tests/test_container_properties_cache_async.py::TestContainerPropertiesCache.test_container_recreate_change_feed
    db, create = containers
    reader = create()
    await result(reader.create_item({"id": "old", "pk": "a"}))
    rows, _ = await poll(reader, start_time="Beginning")
    assert [r["id"] for r in rows] == ["old"]
    db.delete_container("orders")
    writer = db.create_container("orders", PartitionKey(path="/pk"))
    for key in ("a", "b"):
        writer.create_item({"id": key, "pk": key})
    rows, _ = await poll(reader, start_time="Beginning")
    assert sorted((r["id"], r["pk"]) for r in rows) == [("a", "a"), ("b", "b")]


@pytest.mark.cosmosEmulator
@pytest.mark.cosmosAADLong
@pytest.mark.asyncio
@pytest.mark.parametrize("asynchronous", [pytest.param(False, marks=pytest.mark.unittest), True], ids=["sync", "async"])
async def test_query_change_feed_all_versions_and_deletes_rust(containers, asynchronous):
    # Source: tests/test_change_feed_all_versions.py::TestChangeAllVersionsFeed.test_query_change_feed_all_versions_and_deletes
    # Source: tests/test_change_feed_all_versions_async.py::TestAllVersionsChangeFeedAsync.test_query_change_feed_all_versions_and_deletes_async
    _, create = containers
    container = create(**({"change_feed_policy": {"retentionDuration": 10}} if TestSettings.is_emulator else {}))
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
        await result(container.create_item(item))
    creates, after_create = await poll(container, continuation=start)
    expected = sorted(i["id"] for i in items)
    assert sorted((r["metadata"]["operationType"], r["current"]["id"]) for r in creates) == [
        ("create", item_id) for item_id in expected
    ]
    scoped_rows, _ = await poll(container, continuation=scoped)
    assert [r["current"]["id"] for r in scoped_rows] == ["doc1"]
    for item in items:
        await result(container.delete_item(item["id"], partition_key=item["pk"]))
    deletes, _ = await poll(container, continuation=after_create)
    assert sorted((r["metadata"]["operationType"], r["metadata"].get("id") or r["previous"]["id"])
                  for r in deletes) == [("delete", item_id) for item_id in expected]
    replay, _ = await poll(container, continuation=start)
    assert Counter((r["metadata"]["operationType"], r["current"].get("id") or r["metadata"].get("id")
                    or r["previous"]["id"]) for r in replay) == Counter(
        (op, item_id) for op in ("create", "delete") for item_id in expected
    )


@pytest.mark.cosmosEmulator
@pytest.mark.cosmosAADLong
@pytest.mark.asyncio
@pytest.mark.parametrize("asynchronous", [pytest.param(False, marks=pytest.mark.unittest), True], ids=["sync", "async"])
async def test_query_change_feed_all_versions_and_deletes_errors_rust(containers, asynchronous):
    # Source: tests/test_change_feed_all_versions.py::TestChangeAllVersionsFeed.test_query_change_feed_all_versions_and_deletes_errors
    # Source: tests/test_change_feed_all_versions_async.py::TestAllVersionsChangeFeedAsync.test_query_change_feed_all_versions_and_deletes_errors_async
    _, create = containers
    container = create()
    for options in ({"mode": "invalid"}, {"start_time": 1.2}, {"start_time": "invalid"},
                    {"partition_key_range_id": "0", "mode": "AllVersionsAndDeletes"},
                    {"is_start_from_beginning": True, "mode": "AllVersionsAndDeletes"},
                    {"is_start_from_beginning": True, "start_time": "Now"},
                    {"start_time": "Beginning", "mode": "AllVersionsAndDeletes"}):
        with pytest.raises(ValueError):
            container.query_items_change_feed(**options)
    with pytest.raises(TypeError):
        container.query_items_change_feed(is_start_from_beginning="Now")
    with pytest.raises(TypeError):
        container.query_items_change_feed("0", False, "token", 10)


@pytest.mark.cosmosQuery
@pytest.mark.cosmosCircuitBreaker
@pytest.mark.cosmosAADCircuitBreaker
@pytest.mark.asyncio
@pytest.mark.parametrize("asynchronous", [pytest.param(False, marks=pytest.mark.unittest), True], ids=["sync", "async"])
@pytest.mark.skip(reason="driver-gap: gap 21, a whole-container poll cannot cover multiple physical partitions.")
async def test_query_change_feed_with_multi_partition_rust(containers, asynchronous):
    # Source: tests/test_change_feed.py::TestChangeFeed.test_query_change_feed_with_multi_partition
    # Source: tests/test_change_feed_async.py::TestChangeFeedAsync.test_query_change_feed_with_multi_partition_async
    _, create = containers
    container = create(offer_throughput=11000)
    for i in range(4):
        await result(container.create_item({"id": str(i), "pk": f"pk{i}"}))
    rows, _ = await poll(container, start_time="Beginning")
    assert sorted(row["id"] for row in rows) == ["0", "1", "2", "3"]


@pytest.mark.cosmosQuery
@pytest.mark.cosmosCircuitBreaker
@pytest.mark.cosmosAADQuery
@pytest.mark.asyncio
@pytest.mark.parametrize("asynchronous", [False, True], ids=["sync", "async"])
async def test_query_change_feed_with_pk_rust(containers, asynchronous):
    # Source: tests/test_query_cross_partition.py::TestCrossPartitionQuery.test_query_change_feed_with_pk
    # Source: tests/test_query_cross_partition_async.py::TestQueryCrossPartitionAsync.test_query_change_feed_with_pk_async
    _, create = containers
    container = create(offer_throughput=TestSettings.THROUGHPUT_FOR_2_PARTITIONS)
    rows, start = await poll(container, partition_key="pk", start_time="Beginning")
    assert rows == []
    await result(container.create_item({"id": "doc1", "pk": "pk"}))
    rows, saved = await poll(container, continuation=start)
    assert [r["id"] for r in rows] == ["doc1"]
    assert saved != start
    for doc, key in (("doc2", "pk"), ("doc3", "pk"), ("outside", "other")):
        await result(container.create_item({"id": doc, "pk": key}))
    for size in (1, 100):
        rows, end = await poll(container, continuation=saved, max_item_count=size)
        assert [r["id"] for r in rows] == ["doc2", "doc3"]
        rows, _ = await poll(container, continuation=end)
        assert rows == []
    rows, _ = await poll(container, partition_key="pk", start_time="Beginning")
    assert [r["id"] for r in rows] == ["doc1", "doc2", "doc3"]


@pytest.mark.cosmosEmulator
@pytest.mark.asyncio
@pytest.mark.parametrize("asynchronous", [False, True], ids=["sync", "async"])
async def test_pkrange_in_change_feed_rust(containers, asynchronous):
    # Source: tests/test_shared_cache_integration.py::TestSharedCacheIntegration.test_pkrange_in_change_feed
    # Source: tests/test_shared_cache_integration_async.py::TestSharedCacheIntegrationAsync.test_pkrange_in_change_feed_async
    _, create = containers
    container = create()
    for key in ("first", "other"):
        await result(container.create_item({"id": key, "pk": key}))
    scoped, _ = await poll(container, start_time="Beginning", partition_key="first")
    whole, _ = await poll(container, start_time="Beginning")
    assert [r["id"] for r in scoped] == ["first"]
    assert sorted(r["id"] for r in whole) == ["first", "other"]


@pytest.mark.cosmosEmulator
@pytest.mark.cosmosAADQuery
@pytest.mark.asyncio
@pytest.mark.parametrize("asynchronous", [False, True], ids=["sync", "async"])
async def test_change_feed_read_timeout_replacement_rust(containers, asynchronous):
    # Source: tests/test_read_timeout_propagation.py::TestReadTimeoutPropagation.test_per_call_read_timeout_propagates_to_change_feed
    # Source: tests/test_read_timeout_propagation_async.py::TestReadTimeoutPropagationAsync.test_per_call_read_timeout_propagates_to_change_feed_async
    _, create = containers
    container = create()
    with pytest.raises(TypeError, match="read_timeout"):
        container.query_items_change_feed(read_timeout=19)
    await result(container.create_item({"id": "one", "pk": "first"}))
    rows, _ = await poll(container, start_time="Beginning", timeout=19)
    assert [r["id"] for r in rows] == ["one"]


@pytest.mark.cosmosCircuitBreaker
@pytest.mark.cosmosMultiRegion
@pytest.mark.cosmosAADCircuitBreaker
@pytest.mark.asyncio
@pytest.mark.parametrize("test_data", read_item_test_data())
@pytest.mark.parametrize("asynchronous", [False, True], ids=["sync", "async"])
async def test_query_items_change_feed_excluded_locations_rust(regional_container, test_data, asynchronous):
    # Source: tests/test_excluded_locations.py::TestExcludedLocations.test_query_items_change_feed
    # Source: tests/test_excluded_locations_async.py::TestExcludedLocationsAsync.test_query_items_change_feed_async
    preferred, client_excluded, per_call, expected = test_data
    client = (create_data_client_async if asynchronous else create_data_client)(
        _backend="rust", preferred_locations=preferred, excluded_locations=client_excluded
    )
    try:
        if asynchronous:
            await client.__aenter__()
        database, name = regional_container
        container = client.get_database_client(database).get_container_client(name)
        completions = []
        container._client_context = replace(container._client_context, telemetry_handlers=(
            _telemetry.CompletionHandler(completions.append, collect_attempts=True),
        ))
        # A complete key keeps the region check independent of multi-partition polling (gap 21).
        options = {} if per_call is None else {"excluded_locations": per_call}
        rows, _ = await poll(container, partition_key=["value1", "value2"], start_time="Beginning", **options)
        assert [r["id"] for r in rows] == ["doc1"]
        assert_serving_regions(completions, expected)
    finally:
        await result(client.close())
