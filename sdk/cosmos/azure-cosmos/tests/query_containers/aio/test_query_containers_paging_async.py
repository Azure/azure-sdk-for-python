# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for
# license information.
# -------------------------------------------------------------------------
# Rust behavior test
"""Live async ``query_containers`` paging and continuation behavior on the Rust backend."""
from __future__ import annotations

import os
import uuid
from unittest.mock import patch

import pytest

from azure.cosmos import CosmosClient as SyncCosmosClient, exceptions
from azure.cosmos.aio import CosmosClient
from azure.cosmos.partition_key import PartitionKey
from common._rust_checks import assert_live_page_headers, run_on_rust_async

pytestmark = [pytest.mark.asyncio, pytest.mark.cosmosEmulator]

CONTAINER_COUNT = 3


@pytest.fixture(scope="module")
def database_with_containers():
    client = SyncCosmosClient(os.environ["ACCOUNT_HOST"], os.environ["ACCOUNT_KEY"], _backend="rust")
    name = "rust_query_containers_a_paging_" + uuid.uuid4().hex[:8]
    container_ids = []
    try:
        database = client.create_database(id=name)
        for index in range(CONTAINER_COUNT):
            container_id = "c{}".format(index)
            database.create_container(id=container_id, partition_key=PartitionKey(path="/pk", kind="Hash"))
            container_ids.append(container_id)
        yield name, container_ids
    finally:
        try:
            client.delete_database(name)
        except exceptions.CosmosResourceNotFoundError:
            pass
        finally:
            client.close()


@pytest.mark.parametrize("form", ["parameters", "dictionary"])
async def test_parameters_changed_before_iteration_async_rust(database_with_containers, form):
    """The service receives the edited parameter, not its value when the pager was created."""
    database_id, container_ids = database_with_containers
    async with CosmosClient(os.environ["ACCOUNT_HOST"], os.environ["ACCOUNT_KEY"], _backend="rust") as client:
        database = client.get_database_client(database_id)
        parameters = [{"name": "@id", "value": container_ids[0]}]
        sql = "SELECT * FROM c WHERE c.id = @id"
        query = {"query": sql, "parameters": parameters} if form == "dictionary" else sql
        kwargs = {"parameters": parameters} if form == "parameters" else {}

        async def target():
            containers = database.query_containers(query, **kwargs)
            parameters[0]["value"] = container_ids[1]
            return [container async for container in containers]

        rows = await run_on_rust_async(client, target)
        assert [container["id"] for container in rows] == [container_ids[1]]


async def test_one_container_per_page_resumes_from_continuation_token_async_rust(database_with_containers):
    """A parameterized query pages one container at a time and resumes from a token with no overlap or loss."""
    database_id, container_ids = database_with_containers
    async with CosmosClient(os.environ["ACCOUNT_HOST"], os.environ["ACCOUNT_KEY"], _backend="rust") as client:
        database = client.get_database_client(database_id)
        query = "SELECT * FROM c WHERE c.id != @excluded"
        options = {"parameters": [{"name": "@excluded", "value": "not_here"}], "max_item_count": 1}
        page_headers = []

        async def target():
            adapter = client._adapter
            with patch.object(adapter, "execute_pages", wraps=adapter.execute_pages) as fetch:
                pages = database.query_containers(
                    query, response_hook=lambda headers, _results: page_headers.append(dict(headers)), **options
                ).by_page()
                first = [item async for item in await pages.__anext__()]
                token = pages.continuation_token
                remaining_pages = [[item async for item in page] async for page in pages]
            assert len(page_headers) == fetch.call_count >= CONTAINER_COUNT
            assert_live_page_headers(page_headers)
            replay = [
                item
                async for page in database.query_containers(query, **options).by_page(continuation_token=token)
                async for item in page
            ]
            return first, token, remaining_pages, replay

        first, token, remaining_pages, replay = await run_on_rust_async(client, target)
    assert len(first) == 1 and token
    assert len(remaining_pages) == CONTAINER_COUNT - 1
    assert all(len(page) == 1 for page in remaining_pages)
    assert replay == [item for page in remaining_pages for item in page]
    assert not {item["id"] for item in first}.intersection(item["id"] for item in replay)
    assert sorted(item["id"] for item in first + replay) == sorted(container_ids)
