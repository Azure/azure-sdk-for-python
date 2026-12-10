# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for
# license information.
# -------------------------------------------------------------------------
"""Offline tests for ``is_feed_range_subset``: input checks, the request it builds
and how the answer is read.

These tests do not need the emulator or a network connection. The range
comparison tests call the compiled extension directly; the other tests use fakes.
"""

from __future__ import annotations
from common.typed_requests import partition_key_header_text

import asyncio
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest
from azure.core.utils import CaseInsensitiveDict

from azure.cosmos._helpers._client_context import CosmosClientContext
from azure.cosmos._backend.contracts import BackendResponse
from azure.cosmos._backend.cosmos_adapter import CosmosAdapter
from azure.cosmos._backend.operations import OP_IS_FEED_RANGE_SUBSET
from azure.cosmos.aio._backend.cosmos_adapter import AsyncCosmosAdapter
from azure.cosmos._change_feed.feed_range_internal import FeedRangeInternalEpk
from azure.cosmos._routing.routing_range import Range
from azure.cosmos._feed_range_requests import (
    build_feed_range_subset_request,
    parse_is_feed_range_subset_payload,
)

def _feed_range(range_min, range_max, is_min_inclusive=True, is_max_inclusive=False):
    """Build a public feed range from explicit boundaries."""
    return FeedRangeInternalEpk(
        Range(range_min, range_max, is_min_inclusive, is_max_inclusive)
    ).to_dict()


# ---------------------------------------------------------------------------
# Input validation
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "parent,error",
    [
        ({}, ValueError),
        ({"Range": {}}, ValueError),
        ({"Range": {"min": ""}}, ValueError),
        ({"Range": None}, TypeError),
        (None, TypeError),
        ([], TypeError),
        (_feed_range("FF", "00"), ValueError),
        (_feed_range("80", "7F", True, True), ValueError),
        (_feed_range("not-hex", "zz"), ValueError),
        (_feed_range("0", "F"), ValueError),
        (_feed_range("00", "FF", 1, 0), TypeError),
        ({**_feed_range("", "FF"), "ignored": float("nan")}, ValueError),
    ],
)
@pytest.mark.parametrize("async_mode", [False, True])
@pytest.mark.parametrize("invalid_side", ["parent", "child"])
def test_invalid_feed_ranges_are_rejected(parent, error, async_mode, invalid_side, monkeypatch):
    """An invalid parent or child feed range is rejected and no request is sent.

    A value that is not a dictionary, or inclusion flags that are not Booleans,
    raise TypeError. Other invalid feed ranges raise ValueError.
    """
    from azure.cosmos.container import ContainerProxy
    from azure.cosmos.aio._container import ContainerProxy as AsyncContainerProxy

    class Sync(CosmosAdapter):
        name = "rust"

        def execute(self, prepared, *, deadline=None):
            pytest.fail("An invalid feed range must not send a request")

    class Async(AsyncCosmosAdapter):
        name = "rust"

        async def execute(self, prepared, *, deadline=None):
            pytest.fail("An invalid feed range must not send a request")

    child = _feed_range("20", "40")
    if invalid_side == "child":
        parent, child = child, parent
    monkeypatch.setattr(
        FeedRangeInternalEpk, "from_json",
        lambda *_: pytest.fail("Invalid feed ranges must not be compared"),
    )
    connection = SimpleNamespace(_adapter=Async() if async_mode else Sync())
    container_type = AsyncContainerProxy if async_mode else ContainerProxy
    container = container_type(connection, "dbs/db", "orders", _client_context=CosmosClientContext(connection._adapter))
    with pytest.raises(error, match=f"{invalid_side}_feed_range"):
        result = container.is_feed_range_subset(
            parent_feed_range=parent,
            child_feed_range=child,
        )
        if async_mode:
            asyncio.run(result)


# ---------------------------------------------------------------------------
# Prepared-request builder
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("parent,child", [
    (_feed_range("", "FF"), _feed_range("3F", "7F")),
    (_feed_range("80", "FF", True, True), _feed_range("80", "90")),
    (_feed_range("00", "FF", False, True), _feed_range("80", "90")),
    (_feed_range("8000", "80", True, True), _feed_range("80", "8000", True, True)),
])
def test_builds_prepared_request_with_both_feed_ranges_in_body(parent, child):
    """The request body contains the parent and child feed ranges unchanged."""
    prepared = build_feed_range_subset_request(
        parent_feed_range=parent, child_feed_range=child
    )
    assert prepared.op == OP_IS_FEED_RANGE_SUBSET
    # No container to target for a pure client-side check.
    assert prepared.container_link == ""
    assert partition_key_header_text(prepared) == "[]"
    # Both feed ranges are sent unchanged under "parent" and "child".
    body = json.loads(prepared.body_bytes)
    assert body == {"parent": parent, "child": child}


