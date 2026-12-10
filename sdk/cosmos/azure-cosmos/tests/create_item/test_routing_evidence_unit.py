# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
# cspell:ignore unpreferred
"""Offline checks of the create routing helpers in ``_routing.py``.

They make sure the helpers fail when the recorded region is wrong or missing, so
the live region tests can't pass by mistake. No request is sent.
"""

from copy import deepcopy
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, Mock

import pytest

from create_item._routing import (
    CREATE_ITEM_TEST_DATA,
    DEFAULT_LOCATION,
    READ_LOCATION,
    WRITE_LOCATION,
    CreateRoutingCapture,
    _unpreferred_region,
    expected_write_region,
    normalize_region,
)


def test_unrelated_exclusion_does_not_match_an_account_preference():
    preferred = ["centralus", "eastus2"]
    assert normalize_region(_unpreferred_region(preferred)) not in preferred


def payload():
    return {
        "activity_id": "rust-create",
        "request_count": 1,
        "retained_request_count": 1,
        "result_status": 201,
        "requests": [
            {
                "pipeline": "data_plane",
                "endpoint": "https://account-westus.documents.azure.com/",
                "region": "westus",
                "status": 201,
            }
        ],
    }


def capture_with_payload(monkeypatch, evidence):
    capture = CreateRoutingCapture(monkeypatch)
    capture.calls.append(("dbs/db/colls/orders", "order", evidence))
    return capture


@pytest.mark.parametrize("asynchronous", [False, True])
@pytest.mark.asyncio
async def test_capture_calls_create_once_and_preserves_response(monkeypatch, asynchronous):
    """The capture wraps only the create function, calls it once with fault details
    turned on, and returns its response unchanged.
    """
    if asynchronous:
        from azure.cosmos.aio._backend import binding_adapter as module
    else:
        from azure.cosmos._backend import binding_adapter as module
    response = (201, 0, {}, b'{"id":"order"}', "diagnostics")
    rust_create = (AsyncMock if asynchronous else Mock)(return_value=(response, payload()))
    other = Mock()
    monkeypatch.setattr(module, "_binding_function_for_op", lambda op: rust_create if op == "create_item" else other)
    capture = CreateRoutingCapture(monkeypatch, asynchronous=asynchronous)
    prepared = SimpleNamespace(container_link="dbs/db/colls/orders", item_id="order")
    function = module._binding_function_for_op("create_item")
    result = function("handle", prepared, timeout_seconds=4.5)
    if asynchronous:
        result = await result
        rust_create.assert_awaited_once()
    assert result is response
    rust_create.assert_called_once_with("handle", prepared, timeout_seconds=4.5, include_fault_diagnostics=True)
    assert module._binding_function_for_op("read_item") is other
    capture.assert_destination(prepared.container_link, prepared.item_id, "West US")


@pytest.mark.parametrize("asynchronous", [False, True])
@pytest.mark.asyncio
async def test_create_failure_is_not_replayed_or_recorded_as_success(monkeypatch, asynchronous):
    """If the create raises, the error reaches the caller, the call is not repeated
    and nothing is recorded.
    """
    if asynchronous:
        from azure.cosmos.aio._backend import binding_adapter as module
    else:
        from azure.cosmos._backend import binding_adapter as module
    failure = RuntimeError("create failure")
    rust_create = (AsyncMock if asynchronous else Mock)(side_effect=failure)
    monkeypatch.setattr(module, "_binding_function_for_op", lambda op: rust_create)
    capture = CreateRoutingCapture(monkeypatch, asynchronous=asynchronous)
    with pytest.raises(RuntimeError) as raised:
        result = module._binding_function_for_op("create_item")("handle", object())
        if asynchronous:
            await result
    assert raised.value is failure
    assert not capture.calls
    rust_create.assert_called_once()


@pytest.mark.parametrize(
    "change",
    [
        {"activity_id": None},
        {"request_count": 2},
        {"retained_request_count": 0},
        {"requests": []},
        {"result_status": 409},
        {"requests": [{"pipeline": "metadata"}]},
    ],
)
def test_missing_or_incomplete_create_evidence_fails(monkeypatch, change):
    """The check fails when the recorded result is incomplete, has no data request,
    or the create did not succeed.
    """
    capture = capture_with_payload(monkeypatch, {**payload(), **change})
    with pytest.raises(AssertionError):
        capture.assert_destination("dbs/db/colls/orders", "order", "West US")


@pytest.mark.parametrize(
    "change",
    [
        {"region": "East US"},
        {"region": None},
        {"endpoint": ""},
        {"endpoint": "https:///"},
        {"status": 429},
    ],
)
def test_wrong_or_missing_attempt_destination_fails(monkeypatch, change):
    """The check fails when an attempt went to the wrong region, has no region or
    endpoint, or did not succeed.
    """
    evidence = payload()
    evidence["requests"][0].update(change)
    capture = capture_with_payload(monkeypatch, evidence)
    with pytest.raises(AssertionError):
        capture.assert_destination("dbs/db/colls/orders", "order", "West US")


def test_metadata_cannot_mask_wrong_create_route(monkeypatch):
    """A container lookup in the right region doesn't hide a create sent to the wrong region."""
    evidence = payload()
    evidence["requests"].insert(0, {**evidence["requests"][0], "pipeline": "metadata"})
    evidence["requests"][1]["region"] = "eastus"
    evidence["request_count"] = evidence["retained_request_count"] = 2
    capture = capture_with_payload(monkeypatch, evidence)
    with pytest.raises(AssertionError, match="Create attempted"):
        capture.assert_destination("dbs/db/colls/orders", "order", "West US")


