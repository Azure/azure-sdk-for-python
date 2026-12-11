# The MIT License (MIT)
# Copyright (c) Microsoft Corporation. All rights reserved.
"""Routing cases for delete, and a helper that records which region each delete request went to.

The helper records the delete call itself and the regions listed in its
diagnostics summary.
"""

import pytest
from azure.cosmos import _rust
from _item_routing import contacted_regions
from create_item._routing import (
    DEFAULT_LOCATION,
    PREFERRED_LOCATIONS,
    READ_LOCATION,
    THIRD_LOCATION,
    WRITE_LOCATION,
    expected_write_region,
    normalize_region,
)

L0 = DEFAULT_LOCATION
L1 = WRITE_LOCATION
L2 = READ_LOCATION
L3 = THIRD_LOCATION

# Client and request region exclusions:
# [preferred_locations, client_excluded_locations, request_excluded_locations, expected_locations]
DELETE_ITEM_TEST_DATA = [
    # Client-only exclusions
    [[L1, L2], [], None, [L1]],
    [[L1, L2], [L1], None, [L2]],
    [[L1, L2], [L1, L2], None, [L0]],
    [[L1, L2], [L3], None, [L1]],
    # Client and request exclusions
    [[L1, L2], [], [L1], [L2]],
    [[L1, L2], [L1], [L1], [L2]],
    [[L1, L2], [L1, L2], [L1], [L2]],
    [[L1, L2], [L1], [L1, L2], [L0]],
    [[L1, L2], [L1, L2], [L1, L2], [L0]],
    [[L1, L2], [L1], [L2], [L1]],
    [[L1, L2], [L1, L2], [L3], [L1]],
    [[L1, L2], [L1, L2], [], [L1]],
]

requires_account_regions = pytest.mark.skipif(
    not hasattr(_rust, "_debug_cached_account_regions"),
    reason="environment-gap: comparing the serving region with the account's write regions needs a test-probes build.",
)


class DeleteRoutingCapture:
    """Record one public delete call. The request is sent once; nothing is replayed."""

    def __init__(self, monkeypatch, *, asynchronous=False):
        self.calls = []
        name = "delete_item_async" if asynchronous else "delete_item"
        function = getattr(_rust, name)

        def capture(handle, prepared, **kwargs):
            response = function(handle, prepared, **kwargs)
            self.calls.append((prepared, response))
            return response

        async def capture_async(handle, prepared, **kwargs):
            response = await function(handle, prepared, **kwargs)
            self.calls.append((prepared, response))
            return response

        monkeypatch.setattr(_rust, name, capture_async if asynchronous else capture)

    def assert_delete(self, container_link, item_id, request_exclusions):
        assert len(self.calls) == 1, "Expected exactly one delete call"
        prepared, response = self.calls[0]
        assert (prepared.container_link, prepared.item_id) == (container_link, item_id), (
            "Evidence belongs to another delete")
        expected_exclusions = None if request_exclusions is None else tuple(request_exclusions)
        assert prepared.settings.excluded_locations == expected_exclusions, (
            "Request exclusions did not reach the delete call")
        assert response[0] == 204

    def assert_destination(self, account_regions, expected_location):
        expected = expected_write_region(account_regions, expected_location)
        _, response = self.calls[0]
        for region in contacted_regions(response[4]):
            assert normalize_region(region) == expected, f"Delete went to {region!r}; expected {expected!r}"


__all__ = ["DELETE_ITEM_TEST_DATA", "PREFERRED_LOCATIONS", "DeleteRoutingCapture", "requires_account_regions"]
