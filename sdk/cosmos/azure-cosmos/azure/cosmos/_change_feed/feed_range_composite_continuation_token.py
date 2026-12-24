# The MIT License (MIT)
# Copyright (c) 2014 Microsoft Corporation

# Permission is hereby granted, free of charge, to any person obtaining a copy
# of this software and associated documentation files (the "Software"), to deal
# in the Software without restriction, including without limitation the rights
# to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
# copies of the Software, and to permit persons to whom the Software is
# furnished to do so, subject to the following conditions:

# The above copyright notice and this permission notice shall be included in all
# copies or substantial portions of the Software.

# THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
# IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
# FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
# AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
# LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
# OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
# SOFTWARE.

"""Internal class for change feed continuation token by feed range in the Azure Cosmos
database service.
"""
from collections import deque
from typing import Any, Deque, Optional

from azure.cosmos._change_feed.composite_continuation_token import CompositeContinuationToken
from azure.cosmos._change_feed.feed_range_internal import (FeedRangeInternal, FeedRangeInternalEpk,
                                                           FeedRangeInternalPartitionKey)
from azure.cosmos._routing.feed_range_continuation import _derive_initial_feedranges
from azure.cosmos._routing.routing_map_provider import SmartRoutingMapProvider
from azure.cosmos._routing.aio.routing_map_provider import SmartRoutingMapProvider as AsyncSmartRoutingMapProvider
from azure.cosmos._routing.routing_range import Range
from azure.cosmos.partition_key import _get_partition_key_from_partition_key_definition

