# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Offline tests for token requests and ownership of shared async credentials."""

import asyncio
import functools
import sys
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest
from azure.core.credentials import AccessToken
from azure.core.pipeline.transport import AioHttpTransport, AsyncHttpResponse
from azure.identity.aio import ClientSecretCredential

from azure.cosmos import CosmosClient
from azure.cosmos._backend._async_credential_bridge import AsyncTokenCredentialBridge
from azure.cosmos._backend.request_settings import _request_settings_schema
from azure.cosmos.aio import CosmosClient as AsyncCosmosClient

pytestmark = pytest.mark.asyncio
ENDPOINT = "https://account.example"
SCOPE = ENDPOINT + "/.default"


@pytest.fixture
def bridges(monkeypatch):
    """Replace the binding layer with a fake that answers every read.

    Each client hands the binding layer a helper object that it uses to ask the
    credential for tokens. The fake records that helper on the client's first read,
    so a test can request tokens through it directly.
    """
    captured = []

    def acquire(endpoint, key, settings, bridge):
        captured.append(bridge)
        return object()

    extension = SimpleNamespace(
        _request_settings_schema=_request_settings_schema,
        acquire_driver_handle=acquire,
        release_driver_handle=Mock(),
        read_item_async=AsyncMock(return_value=(200, 0, {}, b'{"id":"item"}', None)),
    )
    monkeypatch.setitem(sys.modules, "azure.cosmos._rust", extension)
    return captured


async def _read(client):
    container = client.get_database_client("db").get_container_client("coll")
    await container.read_item("item", partition_key="key")


@pytest.mark.parametrize("returns_awaitable", [False, True], ids=["token", "awaitable"])
async def test_plain_get_token_result_is_used(bridges, returns_awaitable):
    """get_token may return the token itself, or an awaitable that gives the token.

    The client uses the token in both cases. It asks for no token when it is created,
    calls get_token on the application's event loop, and never opens or closes the
    credential.
    """
    token = AccessToken("offline-token", 4102444800)
    loops = []

    class Credential:
        async def __aenter__(self):
            raise AssertionError("The client must not open the credential")

        async def __aexit__(self, *exc):
            raise AssertionError("The client must not close the credential")

        def get_token(self, scope):
            assert scope == SCOPE
            loops.append(asyncio.get_running_loop())
            if returns_awaitable:
                async def complete():
                    return token
                return complete()
            return token

    async with AsyncCosmosClient(ENDPOINT, Credential()) as client:
        assert not loops
        await _read(client)
        request = bridges[0]._start_token_request(SCOPE)
        assert await asyncio.wait_for(asyncio.wrap_future(request), 5) is token
        assert loops == [asyncio.get_running_loop()]


@pytest.mark.parametrize("decoration", ["wrapped", "asyncio_marked"])
async def test_decorated_async_get_token(bridges, decoration):
    """get_token can be async even when a decorator hides that.

    The sync client rejects such a credential. The async client accepts it and gets
    its token.
    """
    token = AccessToken("offline-token", 4102444800)

    async def get_token(scope):
        assert scope == SCOPE
        return token

    def decorated(scope):
        return get_token(scope)

    if decoration == "wrapped":
        decorated = functools.wraps(get_token)(decorated)
    else:
        marker = getattr(asyncio.coroutines, "_is_coroutine", None)
        if marker is None:
            pytest.skip("This Python version has no asyncio coroutine marker")
        decorated._is_coroutine = marker
        if not asyncio.iscoroutinefunction(decorated):
            pytest.skip("This Python version ignores the asyncio coroutine marker")

    credential = SimpleNamespace(get_token=decorated)
    with pytest.raises(TypeError, match="synchronous token credential"):
        CosmosClient(ENDPOINT, credential)
    async with AsyncCosmosClient(ENDPOINT, credential) as client:
        await _read(client)
        request = bridges[0]._start_token_request(SCOPE)
        assert await asyncio.wait_for(asyncio.wrap_future(request), 5) is token


class _WaitingCredential:
    """An async credential whose get_token waits until the test supplies a token.

    It records when a token request starts and when a request is cancelled.
    """

    def __init__(self):
        self.started = asyncio.Event()
        self.cancelled = asyncio.Event()
        self.tokens = asyncio.Queue()

    async def get_token(self, *scopes):
        self.started.set()
        try:
            return await self.tokens.get()
        except asyncio.CancelledError:
            self.cancelled.set()
            raise


async def test_cancelling_token_request_stops_get_token():
    """Cancelling a token request also cancels the credential's get_token call."""
    credential = _WaitingCredential()
    bridge = AsyncTokenCredentialBridge.acquire(credential)
    try:
        request = bridge._start_token_request(SCOPE)
        await asyncio.wait_for(credential.started.wait(), 5)
        assert request.cancel()
        await asyncio.wait_for(credential.cancelled.wait(), 5)
    finally:
        bridge._close_cosmos_async_bridge()


