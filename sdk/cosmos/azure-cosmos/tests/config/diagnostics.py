# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Helpers that read test counters from the compiled extension and print fault-test results."""

import json


def _fault_rule_counter():
    try:
        from azure.cosmos import _rust
    except ImportError as error:
        raise NotImplementedError(
            "Fault injection requires the compiled azure.cosmos._rust module."
        ) from error
    if _rust is None:
        raise NotImplementedError("Fault injection requires the compiled azure.cosmos._rust module.")
    counter = getattr(_rust, "_debug_fault_injection_rule_hit_count", None)
    if not callable(counter):
        raise NotImplementedError("Reading fault-rule counts requires a wheel built with --features test-probes.")
    return counter


def _client_handle(client):
    handle = client.client_connection.item_client._handle  # pylint: disable=protected-access
    assert handle is not None, "Run an item operation before reading fault-rule counts"
    return handle


def fault_rule_hit_count(client, rule_id: str) -> int:
    """Return how many times the fault rule ``rule_id`` fired for this client.

    Run at least one item operation on the client first.
    """
    counter = _fault_rule_counter()
    return int(counter(_client_handle(client), rule_id))


async def fault_rule_hit_count_async(client, rule_id: str) -> int:
    """Async version of fault_rule_hit_count."""
    counter = _fault_rule_counter()
    return int(counter(_client_handle(client), rule_id))


def _extension_operation_count() -> int:
    """Return how many operations the compiled extension has started in this process."""
    try:
        from azure.cosmos import _rust
        counter = getattr(_rust, "_debug_operation_count", None)
        if callable(counter):
            return int(counter())
    except (ImportError, TypeError, ValueError):
        pass
    raise AssertionError("The operation counter requires a wheel built with --features test-probes")


def emit(kind, **fields):
    """Print one line of JSON that records what a fault test did, so a person can read it in the test log."""
    print("FAULT_EVIDENCE " + json.dumps({"kind": kind, **fields}, sort_keys=True), flush=True)
