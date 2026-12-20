# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Check the opt-in gate and split controls used by the real-split tests, without a service."""

import asyncio
import importlib
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, Mock

import pytest

from get_latest_session_token import _split_support as support


@pytest.fixture(autouse=True)
def clear_ci_split_selection(monkeypatch):
    monkeypatch.delenv("TF_BUILD", raising=False)
    monkeypatch.delenv("TESTMARKARGUMENT", raising=False)


@pytest.mark.parametrize("lane", ["cosmosSplit", "cosmosAADSplit", "cosmosEmulator", "cosmosSplit or cosmosEmulator"])
@pytest.mark.parametrize("ci", ["true", "false"])
def test_only_dedicated_ci_split_lanes_authorize_throughput(monkeypatch, lane, ci):
    monkeypatch.delenv(support.REAL_SPLIT_ENV, raising=False)
    monkeypatch.setenv("TF_BUILD", ci)
    monkeypatch.setenv("TESTMARKARGUMENT", lane)
    monkeypatch.setenv("ACCOUNT_HOST", "unused")
    monkeypatch.setenv("ACCOUNT_KEY", "unused")
    if ci == "true" and lane in ("cosmosSplit", "cosmosAADSplit"):
        support.require_real_split()
    else:
        with pytest.raises(unittest.SkipTest, match="explicit approval"):
            support.require_real_split()


@pytest.mark.parametrize("asynchronous", [False, True])
@pytest.mark.parametrize("bounds", [
    [("", "80"), ("80", "FF")],
    [("", "70"), ("80", "FF")],
    [("", "90"), ("80", "FF")],
    [("", "80"), ("80", "FE")],
])
def test_public_range_polling_requires_two_adjacent_children(monkeypatch, asynchronous, bounds):
    ranges = [{"Range": {"min": low, "max": high}} for low, high in bounds]
    parent = {"Range": {"min": "", "max": "FF"}}
    monkeypatch.setattr(support.time, "monotonic", lambda: 1)

    async def async_ranges(**kwargs):
        for item in ranges:
            yield item

    container = SimpleNamespace(read_feed_ranges=Mock(
        side_effect=async_ranges if asynchronous else lambda **kwargs: iter(ranges),
    ))

    def poll():
        if asynchronous:
            return asyncio.run(support.wait_for_feed_range_split_async(container, parent, 0))
        return support.wait_for_feed_range_split(container, parent, 0)

    if bounds == [("", "80"), ("80", "FF")]:
        poll()
    else:
        with pytest.raises(AssertionError, match="did not converge"):
            poll()
    container.read_feed_ranges.assert_called_once_with(force_refresh=True)


@pytest.mark.parametrize("surface", ["sync", "aio"])
@pytest.mark.parametrize("opt_in", [None, "", "0", "true"])
def test_real_split_setup_rejects_missing_explicit_approval_before_clients(monkeypatch, surface, opt_in):
    if opt_in is None:
        monkeypatch.delenv(support.REAL_SPLIT_ENV, raising=False)
    else:
        monkeypatch.setenv(support.REAL_SPLIT_ENV, opt_in)
    name = "test_latest_session_token_real_split" + ("_async" if surface == "aio" else "")
    module = importlib.import_module(f"get_latest_session_token.{surface}.{name}")
    constructor = Mock(side_effect=AssertionError("Client must not be constructed without approval"))
    suffix = "_async" if surface == "aio" else ""
    for factory in ("create_setup_client", "create_data_client"):
        monkeypatch.setattr(module, factory + suffix, constructor)
    cls = module.TestLatestSessionTokenRealSplitAsync if surface == "aio" else module.TestLatestSessionTokenRealSplit
    case = cls()
    with pytest.raises(unittest.SkipTest, match="environment-gap:.*explicit approval"):
        if surface == "aio":
            asyncio.run(case.asyncSetUp())
        else:
            case.setUp()
    constructor.assert_not_called()


