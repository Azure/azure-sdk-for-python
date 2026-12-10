# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
# cspell:ignore unpreferred
"""Routing cases for create, and a helper that records which region each create request went to."""

import os
from urllib.parse import urlsplit

from fault_injection._regional_routing import native_records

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
# region. The region used for the container lookup is checked by the Rust tests,
# not here.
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
    assert isinstance(region, str) and region.strip(), "Missing Rust attempt region"
    return region.replace(" ", "").lower()


def expected_write_region(account_regions, expected_multi_write_region):
    """Return the region a create should go to.

    ``account_regions`` is the account's (write regions, read regions). A
    single-write account always uses its one write region. A multi-write account
    uses ``expected_multi_write_region``, or its first write region for "Default".
    """
    assert account_regions is not None, "Missing Rust account topology"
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
        if asynchronous:
            from azure.cosmos.aio._backend import binding_adapter as module
        else:
            from azure.cosmos._backend import binding_adapter as module

        self.calls = []
        original = module._binding_function_for_op

        def select(operation):
            function = original(operation)
            if operation != "create_item":
                return function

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

            return capture_async if asynchronous else capture

        monkeypatch.setattr(module, "_binding_function_for_op", select)

    def assert_destination(self, container_link, item_id, expected_region):
        assert len(self.calls) == 1, "Expected exactly one Rust create result"
        actual_container, actual_id, payload = self.calls[0]
        assert (actual_container, actual_id) == (container_link, item_id), "Evidence belongs to another create"
        records = native_records(payload)
        assert payload["result_status"] == 201, "Rust create did not succeed"
        expected = normalize_region(expected_region)
        for record in records:
            endpoint = urlsplit(record["endpoint"])
            assert endpoint.scheme == "https" and endpoint.hostname, "Missing request destination for the Rust create"
            assert (
                normalize_region(record["region"]) == expected
            ), f"Create attempted {record['region']!r}; expected {expected_region!r}"
        assert records[-1]["status"] == 201, "No successful create attempt"
