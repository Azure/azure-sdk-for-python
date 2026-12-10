# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
# cspell:ignore Dmaster
"""Offline checks for migrated fixtures; these do not prove live regional parity."""
import io
import json
import ssl
import warnings
from contextlib import nullcontext
from http.server import BaseHTTPRequestHandler
from threading import Thread
from types import SimpleNamespace
from urllib.error import HTTPError
from unittest.mock import AsyncMock, Mock

import pytest

from azure.cosmos.exceptions import CosmosHttpResponseError
from common.local_cosmos_server import LocalHTTPServer
from config import account_discovery
from routing import regional_seed

from read_item._routing import CONTAINER_ID, ReadRoutingCapture
from read_item import test_read_consistency_emulator as consistency


@pytest.fixture(autouse=True)
def clear_emulator_tls_opt_in(monkeypatch):
    monkeypatch.delenv("COSMOS_TEST_ALLOW_INSECURE_EMULATOR_TLS", raising=False)


def _payload():
    return {
        "activity_id": "read-operation", "request_count": 1, "retained_request_count": 1,
        "result_status": 200,
        "requests": [{"pipeline": "data_plane", "region": "westus",
                      "endpoint": "https://account-westus.documents.azure.com/", "status": 200}],
    }


@pytest.mark.asyncio
@pytest.mark.parametrize("asynchronous", [False, True])
async def test_read_capture_preserves_native_result_and_exclusions(monkeypatch, asynchronous):
    if asynchronous:
        from azure.cosmos.aio._backend import binding_adapter as module
    else:
        from azure.cosmos._backend import binding_adapter as module
    response = (200, 0, {}, b'{"id":"doc1"}', None)
    native = (AsyncMock if asynchronous else Mock)(return_value=(response, _payload()))
    other = Mock()
    monkeypatch.setattr(module, "_binding_function_for_op", lambda op: native if op == "read_item" else other)
    capture = ReadRoutingCapture(monkeypatch, asynchronous=asynchronous)
    prepared = SimpleNamespace(
        container_link=f"dbs/db/colls/{CONTAINER_ID}", item_id="doc1",
        settings=SimpleNamespace(excluded_locations=("East US",)),
    )
    result = module._binding_function_for_op("read_item")("handle", prepared, timeout_seconds=5)
    if asynchronous:
        result = await result
        native.assert_awaited_once()
    assert result is response
    native.assert_called_once_with("handle", prepared, timeout_seconds=5, include_fault_diagnostics=True)
    assert module._binding_function_for_op("create_item") is other
    capture.assert_destination("db", ["East US"], ["West US"])


@pytest.mark.parametrize("fault", ["wrong-region", "incomplete-history", "metadata-only", "wrong-item"])
def test_read_capture_rejects_misleading_routing_evidence(monkeypatch, fault):
    capture = ReadRoutingCapture(monkeypatch)
    payload = _payload()
    prepared = SimpleNamespace(
        container_link=f"dbs/db/colls/{CONTAINER_ID}", item_id="doc1", settings=SimpleNamespace(excluded_locations=None)
    )
    if fault == "wrong-region":
        payload["requests"][0]["region"] = "eastus"
    elif fault == "incomplete-history":
        payload["request_count"] = 2
    elif fault == "metadata-only":
        payload["requests"][0]["pipeline"] = "metadata"
    else:
        prepared.item_id = "another-item"
    capture.calls.append((prepared, payload))
    with pytest.raises(AssertionError):
        capture.assert_destination("db", None, ["West US"])


