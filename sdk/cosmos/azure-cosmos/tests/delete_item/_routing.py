# The MIT License (MIT)
# Copyright (c) Microsoft Corporation. All rights reserved.
"""Delete routing evidence from the real binding, not Python request logs.

The original delete matrix read request URLs from a Python logging handler.
Rust requests never reach that handler, so this module records the native
delete call itself and, when the binding can report it, the region of each
data-plane attempt.
"""

import pytest
from azure.cosmos import _rust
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

# Same inputs and expected write locations as the original
# tests/test_excluded_locations.py::write_item_test_data() with ALL_TESTS:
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
    reason="environment-gap: Gap 33 - comparing the serving region with the account's write regions needs a test-probes build.",
)


class DeleteRoutingCapture:
    """Capture one public delete's native call without replaying the request."""

    def __init__(self, monkeypatch, *, asynchronous=False):
        if asynchronous:
            from azure.cosmos.aio._backend import binding_adapter as module
        else:
            from azure.cosmos._backend import binding_adapter as module

        self.calls = []
        original = module._binding_function_for_op

        def select(operation):
            function = original(operation)
            if operation != "delete_item":
                return function
            def capture(handle, prepared, **kwargs):
                response, payload = function(handle, prepared, **{**kwargs, "include_attempts": True})
                self.calls.append((prepared, payload))
                return (response, payload) if kwargs.get("include_attempts") else response

            async def capture_async(handle, prepared, **kwargs):
                response, payload = await function(handle, prepared, **{**kwargs, "include_attempts": True})
                self.calls.append((prepared, payload))
                return (response, payload) if kwargs.get("include_attempts") else response

            return capture_async if asynchronous else capture

        monkeypatch.setattr(module, "_binding_function_for_op", select)

    def assert_delete(self, container_link, item_id, request_exclusions):
        assert len(self.calls) == 1, "Expected exactly one native delete call"
        prepared, payload = self.calls[0]
        assert (prepared.container_link, prepared.item_id) == (container_link, item_id), (
            "Evidence belongs to another delete")
        expected_exclusions = None if request_exclusions is None else tuple(request_exclusions)
        assert prepared.settings.excluded_locations == expected_exclusions, (
            "Request exclusions did not reach the native delete")
        assert payload["status_code"] == 204
        assert payload["attempts"][-1]["driver_status_code"] == 204

    def assert_destination(self, account_regions, expected_location):
        expected = expected_write_region(account_regions, expected_location)
        _, payload = self.calls[0]
        for record in payload["attempts"]:
            assert record["server_address"], "Missing native request destination"
            assert normalize_region(record["region"]) == expected, (
                f"Delete attempted {record['region']!r}; expected {expected!r}")


__all__ = ["DELETE_ITEM_TEST_DATA", "PREFERRED_LOCATIONS", "DeleteRoutingCapture", "requires_account_regions"]
