# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Shared helpers for the regional routing tests (earlier logs call them "F02").

These tests check that the SDK sends writes to the write region and reads to
the preferred read region. They are used by test_regional_routing_fault*.py
and _region_down.py.

The local emulator has only one region, so the tests fake two on it:
- https://127.0.0.1:<port>/ acts as "East US", the write region;
- https://localhost:<port>/ acts as "West US", a read-only region.
Both addresses reach the same emulator, so the stored data is real. A
fault-injection rule replaces the account details the SDK downloads, so the
SDK believes the account has these two regions.

Each test runs in its own pytest process; see isolate().
"""
import copy
import asyncio
import json
import os
from pathlib import Path
import subprocess
import sys
import time
from urllib.parse import urlsplit

import pytest

from azure.cosmos import exceptions

from fault_injection._delayed_create import emit
from config.diagnostics import fault_rule_hit_count_async

WRITE_REGION = "East US"
READ_REGION = "West US"
READ_SECONDS = 2
TIMEOUT = 30

REGIONAL_ROUTING_CASES = [
    pytest.param("routing", id="routing-rust"),
    pytest.param("guard", id="guard-rust"),
    pytest.param("guard-disabled", id="guard-disabled-rust"),
]


def emulator_endpoints(endpoint):
    parsed = urlsplit(endpoint)
    if (parsed.scheme != "https" or parsed.hostname not in ("localhost", "127.0.0.1")
            or parsed.username or parsed.password or parsed.path not in ("", "/")
            or parsed.query or parsed.fragment):
        raise ValueError(
            "Regional routing tests require an HTTPS localhost/127.0.0.1 emulator endpoint, not a cloud account"
        )
    port = parsed.port or 443
    return f"https://127.0.0.1:{port}/", f"https://localhost:{port}/"


def mock_account():
    """Build the account document, as the Rust SDK's mock_account.rs does.

    No test reads the real document; topology() supplies the regions.
    No "_etag", so the driver rebuilds its regions on every injected refresh.
    """
    return {
        "_self": "",
        "id": "localhost",
        "_rid": "localhost.documents.azure.com",
        "media": "//media/",
        "addresses": "//addresses/",
        "_dbs": "//dbs/",
        "writableLocations": [],
        "readableLocations": [],
        "enableMultipleWriteLocations": False,
        "continuousBackupEnabled": False,
        "enableNRegionSynchronousCommit": False,
        "enablePerPartitionFailoverBehavior": False,
        "userReplicationPolicy": {"asyncReplication": False, "minReplicaSetSize": 3, "maxReplicasetSize": 4},
        "userConsistencyPolicy": {"defaultConsistencyLevel": "Session"},
        "systemReplicationPolicy": {"minReplicaSetSize": 3, "maxReplicasetSize": 4, "asyncReplication": False},
        "readPolicy": {"primaryReadCoefficient": 1, "secondaryReadCoefficient": 1},
        "queryEngineConfiguration": json.dumps({"allowNewKeywords": True}),
    }


def topology(account, write_endpoint, read_endpoint, target_guard):
    result = copy.deepcopy(account)
    east = {"name": WRITE_REGION, "databaseAccountEndpoint": write_endpoint}
    west = {"name": READ_REGION, "databaseAccountEndpoint": read_endpoint}
    result["readableLocations"] = [east, west]
    # The guard control deliberately directs the write to the forbidden alias.
    result["writableLocations"] = [west if target_guard else east]
    result["enableMultipleWriteLocations"] = False
    result["enablePerPartitionFailoverBehavior"] = False
    # This copied legacy scenario exercises Gateway V1, not a thin-client proxy.
    result.pop("thinClientReadableLocations", None)
    result.pop("thinClientWritableLocations", None)
    return result


def rules(rule_id, container_id, account, inject=True):
    return [
        {
            "id": rule_id + "-topology",
            "operation_type": "MetadataReadDatabaseAccount",  # Startup and later account reads.
            "status_code": 200,  # Supply the simulated account document, not an error.
            "response_body": json.dumps(account).encode("utf-8"),  # Preserve unrelated account fields.
            "probability": 1.0,  # Keep later refreshes consistent with the test topology.
        },
        {
            "id": rule_id,
            "operation_type": "CreateItem",  # Leave setup, metadata and reads alone.
            "container_id": container_id,  # Unique test-owned container only.
            "region": READ_REGION,  # Reject creates routed to West US.
            "status_code": 403,
            "sub_status": 3,  # WriteForbidden, as in the legacy test.
            "probability": 1.0 if inject else 0.0,  # Disabled control must reach storage.
            "hit_limit": None,  # Retries must not escape by exhausting the rule.
        },
    ]


def assert_fields(actual, expected):
    assert isinstance(actual, dict), "Expected an item dictionary"
    for field, value in expected.items():
        assert field in actual and actual[field] == value, f"Customer field mismatch: {field}"


def assert_destination(records, endpoint, status):
    assert records, "No item-attempt destination evidence"
    for record in records:
        actual = urlsplit(record["endpoint"])
        expected = urlsplit(endpoint)
        assert (actual.scheme, actual.hostname, actual.port) == (
            expected.scheme, expected.hostname, expected.port), "Wrong item-attempt destination"
        assert record["status"] == status, "Unexpected item-attempt status"


def native_records(payload):
    assert isinstance(payload, dict), "Missing Rust operation diagnostics"
    assert payload.get("activity_id"), "Missing Rust operation association"
    assert payload["request_count"] == payload["retained_request_count"] == len(payload["requests"]), (
        "Incomplete Rust attempt history")
    records = [record for record in payload["requests"] if record["pipeline"] == "data_plane"]
    assert records, "No Rust data-plane attempt evidence"
    return records


def assert_guard(error, records, read_endpoint, hits, rule_id):
    assert isinstance(error, exceptions.CosmosHttpResponseError), "Guard did not reject the create"
    # As in Rust, the operation reports 503/20311; each attempt keeps the wire 403/3.
    assert error.status_code == 503 and error.sub_status == 20311, "Expected ClientWriteForbidden 503/20311"
    assert hits > 0, "Forbidden-write rule was not applied"
    assert_destination(records, read_endpoint, 403)
    applied = sum(
        entry["rule_id"] == rule_id and entry["applied"]
        for record in records for entry in record["evaluations"]
    )
    assert applied == hits, "Named guard hits do not match the operation's attempts"
    assert all(record["sub_status"] == 3 for record in records)


def capture_native(monkeypatch, records, asynchronous=False, *, driver_handle):
    if asynchronous:
        from azure.cosmos.aio._backend import binding_adapter as module
    else:
        from azure.cosmos._backend import binding_adapter as module
    original = module._binding_function_for_op

    def record(payload, operation):
        records.extend(native_records(payload))
        emit("regional_diagnostics", operation=operation, **payload)

    def select(operation):
        function = original(operation)
        if operation not in ("create_item", "upsert_item", "read_item"):
            return function

        def capture(*args, **kwargs):
            if args[0] is not driver_handle:
                return function(*args, **kwargs)
            try:
                response, payload = function(*args, **kwargs, include_fault_diagnostics=True)
            except module._DRIVER_TRANSPORT_ERROR as error:
                payload = getattr(error, "_cosmos_fault_diagnostics", None)
                if payload is not None:
                    record(payload, operation)
                raise
            record(payload, operation)
            return response

        async def capture_async(*args, **kwargs):
            if args[0] is not driver_handle:
                return await function(*args, **kwargs)
            try:
                response, payload = await function(*args, **kwargs, include_fault_diagnostics=True)
            except module._DRIVER_TRANSPORT_ERROR as error:
                payload = getattr(error, "_cosmos_fault_diagnostics", None)
                if payload is not None:
                    record(payload, operation)
                raise
            record(payload, operation)
            return response

        return capture_async if asynchronous else capture

    monkeypatch.setattr(module, "_binding_function_for_op", select)


def expected_regions(target_guard, multi_write=False):
    if multi_write:
        return (["eastus", "westus"], ["eastus", "westus"])
    return (["westus" if target_guard else "eastus"], ["eastus", "westus"])


def wait_topology(client, rule_id, target_guard, *, multi_write=False):
    from azure.cosmos import _rust

    handle = client._adapter._ensure_driver_handle()
    deadline = time.monotonic() + TIMEOUT
    while True:
        cached = _rust._debug_cached_account_regions(handle)
        hits = _rust._debug_fault_injection_rule_hit_count(handle, rule_id + "-topology")
        if cached == expected_regions(target_guard, multi_write) and hits > 0:
            emit("regional_topology", writable=cached[0], readable=cached[1], hits=hits)
            return
        assert time.monotonic() < deadline, f"Rust did not observe simulated topology: {cached!r}; hits={hits}"
        time.sleep(0.05)


async def wait_topology_async(client, rule_id, target_guard, *, multi_write=False):
    from azure.cosmos import _rust

    handle = await client._adapter._ensure_driver_handle()
    deadline = time.monotonic() + TIMEOUT
    while True:
        cached = await asyncio.to_thread(_rust._debug_cached_account_regions, handle)
        hits = await fault_rule_hit_count_async(client._adapter, rule_id + "-topology")
        if cached == expected_regions(target_guard, multi_write) and hits > 0:
            emit("regional_topology", writable=cached[0], readable=cached[1], hits=hits)
            return
        assert time.monotonic() < deadline, f"Rust did not observe simulated topology: {cached!r}; hits={hits}"
        await asyncio.sleep(0.05)


def isolate(request, target):
    """Run the current test again in a new pytest process (the worker) and wait.

    Returns True in the normal test run (the parent): the worker ran the test,
    so the caller returns. Returns False inside the worker: the caller runs the
    test body.

    Why a separate process: pytest.ini sets timeout_method = thread, which ends
    the whole pytest process when a test hangs. All later tests are then lost,
    and this test's database is never deleted. Here the parent owns the
    database and container (the owned_target fixture), stops the worker after
    150 s (before the test's own 180 s limit), and always deletes them. Only the
    worker gets the 100 ms account refresh below, so other tests are not affected.

    The failure message puts the worker's ERROR and FAILED lines first, so the
    pipeline still shows the reason when it cuts off the longer output.
    Use short tracebacks but full summaries; quiet mode can cut off the error.
    """
    if request.config.getoption("--regional-routing-worker"):
        return False
    database_id, container = target
    root = Path(__file__).resolve().parents[2]
    node = str(request.node.path.relative_to(root)) + "::" + request.node.name
    environment = dict(os.environ)
    environment["REGIONAL_ROUTING_DATABASE_ID"] = database_id
    environment["REGIONAL_ROUTING_CONTAINER_ID"] = container.id
    # Existing driver E2E control: wait for observed topology, never a fixed sleep.
    environment["AZURE_COSMOS_E2E_BACKGROUND_ACCOUNT_REFRESH_INTERVAL_MS"] = "100"
    # Keep the source checkout from hiding the parent's installed wheel.
    import_paths = [str(Path(path).resolve()) for path in sys.path]
    bootstrap = f"import sys; sys.path[:] = {import_paths!r}; import pytest; sys.exit(pytest.main())"
    command = [
        sys.executable, "-c", bootstrap, "-vv", "-s", "-o", "pythonpath=tests",
        "--no-header", "--tb=short", "--color=no", "-rfE",
        "--confcutdir", str(root / "tests" / "fault_injection"), "--regional-routing-worker", node,
    ]
    result = subprocess.run(command, cwd=root, env=environment, capture_output=True, text=True, timeout=150)
    print(result.stdout, end="")
    if result.stderr:
        print(result.stderr, end="", file=sys.stderr)
    summary = "\n".join(
        line for line in result.stdout.splitlines()
        if line.startswith(("ERROR ", "FAILED "))
    )
    summary_section = f"--- worker failure summary ---\n{summary}\n" if summary else ""
    assert result.returncode == 0, (
        f"Isolated regional routing worker failed with exit {result.returncode}\n"
        f"Test: {node}\n"
        f"{summary_section}"
        f"--- worker stdout ---\n{result.stdout}\n"
        f"--- worker stderr ---\n{result.stderr}"
    )
    emit("regional_worker", nodeid=node, exit_code=result.returncode)
    return True
