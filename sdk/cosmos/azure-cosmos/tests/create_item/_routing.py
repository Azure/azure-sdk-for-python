# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
# cspell:ignore unpreferred
"""Routing cases for create, and a helper that records which region each create request went to."""

import os
from urllib.parse import urlsplit

from _fault_evidence import data_plane_attempts

from azure.cosmos import _rust

WRITE_LOCATION = os.environ.get("COSMOS_TEST_WRITE_LOCATION") or os.environ.get("WRITE_LOCATION") or "West US"
READ_LOCATION = os.environ.get("COSMOS_TEST_READ_LOCATION") or os.environ.get("READ_LOCATION") or "East US"
DEFAULT_LOCATION = "Default"
PREFERRED_LOCATIONS = [WRITE_LOCATION, READ_LOCATION]


def _unpreferred_region(preferred):
    names = {region.replace(" ", "").lower() for region in preferred}
    return next(region for region in ("East US 2", "West US 2", "North Europe")
                if region.replace(" ", "").lower() not in names)


THIRD_LOCATION = _unpreferred_region(PREFERRED_LOCATIONS)

# Each row: (regions excluded on the client, regions excluded on the request,
# expected write region on a multi-write account). "Default" means the account's
# first write region. On a single-write account every row expects that one write
# region. The region used for the container lookup is not checked here.
CREATE_ITEM_TEST_DATA = [
    ([], None, WRITE_LOCATION),
    ([WRITE_LOCATION], None, READ_LOCATION),
    ([WRITE_LOCATION, READ_LOCATION], None, DEFAULT_LOCATION),
    ([THIRD_LOCATION], None, WRITE_LOCATION),
    ([], [WRITE_LOCATION], READ_LOCATION),
    ([WRITE_LOCATION], [WRITE_LOCATION], READ_LOCATION),
    ([WRITE_LOCATION, READ_LOCATION], [WRITE_LOCATION], READ_LOCATION),
    ([WRITE_LOCATION], [WRITE_LOCATION, READ_LOCATION], DEFAULT_LOCATION),
    ([WRITE_LOCATION, READ_LOCATION], [WRITE_LOCATION, READ_LOCATION], DEFAULT_LOCATION),
    ([WRITE_LOCATION], [READ_LOCATION], WRITE_LOCATION),
    ([WRITE_LOCATION, READ_LOCATION], [THIRD_LOCATION], WRITE_LOCATION),
    ([WRITE_LOCATION, READ_LOCATION], [], WRITE_LOCATION),
]


def normalize_region(region):
    assert isinstance(region, str) and region.strip(), "Missing attempt region"
    return region.replace(" ", "").lower()


def expected_write_region(account_regions, expected_multi_write_region):
    """Return the region a create should go to.

    ``account_regions`` is the account's (write regions, read regions). A
    single-write account always uses its one write region. A multi-write account
    uses ``expected_multi_write_region``, or its first write region for "Default".
    """
    assert account_regions is not None, "Missing account topology"
    writes, reads = account_regions
    preferred = {normalize_region(region) for region in PREFERRED_LOCATIONS}
    assert preferred.issubset(
        {normalize_region(region) for region in reads}
    ), "Routing matrix requires both configured preferred regions in the account"
    assert writes, "Account has no writable regions"
    if len(writes) == 1 or expected_multi_write_region == DEFAULT_LOCATION:
        return normalize_region(writes[0])
    assert preferred.issubset(
        {normalize_region(region) for region in writes}
    ), "Multi-write matrix requires both preferred regions to be writable"
    return normalize_region(expected_multi_write_region)


class CreateRoutingCapture:
    """Record what azure.cosmos._rust reports for one create.

    It keeps the container, the item id and the region and endpoint of each
    attempt. The request is sent once; nothing is replayed.
    """

    def __init__(self, monkeypatch, *, asynchronous=False):
        self.calls = []
        name = "create_item_async" if asynchronous else "create_item"
        function = getattr(_rust, name)

        def capture(handle, prepared, **kwargs):
            assert not kwargs.get("include_attempts"), "Turn tracing off for routing tests"
            response, payload = function(handle, prepared, **kwargs, include_fault_diagnostics=True)
            self.calls.append((prepared.container_link, prepared.item_id, payload))
            return response

        async def capture_async(handle, prepared, **kwargs):
            assert not kwargs.get("include_attempts"), "Turn tracing off for routing tests"
            response, payload = await function(handle, prepared, **kwargs, include_fault_diagnostics=True)
            self.calls.append((prepared.container_link, prepared.item_id, payload))
            return response

        monkeypatch.setattr(_rust, name, capture_async if asynchronous else capture)

    def assert_destination(self, container_link, item_id, expected_region):
        assert len(self.calls) == 1, "Expected exactly one create result"
        actual_container, actual_id, payload = self.calls[0]
        assert (actual_container, actual_id) == (container_link, item_id), "Evidence belongs to another create"
        records = data_plane_attempts(payload)
        assert payload["result_status"] == 201, "Create did not succeed"
        expected = normalize_region(expected_region)
        for record in records:
            endpoint = urlsplit(record["endpoint"])
            assert endpoint.scheme == "https" and endpoint.hostname, "Missing request destination for the create"
            assert (
                normalize_region(record["region"]) == expected
            ), f"Create attempted {record['region']!r}; expected {expected_region!r}"
        assert records[-1]["status"] == 201, "No successful create attempt"
