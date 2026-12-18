# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
import asyncio

import pytest

from azure.cosmos import exceptions
from fault_injection._async_cancellation import assert_cancelled, cancellation_rule, capture_read_lifecycle
from fault_injection._delayed_create import checked_rules
def test_missing_probe_requires_test_build_before_instrumenting_read(monkeypatch):
    from azure.cosmos import _rust

    original = _rust.read_item_async
    monkeypatch.delattr(_rust, "_AsyncOperationProbe", raising=False)
    with pytest.raises(RuntimeError, match="maturin develop --locked --features test-probes"):
        capture_read_lifecycle(monkeypatch)
    assert _rust.read_item_async is original


@pytest.mark.parametrize("inject", [True, False])
def test_cancellation_rule_is_scoped_delayed_and_consumed_once(inject):
    rule, = checked_rules([cancellation_rule("cancel", "owned", inject)])
    assert rule["id"] == "cancel" and rule["container_id"] == "owned"
    assert rule["operation_type"] == "ReadItem" and rule["status_code"] == 503
    assert rule["delay_ms"] == 5000 and rule["hit_limit"] == 1
    assert rule["probability"] == (1.0 if inject else 0.0)


@pytest.mark.parametrize("status", ["created", "scheduled", "running", "completed"])
def test_caller_cancellation_alone_does_not_prove_the_operation_stopped(status):
    with pytest.raises(AssertionError, match="operation itself must stop"):
        assert_cancelled(asyncio.CancelledError(), status, 0.02)


@pytest.mark.parametrize("error", [None, TimeoutError(), exceptions.CosmosClientTimeoutError(),
                                  exceptions.CosmosHttpResponseError(503)])
def test_cancellation_rejects_wrong_outcome(error):
    with pytest.raises(AssertionError, match="CancelledError"):
        assert_cancelled(error, "dropped", 0.02)


@pytest.mark.parametrize("elapsed", [-1, 1, 5, float("inf"), float("nan")])
def test_cancellation_rejects_late_or_invalid_completion(elapsed):
    with pytest.raises(AssertionError, match="prompt"):
        assert_cancelled(asyncio.CancelledError(), "dropped", elapsed)


def test_cancellation_accepts_stopped_operation():
    assert_cancelled(asyncio.CancelledError(), "dropped", 0.02)
