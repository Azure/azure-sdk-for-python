# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Unit tests for what the caller sees when a token credential fails.

The client must raise the credential's own error unchanged, must not report a credential
timeout as the operation running out of time, and must ask the credential for the right
token scope. Each test credential fails on purpose, and no request reaches
a Cosmos DB account.
"""

import asyncio
import inspect
import os
import subprocess
import time

import pytest
from azure.core.credentials import AccessToken
from azure.core.exceptions import AzureError, ClientAuthenticationError, HttpResponseError

from azure.cosmos import CosmosClient
from azure.cosmos._base import create_scope_from_url
from azure.cosmos.aio import CosmosClient as AsyncCosmosClient
from azure.cosmos.exceptions import CosmosClientTimeoutError

from common._stand_in_extension import FailingExtension, use_extension
from common.local_cosmos_server import item_response, local_cosmos_server
from common.sdk_subprocess import sdk_python_command

pytest.importorskip("azure.cosmos._rust", reason="The compiled Cosmos extension is not installed.")

_OVERRIDE_ENV = "AZURE_COSMOS_AAD_SCOPE_OVERRIDE"
_GLOBAL_SCOPE = "https://cosmos.azure.com/.default"
_OVERRIDE_SCOPE = "https://override.example/.default"
_ENDPOINTS = [
    "https://alpha-bank-account.documents.azure.com:443/",
    "https://alpha-bank-account.documents.azure.cn/",
    "https://localhost:8081/",
]


@pytest.mark.parametrize("asynchronous", [False, True], ids=["sync", "async"])
@pytest.mark.parametrize("credential", [
    "AccountEndpoint=https://example.invalid;AccountKey=dGVzdA==;",
    {"masterKey": "dGVzdA==\n"},
], ids=["whole-connection-string", "trailing-newline"])
def test_malformed_key_fails_on_first_read_without_exposing_key(asynchronous, credential):
    endpoint = "https://authentication-error.invalid"

    async def read_async():
        async with AsyncCosmosClient(endpoint, credential) as client:
            with pytest.raises(ValueError) as raised:
                await client.get_database_client("db").read(timeout=2)
            return raised.value

    if asynchronous:
        error = asyncio.run(read_async())
    else:
        with CosmosClient(endpoint, credential) as client:
            with pytest.raises(ValueError) as raised:
                client.get_database_client("db").read(timeout=2)
            error = raised.value
    assert "account key is not valid Base64" in str(error)
    assert "connection string" in str(error)
    assert "dGVzdA" not in str(error)
    assert "401" not in str(error)


class CustomAuthenticationError(ClientAuthenticationError):
    """A subclass, to check that the client keeps the exact error type."""


class CustomTimeoutError(TimeoutError):
    """A TimeoutError that fails the test if the client reads or sets its own marker on
    the error through the error's own code. The client must not run code defined by the
    caller's error class.
    """

    def __getattribute__(self, name):
        if name in ("__dict__", "_cosmos_credential_error"):
            raise AssertionError("the client must not read this attribute through the error's own code")
        return super().__getattribute__(name)

    def __setattr__(self, name, value):
        if name == "_cosmos_credential_error":
            raise AssertionError("the client must not set this attribute through the error's own code")
        super().__setattr__(name, value)


@pytest.mark.parametrize("client_kind", ["sync", "async-sync-credential", "async-credential"])
@pytest.mark.parametrize("error_type", [
    ClientAuthenticationError, CustomAuthenticationError,
    ValueError, TimeoutError, CustomTimeoutError, RuntimeError,
])
def test_credential_error_reaches_caller_unchanged(client_kind, error_type):
    """Both clients raise the credential's own error, with its message, arguments and cause."""
    endpoint = "https://authentication-error.invalid"
    scope = f"{endpoint}/.default"
    error = error_type("AADSTS7000215: offline authentication failure")
    original_args = error.args
    original_cause = ValueError("offline credential cause")
    error.__cause__ = original_cause
    calls = []

    class Credential:
        def get_token(self, *scopes, **kwargs):
            calls.append(scopes)
            raise error

    class AsyncCredential(Credential):
        async def get_token(self, *scopes, **kwargs):
            return super().get_token(*scopes, **kwargs)

    credential = AsyncCredential() if client_kind == "async-credential" else Credential()

    async def async_steps():
        client = AsyncCosmosClient(endpoint, credential)
        try:
            with pytest.raises(error_type) as raised:
                await client.get_database_client("db").read(timeout=2)
            assert raised.value is error
        finally:
            await client.close()

    if client_kind == "sync":
        client = CosmosClient(endpoint, credential)
        try:
            with pytest.raises(error_type) as raised:
                client.get_database_client("db").read(timeout=2)
            assert raised.value is error
        finally:
            client.close()
    else:
        asyncio.run(async_steps())
    assert calls == [(scope,)]
    assert str(error) == "AADSTS7000215: offline authentication failure"
    assert error.args == original_args
    assert error.__cause__ is original_cause