@pytest.mark.parametrize("missing", ["ACCOUNT_HOST", "ACCOUNT_KEY"])
def test_real_split_requires_credentials_even_when_approved(monkeypatch, missing):
    monkeypatch.setenv(support.REAL_SPLIT_ENV, "1")
    monkeypatch.setenv("ACCOUNT_HOST", "unused")
    monkeypatch.setenv("ACCOUNT_KEY", "unused")
    monkeypatch.delenv(missing)
    with pytest.raises(unittest.SkipTest, match="environment-gap:.*ACCOUNT_HOST"):
        support.require_real_split()


def test_real_split_gate_accepts_only_explicit_approval_with_configuration(monkeypatch):
    monkeypatch.setenv(support.REAL_SPLIT_ENV, "1")
    monkeypatch.setenv("ACCOUNT_HOST", "unused")
    monkeypatch.setenv("ACCOUNT_KEY", "unused")
    support.require_real_split()


@pytest.mark.parametrize("asynchronous", [False, True])
def test_throughput_helper_itself_cannot_bypass_opt_in(monkeypatch, asynchronous):
    monkeypatch.delenv(support.REAL_SPLIT_ENV, raising=False)
    container = Mock()
    with pytest.raises(unittest.SkipTest, match="environment-gap:.*explicit approval"):
        if asynchronous:
            asyncio.run(support.trigger_split_async(container, 11000))
        else:
            support.trigger_split(container, 11000)
    assert container.mock_calls == []


@pytest.mark.parametrize("asynchronous", [False, True])
@pytest.mark.parametrize("timeout", [False, True])
def test_split_control_uses_one_throughput_attempt_and_bounded_polling(monkeypatch, asynchronous, timeout):
    monkeypatch.setattr(support, "require_real_split", lambda: None)
    times = iter([0, support.SPLIT_TIMEOUT + 1 if timeout else 1])
    monkeypatch.setattr(support.time, "time", lambda: next(times))
    monkeypatch.setattr(support.time, "sleep", Mock())
    monkeypatch.setattr(support.asyncio, "sleep", AsyncMock())
    offers = [
        SimpleNamespace(properties={"content": {"isOfferReplacePending": True}}),
        SimpleNamespace(properties={"content": {}}),
    ]
    mock_type = AsyncMock if asynchronous else Mock
    container = SimpleNamespace(
        replace_throughput=mock_type(), get_throughput=mock_type(side_effect=offers),
    )

    def trigger():
        if asynchronous:
            return asyncio.run(support.trigger_split_async(container, 11000))
        return support.trigger_split(container, 11000)

    if timeout:
        with pytest.raises(unittest.SkipTest, match="environment-gap: the partition split"):
            trigger()
    else:
        trigger()
    container.replace_throughput.assert_called_once_with(11000)
    assert container.get_throughput.call_count == (1 if timeout else 2)


@pytest.mark.parametrize("latest", ["7:1#55", "0:1#51,7:1#55", "7:1#56,1:1#42"])
def test_split_progress_uses_the_target_write_range(latest):
    diagnostics = {}
    support.assert_physical_session_progress("0:1#51", "7:1#55", latest, diagnostics)
    assert diagnostics == {"expected_range_present": True, "lsn_not_regressed": True}


@pytest.mark.parametrize("latest", ["12:1#99", "2:1#54,1:1#99", "2:1#55,2:1#56"])
def test_other_ranges_cannot_hide_missing_stale_or_duplicate_child_progress(latest):
    with pytest.raises(AssertionError):
        support.assert_physical_session_progress("0:1#51", "2:1#55", latest, {})


def test_post_split_failures_accumulate_without_losing_customer_assertions():
    failures = []
    for stage in ("read_items_after", "change_feed_after", "logical_session_token_after", "physical_session_token_after"):
        with support.split_stage(stage, failures) as context:
            context["token_matches"] = False
            raise AssertionError(stage)
    assert [failure["stage"] for failure in failures] == [
        "read_items_after", "change_feed_after", "logical_session_token_after", "physical_session_token_after",
    ]
    with pytest.raises(AssertionError, match="Post-split checks failed:"):
        support.assert_no_stage_failures(failures)
    support.assert_no_stage_failures([])
