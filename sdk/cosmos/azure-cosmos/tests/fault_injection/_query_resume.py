# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Fail a query page after an earlier page was returned, then resume from the saved continuation token.

The test runs against the Cosmos DB emulator. Fault rules start turned off
and are turned on only between page requests; nothing is mocked and the
token is never decoded or changed. The test covers an ordered query over one
partition whose data does not change while it runs.
"""

import math

from azure.cosmos import exceptions

QUERY = "SELECT * FROM c ORDER BY c.id"
PAGE_BUDGET = 30
FAULT_STATUS = 429
FAULT_SUBSTATUS = 32001


def resume_rule(rule_id, container_id, inject):
    return {
        "id": rule_id,
        "operation_type": "QueryItem",
        "container_id": container_id,
        "status_code": FAULT_STATUS,
        "sub_status": FAULT_SUBSTATUS,
        "probability": 1.0 if inject else 0.0,
        "enabled": False,
        "hit_limit": None,
    }


def capture_query_calls(monkeypatch, *, asynchronous=False):
    """Record which cursor each page request uses, and pass every request on unchanged."""
    from azure.cosmos import _rust

    name = "fetch_page_with_cursor_async" if asynchronous else "fetch_page_with_cursor"
    original = getattr(_rust, name)
    calls = []

    def observed(handle, prepared, cursor, **kwargs):
        assert prepared.op == "query_items"
        assert isinstance(cursor, _rust._ItemFeedCursor)
        budget = kwargs.get("timeout_seconds")
        # Deadline subtraction can round just above the original budget.
        assert (
            budget is not None
            and math.isfinite(budget)
            and budget > 0
            and (
                budget <= PAGE_BUDGET
                or math.isclose(budget, PAGE_BUDGET, rel_tol=0, abs_tol=1e-6)
            )
        ), (
            f"Unexpected query timeout budget: {budget!r}; "
            f"expected 0 < budget <= {PAGE_BUDGET}s (1us rounding tolerance)"
        )
        calls.append((handle, cursor))
        return original(handle, prepared, cursor, **kwargs)

    monkeypatch.setattr(_rust, name, observed)
    return calls


def assert_failure(error, bookmark, hits, elapsed):
    assert isinstance(
        error, exceptions.CosmosHttpResponseError
    ), "Expected the injected HTTP error"
    assert error.status_code == FAULT_STATUS
    assert error.headers.get("x-ms-substatus") == str(FAULT_SUBSTATUS)
    assert hits == 1, "Expected one faulted attempt with throttle retries disabled"
    assert math.isfinite(elapsed) and 0 <= elapsed < PAGE_BUDGET
    assert isinstance(bookmark, str) and bookmark
    assert (
        error.continuation_token == bookmark
    ), "Error advanced or lost the delivered public bookmark"


def assert_complete(first, remainder, expected):
    """Ordered equality catches gaps, duplicates, replay and changed fields."""
    rows = first + remainder
    fields = tuple(expected[0])
    assert [{field: row[field] for field in fields} for row in rows] == expected


def set_rule(handle, rule_id, enabled):
    """Turn the fault rule ``rule_id`` on or off for the client connection ``handle``."""
    from azure.cosmos import _rust

    toggle = getattr(_rust, "_debug_set_fault_injection_rule_enabled", None)
    if toggle is None:
        raise RuntimeError("Turning fault rules on and off needs a wheel built with --features test-probes")
    toggle(handle, rule_id, enabled)
