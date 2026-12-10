# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Helpers for live tests that must run against a Gateway V2 account."""
import ipaddress
import os
import re
from urllib.parse import urlsplit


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


def assert_gateway_v2_read(headers):
    """Check that every data request behind a response went through Gateway V2.

    The SDK adds a ``transports=[...]`` list to the ``x-ms-cosmos-sdk-diagnostics`` response
    header, with one ``kind/transport`` entry per request, for example ``data_plane/gateway_v2``.
    """
    summary = headers.get("x-ms-cosmos-sdk-diagnostics", "")
    attempts = [
        entry.strip()
        for group in re.findall(r"\btransports=\[([^\]]*)\]", summary)
        for entry in group.split(",")
        if entry.strip().startswith("data_plane/")
    ]
    assert attempts, "Read diagnostics contain no data-plane transport"
    assert set(attempts) == {"data_plane/gateway_v2"}, f"Unexpected read transports: {attempts}"
