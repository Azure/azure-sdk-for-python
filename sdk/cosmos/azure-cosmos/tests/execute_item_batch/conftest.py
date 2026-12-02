# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.

import uuid
from contextlib import AsyncExitStack
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
import pytest_asyncio

from azure.cosmos import PartitionKey, _rust, exceptions
from common.throughput_fixtures import owned_database
from config import clients, resources, settings
from execute_item_batch._helpers import invoke


@pytest.fixture(scope="module")
def batch_database():
    with clients.create_setup_client(timeout=30) as client:
        with owned_database(client, settings.unique_database_id("batch")) as database:
            yield database


@pytest.fixture
def observer(batch_database):
    identifier = "orders_" + uuid.uuid4().hex
    owned = True
    try:
        try:
            container = resources.create_owned_container(
                batch_database, id=identifier, partition_key=PartitionKey("/pk")
            )
        except exceptions.CosmosResourceExistsError:
            owned = False
            raise
        yield container
    finally:
        if owned:
            try:
                resources.retry_control_plane(batch_database.delete_container, identifier)
            except exceptions.CosmosResourceNotFoundError:
                pass


@pytest.fixture(params=[False, True], ids=["sync", "async"])
def asynchronous(request):
    return request.param


@pytest_asyncio.fixture
async def fault_client(asynchronous, batch_database, observer, monkeypatch):
    async with AsyncExitStack() as stack:
        async def make(rules=(), **kwargs):
            factory = clients.create_data_client_async if asynchronous else clients.create_data_client
            if rules:
                kwargs["_fault_injection_rules"] = rules
                kwargs["retry_throttle_total"] = 0
            client = factory(_backend="rust", consistency_level="Session", timeout=30, **kwargs)
            if asynchronous:
                await stack.enter_async_context(client)
            else:
                stack.enter_context(client)
            handle = await invoke(client._adapter._ensure_driver_handle)
            container = client.get_database_client(batch_database.id).get_container_client(observer.id)
            name = "execute_item_batch_async" if asynchronous else "execute_item_batch"
            native = Mock(wraps=getattr(_rust, name))
            monkeypatch.setattr(_rust, name, native)
            connection = getattr(client, "client_connection", None)
            if hasattr(connection, "Batch"):
                monkeypatch.setattr(connection, "Batch", Mock(side_effect=AssertionError("Rust batch called legacy Batch")))
            return SimpleNamespace(client=client, container=container, handle=handle, native=native)

        yield make
