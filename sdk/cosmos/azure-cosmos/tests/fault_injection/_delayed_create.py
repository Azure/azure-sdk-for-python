# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Shared assertions for the delayed-create scenario and its control."""
import json
import math

import pytest

from azure.cosmos import CosmosClient
from azure.cosmos.exceptions import CosmosHttpResponseError
from config.clients import _snapshot_fault_rules, create_test_client
from config.diagnostics import emit as emit  # pylint: disable=unused-import

DELAY_MS = 10000
OPERATION_TIMEOUT = 90


def checked_rules(rules):
    """Return the fault rules as the client stores them; raises if their basic shape is wrong."""
    return json.loads(_snapshot_fault_rules(rules))


def assert_client_rejects_rules(rules, match):
    """Check that the client refuses these fault rules with a ValueError.

    The client checks its rules before it connects, so the unused local
    address below is never contacted.
    """
    with create_test_client(CosmosClient, "https://127.0.0.1:9/", "a2V5", fault_rules=rules, timeout=5) as client:
        with pytest.raises(ValueError, match=match):
            client.get_database_client("unused").read(timeout=5)


def create_rule(rule_id, container_id, inject):
    return {
        "id": rule_id,  # Identifies the rule whose application count we inspect.
        "operation_type": "CreateItem",  # Do not inject faults into setup, metadata, or independent reads.
        "container_id": container_id,  # URL-substring match; use a unique owned container.
        "status_code": 502,  # Fabricated failure returned instead of sending the write.
        "delay_ms": DELAY_MS,  # Delay each affected attempt by ten seconds.
        "probability": 1.0 if inject else 0.0,  # The control never applies the rule or its delay.
        "hit_limit": None,  # Keep failing retries; this is not a transient-recovery test.
    }


def assert_failure(error, elapsed, hits):
    assert isinstance(error, CosmosHttpResponseError), "Expected a Cosmos HTTP failure, not success"
    assert error.status_code == 502, "Expected the injected 502"
    assert math.isfinite(elapsed) and elapsed > DELAY_MS / 1000, "Injected delay was not preserved"
    assert hits > 0, "The intended fault did not apply"


def assert_control(returned, stored, item, hits):
    assert hits == 0, "The no-injection control applied a fault"
    for result in (returned, stored):
        assert isinstance(result, dict), "Expected an item response"
        assert {field: result[field] for field in item} == item, "Customer fields changed"


def assert_route(before, after):
    assert after - before == 1, "Expected exactly one SDK operation"
