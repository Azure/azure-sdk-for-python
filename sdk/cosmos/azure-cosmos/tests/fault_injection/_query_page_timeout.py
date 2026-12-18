# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""A query page whose timeout expires while a fault rule delays the request.

The test runs against the Cosmos DB emulator. It covers the first page and
checks that each later page gets a fresh timeout. It does not cover failure
and resume after a page was already returned, or queries over many partitions.
"""
import math

from azure.cosmos.exceptions import CosmosClientTimeoutError
from fault_injection._point_timeout import (
    MAX_OPERATION_ELAPSED, MIN_TIMEOUT_ELAPSED, OPERATION_TIMEOUT,
    read_operation_timeout_rule,
)

PAGE_TIMEOUT = OPERATION_TIMEOUT
BETWEEN_PAGES_DELAY = PAGE_TIMEOUT + 0.1


def query_timeout_rule(rule_id, container_id, inject):
    return {**read_operation_timeout_rule(rule_id, container_id, inject), "operation_type": "QueryItem"}


def capture_page_calls(monkeypatch, *, asynchronous=False):
    """Record each page request without replacing the page or its timer."""
    from azure.cosmos import _rust

    name = "fetch_page_with_cursor_async" if asynchronous else "fetch_page_with_cursor"
    original = getattr(_rust, name)
    calls = []

    def observed(*args, **kwargs):
        calls.append({
            "op": args[1].op,
            "timeout_seconds": kwargs.get("timeout_seconds"),
            "cursor_id": id(args[2]),
            "query_cursor": isinstance(args[2], _rust._ItemFeedCursor),
        })
        return original(*args, **kwargs)

    monkeypatch.setattr(_rust, name, observed)
    return calls


def assert_page_call(calls):
    assert len(calls) == 1, "Expected one page request on the same query cursor"
    call, = calls
    assert call["op"] == "query_items" and call["query_cursor"], "Expected the real query cursor path"
    budget = call["timeout_seconds"]
    assert (
        budget is not None and math.isfinite(budget) and 0 < budget <= PAGE_TIMEOUT
    ), "The page request did not get the remaining page budget"


def assert_page_timeout(error, elapsed, hits):
    assert isinstance(error, CosmosClientTimeoutError), "Expected CosmosClientTimeoutError"
    assert hits > 0, "The intended query fault did not apply"
    assert (
        math.isfinite(elapsed) and MIN_TIMEOUT_ELAPSED <= elapsed <= MAX_OPERATION_ELAPSED
    ), "The page did not stop within the page budget's scheduling allowance"


def assert_control_page(rows, items, elapsed, hits):
    assert hits == 0, "The no-injection query applied a fault"
    assert math.isfinite(elapsed) and 0 <= elapsed <= MAX_OPERATION_ELAPSED
    assert len(rows) == 1, "Expected one order per page"
    expected = {item["id"]: item for item in items}
    assert rows[0]["id"] in expected
    item = expected[rows[0]["id"]]
    assert {field: rows[0][field] for field in item} == item
