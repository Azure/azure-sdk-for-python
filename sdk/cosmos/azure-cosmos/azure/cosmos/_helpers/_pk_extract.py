# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for
# license information.
# -------------------------------------------------------------------------
"""Extract partition-key values from an item using the container's partition-key definition."""
from __future__ import annotations

from collections.abc import Mapping
from typing import Any, List, Union

from ..partition_key import (
    _Empty,
    _Undefined,
    _return_undefined_or_empty_partition_key,
)


def retrieve_partition_key(
    partition_key_parts: List[str],
    document: Mapping[str, Any],
    is_system_key: bool,
) -> Union[str, float, bool, None, _Empty, _Undefined]:
    """Follow ``partition_key_parts`` through ``document`` and return the value at the end.

    If a property on the path is missing, or the path ends at an object
    instead of a value, the result is a missing-value marker: ``_Empty`` for a
    system key, otherwise ``_Undefined``. A partly matched path never returns
    a partial value.

    :param partition_key_parts: The parsed property tokens for one path.
    :type partition_key_parts: List[str]
    :param document: The Cosmos document being navigated.
    :type document: Mapping[str, Any]
    :param is_system_key: Whether the definition marks a system key.
    :type is_system_key: bool
    :returns: The value at the end of the path, or a missing-value marker.
    :rtype: Union[str, float, bool, _Empty, _Undefined]
    """
    expected_match_count = len(partition_key_parts)
    match_count = 0
    partition_key: Any = document
    for part in partition_key_parts:
        # Once we reach a non-mapping leaf, stop descending.
        if not isinstance(partition_key, Mapping):
            break
        # A missing sub-property means the value is undefined for this doc.
        if part not in partition_key:
            return _return_undefined_or_empty_partition_key(is_system_key)
        partition_key = partition_key[part]
        match_count += 1

    # Validate we hopped exactly as many levels as the path has, and that we
    # did not stop on a sub-object rather than a leaf value.
    if (match_count != expected_match_count) or isinstance(partition_key, Mapping):
        return _return_undefined_or_empty_partition_key(is_system_key)
    return partition_key
