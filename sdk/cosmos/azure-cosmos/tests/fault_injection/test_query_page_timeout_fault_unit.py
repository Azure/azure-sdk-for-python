# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
import pytest

from azure.core.exceptions import ServiceResponseError
from azure.cosmos import exceptions
from fault_injection._delayed_create import checked_rules
from fault_injection._point_timeout import DELAY_MS
from fault_injection._query_page_timeout import (
    BETWEEN_PAGES_DELAY, PAGE_TIMEOUT, assert_page_call, assert_page_timeout, query_timeout_rule,
)


@pytest.mark.parametrize("inject", [True, False])
def test_query_timeout_rule_targets_execution_not_metadata_or_point_reads(inject):
    prepared, = checked_rules([query_timeout_rule("rule", "owned-container", inject)])
    assert prepared["id"] == "rule" and prepared["container_id"] == "owned-container"
    assert prepared["operation_type"] == "QueryItem"
    assert prepared["status_code"] == 503 and "error_type" not in prepared
    assert prepared["delay_ms"] == DELAY_MS == 5000
    assert prepared["probability"] == (1.0 if inject else 0.0)
    assert prepared["hit_limit"] is None and "enabled" not in prepared
    assert 0 < PAGE_TIMEOUT < BETWEEN_PAGES_DELAY < DELAY_MS / 1000


@pytest.mark.parametrize("error,elapsed,hits", [
    (None, 1, 1),
    (TimeoutError(), 1, 1),
    (exceptions.CosmosHttpResponseError(408), 1, 1),
    (ServiceResponseError("timeout"), 1, 1),
    (exceptions.CosmosClientTimeoutError(), 0, 1),
    (exceptions.CosmosClientTimeoutError(), 5, 1),
    (exceptions.CosmosClientTimeoutError(), float("nan"), 1),
    (exceptions.CosmosClientTimeoutError(), float("inf"), 1),
    (exceptions.CosmosClientTimeoutError(), 1, 0),
])
def test_query_page_timeout_rejects_false_positive(error, elapsed, hits):
    with pytest.raises(AssertionError):
        assert_page_timeout(error, elapsed, hits)


def test_query_page_timeout_accepts_applied_bounded_timeout():
    assert_page_timeout(exceptions.CosmosClientTimeoutError(), 1, 1)


@pytest.mark.parametrize("budget", [None, 0, -1, 1.01, float("nan"), float("inf")])
def test_query_page_requires_valid_remaining_budget(budget):
    with pytest.raises(AssertionError, match="remaining page budget"):
        assert_page_call([{"op": "query_items", "query_cursor": True, "timeout_seconds": budget}])


@pytest.mark.parametrize("op,query_cursor", [("query_items_change_feed", True), ("query_items", False)])
def test_query_page_requires_real_query_cursor(op, query_cursor):
    with pytest.raises(AssertionError, match="real query cursor"):
        assert_page_call([{"op": op, "query_cursor": query_cursor, "timeout_seconds": 0.99}])


@pytest.mark.parametrize("count", [0, 2])
def test_query_page_requires_exactly_one_page_request(count):
    call = {"op": "query_items", "query_cursor": True, "timeout_seconds": 0.99}
    with pytest.raises(AssertionError, match="one page request"):
        assert_page_call([call] * count)


def test_query_page_accepts_remaining_page_budget():
    assert_page_call([{"op": "query_items", "query_cursor": True, "timeout_seconds": 0.99}])
