# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Normalize partition keys for requests and continuation tokens.

Keep missing values distinct from JSON null where the operation requires it.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from typing import Any, Sequence

from .._backend.partition_key_input import BindingPartitionKey, UNDEFINED_PARTITION_KEY
from ..partition_key import NonePartitionKeyValue, _Empty, _Undefined
from .._backend.partition_key_input import PartitionKeyComponent
from ._wire_encoding import normalize_utf16_surrogates


def _scalar(value: Any) -> PartitionKeyComponent:
    """Return the base scalar value, or the undefined-key marker for an empty dictionary.

    Normalize surrogate pairs in strings and reject unsupported component types.

    :param value: The partition key component to normalize.
    :type value: Any
    """
    if value is None:
        return None
    if isinstance(value, bool):
        return bool(value)
    if isinstance(value, str):
        text = str.__str__(value)
        return text if text.isascii() else normalize_utf16_surrogates(text)
    if isinstance(value, int):
        return int.__int__(value)
    if isinstance(value, float):
        return float.__float__(value)
    if isinstance(value, dict) and not value:
        return UNDEFINED_PARTITION_KEY
    raise TypeError("Unsupported partition-key component type")


def normalize_partition_key(value: Any) -> BindingPartitionKey:
    """Convert a partition key used by item operations, batch and query.

    Examples:

    * ``"customer-17"`` becomes one component, ``("customer-17",)``.
    * ``["tenant-1", "user-7"]`` becomes two components.
    * ``[]`` becomes the "empty_sequence" kind.
    * ``NonePartitionKeyValue`` becomes the "empty_sentinel" kind.

    The empty list and ``NonePartitionKeyValue`` get different kinds so that
    each operation can decide what they mean. Inside a list, a missing-value
    marker becomes ``None``.

    :param Any value: A single value, a list of up to three values, or a missing-value marker.
    :return: The typed partition-key input.
    :rtype: ~azure.cosmos._backend.partition_key_input.BindingPartitionKey
    :raises TypeError: A value is not a bool, str, int, float, None or empty dict.
    """
    if isinstance(value, _Undefined):
        return BindingPartitionKey("components", (UNDEFINED_PARTITION_KEY,))
    if isinstance(value, _Empty) or value is NonePartitionKeyValue:
        return BindingPartitionKey("empty_sentinel")
    if isinstance(value, Sequence) and not isinstance(value, (str, bytes)):
        if not value:
            return BindingPartitionKey("empty_sequence")
        return BindingPartitionKey(
            "components",
            tuple(
                (
                    None
                    if isinstance(component, (_Empty, _Undefined))
                    else _scalar(component)
                )
                for component in value
            ),
        )
    return BindingPartitionKey("components", (_scalar(value),))


def query_partition_key_components(components: Sequence[Any]) -> BindingPartitionKey:
    """Convert the values of a multi-level key used by a query or the change feed.

    Unlike ``normalize_partition_key``, a level with no value stays "no value"
    (``UNDEFINED_PARTITION_KEY``) instead of becoming ``None``. For example,
    ``["a", _Undefined(), _Empty()]`` becomes ``("a", UNDEFINED_PARTITION_KEY, None)``.

    :param Sequence[Any] components: One value per key level; levels may hold missing-value markers.
    :return: The typed partition-key input of the "components" kind.
    :rtype: ~azure.cosmos._backend.partition_key_input.BindingPartitionKey
    """
    return BindingPartitionKey(
        "components",
        tuple(
            (
                UNDEFINED_PARTITION_KEY
                if isinstance(value, _Undefined)
                else None if isinstance(value, _Empty) else _scalar(value)
            )
            for value in components
        ),
    )


def normalize_feed_range_partition_key(value: Any) -> BindingPartitionKey:
    """Convert the partition key passed to ``feed_range_from_partition_key``.

    An empty mapping denotes a missing key, alone or as one component.
    In a non-empty list, ``NonePartitionKeyValue`` and ``_Undefined`` mean "no
    value" and ``_Empty`` means ``None``, so a level with no value gives a
    different feed range from a level set to JSON ``null``.

    :param Any value: The partition key the feed range is computed for.
    :return: The typed partition-key input.
    :rtype: ~azure.cosmos._backend.partition_key_input.BindingPartitionKey
    """
    if isinstance(value, Mapping):
        value = (value,)
    elif not isinstance(value, Sequence) or isinstance(value, (str, bytes)) or not value:
        return normalize_partition_key(value)
    return BindingPartitionKey(
        "components",
        tuple(
            UNDEFINED_PARTITION_KEY
            if (
                component is NonePartitionKeyValue
                or isinstance(component, _Undefined)
                or (isinstance(component, Mapping) and not component)
            )
            else None if isinstance(component, _Empty) else _scalar(component)
            for component in value
        ),
    )


def parse_customer_partition_key_header(header: str) -> BindingPartitionKey:
    """Parse a partition-key header supplied for a query.

    The header holds a JSON array, for example ``'["a",1]'``. An empty array
    ``'[]'`` means the query runs across all partitions.

    :param str header: The header value: a JSON array of key values.
    :return: The typed partition-key input, or the "cross_partition" kind for ``[]``.
    :rtype: ~azure.cosmos._backend.partition_key_input.BindingPartitionKey
    :raises ValueError: The header is not a JSON array.
    """
    values = json.loads(header)
    if not isinstance(values, list):
        raise ValueError("Partition-key header must contain a JSON array")
    if not values:
        return BindingPartitionKey("cross_partition")
    return normalize_partition_key(values)


def serialize_partition_key_for_continuation(key: BindingPartitionKey) -> str:
    """Write a partition key into the form saved in a change-feed continuation token.

    For example, ``("customer-17",)`` becomes ``'["customer-17"]'`` and a level
    with no value becomes ``{}``, so ``("a", UNDEFINED_PARTITION_KEY, None)``
    becomes ``'["a",{},null]'``. Do not change this form: tokens that customers
    have already saved must still match.

    :param BindingPartitionKey key: A typed partition-key input of the "components" kind.
    :return: A compact JSON array.
    :rtype: str
    :raises ValueError: The key is not of the "components" kind.
    """
    if key.kind != "components":
        raise ValueError("This partition key cannot be saved in a change feed continuation token.")
    return json.dumps(
        [{} if value is UNDEFINED_PARTITION_KEY else value for value in key.values],
        separators=(",", ":"),
        allow_nan=False,
    )