@pytest.mark.parametrize("status,sub_status,recovers,attempts", [
    (404, 1013, True, 2), (404, 0, False, 2), (403, 5302, False, 1), (401, 0, False, 1),
])
def test_regional_seed_wait(monkeypatch, status, sub_status, recovers, attempts):
    failure = CosmosHttpResponseError(status_code=status, sub_status=sub_status)
    container = Mock()
    container.read_item.side_effect = [failure, {"id": "seed"} if recovers else failure]
    client = Mock()
    client.get_database_client.return_value.get_container_client.return_value = container
    factory = Mock(return_value=nullcontext(client))
    monkeypatch.setattr(regional_seed.clients, "create_data_client", factory)
    clock = Mock()
    clock.monotonic.side_effect = [0, 0, 0, 1, 60]
    monkeypatch.setattr(regional_seed, "time", clock)
    if recovers:
        regional_seed.wait_for_regional_seed("db", "orders", "seed", "pk", regions=["home", "other"], target="other")
    else:
        with pytest.raises(CosmosHttpResponseError) as caught:
            regional_seed.wait_for_regional_seed("db", "orders", "seed", "pk", regions=["home", "other"], target="other")
        assert caught.value is failure
    factory.assert_called_once_with(preferred_locations=["other"], excluded_locations=["home"])
    assert container.read_item.call_count == attempts


@pytest.mark.parametrize("level,multi_write,expected", [
    ("Strong", False, True), ("Strong", True, False), ("Session", False, False),
])
@pytest.mark.parametrize("opt_in", [None, "0", "1"])
@pytest.mark.parametrize("endpoint,loopback", [
    ("https://account.invalid/", False),
    ("https://localhost:8081/", True),
    ("https://127.0.0.1:8081/", True),
    ("https://localhost.account.invalid/", False),
    ("https://127.0.0.1.account.invalid/", False),
    ("https://localhost@account.invalid/", False),
])
def test_consistency_fixture_reads_account_without_legacy_sdk(
    monkeypatch, level, multi_write, expected, endpoint, loopback, opt_in
):
    if opt_in is not None:
        monkeypatch.setenv("COSMOS_TEST_ALLOW_INSECURE_EMULATOR_TLS", opt_in)
    verify = not (loopback and opt_in == "1")
    document = {
        "userConsistencyPolicy": {"defaultConsistencyLevel": level},
        "enableMultipleWriteLocations": multi_write,
    }
    response = io.BytesIO(json.dumps(document).encode())
    request = Mock(return_value=response)
    opener = Mock(return_value=SimpleNamespace(open=request))
    monkeypatch.setattr(account_discovery, "build_opener", opener)
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        assert consistency._account_supports_strong_reads(endpoint, "ZmFrZQ==") is expected
    if verify:
        assert not caught
    else:
        assert len(caught) == 1
        assert caught[0].category is RuntimeWarning
        assert "COSMOS_TEST_ALLOW_INSECURE_EMULATOR_TLS=1" in str(caught[0].message)
    context = opener.call_args.args[0]._context
    assert context.check_hostname is verify
    assert context.verify_mode == (ssl.CERT_REQUIRED if verify else ssl.CERT_NONE)
    sent = request.call_args.args[0]
    assert sent.get_method() == "GET"
    assert sent.full_url == endpoint
    assert sent.get_header("Authorization").startswith("type%3Dmaster%26ver%3D1.0%26sig%3D")
    assert request.call_args.kwargs["timeout"] == 30


def test_consistency_fixture_propagates_account_discovery_failure(monkeypatch):
    failure = OSError("account unavailable")
    monkeypatch.setattr(
        account_discovery, "build_opener", Mock(return_value=SimpleNamespace(open=Mock(side_effect=failure)))
    )
    with pytest.raises(OSError) as caught:
        consistency._account_supports_strong_reads("https://account.invalid/", "ZmFrZQ==")
    assert caught.value is failure


@pytest.mark.parametrize("status", [301, 302, 303, 307, 308])
def test_consistency_fixture_does_not_follow_account_redirects(status):
    requests = []

    class RedirectHandler(BaseHTTPRequestHandler):
        def do_GET(self):
            requests.append(self.path)
            self.send_response(status if self.path == "/" else 500)
            self.send_header("Location", "/redirected")
            self.end_headers()

        def log_message(self, format, *args):
            pass

    with LocalHTTPServer(("127.0.0.1", 0), RedirectHandler) as server:
        worker = Thread(target=server.serve_forever)
        worker.start()
        try:
            with pytest.raises(HTTPError) as caught:
                consistency._account_supports_strong_reads(
                    f"http://127.0.0.1:{server.server_port}/", "ZmFrZQ=="
                )
            assert caught.value.code == status
            caught.value.close()
            assert requests == ["/"]
        finally:
            server.shutdown()
            worker.join()
