# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Checks for the wheel customers install. These tests must not run against the test-probes wheel."""

import asyncio
import base64
import hashlib
import inspect
import json
from importlib.metadata import distribution
from types import SimpleNamespace

import pytest

from azure.cosmos import CosmosClient, _rust
from azure.cosmos.aio import CosmosClient as AsyncCosmosClient
from config.clients import create_test_client

pytestmark = pytest.mark.cosmosCustomerWheel


def test_customer_wheel_notices_cover_installed_components():
    package = distribution("azure-cosmos")
    files = package.files or []
    (notice,) = [path for path in files if path.match("*.dist-info/licenses/NOTICE")]
    (inventory,) = [path for path in files if path.match("*.dist-info/sboms/azure_cosmos_rust.cyclonedx.json")]
    assert "NOTICE" in package.metadata.get_all("License-File", [])
    data = notice.read_binary()
    assert notice.hash.mode == "sha256"
    assert notice.hash.value == base64.urlsafe_b64encode(hashlib.sha256(data).digest()).decode().rstrip("=")
    lines = set(data.decode("utf-8").splitlines())
    components = json.loads(inventory.read_binary())["components"]
    assert components
    assert not {f"{c['name']} {c['version']}" for c in components} - lines
    assert not [path for path in files if "queryplaninterop" in path.name.lower()], (
        "Review native library attribution before shipping QueryPlanInterop"
    )


def test_customer_wheel_has_no_test_probes():
    assert not [name for name in dir(_rust) if name.startswith("_debug_")]
    assert not hasattr(_rust, "_create_in_memory_emulator_runtime")
    assert not hasattr(_rust, "_AsyncOperationProbe")
    with pytest.raises(TypeError, match="unexpected keyword argument '_debug_lifecycle'"):
        _rust.read_item_async(None, None, _debug_lifecycle=None)


@pytest.mark.parametrize("client_type", [CosmosClient, AsyncCosmosClient])
@pytest.mark.parametrize("rules", [[], (), [{"id": "test", "operation_type": "ReadItem", "status_code": 503}]])
def test_customer_wheel_rejects_fault_rules_even_with_test_switch(monkeypatch, client_type, rules):
    monkeypatch.setenv("COSMOS_ENABLE_FAULT_INJECTION", "1")
    with pytest.raises(TypeError, match="unexpected keyword argument '_fault_injection_rules'"):
        client_type("https://127.0.0.1:1/", "a2V5", _fault_injection_rules=rules)
    with pytest.raises(TypeError, match="test-probes build"):
        create_test_client(client_type, "https://127.0.0.1:1/", "a2V5", fault_rules=rules)


@pytest.mark.parametrize("acquire", [False, True])
def test_customer_wheel_rejects_fault_rules_in_client_settings(monkeypatch, acquire):
    monkeypatch.setenv("COSMOS_ENABLE_FAULT_INJECTION", "1")
    config = SimpleNamespace(fault_injection_rules=[object()])
    with pytest.raises(ValueError, match="fault_injection_rules are not supported"):
        if acquire:
            _rust.acquire_driver_handle("https://127.0.0.1:1/", "a2V5", config=config)
        else:
            _rust._reject_unsupported_client_settings(config)


@pytest.mark.parametrize("operation", ["create_item", "create_item_async", "read_item", "read_item_async"])
@pytest.mark.parametrize("enabled", [False, True])
def test_customer_wheel_omits_fault_diagnostics_keyword(operation, enabled):
    function = getattr(_rust, operation)
    assert "include_fault_diagnostics" not in inspect.signature(function).parameters
    with pytest.raises(TypeError, match="unexpected keyword argument 'include_fault_diagnostics'"):
        function(None, None, include_fault_diagnostics=enabled)


def _feed_range(low, high):
    return {"Range": {"min": low, "max": high, "isMinInclusive": True, "isMaxInclusive": False}}


@pytest.mark.parametrize("child_max,expected", [("60", True), ("C0", False)])
def test_customer_wheel_runs_local_operations(child_max, expected):
    """is_feed_range_subset is answered locally, so it needs no account."""
    parent, child = _feed_range("00", "80"), _feed_range("40", child_max)
    with CosmosClient("https://127.0.0.1:1/", "a2V5") as client:
        container = client.get_database_client("db").get_container_client("coll")
        assert container.is_feed_range_subset(parent, child) is expected

    async def check_async():
        async with AsyncCosmosClient("https://127.0.0.1:1/", "a2V5") as client:
            container = client.get_database_client("db").get_container_client("coll")
            return await container.is_feed_range_subset(parent, child)

    assert asyncio.run(check_async()) is expected
