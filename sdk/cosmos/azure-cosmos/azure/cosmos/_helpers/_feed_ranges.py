# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""List a container's feed ranges, find the range for a partition key, and check whether one range holds another.

A feed range is a dictionary such as ``{"Range": {"min": "", "max": "FF", "isMinInclusive": True,
"isMaxInclusive": False}}``. Bounds are returned in upper case, so a saved range compares equal to a new one.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence
from contextlib import contextmanager
from copy import deepcopy
from dataclasses import dataclass
import json
import threading
import time
from typing import Any, ClassVar

from azure.core.utils import CaseInsensitiveDict

from .._backend._item_request import _scalar, binding_partition_key
from .._backend._item_telemetry import ItemTelemetry
from .._backend._resource_request import budget
from .._backend.item_client import _remaining, _Response
from .._backend.partition_key_input import BindingPartitionKey, UNDEFINED_PARTITION_KEY
from .._cosmos_responses import CosmosItemPaged
from ..partition_key import NonePartitionKeyValue, _Empty, _Undefined

READ_FEED_RANGES = "read_feed_ranges"
FROM_PARTITION_KEY = "feed_range_from_partition_key"
IS_SUBSET = "is_feed_range_subset"
_READ_KEYWORDS = frozenset({"timeout", "logger", "logging_enable", "tracing_options", "tracing_attributes"})
_RANGE_KEYS = frozenset({"min", "max", "isMinInclusive", "isMaxInclusive"})


@dataclass(frozen=True)
class PreparedFeedRange:
    protocol_version: ClassVar[int] = 4
    op: str
    container_link: str
    partition_key: BindingPartitionKey
    body_bytes: bytes


def _feed_range(minimum: str, maximum: str, min_inclusive: bool, max_inclusive: bool) -> dict[str, Any]:
    return {"Range": {"min": minimum.upper(), "max": maximum.upper(),
                      "isMinInclusive": min_inclusive, "isMaxInclusive": max_inclusive}}


def _json_object(response: _Response, operation: str) -> Mapping[str, Any]:
    payload = json.loads(response.body()) if response.body() else None
    if not isinstance(payload, Mapping):
        raise ValueError(f"The {operation} response was not a JSON object.")
    return payload


def _parse_ranges(response: _Response) -> list[dict[str, Any]]:
    raw_ranges = _json_object(response, READ_FEED_RANGES).get("PartitionKeyRanges")
    if not isinstance(raw_ranges, list) or not raw_ranges:
        raise ValueError("The read_feed_ranges response did not contain a nonempty list of feed ranges.")
    ranges = []
    for index, raw in enumerate(raw_ranges):
        if not isinstance(raw, Mapping):
            raise ValueError(
                f"The read_feed_ranges response contained an invalid range at index {index}: expected an object."
            )
        minimum, maximum = raw.get("minInclusive"), raw.get("maxExclusive")
        if not isinstance(minimum, str) or not isinstance(maximum, str):
            raise ValueError(
                f"The read_feed_ranges response contained an invalid range at index {index}: "
                "the lower and upper bounds must be strings."
            )
        ranges.append(_feed_range(minimum, maximum, True, False))
    return ranges


def _parse_partition_key_range(response: _Response) -> dict[str, Any]:
    raw = _json_object(response, FROM_PARTITION_KEY).get("Range")
    if not isinstance(raw, Mapping):
        raise ValueError("The feed_range_from_partition_key response did not contain a valid feed range.")
    minimum, maximum = raw.get("min"), raw.get("max")
    if not isinstance(minimum, str) or not isinstance(maximum, str):
        raise ValueError("The lower and upper bounds in the feed_range_from_partition_key response must be strings.")
    min_inclusive, max_inclusive = raw.get("isMinInclusive"), raw.get("isMaxInclusive")
    if not isinstance(min_inclusive, bool) or not isinstance(max_inclusive, bool):
        raise ValueError(
            "The feed_range_from_partition_key response did not say whether each bound is included."
        )
    return _feed_range(minimum, maximum, min_inclusive, max_inclusive)


def _parse_subset(response: _Response) -> bool:
    is_subset = _json_object(response, IS_SUBSET).get("IsSubset")
    if not isinstance(is_subset, bool):
        raise ValueError("The is_feed_range_subset response did not say whether the parent range holds the child.")
    return is_subset


