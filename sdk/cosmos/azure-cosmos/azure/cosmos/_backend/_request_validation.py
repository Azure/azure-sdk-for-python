# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Argument checks shared by queries, the change feed and read_items."""
from __future__ import annotations

from collections.abc import Mapping, Sequence
import math

from ..partition_key import NonePartitionKeyValue, NullPartitionKeyValue, _Empty, _Undefined
from ._item_request import normalize_key_component


def max_fan_out(operation, limit):
    """Check the max_fan_out keyword.

    :param str operation: The method name used in error messages.
    :param limit: The value passed by the customer app.
    :type limit: int or None
    :return: The limit, or None when it is not set or is 0.
    :rtype: int or None
    """
    if limit is not None:
        if type(limit) is not int:  # pylint: disable=unidiomatic-typecheck
            raise TypeError(f"{operation} max_fan_out must be an integer or None.")
        if not 0 <= limit < 2**32:
            raise ValueError(f"{operation} max_fan_out must be between 0 and 4294967295.")
    return limit or None


def key_component(operation, value):
    """Check and normalize one partition key component.

    :param str operation: The method name used in error messages.
    :param value: One component of the partition key.
    :type value: object
    :return: The normalized value. ``Ellipsis`` stands for a missing key and ``None`` for a null key.
    :rtype: str or bool or int or float or None or ellipsis
    """
    if (
        value is NonePartitionKeyValue or isinstance(value, (_Undefined, _Empty))
        or isinstance(value, Mapping) and not value
    ):
        return Ellipsis
    if value is None or value is NullPartitionKeyValue:
        return None
    if isinstance(value, (str, bool)):
        return normalize_key_component(value)
    if isinstance(value, (int, float)):
        value = normalize_key_component(value)
        try:
            if math.isfinite(value):
                return value
        except OverflowError:
            pass
        raise ValueError(f"{operation} partition key numbers must be finite.")
    raise TypeError(f"{operation} partition key components must be scalar values or missing-key sentinels.")


def is_sequence(value):
    """Return True for a list or tuple of components, but not for a string or bytes.

    :param value: The value to check.
    :type value: object
    :return: True when the value is a list or tuple of components.
    :rtype: bool
    """
    return isinstance(value, Sequence) and not isinstance(value, (str, bytes, bytearray))
