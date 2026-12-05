# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Customer options reach the typed Rust read-many request, without legacy transport."""

from copy import deepcopy
from dataclasses import replace
from unittest.mock import MagicMock

import pytest

from azure.cosmos._helpers._client_context import ClientOperationDefaults
from ._helpers import make_proxy, page


@pytest.mark.asyncio
@pytest.mark.parametrize("asynchronous", [False, True])
@pytest.mark.parametrize("strategy", [None, "Default", "Eventual", "Session", "LatestCommitted", "GlobalStrong"])
async def test_consistency_and_routing_options_reach_typed_request_rust(asynchronous, strategy):
    proxy, backend = make_proxy(asynchronous, [page([], more=True), page([])])
    options = {"sessionToken": "old", "initialHeaders": {"x-test": "yes"}}
    original = deepcopy(options)
    kwargs = dict(
        read_consistency_strategy=strategy, session_token="new", excluded_locations=["West US"],
        priority="High", throughput_bucket=2, request_options=options, max_item_count=1,
        availability_strategy=False, timeout=5,
    )
    result = proxy.read_items([("a", "p")], **kwargs)
    if asynchronous:
        await result
    prepared = backend.calls[0]
    assert prepared.op == "read_items" and prepared.query is None
    assert [request.settings.read_consistency_strategy for request in backend.calls] == [strategy, strategy]
    assert prepared.settings.session_token == "new"
    assert prepared.settings.excluded_locations == ("West US",)
    assert prepared.settings.priority == "High"
    assert prepared.settings.throughput_bucket == 2
    assert prepared.settings.query.max_item_count == 1
    assert 0 < prepared.settings.timeout_seconds <= 5
    assert prepared.headers == {"x-test": "yes"}
    assert prepared.read_many_items[0].item_id == "a"
    assert prepared.read_many_items[0].partition_key.values == ("p",)
    assert options == original
    assert backend.deadlines[0] == backend.get_container_metadata.call_args.kwargs["deadline"]


@pytest.mark.asyncio
@pytest.mark.parametrize("asynchronous", [False, True])
@pytest.mark.parametrize("strategy,expected", [
    (None, None), (False, (False, None)), (True, (True, 500)), ({"threshold_ms": 25}, (True, 25)),
])
async def test_read_many_retains_per_call_availability_strategy_rust(asynchronous, strategy, expected):
    proxy, backend = make_proxy(asynchronous)
    result = proxy.read_items([("a", "p")], availability_strategy=strategy)
    if asynchronous:
        await result
    hedging = backend.calls[0].settings.hedging
    assert (None if hedging is None else (hedging.enabled, hedging.threshold_ms)) == expected


@pytest.mark.asyncio
@pytest.mark.parametrize("asynchronous", [False, True])
@pytest.mark.parametrize("defaults", [None, ClientOperationDefaults(priority="Low", throughput_bucket=4)])
async def test_omitted_options_and_client_defaults_rust(asynchronous, defaults):
    proxy, backend = make_proxy(asynchronous, defaults=defaults)
    result = proxy.read_items([("a", "p")])
    if asynchronous:
        await result
    settings = backend.calls[0].settings
    assert settings.read_consistency_strategy is None and settings.excluded_locations is None
    assert settings.priority == (None if defaults is None else "Low")
    assert settings.throughput_bucket == (None if defaults is None else 4)


@pytest.mark.asyncio
@pytest.mark.parametrize("asynchronous", [False, True])
async def test_result_and_hook_expose_only_total_charge_rust(asynchronous):
    rows = [{"id": "b", "pk": "p"}, {"id": "a", "pk": "p"}]
    pages = [
        page(
            [rows[index]] if index < 2 else [], 2, more=index < 2,
            diagnostics=f"activity={name} requests=1",
        )
        for index, name in enumerate(("b", "a", "missing"))
    ]
    pages[-1] = replace(pages[-1], headers={**pages[-1].headers, "x-ms-activity-id": "last-page"})
    proxy, backend = make_proxy(asynchronous, pages)
    hook = MagicMock()
    result = proxy.read_items([("b", "p"), ("a", "p"), ("missing", "p")], response_hook=hook)
    result = await result if asynchronous else result
    assert result == rows
    headers = result.get_response_headers()
    assert headers == {"x-ms-request-charge": "6.0"}
    hook.assert_called_once_with(headers, result)
    assert hook.call_args.args[1].get_response_headers() == headers
    assert backend.closed == 3


@pytest.mark.asyncio
@pytest.mark.parametrize("asynchronous", [False, True])
async def test_absent_charge_is_not_invented_rust(asynchronous):
    proxy, _ = make_proxy(asynchronous, [page([{"id": "a", "pk": "p"}], diagnostics="no charge")])
    result = proxy.read_items([("a", "p")])
    result = await result if asynchronous else result
    assert result.get_response_headers() == {}