def _feed_range_key(value: Any) -> BindingPartitionKey:
    """Convert the partition key given to ``feed_range_from_partition_key``.

    An empty dictionary means "no value", alone or as one level of a hierarchical key. In a list,
    ``NonePartitionKeyValue`` also means "no value", and an empty-key marker means JSON null. So a
    level with no value gives a different feed range from a level set to null.

    :param Any value: The partition key, after the container's sentinels are resolved.
    :return: The partition key in the form the driver reads.
    :rtype: ~azure.cosmos._backend.partition_key_input.BindingPartitionKey
    """
    if value is NonePartitionKeyValue:
        return BindingPartitionKey("empty_sentinel")
    if isinstance(value, Mapping):
        value = (value,)
    elif not isinstance(value, Sequence) or isinstance(value, (str, bytes)) or not value:
        return binding_partition_key(value)
    return BindingPartitionKey("components", tuple(
        UNDEFINED_PARTITION_KEY
        if (component is NonePartitionKeyValue or isinstance(component, _Undefined)
            or (isinstance(component, Mapping) and not component))
        else None if isinstance(component, _Empty) else _scalar(component)
        for component in value
    ))


def validate_subset_ranges(parent_feed_range: Any, child_feed_range: Any) -> None:
    """Reject a feed range that is not in the form the SDK returns.

    :param Any parent_feed_range: The range that may hold the child.
    :param Any child_feed_range: The range to check.
    :raises TypeError: A range is not a dictionary, or its bounds or flags have the wrong type.
    :raises ValueError: A range has missing or extra fields, or invalid bounds.
    """
    for name, value in (("parent_feed_range", parent_feed_range), ("child_feed_range", child_feed_range)):
        if not isinstance(value, dict):
            raise TypeError(f"{name} must be a feed-range dictionary returned by the SDK.")
        if set(value) != {"Range"}:
            raise ValueError(f"{name} must be a feed-range dictionary returned by the SDK, with only a 'Range' field.")
        interval = value["Range"]
        if not isinstance(interval, dict):
            raise TypeError(f"{name} 'Range' must be a dictionary.")
        if set(interval) != _RANGE_KEYS:
            raise ValueError(f"{name} must have the bounds and flags of a feed range returned by the SDK.")
        if not all(isinstance(interval[key], bool) for key in ("isMinInclusive", "isMaxInclusive")):
            raise TypeError(f"{name} must have True or False for isMinInclusive and isMaxInclusive.")
        for key in ("min", "max"):
            bound = interval[key]
            if not isinstance(bound, str):
                raise TypeError(f"{name} must have string bounds.")
            if len(bound) % 2 or any(char not in "0123456789abcdefABCDEF" for char in bound):
                raise ValueError(f"{name} must have hexadecimal bounds with an even number of digits.")
        # Trailing zero bytes don't change the position: "80" and "8000" are the same point.
        if bytes.fromhex(interval["min"]).rstrip(b"\0") > bytes.fromhex(interval["max"]).rstrip(b"\0"):
            raise ValueError(f"{name} must not have its lower bound above its upper bound.")


def prepare_read(connection, force_refresh: Any, kwargs: dict[str, Any]):
    if not isinstance(force_refresh, bool):
        raise TypeError("read_feed_ranges force_refresh must be a bool.")
    unknown = kwargs.keys() - _READ_KEYWORDS
    if unknown:
        raise TypeError(f"read_feed_ranges does not support option {sorted(unknown)[0]!r}.")
    budget(connection, kwargs, {})


def prepare_from_partition_key(container_link: str, partition_key: Any) -> PreparedFeedRange:
    return PreparedFeedRange(FROM_PARTITION_KEY, container_link, _feed_range_key(partition_key), b"")


def prepare_subset(parent_feed_range: Any, child_feed_range: Any) -> PreparedFeedRange:
    validate_subset_ranges(parent_feed_range, child_feed_range)
    body = json.dumps({"parent": parent_feed_range, "child": child_feed_range}, separators=(",", ":")).encode()
    return PreparedFeedRange(IS_SUBSET, "", BindingPartitionKey("cross_partition"), body)


