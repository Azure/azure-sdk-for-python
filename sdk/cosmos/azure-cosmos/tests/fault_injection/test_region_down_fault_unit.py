# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Offline checks for the regional outage helpers; only live runs show outage and failover behavior."""

import json

import pytest

from fault_injection._region_down import CASES, RouteHistory, assert_fault_evidence, outage_rules
from fault_injection._regional_routing import READ_REGION, WRITE_REGION, expected_regions


EAST = "https://127.0.0.1:8081/"
WEST = "https://localhost:8081/"


def attempt(endpoint, status, sub_status=0, request_sent="sent"):
    return {"endpoint": endpoint, "status": status, "sub_status": sub_status, "request_sent": request_sent}


TIMED_OUT = [attempt(EAST, 408), attempt(WEST, 200)]
NOT_CONNECTED = [attempt(EAST, 503, 20003, "not_sent"), attempt(EAST, 503, 20003, "not_sent"), attempt(WEST, 200)]
STARTS_WEST = [attempt(WEST, 200)]


def test_control_accepts_preferred_region_and_recovery_after_service_timeout():
    RouteHistory().check("upsert_item", [attempt(EAST, 201)], EAST, WEST)
    RouteHistory().check("upsert_item", [attempt(EAST, 429), *TIMED_OUT], EAST, WEST)


@pytest.mark.parametrize("records,alternate", [
    (STARTS_WEST, WEST),
    ([attempt(WEST, 408), attempt(EAST, 200)], WEST),
    (TIMED_OUT, None),
    ([attempt(EAST, 408), attempt("https://localhost:9999/", 200)], WEST),
    ([attempt(EAST, 408), attempt(EAST, 429), attempt(WEST, 200)], WEST),
    ([attempt(EAST, 409), attempt(WEST, 201)], WEST),
    ([attempt(EAST, 200), attempt(WEST, 200)], WEST),
    ([attempt(EAST, 408)], WEST),
])
def test_control_rejects_unexplained_routing_or_incomplete_recovery(records, alternate):
    with pytest.raises(AssertionError):
        RouteHistory().check("upsert_item", records, EAST, alternate)


def test_failed_connection_moves_later_reads_and_writes():
    history = RouteHistory()
    history.check("upsert_item", NOT_CONNECTED, EAST, WEST)
    history.check("read_item", STARTS_WEST, EAST, WEST)
    history.check("upsert_item", STARTS_WEST, EAST, WEST)


def test_reconnecting_in_the_same_region_does_not_move_later_requests():
    history = RouteHistory()
    history.check("upsert_item", [NOT_CONNECTED[0], attempt(EAST, 200)], EAST, WEST)
    with pytest.raises(AssertionError, match="Wrong initial"):
        history.check("read_item", STARTS_WEST, EAST, WEST)


@pytest.mark.parametrize("operation,other,limit", [
    ("upsert_item", "read_item", 5),
    ("read_item", "upsert_item", 10),
])
def test_repeated_timeouts_move_only_the_same_kind_of_request(operation, other, limit):
    history = RouteHistory()
    for _ in range(limit - 1):
        history.check(operation, TIMED_OUT, EAST, WEST)
    with pytest.raises(AssertionError, match="Wrong initial"):
        history.check(operation, STARTS_WEST, EAST, WEST)
    history.check(operation, TIMED_OUT, EAST, WEST)
    history.check(operation, STARTS_WEST, EAST, WEST)
    with pytest.raises(AssertionError, match="Wrong initial"):
        history.check(other, STARTS_WEST, EAST, WEST)


def test_waiting_for_a_write_to_reach_a_region_does_not_move_later_reads():
    history = RouteHistory()
    for _ in range(10):
        history.check("read_item", [attempt(EAST, 404, 1002), attempt(WEST, 200)], EAST, WEST)
    with pytest.raises(AssertionError, match="Wrong initial"):
        history.check("read_item", STARTS_WEST, EAST, WEST)


