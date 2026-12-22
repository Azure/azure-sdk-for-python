# The MIT License (MIT)
# Copyright (c) Microsoft Corporation. All rights reserved.

import base64
import json
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, Mock

import pytest

from azure.cosmos import ContainerProxy, PartitionKey
from azure.cosmos.aio import ContainerProxy as AsyncContainerProxy
from azure.cosmos._change_feed.aio.change_feed_iterable import ChangeFeedIterable as AsyncChangeFeedIterable
from azure.cosmos._change_feed.change_feed_iterable import ChangeFeedIterable
from azure.cosmos._change_feed.change_feed_state import ChangeFeedStateV2
from azure.cosmos._change_feed.composite_continuation_token import CompositeContinuationToken
from azure.cosmos._routing.routing_range import Range
from azure.cosmos.http_constants import HttpHeaders


pytestmark = pytest.mark.cosmosEmulator


@pytest.mark.asyncio
@pytest.mark.parametrize("use_async", [False, True])
@pytest.mark.parametrize("parent_etag", [None, '"42"'])
@pytest.mark.parametrize(
    "start_time", ["Beginning", datetime(2026, 12, 22, 7, 0, 0, 123000, tzinfo=timezone(timedelta(hours=-5)))]
)
async def test_partial_hpk_split_and_page_one_resume(use_async, parent_etag, start_time):
    key = PartitionKey(path=["/tenant", "/user"], kind="MultiHash")
    prefix = key._get_epk_range_for_partition_key(["tenant-shared"])
    midpoint = prefix.min + "20" + "00" * 15
    children = [
        {"id": "1", "minInclusive": "", "maxExclusive": midpoint},
        {"id": "2", "minInclusive": midpoint, "maxExclusive": "FF"},
    ]
    state = ChangeFeedStateV2.from_initial_state("link", "rid", {
        "partitionKey": ["tenant-shared"], "partitionKeyFeedRange": prefix, "startTime": start_time,
    })
    if parent_etag is not None:
        state.apply_server_response_continuation(parent_etag, True)
    provider = Mock()
    if use_async:
        provider.get_overlapping_ranges = AsyncMock(return_value=children)
        await state.handle_feed_range_gone_async(provider, "link")
    else:
        provider.get_overlapping_ranges.return_value = children
        state.handle_feed_range_gone(provider, "link")

    left = Range(prefix.min, midpoint, True, False)
    right = Range(midpoint, prefix.max, True, False)
    assert state.to_dict()["continuation"]["continuation"] == [
        {"range": left.to_dict(), "token": parent_etag},
        {"range": right.to_dict(), "token": parent_etag},
    ]
    state.apply_server_response_continuation('"43"', True)
    state._continuation._move_to_next_token()
    resumed = ChangeFeedStateV2.from_continuation("link", "rid", json.loads(json.dumps(state.to_dict())), key)
    assert resumed.to_dict()["startFrom"] == state.to_dict()["startFrom"]
    for child, expected, etag in [(children[1], right, parent_etag), (children[0], left, '"43"')]:
        headers = {}
        provider.get_overlapping_ranges.return_value = [child]
        if use_async:
            await resumed.populate_request_headers_async(provider, headers)
        else:
            resumed.populate_request_headers(provider, headers)
        assert headers[HttpHeaders.PartitionKeyRangeID] == child["id"]
        assert headers[HttpHeaders.ReadFeedKeyType] == "EffectivePartitionKeyRange"
        assert headers[HttpHeaders.StartEpkString] == expected.min
        assert headers[HttpHeaders.EndEpkString] == expected.max
        assert headers.get(HttpHeaders.IfNoneMatch) == etag
        if isinstance(start_time, datetime):
            assert headers[HttpHeaders.IfModified_since] == "Tue, 22 Dec 2026 12:00:00 GMT"
        resumed._continuation._move_to_next_token()


@pytest.mark.asyncio
@pytest.mark.parametrize("use_async", [False, True])
async def test_idle_read_stops_after_both_original_ranges_split(use_async):
    state = ChangeFeedStateV2.from_initial_state("link", "rid", {"startTime": "Beginning"})
    continuation = state._continuation

    async def split_current(boundary):
        parent = continuation.current_token.feed_range
        children = [
            {"minInclusive": parent.min, "maxExclusive": boundary},
            {"minInclusive": boundary, "maxExclusive": parent.max},
        ]
        provider = Mock()
        if use_async:
            provider.get_overlapping_ranges = AsyncMock(return_value=children)
            await state.handle_feed_range_gone_async(provider, "link")
        else:
            provider.get_overlapping_ranges.return_value = children
            state.handle_feed_range_gone(provider, "link")

    def read_empty():
        state.apply_server_response_continuation('"42"', False)
        continuation._move_to_next_token()
        return state.should_retry_on_not_modified_response()

    await split_current("20")
    assert read_empty()  # A is now the stop marker, and B is next.
    await split_current("30")  # B splits, moving A back to the head.
    await split_current("10")  # A splits before it can be revisited.
    assert [read_empty() for _ in range(4)] == [True, True, True, False]


