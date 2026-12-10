# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for
# license information.
# -------------------------------------------------------------------------
"""Offline tests for replacing throughput: the request built and the options it accepts."""

from __future__ import annotations
from common.typed_requests import partition_key_header_text
from common.typed_requests import wire_headers, settings_options, settings_from_options
from common.sdk_subprocess import sdk_python_command
from common.local_cosmos_server import local_cosmos_server

from copy import deepcopy
from contextlib import contextmanager
import json
import os
import subprocess
import time
from types import SimpleNamespace

import pytest

from azure.cosmos._backend.operations import OP_REPLACE_THROUGHPUT, OP_TO_BINDING_FUNCTION_NAME
from azure.cosmos._helpers._request_throughput import build_replace_throughput_request
from azure.cosmos._helpers._throughput_requests import (
    build_replace_throughput_from_context,
)

_OFFER = {"id": "offer", "_self": "offers/AAAAAA==/", "content": {"offerThroughput": 500}}


@pytest.mark.parametrize("resource_link", ["dbs/db", "dbs/db/colls/coll"])
def test_replace_preparation_preserves_offer_and_headers(resource_link):
    """Building a throughput replacement targets the right offer and keeps the caller's inputs.

    - The offer id is taken from its ``_self`` link, so the right offer is replaced.
    - The body is the whole offer, unchanged.
    - The etag condition becomes an ``if-match`` header, so a change made by someone
      else in the meantime is not overwritten.
    - The caller's activity id and session token and the client's default
      headers are kept.
    - The timeout and excluded locations become request settings, not headers.

    Both database and container links are checked. The partition key is empty
    because throughput settings have no partition key.
    """
    options = {
        "containerRID": "owner-rid",
        "excludedLocations": ["West US"],
        "timeout": 12,
        "accessCondition": {"type": "IfMatch", "condition": '"etag"'},
        "initialHeaders": {"X-MS-ACTIVITY-ID": "caller", "X-MS-SESSION-TOKEN": "raw-session"},
    }
    original = deepcopy((_OFFER, options))
    kwargs = dict(
        client_context=SimpleNamespace(default_headers={"Authorization": "SDK default"}),
        resource_link=resource_link,
        offer=_OFFER,
        options=options,
    )
    prepared = build_replace_throughput_from_context(**kwargs)
    assert (_OFFER, options) == original
    assert prepared.op == OP_REPLACE_THROUGHPUT == OP_TO_BINDING_FUNCTION_NAME[OP_REPLACE_THROUGHPUT]
    assert prepared.container_link == resource_link
    assert partition_key_header_text(prepared) == "[]"
    assert prepared.item_id == "AAAAAA=="
    assert json.loads(prepared.body_bytes) == _OFFER
    assert wire_headers(prepared) == {
        "authorization": "SDK default",
        "x-ms-cosmos-intended-collection-rid": "owner-rid",
        "x-ms-activity-id": "caller",
        "x-ms-session-token": "raw-session",
        "if-match": '"etag"',
    }
    assert settings_options(prepared) == {"excludedLocations": ["West US"], "timeout_seconds": 12}


def test_replace_builder_requires_offer_identity():
    """An offer with no ``_self`` link raises a KeyError naming ``_self``.

    The link identifies which offer to replace, so the request cannot be built without it.
    """
    with pytest.raises(KeyError, match="_self"):
        build_replace_throughput_request(
            resource_link="dbs/db",
            offer_body={"content": {}},
            request_options={},
            default_headers={},
        )


@contextmanager
def _driver_session():
    """Create a real client handle against a local fake server that returns account details."""
    from azure.cosmos import ConnectionPoolOptions, CosmosClient, CosmosRuntime

    runtime = CosmosRuntime.create(connection_pool=ConnectionPoolOptions(proxy_allowed=False))
    with local_cosmos_server() as server:
        with CosmosClient(server.endpoint, "ZmFrZQ==", runtime=runtime) as client:
            handle = client._adapter._ensure_driver_handle(deadline=time.monotonic() + 5)
            assert [request.path for request in server.requests] == ["/"]
            yield SimpleNamespace(handle=handle, requests=server.requests)


@pytest.mark.parametrize("asynchronous", [False, True])
def test_replacement_accepts_deadline_and_attempt_controls(asynchronous):
    # Runs in a separate process so the mocked clocks used by other tests do not affect it.
    """The replace call accepts the timeout and attempt-reporting options and rejects a zero timeout."""
    result = subprocess.run(
        sdk_python_command(
            "from replace_throughput.test_replace_throughput_requests_unit "
            "import _check_replacement_controls; "
            f"_check_replacement_controls({asynchronous!r})"
        ),
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr


def _check_replacement_controls(asynchronous):
    # This subprocess's loopback server supports HTTP/1.x, not HTTP/2.
    os.environ["AZURE_COSMOS_CONNECTION_POOL_IS_HTTP2_ALLOWED"] = "false"
    from azure.cosmos import _rust

    prepared = build_replace_throughput_request(
        resource_link="dbs/db",
        offer_body=_OFFER,
        request_options={},
        default_headers={},
    )
    function = _rust.replace_throughput_async if asynchronous else _rust.replace_throughput
    with _driver_session() as driver:
        # With a real handle, the call gets as far as checking the timeout.
        with pytest.raises(ValueError, match="timeout_seconds must be positive"):
            function(driver.handle, prepared, timeout_seconds=0, include_attempts=True)
        assert [request.path for request in driver.requests] == ["/"]
    assert not hasattr(_rust, "read_offer")
    assert not hasattr(_rust, "replace_offer")
