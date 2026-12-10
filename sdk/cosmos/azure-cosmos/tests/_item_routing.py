# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
from contextlib import contextmanager
from unittest.mock import patch
from urllib.parse import urlsplit

import pytest

from azure.cosmos import _rust


def needs_python_transport(*case):
    return pytest.param(*case, marks=pytest.mark.skip(
        reason="Queries and read-all do not accept a custom transport, so this test cannot make one region fail."
    ))



def regional_endpoint(endpoint, region):
    """Return the account URL for one region, for example contoso-eastus for East US."""
    url = urlsplit(endpoint)
    account = url.hostname.split(".", 1)[0]
    suffix = "".join(region.lower().split()).replace("-", "").replace("_", "")
    return url._replace(netloc=url.netloc.lower().replace(account, f"{account}-{suffix}", 1)).geturl()


needs_account_regions = pytest.mark.skipif(
    not hasattr(_rust, "_debug_cached_account_regions"),
    reason="Finding the account's write regions needs a package built with the test-probes feature.",
)


def _normalize(region):
    return region.replace(" ", "").lower()


def account_regions(client):
    """Return the account's (write regions, read regions) as seen by the client.

    Call this after the client has sent at least one request.
    """
    handle = client.client_connection.item_client._handle
    assert handle is not None, "The client has not sent a request yet"
    return _rust._debug_cached_account_regions(handle)


def expected_write_region(regions, expected):
    """Return the region a write should go to.

    An account with one write region sends every write there. On an account with more
    than one write region, "Default" means the first write region.
    """
    writes, _ = regions
    assert writes, "The account has no write regions"
    return writes[0] if len(writes) == 1 or expected == "Default" else expected


def assert_regions(regions, expected):
    """Check that the recorded regions are exactly the expected ones."""
    assert regions == {_normalize(name) for name in expected}, (regions, expected)


@contextmanager
def record_item_regions(method):
    """Record the regions that the item requests went to, in the set this yields."""
    send = getattr(_rust, method)
    regions = set()

    def record(result, include_attempts):
        response, diagnostics = result
        # A query cursor can finish without sending another request.
        if diagnostics is None:
            assert method.startswith("fetch_page_with_cursor") and not response[2], "Missing item request diagnostics"
        else:
            attempts = diagnostics["attempts"]
            assert not diagnostics["error"], diagnostics["error"]
            assert diagnostics["request_count"] == len(attempts), "Missing driver attempts"
            for attempt in attempts:
                assert attempt["region"], "Missing region on a driver attempt"
                regions.add(_normalize(attempt["region"]))
        return result if include_attempts else response

    def sync_send(*args, include_attempts=False, **kwargs):
        return record(send(*args, include_attempts=True, **kwargs), include_attempts)

    async def async_send(*args, include_attempts=False, **kwargs):
        return record(await send(*args, include_attempts=True, **kwargs), include_attempts)

    with patch.object(_rust, method, async_send if method.endswith("_async") else sync_send):
        yield regions


@contextmanager
def check_item_regions(method, expected):
    """Check which regions the item requests went to."""
    with record_item_regions(method) as regions:
        yield
    assert_regions(regions, expected)
