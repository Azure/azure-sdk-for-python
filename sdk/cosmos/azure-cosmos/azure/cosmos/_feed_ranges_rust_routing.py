# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for
# license information.
# --------------------------------------------------------------------------
"""Prepare feed-range requests and interpret their responses.

Both clients return reusable feed-range dictionaries with uppercase bounds.
"""

from __future__ import annotations

from typing import Any, Mapping

from . import _base as base
from ._backend.constants import is_rust_backend
from ._backend.partition_key_input import BindingPartitionKey
from ._backend.operations import (
    OP_FEED_RANGE_FROM_PARTITION_KEY,
    OP_IS_FEED_RANGE_SUBSET,
    OP_READ_FEED_RANGES,
)
from ._backend.contracts import PreparedRequest
from ._change_feed.feed_range_internal import FeedRangeInternalEpk
from ._helpers._wire_encoding import serialize_body_to_bytes
from ._helpers._partition_key import normalize_feed_range_partition_key
from ._routing.routing_range import Range


def _require_object(payload: Any, operation: str) -> None:
    """Raise ValueError if a decoded response body is not a JSON object.

    :param payload: Decoded response body.
    :type payload: Any
    :param str operation: Operation name used in the error message.
    :raises ValueError: The body is not a JSON object.
    """
    if not isinstance(payload, Mapping):
        raise ValueError(f"The {operation} response was not a JSON object.")


def can_use_rust_read_feed_ranges(
    *,
    backend: Any,
    kwargs: Mapping[str, Any],
) -> bool:
    """Check whether the backend can list feed ranges with the supplied options.

    :keyword backend: The client's backend.
    :paramtype backend: Any
    :keyword kwargs: The caller's keyword arguments.
    :paramtype kwargs: Mapping[str, Any]
    :return: True for the Rust backend when no keyword other than ``timeout`` is supplied.
    :rtype: bool
    """
    if not is_rust_backend(backend):
        return False
    return kwargs.keys() <= {"timeout"}


def validate_read_feed_ranges_force_refresh(force_refresh: bool) -> None:
    """Check that the refresh flag is a Boolean.

    :param bool force_refresh: The refresh flag to check.
    :raises TypeError: force_refresh is not a bool.
    """
    if not isinstance(force_refresh, bool):
        raise TypeError("read_feed_ranges force_refresh must be a bool.")


def build_read_feed_ranges_request(
    *,
    container_link: str,
    force_refresh: bool,
) -> PreparedRequest:
    """Prepare a request for the container's feed ranges.

    :keyword str container_link: Container link; leading and trailing slashes are removed.
    :keyword bool force_refresh: Whether to refresh the cached range information first.
    :return: The request, with the refresh flag in its body.
    :rtype: ~azure.cosmos._backend.contracts.PreparedRequest
    :raises TypeError: force_refresh is not a bool.
    """
    validate_read_feed_ranges_force_refresh(force_refresh)
    normalized_container_link = base.TrimBeginningAndEndingSlashes(container_link)
    body_bytes = serialize_body_to_bytes({"forceRefresh": force_refresh})
    return PreparedRequest(
        op=OP_READ_FEED_RANGES,
        container_link=normalized_container_link,
        body_bytes=body_bytes,
        partition_key=BindingPartitionKey("cross_partition"),
        headers={},
        item_id=None,
    )


