# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Shared pieces for tests that check a call stops at its timeout while the service keeps throttling it."""

import time
import uuid

from azure.cosmos import _rust


def delayed_throttling_rule():
    """A fault rule, off at first, that waits 5 seconds and then answers every request with 429."""
    return {
        "id": "listing-throttle-" + uuid.uuid4().hex,
        "operation_type": "All",
        "status_code": 429,
        "delay_ms": 5000,
        "enabled": False,
    }


def driver_handle(client):
    """The handle the client uses to send requests. It exists only after the client's first call."""
    handle = client.client_connection.item_client._handle  # pylint: disable=protected-access
    assert handle is not None, "Make one call with the client before asking for its handle"
    return handle


def snapshot(handle, rule_id):
    """Return the current time and how many times the rule has been hit so far."""
    return (
        time.monotonic(),
        _rust._debug_fault_injection_rule_hit_count(handle, rule_id),  # pylint: disable=protected-access
    )


def assert_throttled_timeout(before, after, timeout):
    """Check the call ran for about ``timeout`` seconds and the 429 was retried at least once."""
    elapsed = after[0] - before[0]
    assert timeout - 0.5 <= elapsed < timeout + 5, f"The call took {elapsed:.1f}s, not about {timeout}s"
    assert after[1] - before[1] >= 2, "The 429 response was not retried"
