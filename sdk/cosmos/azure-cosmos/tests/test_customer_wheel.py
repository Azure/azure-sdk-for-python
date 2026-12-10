# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Checks for the wheel customers install. These tests must not run against the test-probes wheel."""

import inspect
import json
from types import SimpleNamespace

import pytest

from azure.cosmos import CosmosClient, _rust
from azure.cosmos._helpers._feed_ranges import prepare_subset
from azure.cosmos.aio import CosmosClient as AsyncCosmosClient

pytestmark = pytest.mark.cosmosCustomerWheel


def test_customer_wheel_has_no_test_probes():
    assert not [name for name in dir(_rust) if name.startswith("_debug_")]
    assert not hasattr(_rust, "_create_in_memory_emulator_runtime")


@pytest.mark.parametrize("client_type", [CosmosClient, AsyncCosmosClient])
@pytest.mark.parametrize("rules", [[], (), [{"id": "test", "operation_type": "ReadItem", "status_code": 503}]])
def test_customer_wheel_rejects_fault_rules_even_with_test_switch(monkeypatch, client_type, rules):
    monkeypatch.setenv("COSMOS_ENABLE_FAULT_INJECTION", "1")
    with pytest.raises(TypeError, match="test-probes build"):
        client_type("https://127.0.0.1:1/", "a2V5", _fault_injection_rules=rules)


@pytest.mark.parametrize("acquire", [False, True])
def test_customer_wheel_rejects_fault_rules_in_runtime_settings(monkeypatch, acquire):
    monkeypatch.setenv("COSMOS_ENABLE_FAULT_INJECTION", "1")
    config = SimpleNamespace(fault_injection_rules=[object()])
    with pytest.raises(ValueError, match="fault_injection_rules are not supported"):
        if acquire:
            _rust.acquire_driver_handle("https://127.0.0.1:1/", "a2V5", config=config)
        else:
            _rust._validate_runtime_configuration(config)


@pytest.mark.parametrize("operation", ["create_item", "create_item_async", "read_item", "read_item_async"])
@pytest.mark.parametrize("enabled", [False, True])
def test_customer_wheel_omits_fault_diagnostics_keyword(operation, enabled):
    function = getattr(_rust, operation)
    assert "include_fault_diagnostics" not in inspect.signature(function).parameters
    with pytest.raises(TypeError, match="unexpected keyword argument 'include_fault_diagnostics'"):
        function(None, None, include_fault_diagnostics=enabled)


@pytest.mark.parametrize("child_max,expected", [("60", True), ("C0", False)])
def test_customer_wheel_runs_local_operations(child_max, expected):
    """is_feed_range_subset is answered locally, so it needs no account."""
    prepared = prepare_subset(
        {"Range": {"min": "00", "max": "80", "isMinInclusive": True, "isMaxInclusive": False}},
        {"Range": {"min": "40", "max": child_max, "isMinInclusive": True, "isMaxInclusive": False}},
    )
    status, _, _, body, _ = _rust.is_feed_range_subset(None, prepared)
    assert status == 200
    assert json.loads(body) == {"IsSubset": expected}