def parse_read_feed_ranges_payload(payload: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Read feed ranges from a decoded partition key range response.

    :param payload: Decoded response with a nonempty PartitionKeyRanges list.
    :type payload: Mapping[str, Any]
    :return: Feed ranges with uppercase bounds, inclusive at the minimum and exclusive at the maximum.
    :rtype: list[dict[str, Any]]
    :raises ValueError: The response has an unexpected shape.
    """
    _require_object(payload, "read_feed_ranges")
    raw_ranges = payload.get("PartitionKeyRanges")
    if not isinstance(raw_ranges, list) or not raw_ranges:
        raise ValueError(
            "The read_feed_ranges response did not contain a nonempty list of feed ranges."
        )

    feed_ranges: list[dict[str, Any]] = []
    for index, partition_key_range in enumerate(raw_ranges):
        if not isinstance(partition_key_range, Mapping):
            raise ValueError(
                f"The read_feed_ranges response contained an invalid range at index {index}: expected an object."
            )
        min_inclusive = partition_key_range.get("minInclusive")
        max_exclusive = partition_key_range.get("maxExclusive")
        if not isinstance(min_inclusive, str) or not isinstance(max_exclusive, str):
            raise ValueError(
                f"The read_feed_ranges response contained an invalid range at index {index}: "
                "the lower and upper bounds must be strings."
            )
        # Same result as Range.PartitionKeyRangeToRange in earlier SDK versions, so
        # customers can compare saved dictionaries or pass them back unchanged.
        feed_ranges.append(
            FeedRangeInternalEpk(
                Range(min_inclusive.upper(), max_exclusive.upper(), True, False)
            ).to_dict()
        )
    return feed_ranges


def can_use_rust_partition_key_range(
    *,
    backend: Any,
) -> bool:
    """Check whether the backend supports looking up a feed range by partition key.

    :keyword backend: The client's backend.
    :paramtype backend: Any
    :return: True if feed_range_from_partition_key can run on this client.
    :rtype: bool
    """
    return is_rust_backend(backend)


def build_partition_key_range_request(
    *,
    container_link: str,
    partition_key_value: Any,
) -> PreparedRequest:
    """Prepare a request for the feed range containing a partition key.

    :keyword str container_link: Container link; leading and trailing slashes are removed.
    :keyword partition_key_value: The customer's partition key value.
    :paramtype partition_key_value: Any
    :return: The request.
    :rtype: ~azure.cosmos._backend.contracts.PreparedRequest
    """
    normalized_container_link = base.TrimBeginningAndEndingSlashes(container_link)
    partition_key = normalize_feed_range_partition_key(partition_key_value)
    return PreparedRequest(
        op=OP_FEED_RANGE_FROM_PARTITION_KEY,
        container_link=normalized_container_link,
        body_bytes=b"",
        partition_key=partition_key,
        headers={},
        item_id=None,
    )


def parse_partition_key_range_payload(
    payload: Mapping[str, Any],
) -> dict[str, Any]:
    """Read a feed range from a partition key lookup response.

    :param payload: Decoded response with the Range object and inclusion flags.
    :type payload: Mapping[str, Any]
    :return: Feed-range dictionary with uppercase bounds and the original inclusion flags.
    :rtype: dict[str, Any]
    :raises ValueError: The response has an unexpected shape.
    """
    _require_object(payload, "feed_range_from_partition_key")
    raw_range = payload.get("Range")
    if not isinstance(raw_range, Mapping):
        raise ValueError(
            "The feed_range_from_partition_key response did not contain a valid feed range."
        )
    min_bound = raw_range.get("min")
    max_bound = raw_range.get("max")
    if not isinstance(min_bound, str) or not isinstance(max_bound, str):
        raise ValueError(
            "The lower and upper bounds in the feed_range_from_partition_key response must be strings."
        )
    is_min_inclusive = raw_range.get("isMinInclusive")
    is_max_inclusive = raw_range.get("isMaxInclusive")
    if not isinstance(is_min_inclusive, bool) or not isinstance(is_max_inclusive, bool):
        raise ValueError(
            "The feed_range_from_partition_key response did not indicate whether each bound is included."
        )
    # Uppercase the bounds as Range.ParseFromDict does. The checks above give a
    # clear ValueError for a malformed response instead of a KeyError.
    return FeedRangeInternalEpk(
        Range(min_bound.upper(), max_bound.upper(), is_min_inclusive, is_max_inclusive)
    ).to_dict()


def validate_is_feed_range_subset(
    *,
    parent_feed_range: dict[str, Any],
    child_feed_range: dict[str, Any],
) -> None:
    """Reject malformed feed ranges before the comparison runs.

    Both ranges must have exactly the expected keys, Boolean inclusion flags,
    hexadecimal bounds of even length, and a minimum that is not above the maximum.

    :keyword parent_feed_range: Feed-range dictionary that may contain the child.
    :paramtype parent_feed_range: dict[str, Any]
    :keyword child_feed_range: Feed-range dictionary to check.
    :paramtype child_feed_range: dict[str, Any]
    :raises ValueError: A feed range is malformed.
    """
    for name, value in (("parent_feed_range", parent_feed_range), ("child_feed_range", child_feed_range)):
        if not isinstance(value, dict) or set(value) != {"Range"}:
            raise ValueError(f"{name} must be an SDK-returned feed-range dictionary with only a 'Range' field.")
        interval = value["Range"]
        if not isinstance(interval, dict) or set(interval) != {
            "min",
            "max",
            "isMinInclusive",
            "isMaxInclusive",
        }:
            raise ValueError(f"{name} must contain range bounds and inclusion flags in the SDK-returned format.")
        if any(
            not isinstance(interval.get(key), bool)
            for key in ("isMinInclusive", "isMaxInclusive")
        ):
            raise ValueError(f"{name} must have Boolean inclusion flags.")
        for key in ("min", "max"):
            bound = interval.get(key)
            if (
                not isinstance(bound, str)
                or len(bound) % 2
                or any(char not in "0123456789abcdefABCDEF" for char in bound)
            ):
                raise ValueError(f"{name} must have hexadecimal string bounds of even length.")
        # Trailing zero bytes do not change the order; for example, "80" and "8000" are the same point.
        minimum = bytes.fromhex(interval["min"]).rstrip(b"\0")
        maximum = bytes.fromhex(interval["max"]).rstrip(b"\0")
        if minimum > maximum:
            raise ValueError(f"{name} must not have reversed bounds.")


def build_feed_range_subset_request(
    *,
    parent_feed_range: dict[str, Any],
    child_feed_range: dict[str, Any],
) -> PreparedRequest:
    """Validate the ranges and prepare a local containment check.

    :keyword parent_feed_range: Feed-range dictionary that may contain the child.
    :paramtype parent_feed_range: dict[str, Any]
    :keyword child_feed_range: Feed-range dictionary to check.
    :paramtype child_feed_range: dict[str, Any]
    :return: The request, with both ranges in its body.
    :rtype: ~azure.cosmos._backend.contracts.PreparedRequest
    :raises ValueError: A feed range is malformed.
    """
    validate_is_feed_range_subset(
        parent_feed_range=parent_feed_range,
        child_feed_range=child_feed_range,
    )
    body_bytes = serialize_body_to_bytes(
        {"parent": parent_feed_range, "child": child_feed_range}
    )
    return PreparedRequest(
        op=OP_IS_FEED_RANGE_SUBSET,
        container_link="",
        body_bytes=body_bytes,
        partition_key=BindingPartitionKey("cross_partition"),
        headers={},
        item_id=None,
    )


def parse_is_feed_range_subset_payload(payload: Mapping[str, Any]) -> bool:
    """Read the result of a feed-range containment check.

    :param payload: Decoded response with a Boolean IsSubset field.
    :type payload: Mapping[str, Any]
    :return: True if the child range is inside the parent range.
    :rtype: bool
    :raises ValueError: The response has an unexpected shape.
    """
    _require_object(payload, "is_feed_range_subset")
    is_subset = payload.get("IsSubset")
    if not isinstance(is_subset, bool):
        raise ValueError(
            "The is_feed_range_subset response did not indicate whether the parent range contains the child range."
        )
    return is_subset
