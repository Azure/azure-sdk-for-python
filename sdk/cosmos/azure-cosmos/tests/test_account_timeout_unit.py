# The MIT License (MIT)
# Copyright (c) Microsoft Corporation. All rights reserved.

"""Account-read timeout retries through the pipeline, without network access."""

import json
import os
import unittest
from unittest.mock import patch

import pytest
import requests
from azure.core.exceptions import ServiceRequestError, ServiceResponseError
from azure.core.pipeline.transport import HttpRequest, HttpResponse

from azure.cosmos import CosmosClient, documents
from azure.cosmos.aio import CosmosClient as CosmosClientAsync
from azure.cosmos._global_endpoint_manager import _GlobalEndpointManager
from _fault_injection_transport import FaultInjectionTransport
from _fault_injection_transport_async import FaultInjectionTransportAsync


pytestmark = pytest.mark.cosmosEmulator

HOST = "https://account-timeout-test.documents.azure.com/"
KEY = "a2V5"
MAX_RETRIES = 4
READ_TIMEOUTS = [0.01, 5, 25, 30, 30]


class AccountResponse(HttpResponse):
    def __init__(self):
        super().__init__(HttpRequest("GET", HOST), None)
        self.status_code = 200
        self.headers = {"Content-Type": "application/json"}
        self.content_type = "application/json"
        self.reason = "OK"

    def body(self):
        return json.dumps({
            "id": "account-timeout-test",
            "readableLocations": [{"name": "West US", "databaseAccountEndpoint": HOST}],
            "writableLocations": [{"name": "West US", "databaseAccountEndpoint": HOST}],
        }).encode("utf-8")


@pytest.fixture
def account_retry_settings(monkeypatch):
    monkeypatch.setenv("AZURE_COSMOS_HEALTH_CHECK_MAX_RETRIES", str(MAX_RETRIES))
    monkeypatch.setenv("AZURE_COSMOS_HEALTH_CHECK_RETRY_AFTER_MS", "0")


def account_connection_policy():
    policy = documents.ConnectionPolicy()
    policy.DBAReadTimeout = READ_TIMEOUTS[0]
    policy.DBAConnectionTimeout = 0.02
    policy.ReadTimeout = 30
    return policy


@pytest.mark.usefixtures("account_retry_settings")
@pytest.mark.parametrize("error_type,cause_type", [
    (ServiceResponseError, requests.exceptions.ReadTimeout),
    (ServiceRequestError, requests.exceptions.ConnectTimeout),
])
@pytest.mark.parametrize("failure_count", [1, MAX_RETRIES, None], ids=["recover", "last-retry", "exhaust"])
def test_account_timeout_retries(error_type, cause_type, failure_count):
    transport = FaultInjectionTransport()
    errors = []

    def inject_timeout(request):
        error = error_type("Injected account timeout", error=cause_type())
        errors.append(error)
        return error

    transport.add_fault(
        FaultInjectionTransport.predicate_is_database_account_call,
        inject_timeout,
        max_inner_count=failure_count,
        after_max_count=AccountResponse(),
    )
    # Observe the actual transport options without bypassing fault injection or retry policies.
    with patch.object(transport, "send", wraps=transport.send) as send, patch.object(
        _GlobalEndpointManager, "_start_background_refresh"
    ), patch.object(
        requests.Session, "request", side_effect=AssertionError("Unexpected network request")
    ):
        try:
            if failure_count is None:
                with pytest.raises(error_type) as caught:
                    CosmosClient(HOST, KEY, transport=transport, connection_policy=account_connection_policy())
                assert caught.value is errors[-1]
            else:
                with CosmosClient(
                    HOST, KEY, transport=transport, connection_policy=account_connection_policy()
                ) as client:
                    assert client.client_connection._global_endpoint_manager._database_account_cache is not None
        finally:
            transport.close()

    attempts = MAX_RETRIES + 1 if failure_count is None else failure_count + 1
    assert send.call_count == attempts
    assert len(errors) == (attempts if failure_count is None else failure_count)
    assert [call.kwargs["read_timeout"] for call in send.call_args_list] == READ_TIMEOUTS[:attempts]
    assert [call.kwargs["connection_timeout"] for call in send.call_args_list] == [0.02] * attempts


class TestAccountTimeoutAsync(unittest.IsolatedAsyncioTestCase):
    async def test_account_timeout_retries_async(self):
        for error_type in (ServiceResponseError, ServiceRequestError):
            for failure_count in (1, MAX_RETRIES, None):
                with self.subTest(error_type=error_type, failure_count=failure_count):
                    await self._check_timeout_retries(error_type, failure_count)

    async def _check_timeout_retries(self, error_type, failure_count):
        transport = FaultInjectionTransportAsync()
        errors = []

        async def inject_timeout(request):
            error = error_type("Injected account timeout", error=TimeoutError())
            errors.append(error)
            return error

        transport.add_fault(
            FaultInjectionTransport.predicate_is_database_account_call,
            inject_timeout,
            max_inner_count=failure_count,
            after_max_count=AccountResponse(),
        )
        with patch.dict(os.environ, {
            "AZURE_COSMOS_HEALTH_CHECK_MAX_RETRIES": str(MAX_RETRIES),
            "AZURE_COSMOS_HEALTH_CHECK_RETRY_AFTER_MS": "0",
        }), patch.object(transport, "send", wraps=transport.send) as send, patch(
            "aiohttp.ClientSession._request", side_effect=AssertionError("Unexpected network request")
        ):
            client = CosmosClientAsync(
                HOST, KEY, transport=transport, connection_policy=account_connection_policy()
            )
            try:
                if failure_count is None:
                    with self.assertRaises(error_type) as caught:
                        async with client:
                            self.fail("Account initialization should time out")
                    self.assertIs(caught.exception, errors[-1])
                else:
                    async with client:
                        self.assertIsNotNone(
                            client.client_connection._global_endpoint_manager._database_account_cache
                        )
            finally:
                await client.close()

        attempts = MAX_RETRIES + 1 if failure_count is None else failure_count + 1
        self.assertEqual(send.call_count, attempts)
        self.assertEqual(len(errors), attempts if failure_count is None else failure_count)
        self.assertEqual(
            [call.kwargs["read_timeout"] for call in send.call_args_list], READ_TIMEOUTS[:attempts]
        )
        self.assertEqual(
            [call.kwargs["connection_timeout"] for call in send.call_args_list], [0.02] * attempts
        )
