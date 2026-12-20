# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Check that query_items sends the throughput bucket with every page request."""

import uuid

import pytest

from azure.cosmos import PartitionKey, _rust
from config.clients import create_data_client, create_data_client_async
from read_items.test_fault_recovery import (
    owned_database,
)  # pylint: disable=unused-import


@pytest.mark.cosmosEmulator
@pytest.mark.cosmosAADLong
@pytest.mark.asyncio
@pytest.mark.parametrize("asynchronous", [False, True], ids=["sync", "async"])
async def test_query_throughput_bucket_on_every_fetch(
    owned_database, monkeypatch, asynchronous
):
    owned = owned_database.create_container(
        "query-bucket-" + uuid.uuid4().hex, partition_key=PartitionKey(path="/pk")
    )
    client = None
    try:
        expected = set()
        for _ in range(10):
            item_id = str(uuid.uuid4())
            expected.add(item_id)
            owned.create_item({"id": item_id, "pk": "mypk"})
        # Read through the data client (Microsoft Entra ID when configured).
        client = (create_data_client_async if asynchronous else create_data_client)(
            throughput_bucket=2,
        )
        if asynchronous:
            await client.__aenter__()
        container = client.get_database_client(
            owned_database.id
        ).get_container_client(owned.id)
        name = (
            "fetch_page_with_cursor_async" if asynchronous else "fetch_page_with_cursor"
        )
        original = getattr(_rust, name)
        calls = []

        def observed(handle, prepared, *args, **kwargs):
            if prepared.op == "query_items":
                calls.append(prepared)
                assert prepared.settings.throughput_bucket == 3
            return original(handle, prepared, *args, **kwargs)

        monkeypatch.setattr(_rust, name, observed)
        pages = container.query_items("SELECT * FROM c", throughput_bucket=3, max_item_count=3)
        assert not calls
        rows = [row async for row in pages] if asynchronous else list(pages)
        assert len(rows) == 10 and {row["id"] for row in rows} == expected
        assert len(calls) > 1
    finally:
        if client is not None:
            if asynchronous:
                await client.close()
            else:
                client.close()
        owned_database.delete_container(owned.id)
