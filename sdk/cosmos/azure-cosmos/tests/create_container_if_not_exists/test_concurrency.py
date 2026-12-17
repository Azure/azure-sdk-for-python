# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Eight callers run ``create_container_if_not_exists`` for the same new container at the same time.

Each caller's first read is held until all eight have seen "not found", so all eight
try to create the container. One create succeeds and the others read the existing
container. Every caller must get back the same container, with the response headers
of the request that produced it.
"""

import asyncio
from concurrent.futures import ThreadPoolExecutor
from contextvars import ContextVar
from threading import Barrier
from unittest.mock import patch

import pytest

from azure.cosmos import PartitionKey
from azure.cosmos.container import ContainerProxy
from azure.cosmos.aio import ContainerProxy as AsyncContainerProxy
from azure.cosmos.exceptions import CosmosResourceNotFoundError
from config.clients import create_setup_client, create_setup_client_async
from config.settings import unique_database_id


@pytest.mark.cosmosEmulator
@pytest.mark.cosmosLong
@pytest.mark.parametrize("asynchronous", [False, True], ids=["sync", "async"])
def test_concurrent_container_creation_returns_same_resource(asynchronous):
    database_id = unique_database_id("ContainerRace")
    initial_read = ContextVar("initial_read", default=False)

    options = dict(return_properties=True, timeout=30)

    def verify(result):
        container, properties = result
        assert container.id == properties["id"] == "orders"
        assert properties["partitionKey"]["paths"] == ["/pk"]
        headers = properties.get_response_headers()
        assert headers["x-ms-activity-id"]
        assert float(headers["x-ms-request-charge"]) > 0
        return properties["_rid"]

    async def async_steps():
        all_callers_ready = asyncio.Event()
        missing_reads = 0
        original_read = AsyncContainerProxy._read

        async def read_then_wait(container, *args, **kwargs):
            nonlocal missing_reads
            is_initial_read = initial_read.get()
            initial_read.set(False)
            try:
                return await original_read(container, *args, **kwargs)
            except CosmosResourceNotFoundError:
                if is_initial_read:
                    missing_reads += 1
                    if missing_reads == 8:
                        all_callers_ready.set()
                    await asyncio.wait_for(all_callers_ready.wait(), 15)
                raise

        # Creating the database and container needs the account key, even when the tests use Microsoft Entra ID.
        async with create_setup_client_async() as client:
            database = await client.create_database(database_id)
            try:
                async def create():
                    initial_read.set(True)
                    result = await database.create_container_if_not_exists(
                        "orders", PartitionKey(path="/pk"), **options
                    )
                    return verify(result)

                # Hold each caller's first read until all eight have seen "not found".
                with patch.object(AsyncContainerProxy, "_read", read_then_wait):
                    results = await asyncio.gather(*[create() for _ in range(8)], return_exceptions=True)
                assert missing_reads == 8
                assert all(isinstance(result, str) for result in results), results
                assert len(set(results)) == 1
            finally:
                await client.delete_database(database_id)

    if asynchronous:
        asyncio.run(async_steps())
        return

    all_callers_ready = Barrier(8)
    original_read = ContainerProxy._read

    def read_then_wait(container, *args, **kwargs):
        is_initial_read = initial_read.get()
        initial_read.set(False)
        try:
            return original_read(container, *args, **kwargs)
        except CosmosResourceNotFoundError:
            if is_initial_read:
                all_callers_ready.wait(timeout=15)
            raise

    with create_setup_client() as client:
        database = client.create_database(database_id)
        try:
            def create():
                initial_read.set(True)
                result = database.create_container_if_not_exists(
                    "orders", PartitionKey(path="/pk"), **options
                )
                assert not initial_read.get()
                return verify(result)

            # Hold each caller's first read until all eight have seen "not found".
            with patch.object(ContainerProxy, "_read", read_then_wait):
                with ThreadPoolExecutor(max_workers=8) as pool:
                    results = list(pool.map(lambda _: create(), range(8)))
            assert len(set(results)) == 1
        finally:
            client.delete_database(database_id)
