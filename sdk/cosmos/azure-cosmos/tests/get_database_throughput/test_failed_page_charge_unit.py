# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Request charges reported when a throughput lookup fails on its second page.

Each case runs a real client against a small local HTTP server. Reading the database
costs 1 RU and the first page of the throughput query costs 2 RU. The second page then
fails.
"""

import asyncio
import os
import subprocess
import time

import pytest
from azure.core.credentials import AccessToken
from azure.core.exceptions import ClientAuthenticationError, ServiceRequestError

from common.local_cosmos_server import local_cosmos_server
from common.sdk_subprocess import sdk_python_command


@pytest.mark.parametrize("surface", ["sync", "async"])
@pytest.mark.parametrize("failure,expected", [
    pytest.param("token", "3.0", id="token-fails-before-the-page-is-sent"),
    pytest.param("token-timeout", "3.0", id="token-times-out-before-the-page-is-sent"),
    pytest.param("charged", "6.0", id="service-error-with-a-charge"),
    pytest.param("uncharged", "unknown", id="service-error-without-a-charge"),
])
def test_failed_second_page_reports_the_total_charge(surface, failure, expected):
    """The total includes every completed request. If one reply has no charge, the total
    is unknown, so no total is reported.
    """
    # Run each case in a new Python process so settings from other tests can't affect it.
    result = subprocess.run(
        sdk_python_command(
            "from get_database_throughput.test_failed_page_charge_unit import _check_failed_page\n"
            "_check_failed_page(*sys.argv[1:])", surface, failure, expected,
        ),
        capture_output=True, text=True, timeout=30, check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr


def _check_failed_page(surface, failure, expected):
    os.environ["AZURE_COSMOS_CONNECTION_POOL_IS_HTTP2_ALLOWED"] = "false"
    from azure.cosmos import ConnectionPoolOptions, CosmosClient, CosmosRuntime
    from azure.cosmos.aio import CosmosClient as AsyncCosmosClient
    from azure.cosmos.exceptions import CosmosHttpResponseError

    errors = {
        "token": ClientAuthenticationError("AADSTS7000222: the client secret has expired"),
        "token-timeout": TimeoutError("the token request timed out"),
    }
    first_page_sent = False

    class Credential:
        def get_token(self, *scopes, **kwargs):
            if first_page_sent and failure in errors:
                raise errors[failure]
            # The client replaces a token within 5 minutes of its expiry, so it asks again for every request.
            return AccessToken("token", int(time.time()) + 60)

    def respond(request):
        nonlocal first_page_sent
        path = request.path.rstrip("/")
        if request.method == "GET" and path == "/dbs/db":
            return 200, {"id": "db", "_rid": "AQAAAA==", "_self": "dbs/AQAAAA==/"}, {"x-ms-request-charge": "1"}
        assert (request.method, path) == ("POST", "/offers")
        if not first_page_sent:
            first_page_sent = True
            return 200, {"Offers": []}, {"x-ms-request-charge": "2", "x-ms-continuation": "page-two"}
        charge = {"x-ms-request-charge": "3"} if failure == "charged" else {}
        return 400, {"code": "BadRequest", "message": "page two failed"}, charge

    seen = []
    runtime = CosmosRuntime.create(connection_pool=ConnectionPoolOptions(proxy_allowed=False))
    options = {"runtime": runtime, "diagnostics_handler": seen.append}
    expected_type = type(errors[failure]) if failure in errors else CosmosHttpResponseError
    with local_cosmos_server(respond) as server:
        if surface == "async":
            async def lookup():
                async with AsyncCosmosClient(server.endpoint, Credential(), **options) as client:
                    with pytest.raises(expected_type) as raised:
                        await client.get_database_client("db").get_throughput()
                    return raised.value, client.client_connection.last_response_headers

            error, last_headers = asyncio.run(lookup())
        else:
            with CosmosClient(server.endpoint, Credential(), **options) as client:
                with pytest.raises(expected_type) as raised:
                    client.get_database_client("db").get_throughput()
                error, last_headers = raised.value, client.client_connection.last_response_headers
        pages = [request for request in server.requests if request.path.rstrip("/") == "/offers"]

    assert len(pages) == (1 if failure in errors else 2)
    if failure in errors:
        assert error is errors[failure]
    total = None if expected == "unknown" else float(expected)
    reported = [last_headers.get("x-ms-request-charge")]
    if failure not in errors:
        reported.append(error.headers.get("x-ms-request-charge"))
    assert [None if charge is None else float(charge) for charge in reported] == [total] * len(reported)
    assert [details.request_charge for details in seen] == [total]


class ReadOnlyHeadersError(ClientAuthenticationError):
    """An authentication error whose headers can't be changed."""

    @property
    def headers(self):
        return None