@pytest.mark.asyncio
@pytest.mark.parametrize("use_async", [False, True])
@pytest.mark.parametrize("scope_type", ["partition_key", "feed_range"])
async def test_resume_legacy_token_repairs_bounds_and_preserves_child_checkpoints(use_async, scope_type):
    key = PartitionKey(path=["/tenant", "/user"], kind="MultiHash")
    if scope_type == "partition_key":
        scope = key._get_epk_range_for_partition_key(["t1"])
        midpoint = scope.min + "20" + "00" * 15
        context = {"partitionKey": ["t1"], "partitionKeyFeedRange": scope}
    else:
        scope = Range("40", "60", True, False)
        midpoint = "50"
        context = {"feedRange": {"Range": scope.to_dict()}}
    # Older SDKs saved entire physical children, in rotation order rather than EPK order.
    saved = ChangeFeedStateV2.from_initial_state("link", "rid", {**context, "startTime": "Beginning"}).to_dict()
    saved["continuation"]["continuation"] = [
        {"range": Range(midpoint, "FF", True, False).to_dict(), "token": '"17"'},
        {"range": Range("", midpoint, True, False).to_dict(), "token": '"42"'},
    ]
    token = base64.b64encode(json.dumps(saved).encode()).decode()
    client = Mock()
    container = (AsyncContainerProxy if use_async else ContainerProxy)(client, "dbs/db", "coll")
    client._container_properties_cache = {container.container_link: {"_rid": "rid", "partitionKey": dict(key)}}
    container.query_items_change_feed(continuation=token)
    options = client.QueryItemsChangeFeed.call_args.kwargs["options"]
    iterator = (AsyncChangeFeedIterable if use_async else ChangeFeedIterable)(
        client, options, collection_link=container.container_link, continuation_token=None)
    if use_async:
        await iterator._initialize_change_feed_fetcher()
    else:
        iterator._initialize_change_feed_fetcher()
    state = iterator._change_feed_fetcher._change_feed_state
    expected = [
        {"range": Range(midpoint, scope.max, True, False).to_dict(), "token": '"17"'},
        {"range": Range(scope.min, midpoint, True, False).to_dict(), "token": '"42"'},
    ]
    assert state.to_dict()["continuation"]["continuation"] == expected
    for child, checkpoint in zip(saved["continuation"]["continuation"], expected):
        physical = {"id": "child", "minInclusive": child["range"]["min"], "maxExclusive": child["range"]["max"]}
        headers = {}
        state.set_pk_range_id_request_headers([physical], headers)
        state.set_start_from_request_headers(headers)
        assert headers[HttpHeaders.ReadFeedKeyType] == "EffectivePartitionKeyRange"
        assert headers[HttpHeaders.StartEpkString] == checkpoint["range"]["min"]
        assert headers[HttpHeaders.EndEpkString] == checkpoint["range"]["max"]
        assert headers[HttpHeaders.IfNoneMatch] == checkpoint["token"]
        state._continuation._move_to_next_token()


def test_legacy_hpk_resume_discards_disjoint_children_after_further_splits():
    key = PartitionKey(path=["/tenant", "/user"], kind="MultiHash")
    prefix = key._get_epk_range_for_partition_key(["t1"])
    saved = ChangeFeedStateV2.from_initial_state("link", "rid", {
        "partitionKey": ["t1"], "partitionKeyFeedRange": prefix, "startTime": "Beginning",
    }).to_dict()
    entries = [
        {"range": Range("", prefix.min + "00" * 16, True, False).to_dict(), "token": '"1"'},
        {"range": prefix.to_dict(), "token": '"2"'},
        {"range": Range(prefix.max, "FF", True, False).to_dict(), "token": '"3"'},
    ]
    saved["continuation"]["continuation"] = entries
    resumed = ChangeFeedStateV2.from_continuation("link", "rid", saved, key)
    assert resumed.to_dict()["continuation"]["continuation"] == [entries[1]]

    with pytest.raises(ValueError, match="without a partition key definition"):
        ChangeFeedStateV2.from_continuation("link", "rid", saved)
    del entries[1]
    with pytest.raises(ValueError, match="no child overlaps"):
        ChangeFeedStateV2.from_continuation("link", "rid", saved, key)


def test_split_excludes_child_ending_at_padded_prefix():
    prefix = Range("AB", "ABFF", True, False)
    state = ChangeFeedStateV2.from_initial_state("link", "rid", {
        "partitionKey": ["tenant"], "partitionKeyFeedRange": prefix, "startTime": "Beginning",
    })
    provider = Mock()
    provider.get_overlapping_ranges.return_value = [
        {"id": "1", "minInclusive": "", "maxExclusive": "AB00"},
        {"id": "2", "minInclusive": "AB00", "maxExclusive": "AB20"},
        {"id": "3", "minInclusive": "AB20", "maxExclusive": "FF"},
    ]
    state.handle_feed_range_gone(provider, "link")
    entries = state.to_dict()["continuation"]["continuation"]
    assert [entry["range"] for entry in entries] == [
        Range("AB00", "AB20", True, False).to_dict(),
        Range("AB20", "ABFF", True, False).to_dict(),
    ]


def test_missing_child_token_is_not_an_unread_child():
    with pytest.raises(ValueError, match="Missing token"):
        CompositeContinuationToken.from_json({"range": Range.get_full_range().to_dict()})
