# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Helpers for network-fault tests.

They print a record of what each test saw, count SDK operations, and collect
the details the SDK reports for each attempt of an item request. Counting and
attempt details need a package built with ``--features test-probes``.
"""

import json

from azure.cosmos import _rust

# Item operations that can report the details of each attempt.
_ITEM_OPERATIONS = ("create_item", "upsert_item", "read_item")


def emit(kind, **fields):
    """Print one line of JSON that records what a fault test did, so a person can read it in the test log."""
    print("FAULT_EVIDENCE " + json.dumps({"kind": kind, **fields}, sort_keys=True), flush=True)


def operation_count():
    """Return how many operations the SDK has started in this process."""
    counter = getattr(_rust, "_debug_operation_count", None)
    if not callable(counter):
        raise AssertionError("The operation counter needs a package built with --features test-probes")
    return int(counter())


def assert_one_operation(before, after):
    """Check that exactly one SDK operation ran between two ``operation_count()`` readings."""
    assert after - before == 1, "Expected exactly one SDK operation"


def assert_fields(actual, expected):
    """Check that ``actual`` is an item that holds every field in ``expected`` with the same value."""
    assert isinstance(actual, dict), "Expected an item dictionary"
    for field, value in expected.items():
        assert field in actual and actual[field] == value, f"Item field mismatch: {field}"


def data_plane_attempts(payload):
    """Return the item-request attempts from one operation's attempt details."""
    assert isinstance(payload, dict), "Missing operation diagnostics"
    assert payload.get("activity_id"), "Missing operation activity ID"
    assert payload["request_count"] == payload["retained_request_count"] == len(payload["requests"]), (
        "Incomplete attempt history")
    records = [record for record in payload["requests"] if record["pipeline"] == "data_plane"]
    assert records, "No item-request attempts"
    return records


def driver_handle(client):
    """Return the connection handle of a client. Run one item operation on the client first."""
    handle = client.client_connection.item_client._handle  # pylint: disable=protected-access
    assert handle is not None, "Run an item operation before reading the connection handle"
    return handle


def rule_hits(client, rule_id):
    """Return how many times the fault rule ``rule_id`` has acted on this client's requests."""
    return int(_rust._debug_fault_injection_rule_hit_count(driver_handle(client), rule_id))


def set_rule_enabled(client, rule_id, enabled):
    """Turn the fault rule ``rule_id`` on or off for this client."""
    _rust._debug_set_fault_injection_rule_enabled(driver_handle(client), rule_id, enabled)


def capture_attempts(monkeypatch, records, asynchronous, handle):
    """Add the attempts of every create, upsert and read on ``handle`` to ``records``.

    Calls made through other clients pass through unchanged. When a call fails
    with a network error, the details attached to the error are kept as well.
    """

    def record(payload, operation):
        records.extend(data_plane_attempts(payload))
        emit("attempt_diagnostics", operation=operation, **payload)

    def wrap(operation, function):
        def capture(*args, **kwargs):
            if args[0] is not handle:
                return function(*args, **kwargs)
            try:
                response, payload = function(*args, **kwargs, include_fault_diagnostics=True)
            except Exception as error:
                payload = getattr(error, "_cosmos_fault_diagnostics", None)
                if payload is not None:
                    record(payload, operation)
                raise
            record(payload, operation)
            return response

        async def capture_async(*args, **kwargs):
            if args[0] is not handle:
                return await function(*args, **kwargs)
            try:
                response, payload = await function(*args, **kwargs, include_fault_diagnostics=True)
            except Exception as error:
                payload = getattr(error, "_cosmos_fault_diagnostics", None)
                if payload is not None:
                    record(payload, operation)
                raise
            record(payload, operation)
            return response

        return capture_async if asynchronous else capture

    for operation in _ITEM_OPERATIONS:
        name = operation + ("_async" if asynchronous else "")
        monkeypatch.setattr(_rust, name, wrap(operation, getattr(_rust, name)))
