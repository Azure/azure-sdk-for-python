# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Unit tests for the credential a client accepts and what happens when a client is created.

A client checks its credential when it is created, so a wrong kind of credential fails
right away instead of on the first operation. Creating a client and entering ``async with``
send no request. No test contacts a Cosmos DB account.
"""

import asyncio
from unittest.mock import Mock

import pytest

from azure.cosmos import CosmosClient, _synchronized_request
from azure.cosmos.aio import CosmosClient as AsyncCosmosClient, _asynchronous_request

ENDPOINT = "https://example.documents.azure.com"


class _TokenCredential:
    def get_token(self, *scopes, **kwargs):
        raise AssertionError("A token must not be requested when a client is created.")


class _AsyncTokenCredential:
    async def get_token(self, *scopes, **kwargs):
        raise AssertionError("A token must not be requested when a client is created.")


def _create(client_type, credential, **kwargs):
    if client_type is CosmosClient:
        client = CosmosClient(ENDPOINT, credential, **kwargs)
        client.close()
        return client

    async def run():
        client = AsyncCosmosClient(ENDPOINT, credential, **kwargs)
        await client.close()
        return client

    return asyncio.run(run())


@pytest.fixture(params=[CosmosClient, AsyncCosmosClient], ids=["sync", "async"])
def client_type(request):
    return request.param


@pytest.mark.parametrize("credential", [
    "test-key==", {"masterKey": "test-key=="}, _TokenCredential(),
], ids=["key", "key-in-dict", "token-credential"])
def test_supported_credentials_are_accepted(client_type, credential):
    _create(client_type, credential)


def test_async_token_credential_is_accepted_by_the_async_client():
    _create(AsyncCosmosClient, _AsyncTokenCredential())


def test_async_token_credential_is_refused_by_the_sync_client():
    with pytest.raises(TypeError, match="synchronous token credential"):
        CosmosClient(ENDPOINT, _AsyncTokenCredential())


@pytest.mark.parametrize("credential", ["", "   ", {"masterKey": ""}, {"masterKey": " "}])
def test_blank_account_key_is_refused(client_type, credential):
    with pytest.raises(ValueError, match="non-empty string"):
        _create(client_type, credential)


@pytest.mark.parametrize("credential", [
    {"resourceTokens": {"dbs/db/colls/c": "token"}},
    {"permissionFeed": [{"resource": "dbs/db/colls/c", "_token": "token"}]},
    {"masterKey": "test-key==", "resourceTokens": {"dbs/db/colls/c": "token"}},
    {"dbs/db/colls/c": "token"},
    [{"resource": "dbs/db/colls/c", "_token": "token"}],
], ids=["resource-tokens", "permission-feed", "key-and-resource-tokens", "token-map", "permission-list"])
def test_resource_tokens_are_refused(client_type, credential):
    with pytest.raises(ValueError, match="does not support resource tokens or permission lists"):
        _create(client_type, credential)


@pytest.mark.parametrize("credential", [None, 42, b"test-key==", {"masterKey": 42}, object()])
def test_unsupported_credential_types_are_refused(client_type, credential):
    with pytest.raises(TypeError):
        _create(client_type, credential)


@pytest.mark.parametrize("hook", [Mock(), None], ids=["hook", "none"])
@pytest.mark.parametrize("from_connection_string", [False, True], ids=["constructor", "connection-string"])
def test_client_refuses_response_hook_and_points_to_the_per_call_hook(client_type, from_connection_string, hook):
    # A client-wide hook would only see some operations, so each operation takes its own hook.
    with pytest.raises(TypeError, match="pass response_hook to each operation"):
        if from_connection_string:
            client_type.from_connection_string(
                f"AccountEndpoint={ENDPOINT};AccountKey=test-key==", response_hook=hook)
        else:
            _create(client_type, "test-key==", response_hook=hook)
    if hook is not None:
        hook.assert_not_called()


def test_creating_a_client_sends_no_request(monkeypatch):
    sync_send = Mock(side_effect=AssertionError("unexpected request"))
    async_send = Mock(side_effect=AssertionError("unexpected request"))
    monkeypatch.setattr(_synchronized_request, "_PipelineRunFunction", sync_send)
    monkeypatch.setattr(_asynchronous_request, "_PipelineRunFunction", async_send)

    with CosmosClient(ENDPOINT, "test-key=="):
        pass

    async def run():
        async with AsyncCosmosClient(ENDPOINT, "test-key=="):
            pass

    asyncio.run(run())
    sync_send.assert_not_called()
    async_send.assert_not_called()
