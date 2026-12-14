# The MIT License (MIT)
# Copyright (c) Microsoft Corporation. All rights reserved.

import json
from unittest.mock import AsyncMock, Mock

import pytest

from azure.cosmos import PartitionKey
from azure.cosmos._change_feed.change_feed_state import ChangeFeedStateV2
from azure.cosmos._change_feed.composite_continuation_token import CompositeContinuationToken
from azure.cosmos._routing.routing_range import Range
from azure.cosmos.http_constants import HttpHeaders


pytestmark = pytest.mark.cosmosEmulator


@pytest.mark.asyncio
@pytest.mark.parametrize("use_async", [False, True])
@pytest.mark.parametrize("parent_etag", [None, '"42"'])
async def test_partial_hpk_split_and_page_one_resume(use_async, parent_etag):
    key = PartitionKey(path=["/tenant", "/user"], kind="MultiHash")
    prefix = key._get_epk_range_for_partition_key(["tenant-shared"])
    midpoint = prefix.min + "20" + "00" * 15
    children = [
        {"id": "1", "minInclusive": "", "maxExclusive": midpoint},
        {"id": "2", "minInclusive": midpoint, "maxExclusive": "FF"},
    ]
    state = ChangeFeedStateV2.from_initial_state("link", "rid", {
        "partitionKey": ["tenant-shared"], "partitionKeyFeedRange": prefix, "startTime": "Beginning",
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
    resumed = ChangeFeedStateV2.from_continuation("link", "rid", json.loads(json.dumps(state.to_dict())))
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
        resumed._continuation._move_to_next_token()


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
