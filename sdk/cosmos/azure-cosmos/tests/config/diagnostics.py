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


def fault_rule_hit_count(adapter, rule_id: str) -> int:
    """Return how many times the fault rule ``rule_id`` fired for this client."""
    counter = _fault_rule_counter()
    return int(counter(adapter._ensure_driver_handle(), rule_id))


async def fault_rule_hit_count_async(adapter, rule_id: str) -> int:
    """Async version of fault_rule_hit_count."""
    counter = _fault_rule_counter()
    driver_handle = await adapter._ensure_driver_handle()
    return int(counter(driver_handle, rule_id))


def _binding_operation_count() -> int:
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