@pytest.mark.parametrize("surface", ["sync", "async"])
@pytest.mark.parametrize("kind", [
    "read-only-headers", "own-headers", "timeout", "connection", "timeout-with-own-diagnostics",
])
def test_credential_error_raised_twice_reports_each_operation(surface, kind):
    """A credential can raise the same error object for several operations. The client
    never adds headers to that object or replaces diagnostics the credential put on it.
    Diagnostics that the client added must describe the latest operation.
    """
    result = subprocess.run(
        sdk_python_command(
            "from get_database_throughput.test_failed_page_charge_unit import _check_repeated_error\n"
            "_check_repeated_error(*sys.argv[1:])", surface, kind,
        ),
        capture_output=True, text=True, timeout=30, check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr


def _check_repeated_error(surface, kind):
    os.environ["AZURE_COSMOS_CONNECTION_POOL_IS_HTTP2_ALLOWED"] = "false"
    from azure.cosmos import ConnectionPoolOptions, CosmosClient, CosmosRuntime
    from azure.cosmos.aio import CosmosClient as AsyncCosmosClient

    error = {
        "read-only-headers": ReadOnlyHeadersError, "own-headers": ClientAuthenticationError,
        "connection": ServiceRequestError,
    }.get(kind, TimeoutError)("the token request failed")
    own_headers = {"x-ms-request-charge": "from the credential"}
    own_diagnostics = object()
    if kind == "own-headers":
        error.headers = own_headers
    if kind == "timeout-with-own-diagnostics":
        error.diagnostics = own_diagnostics
    token_fails = False
    page_charge = None

    class Credential:
        def get_token(self, *scopes, **kwargs):
            if token_fails:
                raise error
            # The client replaces a token within 5 minutes of its expiry, so it asks again for every request.
            return AccessToken("token", int(time.time()) + 60)

    def respond(request):
        nonlocal token_fails
        if request.path.rstrip("/") == "/dbs/db":
            return 200, {"id": "db", "_rid": "AQAAAA==", "_self": "dbs/AQAAAA==/"}, {"x-ms-request-charge": "1"}
        token_fails = True
        return 200, {"Offers": []}, {"x-ms-request-charge": page_charge, "x-ms-continuation": "page-two"}

    seen = []

    async def finish(result):
        return await result if hasattr(result, "__await__") else result

    async def run(endpoint):
        nonlocal token_fails, page_charge
        runtime = CosmosRuntime.create(connection_pool=ConnectionPoolOptions(proxy_allowed=False))
        client_type = AsyncCosmosClient if surface == "async" else CosmosClient
        client = client_type(endpoint, Credential(), runtime=runtime, diagnostics_handler=seen.append)
        database = client.get_database_client("db")
        try:
            # The first lookup also reads the database (1 RU). The second uses the saved details.
            for page_charge, total in (("2", 3), ("7", 7)):
                token_fails = False
                with pytest.raises(type(error)) as raised:
                    await finish(database.get_throughput())
                assert raised.value is error
                assert seen[-1].request_charge == total
                assert float(client.client_connection.last_response_headers["x-ms-request-charge"]) == total
                if kind in ("timeout", "connection"):
                    assert error.diagnostics is seen[-1]
            token_fails = True
            with pytest.raises(type(error)):
                await finish(database.read())
            if kind in ("timeout", "connection"):
                assert error.diagnostics is seen[-1] and error.diagnostics.operation_name == "read_database"
        finally:
            await finish(client.close())

    with local_cosmos_server(respond) as server:
        asyncio.run(run(server.endpoint))
    assert len(seen) == 3
    if kind == "own-headers":
        assert error.headers is own_headers and own_headers == {"x-ms-request-charge": "from the credential"}
    elif kind != "read-only-headers":
        assert not hasattr(error, "headers")
    if kind == "timeout-with-own-diagnostics":
        assert error.diagnostics is own_diagnostics
