# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
import logging
import re
from contextlib import contextmanager
from unittest.mock import patch
from urllib.parse import urlsplit

import pytest

from azure.cosmos import _rust


def needs_python_transport(*case):
    return pytest.param(*case, marks=pytest.mark.skip(
        reason="Queries, read-all and the change feed do not accept a custom transport, so this test cannot make "
               "one region fail."
    ))


def regional_endpoint(endpoint, region):
    """Return the account URL for one region, for example contoso-eastus for East US."""
    url = urlsplit(endpoint)
    account = url.hostname.split(".", 1)[0]
    suffix = "".join(region.lower().split()).replace("-", "").replace("_", "")
    return url._replace(netloc=url.netloc.lower().replace(account, f"{account}-{suffix}", 1)).geturl()


_REGIONS = re.compile(r"\bregions=\[([^\]]*)\]")


def _region_key(name):
    return name.replace(" ", "").lower()


class ItemRegions(logging.Handler):
    """Collect the regions that item requests went to, using the client's diagnostics log.

    Pass ``client_options()`` to the client, run the operation, then call ``check``.
    """

    def __init__(self):
        super().__init__(logging.DEBUG)
        self.logger = logging.getLogger(f"cosmos.tests.item_regions.{id(self)}")
        self.logger.setLevel(logging.DEBUG)
        self.logger.propagate = False
        self.logger.addHandler(self)
        self.responses = 0
        self.without_regions = 0
        self.regions = set()

    def client_options(self):
        return {"enable_diagnostics_logging": True, "logger": self.logger}

    def emit(self, record):
        # The same logger also receives HTTP logs for account and container requests; skip those.
        if getattr(record, "diagnostics", None) is None:
            return
        # The SDK hides errors raised by log handlers, so count problems here and check them later.
        self.responses += 1
        match = _REGIONS.search(str(record.diagnostics))
        if not match:
            self.without_regions += 1
            return
        self.regions.update(_region_key(name) for name in match.group(1).split(",") if name)

    def check(self, expected):
        assert self.responses, "No item responses were logged"
        assert not self.without_regions, "Some diagnostics log entries have no region list"
        assert self.regions == {_region_key(name) for name in expected}


needs_account_regions = pytest.mark.skipif(
    not hasattr(_rust, "_debug_cached_account_regions"),
    reason="Finding the account's write regions needs a package built with the test-probes feature.",
)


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


def contacted_regions(diagnostics):
    """Return the regions listed in a response's diagnostics summary, in order."""
    match = _REGIONS.search(str(diagnostics))
    assert match and match.group(1), f"The diagnostics have no region list: {diagnostics}"
    return match.group(1).split(",")


def assert_regions(regions, expected):
    """Check that the recorded regions are exactly the expected ones."""
    assert regions == {_region_key(name) for name in expected}, (regions, expected)


@contextmanager
def record_item_regions(method):
    """Record the regions that the item requests went to, in the set this yields.

    The regions come from the diagnostics summary each response carries.
    """
    send = getattr(_rust, method)
    regions = set()

    def record(response):
        diagnostics = response[4]
        # A query can finish its last page without sending another request.
        if diagnostics is None:
            assert method.startswith("fetch_page_with_cursor"), "Missing item request diagnostics"
            return response
        regions.update(_region_key(name) for name in contacted_regions(diagnostics))
        return response

    def sync_send(*args, **kwargs):
        return record(send(*args, **kwargs))

    async def async_send(*args, **kwargs):
        return record(await send(*args, **kwargs))

    with patch.object(_rust, method, async_send if method.endswith("_async") else sync_send):
        yield regions
