# The MIT License (MIT)
# Copyright (c) Microsoft Corporation. All rights reserved.

from concurrent.futures import ThreadPoolExecutor
from unittest.mock import MagicMock

import pytest
from requests.structures import CaseInsensitiveDict

from azure.cosmos import _retry_utility, exceptions
from azure.cosmos._request_object import RequestObject
from azure.cosmos._retry_options import RetryOptions
from azure.cosmos.documents import ConnectionPolicy, _OperationType
from azure.cosmos.http_constants import HttpHeaders, ResourceType, StatusCodes


def _client_and_manager():
    client = MagicMock()
    client.connection_policy = ConnectionPolicy()
    client.connection_policy.RetryOptions = RetryOptions(2, 1)
    client._container_properties_cache = {}
    client.last_response_headers = CaseInsensitiveDict({
        HttpHeaders.Continuation: "query-continuation",
        HttpHeaders.SessionToken: "query-session",
    })
    manager = MagicMock()
    manager.is_per_partition_automatic_failover_applicable.return_value = False
    manager.is_circuit_breaker_applicable.return_value = False
    return client, manager


def _error(status_code, headers):
    return exceptions.CosmosHttpResponseError(
        response=exceptions._InternalCosmosException(status_code, headers),
    )


@pytest.mark.parametrize("resource_type", [ResourceType.DatabaseAccount, ResourceType.Document])
@pytest.mark.parametrize("fails", [False, True])
def test_competing_request_does_not_mutate_query_headers(resource_type, fails):
    client, manager = _client_and_manager()
    query_headers = client.last_response_headers
    expected = query_headers.copy()
    iterator = iter(query_headers)
    next(iterator)
    request = RequestObject(resource_type, _OperationType.Read, {})
    response_headers = CaseInsensitiveDict({HttpHeaders.SessionToken: "writer-session"})
    error = _error(StatusCodes.BAD_REQUEST, response_headers)

    def execute(_manager, _request):
        if fails:
            raise error
        return {"id": "writer"}, response_headers

    with ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(_retry_utility.Execute, client, manager, execute, request)
        if fails:
            with pytest.raises(exceptions.CosmosHttpResponseError) as raised:
                future.result(timeout=5)
            assert raised.value is error
            own_headers = error.headers
        else:
            body, own_headers = future.result(timeout=5)
            assert body == {"id": "writer"}

    # Resume the same OrderedDict iterator after the competing request finishes.
    assert list(iterator) == list(expected)[1:]
    assert query_headers == expected
    assert own_headers[HttpHeaders.SessionToken] == "writer-session"
    assert own_headers[HttpHeaders.ThrottleRetryCount] == 0
    assert own_headers[HttpHeaders.ThrottleRetryWaitTimeInMs] == 0
    if fails:
        assert client.last_response_headers is own_headers
        assert response_headers == {HttpHeaders.SessionToken: "writer-session"}


@pytest.mark.parametrize("fails", [False, True])
def test_throttle_statistics_belong_to_request_after_retries(fails, monkeypatch):
    client, manager = _client_and_manager()
    previous_headers = client.last_response_headers
    request = RequestObject(ResourceType.Document, _OperationType.Read, {})
    attempts = 0
    sleeps = []
    monkeypatch.setattr(_retry_utility.time, "sleep", sleeps.append)
    terminal_error = None

    def execute(_manager, _request):
        nonlocal attempts, terminal_error
        attempts += 1
        if fails or attempts < 3:
            terminal_error = _error(StatusCodes.TOO_MANY_REQUESTS, CaseInsensitiveDict({
                HttpHeaders.RetryAfterInMilliseconds: "1",
                HttpHeaders.SessionToken: "own-session",
            }))
            raise terminal_error
        return {"id": "item"}, CaseInsensitiveDict({HttpHeaders.SessionToken: "own-session"})

    if fails:
        with pytest.raises(exceptions.CosmosHttpResponseError) as raised:
            _retry_utility.Execute(client, manager, execute, request)
        assert raised.value is terminal_error
        headers = raised.value.headers
        assert client.last_response_headers is headers
    else:
        _, headers = _retry_utility.Execute(client, manager, execute, request)

    assert attempts == 3
    assert len(sleeps) == 2
    assert headers[HttpHeaders.ThrottleRetryCount] == 2
    assert headers[HttpHeaders.ThrottleRetryWaitTimeInMs] == 2
    assert headers[HttpHeaders.SessionToken] == "own-session"
    assert HttpHeaders.ThrottleRetryCount not in previous_headers


@pytest.mark.parametrize("items", [[], [{"id": "one"}], [{"id": "one"}, {"id": "two"}]])
def test_callback_preserves_inner_request_headers_and_result(items):
    client, manager = _client_and_manager()
    headers = client.last_response_headers
    headers[HttpHeaders.ThrottleRetryCount] = 2
    headers[HttpHeaders.ThrottleRetryWaitTimeInMs] = 10
    expected = headers.copy()

    assert _retry_utility.Execute(client, manager, lambda: items) is items
    assert client.last_response_headers is headers
    assert headers == expected


def test_callback_failure_preserves_checkpoint_and_inner_retry_statistics():
    client, manager = _client_and_manager()
    checkpoint = client.last_response_headers
    error = _error(StatusCodes.BAD_REQUEST, {
        HttpHeaders.ThrottleRetryCount: 2,
        HttpHeaders.ThrottleRetryWaitTimeInMs: 10,
    })

    def callback():
        raise error

    with pytest.raises(exceptions.CosmosHttpResponseError) as raised:
        _retry_utility.Execute(client, manager, callback)

    assert raised.value is error
    assert client.last_response_headers is checkpoint
    assert checkpoint == {
        HttpHeaders.Continuation: "query-continuation",
        HttpHeaders.SessionToken: "query-session",
    }
    assert error.headers[HttpHeaders.ThrottleRetryCount] == 2


def test_session_cleanup_uses_failed_request_headers():
    client, manager = _client_and_manager()
    request = RequestObject(ResourceType.Document, _OperationType.Read, {})
    request.should_clear_session_token_on_session_read_failure = True
    error = _error(StatusCodes.BAD_REQUEST, {HttpHeaders.SessionToken: "failed-session"})

    def execute(_manager, _request):
        raise error

    with pytest.raises(exceptions.CosmosHttpResponseError):
        _retry_utility.Execute(client, manager, execute, request)

    client.session.clear_session_token.assert_called_once_with(error.headers)
