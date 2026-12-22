# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Check that feed ranges and point reads distinguish missing, null and ordinary keys."""

import pytest
import pytest_asyncio

from azure.cosmos import PartitionKey
from azure.cosmos.partition_key import NonePartitionKeyValue, NullPartitionKeyValue, _Empty, _Undefined
from config.clients import create_setup_client, create_setup_client_async
from config.settings import unique_database_id

pytestmark = [pytest.mark.cosmosEmulator, pytest.mark.asyncio]


@pytest_asyncio.fixture(params=[False, True], ids=["sync", "async"])
async def database(request):
    with create_setup_client() as setup:
        db = setup.create_database(unique_database_id("partition-key-values"))
        try:
            if request.param:
                async with create_setup_client_async() as client:
                    yield client.get_database_client(db.id), True
            else:
                yield db, False
        finally:
            setup.delete_database(db.id)


@pytest.mark.parametrize("definition", [
    pytest.param(PartitionKey("/pk", version=1), id="hash-v1"),
    pytest.param(PartitionKey("/pk", version=2), id="hash-v2"),
    pytest.param(PartitionKey(["/pk", "/region"], kind="MultiHash"), id="hierarchical"),
])
async def test_partition_key_values(database, definition):
    db, asynchronous = database

    async def result(value):
        return await value if asynchronous else value

    container = await result(db.create_container("orders", partition_key=definition))
    hierarchical = definition.kind == "MultiHash"
    base = {"id": "order"}
    if hierarchical:
        base["region"] = "west"

    async def check_key(value, label, region="west"):
        key = [value, region] if hierarchical else value
        row = await result(container.read_item("order", partition_key=key))
        assert row["label"] == label
        feed_range = await result(container.feed_range_from_partition_key(key))
        rows = container.query_items("SELECT VALUE c.label FROM c", feed_range=feed_range)
        labels = [item async for item in rows] if asynchronous else list(rows)
        assert labels == [label]
        return feed_range

    # Only the partition key distinguishes these items with the same id.
    await result(container.create_item({**base, "label": "missing"}))
    await result(container.create_item({**base, "pk": None, "label": "null"}))
    if hierarchical:
        await result(container.create_item({**base, "region": "east", "label": "missing-east"}))
        await result(container.create_item({**base, "region": "east", "pk": None, "label": "null-east"}))
        await check_key(NonePartitionKeyValue, "missing-east", "east")
        await check_key(None, "null-east", "east")

    missing = await check_key(NonePartitionKeyValue, "missing")
    assert await check_key({}, "missing") == missing
    assert await check_key(_Undefined(), "missing") == missing
    null = await check_key(None, "null")
    assert await check_key(NullPartitionKeyValue, "null") == null
    assert missing != null

    ranges = [missing, null]
    for value in (True, False, 0, 1, -1, 3.5, "", "a", "x" * 150):
        await result(container.create_item({**base, "pk": value, "label": repr(value)}))
        interval = await check_key(value, repr(value))
        assert interval not in ranges
        ranges.append(interval)

    empty = await result(container.feed_range_from_partition_key(_Empty()))
    assert empty == {"Range": {"min": "", "max": "00", "isMinInclusive": True, "isMaxInclusive": False}}
    assert empty not in ranges
    if hierarchical:
        assert await check_key(_Empty(), "null") == null
