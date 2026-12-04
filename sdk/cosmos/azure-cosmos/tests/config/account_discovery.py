# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Read live test prerequisites independently of the SDK under test."""

import base64
from email.utils import formatdate
import hashlib
import hmac
import json
import os
import ssl
from urllib.parse import quote, urlparse
from urllib.request import HTTPRedirectHandler, HTTPSHandler, Request, build_opener
import warnings


class _NoAccountRedirect(HTTPRedirectHandler):
    """Stop the account request from following redirects."""
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def read_account(endpoint, key):
    """Read the account properties over HTTPS without using the SDK.

    Plain HTTP is allowed only for localhost.
    """
    return _request_json(endpoint, key, "GET", "", "", "")


def create_test_udf(endpoint, key, container_link, definition):
    """Deploy a test function so the query client only has to invoke it."""
    return _request_json(endpoint, key, "POST", "udfs", container_link, f"{container_link}/udfs", definition)


def _request_json(endpoint, key, method, resource_type, resource_link, path, body=None):
    address = urlparse(endpoint)
    if address.scheme != "https" and not (
        address.scheme == "http" and address.hostname in ("localhost", "127.0.0.1")
    ):
        raise ValueError("Account discovery requires HTTPS")
    context = ssl.create_default_context()
    if (
        os.environ.get("COSMOS_TEST_ALLOW_INSECURE_EMULATOR_TLS") == "1"
        and address.hostname in ("localhost", "127.0.0.1")
    ):
        warnings.warn(
            "Account discovery TLS certificate verification is disabled by "
            "COSMOS_TEST_ALLOW_INSECURE_EMULATOR_TLS=1; use only with a trusted local emulator.",
            RuntimeWarning,
            stacklevel=2,
        )
        context.check_hostname = False
        context.verify_mode = ssl.CERT_NONE
    opener = build_opener(HTTPSHandler(context=context), _NoAccountRedirect())
    date = formatdate(usegmt=True)
    payload = f"{method.lower()}\n{resource_type}\n{resource_link}\n{date.lower()}\n\n".encode("utf-8")
    signature = base64.b64encode(hmac.new(base64.b64decode(key), payload, hashlib.sha256).digest()).decode()
    headers = {
        "authorization": quote(f"type=master&ver=1.0&sig={signature}", safe=""),
        "x-ms-date": date, "x-ms-version": "2018-12-31",
    }
    data = None
    if body is not None:
        headers["Content-Type"] = "application/json"
        data = json.dumps(body).encode("utf-8")
    url = f"{endpoint.rstrip('/')}/{path}" if path else endpoint
    request = Request(url, method=method, headers=headers, data=data)
    with opener.open(request, timeout=30) as response:
        return json.load(response)