def read_request(connection, container_link: str, force_refresh: bool, kwargs: dict[str, Any]):
    # The time limit starts when iteration starts, not when the pager is created.
    _, deadline = budget(connection, kwargs, {}, started_at=time.monotonic())
    body = json.dumps({"forceRefresh": force_refresh}).encode()
    prepared = PreparedFeedRange(
        READ_FEED_RANGES, container_link.strip("/"), BindingPartitionKey("cross_partition"), body
    )
    return prepared, deadline, telemetry(connection, kwargs, prepared)


def telemetry(connection, kwargs: Mapping[str, Any], prepared: PreparedFeedRange) -> ItemTelemetry:
    return ItemTelemetry(connection.item_client._telemetry, kwargs, prepared.container_link, prepared.op)


def finish(raw, prepared: PreparedFeedRange, deadline, call_telemetry: ItemTelemetry, connection=None):
    """Check the response and read its result.

    :param raw: The driver's response.
    :param PreparedFeedRange prepared: The request that was sent.
    :param deadline: When the call's time limit runs out, or None.
    :param ItemTelemetry call_telemetry: Logging and tracing for this call.
    :param connection: Set to keep the response headers as the client's last response headers.
    :return: The response, and the parsed result.
    :rtype: tuple
    """
    response = _Response(call_telemetry.response(raw))
    call_telemetry.log(response)
    if connection is not None:
        connection.last_response_headers = response.headers.copy()
    if not 200 <= response.status_code < 300:
        raise response.error(None, prepared.container_link)
    parse = {READ_FEED_RANGES: _parse_ranges, FROM_PARTITION_KEY: _parse_partition_key_range,
             IS_SUBSET: _parse_subset}[prepared.op]
    result = parse(response)
    _remaining(deadline)
    return response, result


class FeedRangesResult:
    """The ranges one pager has read, their response headers, and a lock so only one fetch runs at a time."""

    def __init__(self) -> None:
        self.ranges: Any = None
        self.headers = CaseInsensitiveDict()
        self._lock = threading.Lock()

    @contextmanager
    def fetch(self, continuation_token: Any):
        if continuation_token is not None:
            raise ValueError("read_feed_ranges does not support continuation tokens.")
        if not self._lock.acquire(blocking=False):
            raise RuntimeError("read_feed_ranges does not support fetching from one result in parallel.")
        try:
            yield
        # A StopIteration here would silently end the caller's loop with no ranges.
        except (StopIteration, StopAsyncIteration) as error:
            raise RuntimeError("read_feed_ranges ended without returning any ranges.") from error
        finally:
            self._lock.release()

    def keep(self, response: _Response, ranges: list[dict[str, Any]]) -> list[dict[str, Any]]:
        self.headers.clear()
        self.headers.update(response.headers.copy())
        self.ranges = ranges
        return deepcopy(ranges)


def read_feed_ranges(container, force_refresh: Any, kwargs: dict[str, Any]) -> CosmosItemPaged:
    connection = container.client_connection
    prepare_read(connection, force_refresh, kwargs)
    kwargs = dict(kwargs)
    result = FeedRangesResult()

    def get_next(continuation_token):
        with result.fetch(continuation_token):
            if result.ranges is not None:
                return deepcopy(result.ranges)
            prepared, deadline, call_telemetry = read_request(
                connection, container.container_link, force_refresh, kwargs)
            raw = connection.item_client._send_raw(
                connection, prepared, deadline, None, call_telemetry, prepared.container_link)
            return result.keep(*finish(raw, prepared, deadline, call_telemetry))

    def extract_data(ranges):
        return None, iter(ranges)

    return CosmosItemPaged(get_next, extract_data, response_headers=result.headers)


def feed_range_from_partition_key(container, partition_key: Any) -> dict[str, Any]:
    connection = container.client_connection
    prepared = prepare_from_partition_key(container.container_link, partition_key)
    call_telemetry = telemetry(connection, {}, prepared)
    raw = connection.item_client._send_raw(connection, prepared, None, None, call_telemetry, prepared.container_link)
    return finish(raw, prepared, None, call_telemetry, connection)[1]


def is_feed_range_subset(container, parent_feed_range: Any, child_feed_range: Any) -> bool:
    connection = container.client_connection
    prepared = prepare_subset(parent_feed_range, child_feed_range)
    call_telemetry = telemetry(connection, {}, prepared)
    raw = connection.item_client._send_raw(connection, prepared, None, None, call_telemetry, "")
    return finish(raw, prepared, None, call_telemetry)[1]
