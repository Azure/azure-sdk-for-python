# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Cancel a real asynchronous read and check that the SDK operation itself stops."""
import asyncio
import math
import time

DELAY_MS = 5000
OPERATION_TIMEOUT = 30.0
CANCELLATION_ALLOWANCE = 1.0


def cancellation_rule(rule_id, container_id, inject):
    return {
        "id": rule_id,
        "operation_type": "ReadItem",
        "container_id": container_id,
        "status_code": 503,
        "delay_ms": DELAY_MS,
        "probability": 1.0 if inject else 0.0,
        "hit_limit": 1,  # Apply once so the same client can recover afterwards.
    }


async def wait_for_evidence(predicate, timeout, description):
    deadline = time.monotonic() + timeout
    while not await predicate():
        assert time.monotonic() < deadline, description
        await asyncio.sleep(0.01)


def assert_cancelled(error, status, elapsed):
    assert isinstance(error, asyncio.CancelledError), "Caller cancellation must remain CancelledError"
    assert status == "dropped", "The SDK operation itself must stop, not only the caller's wait"
    assert math.isfinite(elapsed) and 0 <= elapsed < CANCELLATION_ALLOWANCE, "Cancellation was not prompt"


def require_read_lifecycle_probe():
    from azure.cosmos import _rust

    if not hasattr(_rust, "_AsyncOperationProbe"):
        raise RuntimeError(
            "Checking that a cancelled read stops needs a test-probes build. "
            "From the package directory run: "
            "maturin develop --locked --features test-probes, then restart Python."
        )
    return _rust._AsyncOperationProbe


def capture_read_lifecycle(monkeypatch):
    from azure.cosmos import _rust

    probe_type = require_read_lifecycle_probe()
    original = _rust.read_item_async
    probes = []

    def observed(*args, **kwargs):
        probe = probe_type()
        probes.append(probe)
        return original(*args, **kwargs, _debug_lifecycle=probe)

    monkeypatch.setattr(_rust, "read_item_async", observed)
    return probes