class FeedRangeCompositeContinuation:
    _version_property_name = "v"
    _container_rid_property_name = "rid"
    _continuation_property_name = "continuation"

    def __init__(
            self,
            container_rid: str,
            feed_range: FeedRangeInternal,
            continuation: Deque[CompositeContinuationToken]) -> None:
        if container_rid is None:
            raise ValueError("container_rid is missing")

        self._container_rid = container_rid
        self._feed_range = feed_range
        self._continuation = continuation
        self._current_token = self._continuation[0]
        self._initial_no_result_range: Optional[Range] = None

    @property
    def current_token(self) -> CompositeContinuationToken:
        return self._current_token

    def to_dict(self) -> dict[str, Any]:
        json_data = {
            self._version_property_name: "v2",
            self._container_rid_property_name: self._container_rid,
            self._continuation_property_name: [childToken.to_dict() for childToken in self._continuation],
        }
        json_data.update(self._feed_range.to_dict())
        return json_data

    @classmethod
    def from_json(
            cls, data, partition_key_definition: Optional[dict[str, Any]] = None
    ) -> 'FeedRangeCompositeContinuation':
        version = data.get(cls._version_property_name)
        if version is None:
            raise ValueError(f"Invalid feed range composite continuation token [Missing {cls._version_property_name}]")
        if version != "v2":
            raise ValueError("Invalid feed range composite continuation token [Invalid version]")

        container_rid = data.get(cls._container_rid_property_name)
        if container_rid is None:
            raise ValueError(f"Invalid feed range composite continuation token "
                             f"[Missing {cls._container_rid_property_name}]")

        continuation_data = data.get(cls._continuation_property_name)
        if continuation_data is None:
            raise ValueError(f"Invalid feed range composite continuation token "
                             f"[Missing {cls._continuation_property_name}]")
        if not isinstance(continuation_data, list) or len(continuation_data) == 0:
            raise ValueError(f"Invalid feed range composite continuation token "
                             f"[The {cls._continuation_property_name} must be non-empty array]")
        continuation = [CompositeContinuationToken.from_json(child_range_continuation_token)
                        for child_range_continuation_token in continuation_data]

        # parsing feed range
        feed_range: Optional[FeedRangeInternal] = None
        if data.get(FeedRangeInternalEpk.type_property_name):
            feed_range = FeedRangeInternalEpk.from_json(data)
            continuation = cls._clip_to_scope(continuation, feed_range.get_normalized_range())
        elif data.get(FeedRangeInternalPartitionKey.type_property_name):
            scope = continuation[0].feed_range
            pk_value = data[FeedRangeInternalPartitionKey.type_property_name]
            if isinstance(pk_value, list) and len(continuation) > 1:
                if partition_key_definition is None:
                    raise ValueError("Cannot restore split partition key scope without a partition key definition")
                key = _get_partition_key_from_partition_key_definition(partition_key_definition)
                if key._is_prefix_partition_key(pk_value):
                    scope = key._get_epk_range_for_partition_key(pk_value)
                    continuation = cls._clip_to_scope(continuation, scope)
            feed_range = FeedRangeInternalPartitionKey.from_json(data, scope)
        else:
            raise ValueError("Invalid feed range composite continuation token [Missing feed range scope]")

        return cls(container_rid=container_rid, feed_range=feed_range, continuation=deque(continuation))

    @staticmethod
    def _clip_to_scope(
            continuation: list[CompositeContinuationToken], scope: Range
    ) -> list[CompositeContinuationToken]:
        # Older SDKs saved full physical children after a split. Preserve checkpoint order on resume.
        clipped = []
        for child in continuation:
            intersection = child.feed_range.intersect(scope)
            if intersection is not None:
                clipped.append(CompositeContinuationToken(intersection, child.token))
        if not clipped:
            raise ValueError("Invalid continuation: no child overlaps the requested feed range")
        return clipped

    def handle_feed_range_gone(
            self,
            routing_provider: SmartRoutingMapProvider,
            collection_link: str,
            feed_options: Optional[dict[str, Any]] = None) -> None:
        overlapping_ranges = routing_provider.get_overlapping_ranges(collection_link,
                                                                     [self._current_token.feed_range], feed_options)

        self._replace_split_parent(overlapping_ranges)

    async def handle_feed_range_gone_async(
            self,
            routing_provider: AsyncSmartRoutingMapProvider,
            collection_link: str,
            feed_options: Optional[dict[str, Any]] = None) -> None:
        overlapping_ranges = \
            await routing_provider.get_overlapping_ranges(
                collection_link,
                [self._current_token.feed_range],
                feed_options)

        self._replace_split_parent(overlapping_ranges)

    def _replace_split_parent(self, overlapping_ranges: list[dict[str, Any]]) -> None:
        if len(overlapping_ranges) == 1:
            return  # A merge leaves the current scope and checkpoint intact.

        parent = self._current_token
        children = _derive_initial_feedranges(parent.feed_range, overlapping_ranges)
        if not children:
            raise ValueError("No physical partition overlaps the current change feed range")

        # Restart the idle scan if its stopping range is leaving the queue.
        if self._initial_no_result_range is parent.feed_range:
            self._initial_no_result_range = None

        self._continuation.popleft()
        self._continuation.extend(CompositeContinuationToken(child, parent.token) for child in children)
        self._current_token = self._continuation[0]

    def should_retry_on_not_modified_response(self) -> bool:
        # when getting 304(Not Modified) response from one sub feed range,
        # we will try to fetch for the next sub feed range
        # we will repeat the above logic until we have looped through all sub feed ranges

        # TODO: validate the response headers, can we get the status code
        if len(self._continuation) > 1:
            return self._current_token.feed_range != self._initial_no_result_range

        return False

    def _move_to_next_token(self) -> None:
        first_composition_token = self._continuation.popleft()
        # add the composition token to the end of the list
        self._continuation.append(first_composition_token)
        self._current_token = self._continuation[0]

    def apply_server_response_continuation(self, etag, has_modified_response: bool) -> None:
        self._current_token.update_token(etag)
        if has_modified_response:
            self._initial_no_result_range = None
        else:
            self.apply_not_modified_response()

    def apply_not_modified_response(self) -> None:
        if self._initial_no_result_range is None:
            self._initial_no_result_range = self._current_token.feed_range

    @property
    def feed_range(self) -> FeedRangeInternal:
        return self._feed_range