class CredentialWithCleanup:
    """Returns a token directly. Its async methods only do setup and cleanup."""

    def get_token(self, *scopes, **kwargs):
        return AccessToken("token", int(time.time()) + 3600)

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        pass


class CredentialWithAsyncTokenInfo:
    """Returns a token directly, and has a separate async method that the sync client never calls."""

    def get_token(self, *scopes, **kwargs):
        return AccessToken("token", int(time.time()) + 3600)

    async def get_token_info(self, *scopes, **kwargs):
        raise AssertionError("The sync client must call get_token().")


class HiddenAsyncCredential:
    """``get_token`` looks synchronous but returns a coroutine, which must be awaited."""

    def __init__(self):
        self.results = []

    def get_token(self, *scopes, **kwargs):
        async def fetch():
            return AccessToken("token", int(time.time()) + 3600)

        self.results.append(fetch())
        return self.results[-1]


class HiddenAsyncCredentialWithCleanup(HiddenAsyncCredential):
    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        pass


@pytest.mark.parametrize("client_kind, credential_name", [
    ("sync", "CredentialWithCleanup"),
    ("sync", "CredentialWithAsyncTokenInfo"),
    ("async", "HiddenAsyncCredentialWithCleanup"),
])
def test_usable_custom_credential_creates_an_item(client_kind, credential_name):
    """The sync client accepts any credential whose ``get_token`` returns a token directly.
    The async client also awaits the result of a credential that supports ``async with``.
    """
    result = subprocess.run(
        sdk_python_command(
            "from auth.test_credential_errors_unit import _check_create_with_credential\n"
            "_check_create_with_credential(sys.argv[1], sys.argv[2])", client_kind, credential_name,
        ),
        capture_output=True, text=True, timeout=60, check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr


def _check_create_with_credential(client_kind, credential_name):
    os.environ["AZURE_COSMOS_CONNECTION_POOL_IS_HTTP2_ALLOWED"] = "false"
    from azure.cosmos import ConnectionPoolOptions, CosmosRuntime

    runtime = CosmosRuntime.create(connection_pool=ConnectionPoolOptions(proxy_allowed=False))
    credential = globals()[credential_name]()
    order = {"id": "order-42", "pk": "customer-17"}

    async def create_async(endpoint):
        async with AsyncCosmosClient(endpoint, credential, runtime=runtime) as client:
            await client.get_database_client("db").get_container_client("coll").create_item(order)

    with local_cosmos_server(item_response) as server:
        if client_kind == "async":
            asyncio.run(create_async(server.endpoint))
        else:
            with CosmosClient(server.endpoint, credential, runtime=runtime) as client:
                client.get_database_client("db").get_container_client("coll").create_item(order)


@pytest.mark.parametrize("client_kind, credential_type", [
    ("sync", HiddenAsyncCredential),
    ("sync", HiddenAsyncCredentialWithCleanup),
    ("async", HiddenAsyncCredential),
])
def test_token_result_that_must_be_awaited_gives_a_clear_error(client_kind, credential_type):
    """The error names the problem instead of reporting a failed sign-in, and the unused
    coroutine is closed so Python does not warn that it was never awaited.
    """
    endpoint = "https://authentication-error.invalid"
    credential = credential_type()

    async def read_async():
        async with AsyncCosmosClient(endpoint, credential) as client:
            await client.get_database_client("db").read(timeout=2)

    with pytest.raises(TypeError, match=r"get_token\(\) returned an object that must be awaited"):
        if client_kind == "async":
            asyncio.run(read_async())
        else:
            with CosmosClient(endpoint, credential) as client:
                client.get_database_client("db").read(timeout=2)
    assert credential.results
    assert {inspect.getcoroutinestate(result) for result in credential.results} == {inspect.CORO_CLOSED}


def test_token_property_is_read_once_for_each_token_request():
    """A custom token can compute ``token`` in a property, so reading it runs customer code."""
    requests, reads = [], []

    class Token:
        expires_on = int(time.time()) + 3600

        @property
        def token(self):
            reads.append(1)
            return ""  # An empty token stops the operation before anything is sent.

    class Credential:
        def get_token(self, *scopes, **kwargs):
            requests.append(1)
            return Token()

    with CosmosClient("https://authentication-error.invalid", Credential()) as client:
        with pytest.raises(AzureError):
            client.get_database_client("db").read(timeout=2)
    assert requests
    assert len(reads) == len(requests)


class ExpiringCredential:
    """A credential that works until ``error`` is set, then raises it.

    Its tokens expire within the 5 minutes in which the client asks for a new one, so
    the client asks again for every request.
    """

    def __init__(self):
        self.error = None

    def get_token(self, *scopes, **kwargs):
        if self.error is not None:
            raise self.error
        return AccessToken("token", int(time.time()) + 60)


class AsyncExpiringCredential(ExpiringCredential):
    async def get_token(self, *scopes, **kwargs):
        return super().get_token(*scopes, **kwargs)


@pytest.mark.parametrize("client_kind", ["sync", "async-sync-credential", "async-credential"])
def test_credential_error_after_a_successful_request_reaches_caller_unchanged(client_kind):
    """A credential can stop working while the application runs, for example when its
    secret expires. Reads, writes, queries and lists then raise the credential's own
    error, the request is not sent, and the operation is still reported to the
    diagnostics handler.
    """
    # Run in a new Python process so settings from other tests can't affect it.
    result = subprocess.run(
        sdk_python_command(
            "from auth.test_credential_errors_unit import _check_error_after_successful_request\n"
            "_check_error_after_successful_request(sys.argv[1])", client_kind,
        ),
        capture_output=True, text=True, timeout=60, check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr


class ReadOnlyError(ClientAuthenticationError):
    """An authentication error that rejects new attributes once it is complete."""

    def __setattr__(self, name, value):
        if name == "patch_tracking_id":
            raise AttributeError(f"{name} cannot be set")
        super().__setattr__(name, value)


@pytest.mark.parametrize("client_kind", ["sync", "async-credential"])
def test_failed_patch_keeps_the_credential_error(client_kind):
    """A failed patch adds its tracking ID to the error. The credential's error must still
    reach the application if it rejects that attribute, and it must not keep the ID of an
    earlier patch.
    """
    result = subprocess.run(
        sdk_python_command(
            "from auth.test_credential_errors_unit import _check_failed_patch\n"
            "_check_failed_patch(sys.argv[1])", client_kind,
        ),
        capture_output=True, text=True, timeout=60, check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr


def _check_failed_patch(client_kind):
    os.environ["AZURE_COSMOS_CONNECTION_POOL_IS_HTTP2_ALLOWED"] = "false"
    from azure.cosmos import ConnectionPoolOptions, CosmosRuntime

    async def finish(result):
        return await result if hasattr(result, "__await__") else result

    async def run(endpoint):
        runtime = CosmosRuntime.create(connection_pool=ConnectionPoolOptions(proxy_allowed=False))
        credential = AsyncExpiringCredential() if client_kind == "async-credential" else ExpiringCredential()
        client_type = AsyncCosmosClient if client_kind == "async-credential" else CosmosClient
        client = client_type(endpoint, credential, runtime=runtime)
        container = client.get_database_client("db").get_container_client("coll")
        change = [{"op": "set", "path": "/status", "value": "Shipped"}]
        # A server-side patch has no tracking ID, so the earlier one must be cleared.
        patches = [("ClientSide", "11111111-1111-4111-8111-111111111111"),
                   ("ClientSide", "22222222-2222-4222-8222-222222222222"), ("ServerSide", None)]
        try:
            await finish(container.create_item({"id": "order-42", "pk": "customer-17"}))
            for error in (ReadOnlyError("expired"), ClientAuthenticationError("expired")):
                credential.error = error
                for strategy, tracking_id in patches:
                    with pytest.raises(ClientAuthenticationError) as raised:
                        await finish(container.patch_item(
                            "order-42", "customer-17", change, patch_strategy=strategy,
                            patch_tracking_id=tracking_id))
                    assert raised.value is error
                    assert error.patch_tracking_id == tracking_id
        finally:
            await finish(client.close())

    with local_cosmos_server(item_response) as server:
        asyncio.run(run(server.endpoint))


def _check_error_after_successful_request(client_kind):
    os.environ["AZURE_COSMOS_CONNECTION_POOL_IS_HTTP2_ALLOWED"] = "false"
    from azure.cosmos import ConnectionPoolOptions, CosmosRuntime

    runtime = CosmosRuntime.create(connection_pool=ConnectionPoolOptions(proxy_allowed=False))
    credential = AsyncExpiringCredential() if client_kind == "async-credential" else ExpiringCredential()
    client_type = CosmosClient if client_kind == "sync" else AsyncCosmosClient
    order = {"id": "order-42", "pk": "customer-17"}
    seen = []

    async def finish(result):
        if hasattr(result, "__aiter__"):
            return [item async for item in result]
        if hasattr(result, "__await__"):
            return await result
        return list(result)

    async def steps(endpoint, requests):
        client = client_type(endpoint, credential, runtime=runtime, diagnostics_handler=seen.append)
        container = client.get_database_client("db").get_container_client("coll")
        calls = {
            "read_item": lambda: container.read_item("order-42", "customer-17"),
            "create_item": lambda: container.create_item(order),
            "query_items": lambda: container.query_items("SELECT * FROM c", partition_key="customer-17"),
            "list_databases": client.list_databases,
        }
        try:
            await finish(calls["create_item"]())
            for name, call in calls.items():
                for error_type in (CustomAuthenticationError, CustomTimeoutError, ValueError):
                    error = credential.error = error_type("AADSTS7000222: the client secret has expired")
                    sent = len(requests)
                    seen.clear()
                    # Raise the same object twice, as a credential that keeps its last error would.
                    for _ in range(2):
                        with pytest.raises(error_type) as raised:
                            await finish(call())
                        assert raised.value is error, name
                    assert len(requests) == sent, name
                    assert [details.operation_name for details in seen] == [name] * 2
                    assert seen[0].request_count is not None
                    assert seen[0].request_count == seen[1].request_count
                    left = BaseException.__dict__["__dict__"].__get__(error)
                    assert not {"_cosmos_request_count", "_cosmos_log_diagnostics"} & set(left)
        finally:
            closed = client.close()
            if closed is not None:
                await closed

    with local_cosmos_server(item_response) as server:
        asyncio.run(steps(server.endpoint, server.requests))


@pytest.mark.parametrize("client_kind", ["async-sync-credential", "async-credential"])
def test_credential_timeout_during_slow_setup_reaches_caller_unchanged(monkeypatch, client_kind):
    """The async client raises the credential's own TimeoutError when the request waits for
    client setup that is still running.

    Python 3.11 and 3.12 copy a TimeoutError from a thread's future into a new object. The
    copy loses the credential mark, and the client then reported a CosmosClientTimeoutError.
    The patch below copies the error the same way, so this test checks it on every Python.
    """
    def copy_timeout_error(exc):
        return TimeoutError(*exc.args) if type(exc) is TimeoutError else exc

    monkeypatch.setattr(asyncio.futures, "_convert_future_exc", copy_timeout_error)
    error = TimeoutError("AADSTS7000215: offline authentication failure")

    class Credential:
        def get_token(self, *scopes, **kwargs):
            # Fail only after the request has started waiting for setup.
            time.sleep(0.5)
            raise error

    class AsyncCredential:
        async def get_token(self, *scopes, **kwargs):
            await asyncio.sleep(0.5)
            raise error

    credential = AsyncCredential() if client_kind == "async-credential" else Credential()

    async def async_steps():
        client = AsyncCosmosClient("https://authentication-error.invalid", credential)
        try:
            with pytest.raises(TimeoutError) as raised:
                await client.get_database_client("db").read(timeout=5)
            assert raised.value is error
        finally:
            await client.close()

    asyncio.run(async_steps())


@pytest.mark.parametrize("async_mode", [False, True])
@pytest.mark.parametrize("operation", ["single_request", "database_page", "item_page"])
@pytest.mark.parametrize("has_time_limit", [False, True])
@pytest.mark.parametrize("credential_error", [False, True])
def test_credential_timeout_is_not_reported_as_operation_timeout(
    async_mode, operation, has_time_limit, credential_error
):
    """A TimeoutError from the compiled extension becomes CosmosClientTimeoutError only
    when the operation has a time limit and the error did not come from the
    credential. Otherwise the original error is raised unchanged. Covers a single
    request, a page of databases and a page of items, sync and async.
    """
    error = CustomTimeoutError("offline timeout")
    if credential_error:
        # Mark the error as coming from the credential, the same way the compiled
        # extension does: write straight into the error's attributes, so the checks
        # in CustomTimeoutError are not triggered.
        BaseException.__dict__["__dict__"].__get__(error)["_cosmos_credential_error"] = True
    extension = FailingExtension(error)
    endpoint = "https://authentication-error.invalid"
    options = {"timeout": 10} if has_time_limit else {}

    def sync_steps(client):
        database = client.get_database_client("db")
        if operation == "single_request":
            database.read(**options)
        elif operation == "database_page":
            list(client.list_databases(**options))
        else:
            list(database.get_container_client("container").query_items("SELECT * FROM c", **options))

    async def async_steps():
        async with AsyncCosmosClient(endpoint, "dGVzdC1rZXk=") as client:
            use_extension(client, extension)
            database = client.get_database_client("db")
            if operation == "single_request":
                await database.read(**options)
            elif operation == "database_page":
                [_ async for _ in client.list_databases(**options)]
            else:
                [_ async for _ in database.get_container_client("container").query_items("SELECT * FROM c", **options)]

    becomes_client_timeout = has_time_limit and not credential_error
    with pytest.raises(CosmosClientTimeoutError if becomes_client_timeout else CustomTimeoutError) as caught:
        if async_mode:
            asyncio.run(async_steps())
        else:
            with CosmosClient(endpoint, "dGVzdC1rZXk=") as client:
                use_extension(client, extension)
                sync_steps(client)
    if becomes_client_timeout:
        assert caught.value.__cause__ is error
    else:
        assert caught.value is error
    assert len(extension.calls) == 1


def _set_override(monkeypatch, override):
    if override is None:
        monkeypatch.delenv(_OVERRIDE_ENV, raising=False)
    else:
        monkeypatch.setenv(_OVERRIDE_ENV, override)


class _FailingCredential:
    """A credential that records each scope it is asked for and then fails.

    With ``fallback=True`` it fails with error AADSTS500011 (resource not found),
    which makes the client try again with the global Cosmos DB scope.
    """

    def __init__(self, fallback):
        self.scopes = []
        self.errors = []
        self.fallback = fallback
        self.closed = False

    def get_token(self, *scopes, **kwargs):
        self.scopes.append(scopes)
        message = "AADSTS500011: scope-test-stop" if self.fallback else "scope-test-stop"
        self.errors.append(HttpResponseError(message=message))
        raise self.errors[-1]

    def close(self):
        self.closed = True


class _AsyncFailingCredential(_FailingCredential):
    def __init__(self, fallback):
        super().__init__(fallback)
        self.loops = []

    async def get_token(self, *scopes, **kwargs):
        self.loops.append(asyncio.get_running_loop())
        return super().get_token(*scopes, **kwargs)

    async def close(self):
        self.closed = True


def _expected_scopes(endpoint, override, fallback):
    """Return the scopes the credential should be asked for.

    First the override if one is set, otherwise the account's own scope. Then the
    global Cosmos DB scope, if the first try failed with AADSTS500011, no override is
    set, and the first scope was not already the global one.
    """
    initial = override or create_scope_from_url(endpoint)
    scopes = [(initial,)]
    if fallback and not override and initial != _GLOBAL_SCOPE:
        scopes.append((_GLOBAL_SCOPE,))
    return scopes


def _assert_credential_error_preserved(raised, credential):
    # The caller gets the credential's own error, not a wrapped one.
    assert type(raised) is HttpResponseError
    assert raised is credential.errors[-1]
    assert len(credential.errors) == len(credential.scopes)
    assert str(raised) == ("AADSTS500011: scope-test-stop" if credential.fallback else "scope-test-stop")


@pytest.mark.parametrize("endpoint", _ENDPOINTS)
@pytest.mark.parametrize("override", [None, "", _OVERRIDE_SCOPE])
@pytest.mark.parametrize("fallback", [False, True])
def test_sync_scope_override_is_read_when_client_is_created(monkeypatch, endpoint, override, fallback):
    """The sync client reads the scope override when it is created.

    Changing the setting later has no effect, and no token is requested until the
    first call. With no override, or an empty one, the client asks for the account's
    own scope, then for the global Cosmos DB scope if the first try fails with
    AADSTS500011. The credential's own error reaches the caller, and closing the
    client does not close the credential.
    """
    _set_override(monkeypatch, override)
    credential = _FailingCredential(fallback)
    client = CosmosClient(endpoint, credential)
    try:
        assert credential.scopes == []
        monkeypatch.setenv(_OVERRIDE_ENV, "https://later.example/.default")
        with pytest.raises(HttpResponseError) as raised:
            client.get_database_client("alpha-bank-db").read()
        assert credential.scopes == _expected_scopes(endpoint, override, fallback)
        _assert_credential_error_preserved(raised.value, credential)
    finally:
        client.close()
    assert not credential.closed


@pytest.mark.parametrize("endpoint", _ENDPOINTS)
@pytest.mark.parametrize("override", [None, "", _OVERRIDE_SCOPE])
@pytest.mark.parametrize("fallback", [False, True])
@pytest.mark.parametrize("async_credential", [False, True])
def test_async_scope_override_is_read_when_client_is_created(
    monkeypatch, endpoint, override, fallback, async_credential
):
    """The async client follows the same scope rules as the sync client, with both sync
    and async credentials. An async credential is called on the application's own
    event loop.
    """
    _set_override(monkeypatch, override)
    credential = (_AsyncFailingCredential if async_credential else _FailingCredential)(fallback)
    client = AsyncCosmosClient(endpoint, credential)
    assert credential.scopes == []
    monkeypatch.setenv(_OVERRIDE_ENV, "https://later.example/.default")

    async def run():
        try:
            with pytest.raises(HttpResponseError) as raised:
                await client.get_database_client("alpha-bank-db").read()
            assert credential.scopes == _expected_scopes(endpoint, override, fallback)
            _assert_credential_error_preserved(raised.value, credential)
            if async_credential:
                assert credential.loops == [asyncio.get_running_loop()] * len(credential.scopes)
        finally:
            await client.close()

    asyncio.run(run())
    assert not credential.closed
