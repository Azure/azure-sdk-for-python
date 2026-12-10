# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.

from contextlib import AsyncExitStack
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
import pytest_asyncio

from azure.cosmos import _rust
from common.throughput_fixtures import owned_database
from config import clients, settings
from execute_item_batch._helpers import invoke


@pytest.fixture(scope="module")
def batch_database():
    with clients.create_setup_client(timeout=30) as client:
        with owned_database(client, settings.unique_database_id("batch")) as database:
            yield database


@pytest.fixture(scope="module")
def observer():
    # Like legacy test_excluded_locations.py, use a /pk container created at session start.
    # In the AAD circuit-breaker lane, conftest already waits for AAD reads on it in every read region.
    with clients.create_setup_client(timeout=30) as client:
        yield client.get_database_client(settings.TestSettings.TEST_DATABASE_ID).get_container_client(
            settings.TestSettings.TEST_SINGLE_PARTITION_CONTAINER_ID
        )


@pytest.fixture(params=[False, True], ids=["sync", "async"])
def asynchronous(request):
    return request.param


@pytest_asyncio.fixture
async def fault_client(asynchronous, observer, monkeypatch):
    async with AsyncExitStack() as stack:
        async def make(rules=(), **kwargs):
            factory = clients.create_data_client_async if asynchronous else clients.create_data_client
            if rules:
                kwargs["_fault_injection_rules"] = rules
                kwargs["retry_throttle_total"] = 0
            client = factory(read_consistency_strategy="Session", timeout=30, **kwargs)
            if asynchronous:
                await stack.enter_async_context(client)
            else:
                stack.enter_context(client)
            handle = await invoke(client._adapter._ensure_driver_handle)
            container = client.get_database_client(settings.TestSettings.TEST_DATABASE_ID).get_container_client(
                observer.id
            )
            name = "execute_item_batch_async" if asynchronous else "execute_item_batch"
            native = Mock(wraps=getattr(_rust, name))
            monkeypatch.setattr(_rust, name, native)
            connection = getattr(client, "_response_state", None)
            if hasattr(connection, "Batch"):
                monkeypatch.setattr(connection, "Batch", Mock(side_effect=AssertionError("Rust batch called legacy Batch")))
            return SimpleNamespace(client=client, container=container, handle=handle, native=native)

        yield make