@pytest.mark.parametrize("case", CASES)
@pytest.mark.parametrize("inject", [True, False])
def test_outage_and_control_keep_topology_and_scope(case, inject):
    configured = outage_rules(case, "scenario", "orders", "https://127.0.0.1:8081/", "https://localhost:8081/", inject)
    metadata, *faults = configured
    assert metadata["operation_type"] == "MetadataReadDatabaseAccount"
    assert metadata["status_code"] == 200 and metadata["probability"] == 1
    account = json.loads(metadata["response_body"])
    multi_write = case in ("mwr-down", "all-down")
    assert account["enableMultipleWriteLocations"] is multi_write
    assert [region["name"] for region in account["writableLocations"]] == (
        [WRITE_REGION, READ_REGION] if multi_write else [WRITE_REGION]
    )
    assert all(rule["container_id"] == "orders" and rule["hit_limit"] is None for rule in faults)
    outages = [rule for rule in faults if "-outage-" in rule["id"]]
    assert all(rule["probability"] == float(inject) for rule in outages)
    assert {rule["region"] for rule in outages} == (
        {WRITE_REGION, READ_REGION}
        if case in ("all-reads-down", "all-down")
        else {WRITE_REGION} if multi_write else {READ_REGION}
    )
    assert {rule["operation_type"] for rule in outages} == ({"UpsertItem", "ReadItem"} if multi_write else {"ReadItem"})
    for rule in outages:
        if case == "read-envoy":
            assert rule["status_code"] == 502 and rule["delay_ms"] == 500
            assert "error_type" not in rule
        else:
            assert rule["error_type"] == "ConnectionError"
            assert "status_code" not in rule
    guards = [rule for rule in faults if "-outage-" not in rule["id"]]
    assert len(guards) == (0 if multi_write else 2)
    assert all((rule["region"], rule["status_code"], rule["sub_status"]) == (READ_REGION, 403, 3) for rule in guards)
    assert len({rule["id"] for rule in configured}) == len(configured)
    assert expected_regions(False, multi_write)[0] == (["eastus", "westus"] if multi_write else ["eastus"])


def test_outage_evidence_requires_every_failed_region_and_matches_named_hits():
    configured = outage_rules("all-reads-down", "case", "orders", "https://127.0.0.1/", "https://localhost/", True)
    counts = {rule["id"]: int("-outage-" in rule["id"]) for rule in configured[1:]}
    attempts = [{"evaluations": [{"rule_id": name, "applied": True}]} for name, count in counts.items() if count]
    assert_fault_evidence(configured, counts, attempts, True)
    with pytest.raises(AssertionError, match="Missing attempt"):
        assert_fault_evidence(configured, counts, attempts[:-1], True)
    missing = {**counts, attempts[-1]["evaluations"][0]["rule_id"]: 0}
    with pytest.raises(AssertionError, match="was not exercised"):
        assert_fault_evidence(configured, missing, attempts[:-1], True)
    with pytest.raises(AssertionError, match="Unexpected fault"):
        assert_fault_evidence(configured, counts, attempts, False)
    assert_fault_evidence(configured, dict.fromkeys(counts, 0), [], False)


def test_outage_rule_generation_does_not_share_mutable_topology():
    first = outage_rules("all-down", "first", "one", "https://127.0.0.1/", "https://localhost/", True)
    second = outage_rules("read-down", "second", "two", "https://127.0.0.1/", "https://localhost/", False)
    assert len(json.loads(first[0]["response_body"])["writableLocations"]) == 2
    assert len(json.loads(second[0]["response_body"])["writableLocations"]) == 1
    assert {rule["id"] for rule in first}.isdisjoint(rule["id"] for rule in second)
    with pytest.raises(ValueError, match="Unknown regional outage"):
        outage_rules("typo", "bad", "orders", "", "", True)