def test_success_does_not_hide_wrong_region_on_an_earlier_attempt(monkeypatch):
    """A wrong-region attempt is caught even when a later attempt succeeds in the right region."""
    evidence = payload()
    evidence["requests"].insert(0, {**evidence["requests"][0], "region": "eastus", "status": 429})
    evidence["request_count"] = evidence["retained_request_count"] = 2
    capture = capture_with_payload(monkeypatch, evidence)
    with pytest.raises(AssertionError, match="Create attempted"):
        capture.assert_destination("dbs/db/colls/orders", "order", "West US")


@pytest.mark.parametrize("container,item", [("dbs/other/colls/orders", "order"), ("dbs/db/colls/orders", "stale")])
def test_other_operation_evidence_fails(monkeypatch, container, item):
    """A record from a different container or item fails the check."""
    capture = capture_with_payload(monkeypatch, payload())
    with pytest.raises(AssertionError, match="another create"):
        capture.assert_destination(container, item, "West US")


@pytest.mark.parametrize("count", [0, 2])
def test_missing_or_extra_create_calls_fail(monkeypatch, count):
    """The check fails unless exactly one create was recorded."""
    capture = CreateRoutingCapture(monkeypatch)
    capture.calls = [("dbs/db/colls/orders", "order", payload())] * count
    with pytest.raises(AssertionError, match="exactly one"):
        capture.assert_destination("dbs/db/colls/orders", "order", "West US")


@pytest.mark.parametrize("multi_write", [False, True])
@pytest.mark.parametrize("test_data", CREATE_ITEM_TEST_DATA)
def test_expected_destination_uses_account_write_capability(test_data, multi_write):
    """For every routing case, a single-write account expects its one write region
    and a multi-write account expects the case's region. The account details are
    not changed.
    """
    writes = [WRITE_LOCATION, READ_LOCATION] if multi_write else [WRITE_LOCATION]
    topology = (writes, [WRITE_LOCATION, READ_LOCATION])
    before = deepcopy(topology)
    expected = test_data[-1]
    actual = expected_write_region(topology, expected)
    assert actual == normalize_region(WRITE_LOCATION if not multi_write or expected == DEFAULT_LOCATION else expected)
    assert topology == before


@pytest.mark.parametrize("topology", [None, ([], [WRITE_LOCATION, READ_LOCATION]), ([WRITE_LOCATION], [])])
def test_missing_account_topology_is_not_assumed_multi_write(topology):
    """The check fails, instead of guessing, when the account details are missing or
    have no write or read regions.
    """
    with pytest.raises(AssertionError):
        expected_write_region(topology, READ_LOCATION)


@pytest.mark.parametrize("asynchronous", [False, True])
@pytest.mark.parametrize("multi_write", [False, True])
@pytest.mark.parametrize("test_data", CREATE_ITEM_TEST_DATA)
@pytest.mark.asyncio
async def test_live_matrix_keeps_overrides_capture_and_cleanup(
    monkeypatch, test_data, multi_write, asynchronous
):
    """Runs the live ``test_create_item`` with fake clients for every routing
    case. Checks that the client and request excluded regions are passed through,
    tracing is off, the client is closed and the case data is not changed.
    """
    if asynchronous:
        from azure.cosmos.aio._backend import binding_adapter as adapter
        from create_item.aio import test_excluded_locations as live

        scenario = live.TestExcludedLocationsAsync()
    else:
        from azure.cosmos._backend import binding_adapter as adapter
        from create_item.sync import test_excluded_locations as live

        scenario = live.TestExcludedLocations()

    topology = ([WRITE_LOCATION, READ_LOCATION] if multi_write else [WRITE_LOCATION], [WRITE_LOCATION, READ_LOCATION])
    evidence = payload()
    evidence["requests"][0]["region"] = expected_write_region(topology, test_data[-1])
    response = (201, 0, {}, b"{}", "diagnostics")
    rust_create = (AsyncMock if asynchronous else Mock)(return_value=(response, evidence))
    monkeypatch.setattr(adapter, "_binding_function_for_op", lambda op: rust_create)
    monkeypatch.setattr(live._rust, "_debug_cached_account_regions", lambda handle: topology)
    options_seen = []

    def create(body, **options):
        options_seen.append(options)
        prepared = SimpleNamespace(
            container_link=f"dbs/{live.DATABASE_ID}/colls/{live.CONTAINER_ID}", item_id=body["id"]
        )
        return adapter._binding_function_for_op("create_item")("handle", prepared)

    async def create_async(body, **options):
        await create(body, **options)
        return dict(body)

    def create_sync(body, **options):
        create(body, **options)
        return dict(body)

    container = SimpleNamespace(create_item=create_async if asynchronous else create_sync)
    client = MagicMock()
    client.__enter__.return_value = client
    client.__aenter__.return_value = client
    client.get_database_client.return_value.get_container_client.return_value = container
    client._adapter._ensure_driver_handle = (AsyncMock if asynchronous else Mock)(return_value="handle")
    factory = Mock(return_value=client)
    factory_name = "create_data_client_async" if asynchronous else "create_data_client"
    monkeypatch.setattr(live.clients, factory_name, factory)
    before = deepcopy(test_data)

    result = scenario.test_create_item(test_data, monkeypatch)
    if asynchronous:
        await result
        client.__aexit__.assert_awaited_once()
    else:
        client.__exit__.assert_called_once()

    expected_options = {"tracing_options": {"enabled": False}}
    if test_data[1] is not None:
        expected_options["excluded_locations"] = test_data[1]
    assert options_seen == [expected_options]
    factory.assert_called_once_with(
        preferred_locations=live.PREFERRED_LOCATIONS, excluded_locations=test_data[0]
    )
    rust_create.assert_called_once()
    assert test_data == before
