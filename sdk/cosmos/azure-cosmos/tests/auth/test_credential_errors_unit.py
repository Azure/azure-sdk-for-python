# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Offline tests for errors raised by a token credential.

When a credential fails while getting a token, the client must raise that same error
unchanged. A timeout raised by the credential must not be reported as the operation
running out of time.
"""

import asyncio
import time
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from azure.core.exceptions import ClientAuthenticationError
from azure.core.pipeline import PipelineContext, PipelineRequest
from azure.core.rest import HttpRequest
from azure.cosmos import CosmosClient
from azure.cosmos._auth_policy import CosmosBearerTokenCredentialPolicy
from azure.cosmos._backend import binding_adapter as sync_adapter
from azure.cosmos._backend.contracts import BindingPartitionKey, PreparedPageRequest, PreparedRequest
from azure.cosmos.aio import CosmosClient as AsyncCosmosClient
from azure.cosmos.aio._auth_policy_async import AsyncCosmosBearerTokenCredentialPolicy
from azure.cosmos.aio._backend import binding_adapter as async_adapter
from azure.cosmos.exceptions import CosmosClientTimeoutError


class CustomAuthenticationError(ClientAuthenticationError):
    """A subclass, to check that the client keeps the exact error type."""
    pass


class CustomTimeoutError(TimeoutError):
    """A TimeoutError that fails the test if the client reads or sets its credential-
    error attribute through normal attribute access. The client must read and set
    that attribute without running the error's own code.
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
def test_credential_error_reaches_caller_unchanged_rust(client_kind, error_type):
    """When the credential raises while getting a token, the client raises that same
    error object, with its message, args and cause unchanged. The old request path's
    sign-in code is checked too, for comparison. Covers the sync client, and the
    async client with a sync or an async credential.
    """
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
    request = PipelineRequest(HttpRequest("GET", endpoint), PipelineContext(None))

    async def async_steps():
        with pytest.raises(error_type) as old_path_error:
            await AsyncCosmosBearerTokenCredentialPolicy(credential, scope).on_request(request)
        assert old_path_error.value is error
        client = AsyncCosmosClient(endpoint, credential, _backend="rust")
        try:
            assert client._adapter.name == "rust"
            with pytest.raises(error_type) as current_path_error:
                await client.get_database_client("db").read(timeout=2)
            assert current_path_error.value is old_path_error.value
        finally:
            await client.close()

    if client_kind == "sync":
        with pytest.raises(error_type) as old_path_error:
            CosmosBearerTokenCredentialPolicy(credential, scope).on_request(request)
        assert old_path_error.value is error
        client = CosmosClient(endpoint, credential, _backend="rust")
        try:
            assert client._adapter.name == "rust"
            with pytest.raises(error_type) as current_path_error:
                client.get_database_client("db").read(timeout=2)
            assert current_path_error.value is old_path_error.value
        finally:
            client.close()
    else:
        asyncio.run(async_steps())
    assert calls == [(scope,), (scope,)]
    assert str(error) == "AADSTS7000215: offline authentication failure"
    assert error.args == original_args
    assert error.__cause__ is original_cause


@pytest.mark.parametrize("async_mode", [False, True])
@pytest.mark.parametrize("operation", ["point", "metadata", "page"])
@pytest.mark.parametrize("has_time_limit", [False, True])
@pytest.mark.parametrize("credential_error", [False, True])
def test_credential_timeout_is_not_reported_as_operation_timeout_rust(
    monkeypatch, async_mode, operation, has_time_limit, credential_error
):
    """A TimeoutError from the compiled extension becomes CosmosClientTimeoutError only
    when the operation has a time limit and the error did not come from the
    credential. Otherwise the original error is raised unchanged. Covers point,
    metadata and page requests, sync and async.
    """
    error = CustomTimeoutError("offline timeout")
    if credential_error:
        # Mark the error as coming from the credential, the same way the compiled
        # extension does: write straight into the error's attributes, so the checks
        # in CustomTimeoutError are not triggered.
        BaseException.__dict__["__dict__"].__get__(error)["_cosmos_credential_error"] = True
    module = async_adapter if async_mode else sync_adapter
    cls = module.AsyncBindingAdapter if async_mode else module.BindingAdapter
    adapter = cls("https://authentication-error.invalid", master_key="test-key")
    mock = AsyncMock if async_mode else MagicMock
    monkeypatch.setattr(adapter, "_ensure_driver_handle", mock(return_value="handle"))
    method = {"point": "read_database", "metadata": "get_container_metadata", "page": "list_databases"}[operation]
    send = mock(side_effect=error)
    monkeypatch.setattr(module, "_rust_module", SimpleNamespace(
        **{method + ("_async" if async_mode else ""): send}
    ))
    time_limit = time.monotonic() + 10 if has_time_limit else None
    prepared = PreparedRequest(
        op="read_database", container_link="dbs/db", body_bytes=b"",
        partition_key=BindingPartitionKey("cross_partition"),
    )
    page = PreparedPageRequest(op="list_databases", container_link="")

    async def async_steps():
        if operation == "point":
            await adapter.execute(prepared, deadline=time_limit)
        elif operation == "metadata":
            await adapter.get_container_metadata("dbs/db/colls/container", deadline=time_limit)
        else:
            async for _ in adapter.execute_pages(page, deadline=time_limit):
                pass

    becomes_client_timeout = has_time_limit and not credential_error
    with pytest.raises(CosmosClientTimeoutError if becomes_client_timeout else CustomTimeoutError) as caught:
        if async_mode:
            asyncio.run(async_steps())
        elif operation == "point":
            adapter.execute(prepared, deadline=time_limit)
        elif operation == "metadata":
            adapter.get_container_metadata("dbs/db/colls/container", deadline=time_limit)
        else:
            list(adapter.execute_pages(page, deadline=time_limit))
    if becomes_client_timeout:
        assert caught.value.__cause__ is error
    else:
        assert caught.value is error
    assert send.call_count == 1