# ---------------------------------------------------------------------------
# Payload parser
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("value", [True, False])
def test_parses_boolean_answer(value):
    """A True or False answer is returned as the same Boolean."""
    assert parse_is_feed_range_subset_payload({"IsSubset": value}) is value


def test_parser_rejects_missing_is_subset():
    """A missing result raises the expected public parsing error."""
    with pytest.raises(ValueError):
        parse_is_feed_range_subset_payload({})


def test_parser_rejects_non_boolean_is_subset():
    """A non-Boolean result raises the expected public parsing error."""
    with pytest.raises(ValueError):
        parse_is_feed_range_subset_payload({"IsSubset": "true"})


@pytest.mark.parametrize("parent,child,expected", [
    (_feed_range("80", "FF", True, True), _feed_range("80", "FF", True, True), True),
    (_feed_range("80", "FF", True, True), _feed_range("80", "90"), True),
    (_feed_range("00", "FF", False, True), _feed_range("80", "90"), True),
    (_feed_range("80", "FF", False, True), _feed_range("80", "90"), False),
    (_feed_range("80", "FF"), _feed_range("FF", "FF", True, True), False),
    (_feed_range("90", "A0"), _feed_range("80", "80"), False),
    (_feed_range("90", "A0"), _feed_range("90", "90"), True),
    (_feed_range("90", "A0"), _feed_range("A0", "A0"), False),
    (_feed_range("8000", "80", True, True), _feed_range("80", "8000", True, True), True),
    (_feed_range("40", "80", True, True), _feed_range("80", "8001"), False),
])
def test_subset_respects_inclusive_and_exclusive_bounds(parent, child, expected):
    """Inclusive and exclusive bounds are respected when comparing two ranges."""
    from azure.cosmos import _rust as binding
    prepared = build_feed_range_subset_request(
        parent_feed_range=parent, child_feed_range=child,
    )
    status, _, _, body, _ = binding.is_feed_range_subset(None, prepared)
    assert status == 200
    assert json.loads(body) == {"IsSubset": expected}


@pytest.mark.parametrize("async_mode", [False, True])
@pytest.mark.parametrize("is_subset", [False, True])
@pytest.mark.parametrize("parent", [
    _feed_range("", "FF"),
    _feed_range("80", "FF", True, True),
])
def test_subset_comparison_preserves_previous_response_headers(async_mode, is_subset, parent, monkeypatch):
    """Comparing feed ranges does not replace the response headers of the previous request."""
    from azure.cosmos.container import ContainerProxy
    from azure.cosmos.aio._container import ContainerProxy as AsyncContainerProxy

    response = BackendResponse(
        status_code=200,
        headers=CaseInsensitiveDict({"x-ms-activity-id": "comparison"}),
        body=json.dumps({"IsSubset": is_subset}).encode(),
    )
    execute = (AsyncMock if async_mode else Mock)(return_value=response)

    class Sync(CosmosAdapter):
        name = "rust"

        def execute(self, prepared, *, deadline=None):
            return execute(prepared, deadline=deadline)

    class Async(AsyncCosmosAdapter):
        name = "rust"

        async def execute(self, prepared, *, deadline=None):
            return await execute(prepared, deadline=deadline)

    monkeypatch.setattr(
        FeedRangeInternalEpk, "from_json", Mock(side_effect=AssertionError("Feed ranges must not be compared locally"))
    )
    previous = CaseInsensitiveDict({"x-ms-activity-id": "previous-read", "x-ms-request-charge": "2"})
    connection = SimpleNamespace(_adapter=Async() if async_mode else Sync(), last_response_headers=previous.copy())
    container_type = AsyncContainerProxy if async_mode else ContainerProxy
    container = container_type(connection, "dbs/db", "orders", _client_context=CosmosClientContext(connection._adapter))
    arguments = {
        "parent_feed_range": parent,
        "child_feed_range": _feed_range("3F", "7F"),
    }

    result = container.is_feed_range_subset(**arguments)
    if async_mode:
        result = asyncio.run(result)

    assert result is is_subset
    execute.assert_called_once()
    assert execute.call_args.args[0].op == OP_IS_FEED_RANGE_SUBSET
    assert connection.last_response_headers == previous
