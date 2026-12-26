# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for
# license information.
# -------------------------------------------------------------------------
"""Live tests for one async token credential used by several clients.

The SDK wraps each async token credential so the client can ask it for tokens on the
application's event loop. Clients that use the same credential on the same event
loop share one wrapper. These tests check that:

* clients that share a credential share one wrapper, and clients with separate
  credentials get separate wrappers;
* every wrapper uses the application's event loop, and no background thread is
  started;
* every client can read the test item.

Runs on the emulator, or on a real Microsoft Entra tenant when the COSMOS_AAD_*
variables are set. Uses ``asyncio.run`` directly instead of pytest-asyncio. An
account-key client creates and deletes the test container; the token clients do all
item writes and reads. The shared test database is left in place.
"""

from __future__ import annotations

import asyncio
import os
import threading
import uuid
from contextlib import AsyncExitStack

import pytest

from azure.cosmos.aio import CosmosClient
from azure.cosmos import PartitionKey, exceptions

from auth._token_credentials import make_async_token_credential, skip_unless_token_auth
from test_config import TestConfig


async def _setup_database(client):
    try:
        return await client.create_database(TestConfig.TEST_DATABASE_ID)
    except exceptions.CosmosResourceExistsError:
        return client.get_database_client(TestConfig.TEST_DATABASE_ID)

pytestmark = [pytest.mark.cosmosEmulator, pytest.mark.cosmosAADCredential,
              skip_unless_token_auth()]

# Name of the background thread an earlier version started for async credentials.
# The tests check that it is not started.
_OLD_THREAD_NAME = "cosmos-async-credential"

_SHARED_CLIENT_COUNT = 4


def _credential_thread_count() -> int:
    """Return how many running threads are named ``_OLD_THREAD_NAME``."""
    return sum(1 for t in threading.enumerate() if t.name == _OLD_THREAD_NAME)


def _credential_wrapper(client):
    """Return the credential wrapper a client set up on its first item operation."""
    return client.client_connection.item_client._bridge  # pylint: disable=protected-access


@pytest.mark.skip(
    reason=(
        "driver-gap: clients can share saved container details, so the account-key "
        "client may delete the container with a token client's sign-in, and the delete "
        "fails with 403 (substatus 5300). Turn this test back on when each client keeps "
        "its own sign-in."
    )
)
def test_shared_async_credential_uses_one_wrapper_on_app_loop():
    """Clients that share one credential share one wrapper on the caller's event loop,
    and no background thread is started.
    """

    async def main():
        credential = make_async_token_credential()
        host = os.environ["ACCOUNT_HOST"]
        before = _credential_thread_count()

        async with AsyncExitStack() as stack:
            if hasattr(credential, "close"):
                stack.push_async_callback(credential.close)
            clients = [
                await stack.enter_async_context(
                    CosmosClient(host, credential)
                )
                for _ in range(_SHARED_CLIENT_COUNT)
            ]

            setup_client = await stack.enter_async_context(
                CosmosClient(host, os.environ["ACCOUNT_KEY"])
            )
            db = await _setup_database(setup_client)
            container_name = "auth_aio_share_" + uuid.uuid4().hex[:8]
            await db.create_container(id=container_name, partition_key=PartitionKey(path="/pk"))
            try:
                first_container = clients[0].get_database_client(TestConfig.TEST_DATABASE_ID).get_container_client(container_name)
                item_id = uuid.uuid4().hex
                await first_container.create_item(body={"id": item_id, "pk": "a", "n": 1})
                # Read the item through every client. Tokens can be cached, so this does
                # not mean the credential was asked for a token once per client.
                for client in clients:
                    container = client.get_database_client(TestConfig.TEST_DATABASE_ID).get_container_client(container_name)
                    read = await container.read_item(item_id, partition_key="a")
                    assert read["id"] == item_id, "each shared-credential client must read the item"

                # The first item operation of each client set up its credential wrapper on this event loop.
                wrappers = {id(_credential_wrapper(c)) for c in clients}
                assert len(wrappers) == 1, (
                    "clients sharing one async credential must share one wrapper, "
                    "got {} different wrappers".format(len(wrappers))
                )
                assert all(_credential_wrapper(c)._loop is asyncio.get_running_loop() for c in clients)
                assert _credential_thread_count() == before
            finally:
                await db.delete_container(container_name)

        assert _credential_thread_count() == before
        assert asyncio.get_running_loop().is_running()

    asyncio.run(main())


@pytest.mark.skip(
    reason=(
        "driver-gap: clients can share saved container details, so the account-key "
        "client may delete the container with a token client's sign-in, and the delete "
        "fails with 403 (substatus 5300). Turn this test back on when each client keeps "
        "its own sign-in."
    )
)
def test_separate_async_credentials_get_separate_wrappers():
    """Separate credentials get separate wrappers, and both use the caller's event
    loop.
    """

    async def main():
        host = os.environ["ACCOUNT_HOST"]
        before = _credential_thread_count()
        cred_a = make_async_token_credential()
        cred_b = make_async_token_credential()
        assert cred_a is not cred_b, "test needs two distinct credential instances"

        async with AsyncExitStack() as stack:
            for credential in (cred_a, cred_b):
                if hasattr(credential, "close"):
                    stack.push_async_callback(credential.close)
            client_a = await stack.enter_async_context(CosmosClient(host, cred_a))
            client_b = await stack.enter_async_context(CosmosClient(host, cred_b))
            setup_client = await stack.enter_async_context(
                CosmosClient(host, os.environ["ACCOUNT_KEY"])
            )
            db = await _setup_database(setup_client)
            container_name = "auth_aio_distinct_" + uuid.uuid4().hex[:8]
            await db.create_container(id=container_name, partition_key=PartitionKey(path="/pk"))
            try:
                first_container = client_a.get_database_client(TestConfig.TEST_DATABASE_ID).get_container_client(container_name)
                item_id = uuid.uuid4().hex
                await first_container.create_item(body={"id": item_id, "pk": "a", "n": 1})
                for client in (client_a, client_b):
                    container = client.get_database_client(TestConfig.TEST_DATABASE_ID).get_container_client(container_name)
                    read = await container.read_item(item_id, partition_key="a")
                    assert read["id"] == item_id

                wrapper_a = _credential_wrapper(client_a)
                wrapper_b = _credential_wrapper(client_b)
                assert wrapper_a is not wrapper_b, "separate credentials must get separate wrappers"
                assert wrapper_a._loop is wrapper_b._loop is asyncio.get_running_loop()
                assert _credential_thread_count() == before
            finally:
                await db.delete_container(container_name)

        assert _credential_thread_count() == before
        assert asyncio.get_running_loop().is_running()

    asyncio.run(main())
