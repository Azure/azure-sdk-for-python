# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Check that read_items accepts None for every optional keyword argument."""

import uuid

import pytest

from azure.cosmos import PartitionKey
from config.clients import create_data_client, create_data_client_async
from read_items.test_fault_recovery import (  # pylint: disable=unused-import
    owned_data_database,
    owned_database,
)


@pytest.mark.cosmosEmulator
@pytest.mark.asyncio
@pytest.mark.parametrize("asynchronous", [False, True], ids=["sync", "async"])
async def test_container_read_items_none_options(
    owned_database, owned_data_database, asynchronous
):
    owned = owned_database.create_container(
        "none-options-" + uuid.uuid4().hex, partition_key=PartitionKey(path="/pk")
    )
    try:
        item = {"id": str(uuid.uuid4()), "pk": "pk-value", "value": 42}
        owned_data_database.get_container_client(owned.id).create_item(item)
        options = dict(
            read_consistency_strategy=None,
            session_token=None,
            initial_headers=None,
            excluded_locations=None,
            priority=None,
            throughput_bucket=None,
        )
        if asynchronous:
            async with create_data_client_async() as client:
                container = client.get_database_client(
                    owned_database.id
                ).get_container_client(owned.id)
                results = await container.read_items(
                    [(item["id"], item["pk"])], **options
                )
        else:
            with create_data_client() as client:
                container = client.get_database_client(
                    owned_database.id
                ).get_container_client(owned.id)
                results = container.read_items([(item["id"], item["pk"])], **options)
        assert any(r["id"] == item["id"] for r in results)
    finally:
        owned_database.delete_container(owned.id)
