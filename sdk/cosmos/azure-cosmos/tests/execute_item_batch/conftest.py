# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.

from contextlib import AsyncExitStack
from unittest.mock import Mock

import pytest
import pytest_asyncio

from azure.cosmos import _rust
from common.throughput_fixtures import owned_database
from config import clients, settings
from config.diagnostics import _client_handle


@pytest.fixture(scope="module")
def batch_database():
    with clients.create_setup_client(timeout=30) as client:
        with owned_database(client, settings.unique_database_id("batch")) as database:
            yield database


@pytest.fixture(scope="module")
def observer():
    # Use the /pk container created at session start.
    # With Microsoft Entra ID circuit-breaker runs, the session setup already waits until
    # Microsoft Entra ID reads on it succeed in every read region.
    with clients.create_setup_client(timeout=30) as client:
        yield client.get_database_client(settings.TestSettings.TEST_DATABASE_ID).get_container_client(
            settings.TestSettings.TEST_SINGLE_PARTITION_CONTAINER_ID
        )


@pytest.fixture(params=[False, True], ids=["sync", "async"])
def asynchronous(request):
    return request.param


class _BatchRun:
    """A data client, its container and a spy on the batch call sent to the service."""

    def __init__(self, client, container, batch_call):
        self.client = client
        self.container = container
        self.batch_call = batch_call

    @property
    def handle(self):
        # The client connects on its first item operation, so read this after one.
        return _client_handle(self.client)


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
            container = client.get_database_client(settings.TestSettings.TEST_DATABASE_ID).get_container_client(
                observer.id
            )
            name = "execute_item_batch_async" if asynchronous else "execute_item_batch"
            batch_call = Mock(wraps=getattr(_rust, name))
            monkeypatch.setattr(_rust, name, batch_call)
            return _BatchRun(client, container, batch_call)

        yield make