async def test_only_last_client_close_cancels_shared_requests(bridges):
    """Closing a client cancels pending token requests only when no other client still
    uses the same credential.

    Two clients share one credential, and a third client has its own. When the first
    shared client closes, a pending request still completes for the other one. When the
    last shared client closes, its pending request is cancelled. The client with its own
    credential is not affected until it closes too.
    """
    shared, separate = _WaitingCredential(), _WaitingCredential()
    async with AsyncCosmosClient(ENDPOINT, separate) as other:
        await _read(other)
        unrelated = bridges[0]._start_token_request(SCOPE)
        await asyncio.wait_for(separate.started.wait(), 5)
        async with AsyncCosmosClient(ENDPOINT, shared) as first:
            async with AsyncCosmosClient(ENDPOINT, shared) as second:
                await _read(first)
                await _read(second)
                assert bridges[1] is bridges[2]
                pending = bridges[1]._start_token_request(SCOPE)
                await asyncio.wait_for(shared.started.wait(), 5)
            token = AccessToken("surviving-client-token", 4102444800)
            shared.tokens.put_nowait(token)
            assert await asyncio.wait_for(asyncio.wrap_future(pending), 5) is token

            shared.started.clear()
            pending = bridges[1]._start_token_request(SCOPE)
            await asyncio.wait_for(shared.started.wait(), 5)
        await asyncio.wait_for(shared.cancelled.wait(), 5)
        assert pending.cancelled()
        assert not unrelated.done()
        assert not separate.cancelled.is_set()
    await asyncio.wait_for(separate.cancelled.wait(), 5)


async def test_active_credential_cannot_move_to_another_loop():
    """A credential in use on one event loop cannot be used from a second event loop."""
    credential = _WaitingCredential()
    bridge = AsyncTokenCredentialBridge.acquire(credential)

    async def use_on_other_loop():
        with pytest.raises(RuntimeError, match="different application loop"):
            AsyncTokenCredentialBridge.acquire(credential)
        with pytest.raises(RuntimeError, match="original application loop"):
            bridge.check_owner_loop(asyncio.get_running_loop())

    try:
        await asyncio.to_thread(asyncio.run, use_on_other_loop())
    finally:
        bridge._close_cosmos_async_bridge()


async def test_stopped_or_closed_loop_is_rejected():
    """A credential cannot be tied to an event loop that is not running or is closed."""
    loop = asyncio.new_event_loop()
    try:
        with pytest.raises(RuntimeError, match="must be running"):
            AsyncTokenCredentialBridge.acquire(_WaitingCredential(), loop=loop)
    finally:
        loop.close()
    with pytest.raises(RuntimeError, match="must be running"):
        AsyncTokenCredentialBridge.acquire(_WaitingCredential(), loop=loop)


async def test_closed_bridge_rejects_new_token_requests():
    """After its token helper is closed, a new token request fails without calling get_token."""
    credential = SimpleNamespace(get_token=AsyncMock())
    bridge = AsyncTokenCredentialBridge.acquire(credential)
    bridge._close_cosmos_async_bridge()
    with pytest.raises(RuntimeError, match="closed"):
        bridge._start_token_request(SCOPE)
    credential.get_token.assert_not_called()


async def test_identity_credential_remains_usable_after_client_close(bridges):
    """Closing the client leaves an azure-identity credential and its connection usable.

    The credential signs in through a fake transport, so no network call is made.
    """

    class TokenResponse(AsyncHttpResponse):
        def body(self):
            return b'{"access_token":"offline-token","expires_in":3600,"token_type":"Bearer"}'

    class OfflineTransport(AioHttpTransport):
        async def send(self, request, **kwargs):
            await self.open()
            response = TokenResponse(request, None)
            response.status_code = 200
            response.headers = {"Content-Type": "application/json"}
            return response

    transport = OfflineTransport()
    async with ClientSecretCredential(
        "tenant", "client", "offline-only", disable_instance_discovery=True, transport=transport
    ) as credential:
        async with AsyncCosmosClient(ENDPOINT, credential) as client:
            await _read(client)
            request = bridges[0]._start_token_request(SCOPE)
            token = await asyncio.wait_for(asyncio.wrap_future(request), 5)
            assert token.token == "offline-token"
            session = transport.session
        assert not session.closed
        # A different scope forces another sign-in instead of returning a cached token.
        token = await credential.get_token("https://other.example/.default")
        assert token.token == "offline-token"
        assert transport.session is session
