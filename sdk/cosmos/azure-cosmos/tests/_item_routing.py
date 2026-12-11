# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
import logging
import re
from urllib.parse import urlsplit

import pytest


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