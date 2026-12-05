# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Helpers for container delete tests.

They send ``delete_container`` calls to a fake, so tests can check what would
have been sent, without a network.
"""

import inspect
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock
from common.async_test_helpers import run_async

from azure.core.utils import CaseInsensitiveDict
from azure.cosmos._backend.contracts import BackendResponse
from azure.cosmos.aio._database import DatabaseProxy as AsyncDatabaseProxy
from azure.cosmos.database import DatabaseProxy
from azure.cosmos._helpers._client_context import CosmosClientContext
from common.container_backend_stubs import _AsyncFakeBackend, _FakeBackend


def make_delete_case(is_async):
    """Set up a database object whose ``delete_container`` calls go to a fake.

    Returns the setup for one test case:
    - ``database``: the database to call ``delete_container`` on.
    - ``sender``: the fake. It replies "204 No Content". ``sender.execute`` is a
      mock, so a test can check how many requests were sent and what they contained.
    - ``connection``: ``ReadContainer`` and ``DeleteContainer`` fail the test if
      they are called.
    - ``is_async``: whether ``database`` is the async version.
    """
    mock = AsyncMock if is_async else MagicMock
    response = BackendResponse(
        status_code=204,
        headers=CaseInsensitiveDict(
            {"x-ms-request-charge": "3", "x-ms-activity-id": "delete"}
        ),
        body=b"",
        diagnostics="delete trace",
    )
    sender = (_AsyncFakeBackend if is_async else _FakeBackend)(response)
    sender.execute = mock(wraps=sender.execute)
    connection = SimpleNamespace(
        _adapter=sender,
        last_response_headers={},
        ReadContainer=mock(
            side_effect=AssertionError("delete_container should not read the container first")
        ),
        DeleteContainer=mock(side_effect=AssertionError("DeleteContainer should not be called")),
    )
    proxy_type = AsyncDatabaseProxy if is_async else DatabaseProxy
    client_context = CosmosClientContext(sender)
    client_context.container_metadata.set_properties = MagicMock(wraps=client_context.container_metadata.set_properties)
    return SimpleNamespace(
        database=proxy_type(connection, "db1", _client_context=client_context),
        client_context=client_context,
        connection=connection,
        sender=sender,
        is_async=is_async,
    )


def _call_container_delete(case, *args, **kwargs):
    """Call ``delete_container`` on the database and wait for it if the client is async."""
    result = case.database.delete_container(*args, **kwargs)
    return run_async(result) if inspect.isawaitable(result) else result


def _assert_no_request_sent(case):
    """Check that nothing was sent and the saved container properties were not touched.

    Tests use this after a call that must fail before any request is made, such as
    a call with an option that is no longer supported.
    """
    case.sender.execute.assert_not_called()
    case.connection.DeleteContainer.assert_not_called()
    case.connection.ReadContainer.assert_not_called()
    case.client_context.container_metadata.set_properties.assert_not_called()
