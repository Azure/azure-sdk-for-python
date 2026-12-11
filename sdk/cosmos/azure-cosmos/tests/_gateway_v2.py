# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Helpers for live tests that must run against a Gateway V2 account."""
import ipaddress
import os
from contextlib import contextmanager
from unittest.mock import patch
from urllib.parse import urlsplit

from azure.cosmos import _rust


def _is_loopback(hostname):
    if hostname == "localhost" or hostname.endswith(".localhost"):
        return True
    try:
        return ipaddress.ip_address(hostname).is_loopback
    except ValueError:
        return False


def _endpoint_port(endpoint):
    try:
        return endpoint.port
    except ValueError:
        return -1


def check_gateway_v2_account(host):
    """Stop the test unless ``host`` is the account the pipeline named as the Gateway V2 target.

    The test writes data before it can tell which gateway served the read, so it refuses
    to run against any other account.
    """
    if not os.environ.get("ACCOUNT_KEY", "").strip():
        raise ValueError("Gateway V2 live tests require ACCOUNT_KEY")
    target = os.environ.get("COSMOS_GATEWAY_V2_ACCOUNT_HOST", "").strip()
    if not target:
        raise ValueError("Gateway V2 live tests require COSMOS_GATEWAY_V2_ACCOUNT_HOST")
    endpoint = urlsplit(host)
    hostname = endpoint.hostname or ""
    if (
        host != os.environ.get("ACCOUNT_HOST")
        or host != target
        or endpoint.scheme != "https"
        or endpoint.username is not None
        or not hostname
        or _is_loopback(hostname)
        or _endpoint_port(endpoint) not in (None, 443)
        or endpoint.path not in ("", "/")
        or endpoint.query
        or endpoint.fragment
    ):
        raise ValueError(
            "Gateway V2 live tests require ACCOUNT_HOST to equal COSMOS_GATEWAY_V2_ACCOUNT_HOST, "
            "an HTTPS account endpoint on port 443"
        )


@contextmanager
def record_read_requests():
    """Record each request behind sync ``read_item`` calls, in the list this yields.

    Each entry says which pipeline sent the request (``data_plane`` or ``metadata``) and
    which transport carried it (for example ``gateway_v2``). Needs a test-probes build.
    """
    send = _rust.read_item
    requests = []

    def read(*args, **kwargs):
        response, payload = send(*args, **kwargs, include_fault_diagnostics=True)
        requests.extend(payload["requests"])
        return response

    with patch.object(_rust, "read_item", read):
        yield requests


def assert_gateway_v2_read(requests):
    """Check that every data request behind a read went through Gateway V2.

    Metadata lookups, such as reading the container, may use the standard gateway.
    """
    attempts = [request["transport"] for request in requests if request["pipeline"] == "data_plane"]
    assert attempts, "The read sent no data-plane request"
    assert set(attempts) == {"gateway_v2"}, f"Unexpected read transports: {attempts}"
