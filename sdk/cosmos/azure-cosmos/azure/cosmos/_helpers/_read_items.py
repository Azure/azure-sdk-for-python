# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for
# license information.
# -------------------------------------------------------------------------
"""Check read_items inputs and put the returned items back in request order.

Each requested item is identified by its id and partition key. The service
can return items in any order; the result follows the order of the request,
and an item requested twice appears twice.
"""
from __future__ import annotations

import math
import time
from collections.abc import Mapping, Sequence
from copy import deepcopy
from typing import Any, Optional

from azure.core.utils import CaseInsensitiveDict

from .._cosmos_responses import CosmosList
from .._operation_deadline import remaining_timeout
from ..exceptions import CosmosHttpResponseError
from ..partition_key import _Empty, _Undefined, NonePartitionKeyValue, NullPartitionKeyValue
from ._item_prep import prepare_item_deadline
from ._paths import parse_paths
from ._pk_extract import retrieve_partition_key
from ._resource_validation import validate_resource
from ._response_parse import call_response_hook, validate_response_hook_is_synchronous


def partition_key_components(value: Any) -> list[Any]:
    """Check one requested partition key and return its parts as a list.

    A single value becomes a one-part list. A missing value
    (NonePartitionKeyValue, or an empty dict, which the SDK treats the same
    way) becomes _Undefined. NullPartitionKeyValue and None become None.

    :param Any value: Partition key from one (id, partition key) pair.
    :return: The parts of the partition key.
    :rtype: list[Any]
    :raises ValueError: A number is NaN or infinite, or the key has no parts.
    :raises TypeError: A part is not a string, number, bool, None or missing-key value.
    """
    values = list(value) if isinstance(value, Sequence) and not isinstance(value, (str, bytes, bytearray)) else [value]
    components: list[Any] = []
    for component in values:
        if component is NonePartitionKeyValue or isinstance(component, (_Undefined, _Empty)):
            components.append(_Undefined())
        elif isinstance(component, Mapping) and not component:
            components.append(_Undefined())
        elif component is NullPartitionKeyValue or component is None:
            components.append(None)
        elif isinstance(component, (str, bool)):
            components.append(component)
        elif isinstance(component, (int, float)):
            try:
                finite = math.isfinite(component)
            except OverflowError:
                finite = False
            if not finite:
                raise ValueError("read_items partition key numbers must be finite.")
            components.append(component)
        else:
            raise TypeError("read_items partition key components must be scalar values or missing-key sentinels.")
    if not components:
        raise ValueError("read_items requires a full partition key, not an empty component list.")
    return components


def partition_key_identity(value: Any) -> tuple:
    """Return a comparable key for matching requested and returned items.

    Each part is tagged with its kind, so True and 1 differ. Numbers are
    compared as floats, so 1 and 1.0 are the same key.

    :param Any value: Partition key to describe.
    :return: A hashable description of the partition key.
    :rtype: tuple
    """
    return tuple(
        ("undefined",) if isinstance(component, _Undefined)
        else ("null",) if component is None
        else ("bool", component) if isinstance(component, bool)
        else ("number", float(component)) if isinstance(component, (int, float))
        else ("string", component)
        for component in partition_key_components(value)
    )


def prepare_read_items(
    items: Any, kwargs: dict[str, Any]
) -> tuple[list[tuple[str, Any]], Optional[float]]:
    """Check the requested (id, partition key) pairs and start the time limit.

    The pairs are copied, so later changes by the caller do not affect the
    request. When a time limit was already set by an outer call, the earlier
    of the two deadlines is used.

    :param Any items: Sequence of (id, partition key) pairs.
    :param dict[str, Any] kwargs: Call keywords; request_options and the deadline are updated in place.
    :return: The copied pairs and the monotonic deadline, or None when there is no time limit.
    :rtype: tuple[list[tuple[str, Any]], float or None]
    """
    started = time.monotonic()
    hook = kwargs.get("response_hook")
    if hook is not None and not callable(hook):
        raise TypeError("read_items response_hook must be callable or None.")
    validate_response_hook_is_synchronous(hook, "read_items")
    if not isinstance(items, Sequence) or isinstance(items, (str, bytes, bytearray)):
        raise TypeError("read_items items must be a sequence of (ID, partition key) pairs.")
    snapshot = []
    for pair in items:
        if not isinstance(pair, Sequence) or isinstance(pair, (str, bytes, bytearray)) or len(pair) != 2:
            raise TypeError("read_items requires (ID, partition key) pairs.")
        item_id, key = pair
        if not isinstance(item_id, str):
            raise TypeError("read_items item IDs must be strings.")
        if not item_id:
            raise ValueError("read_items item IDs must not be empty.")
        validate_resource({"id": item_id})
        partition_key_components(key)
        snapshot.append((item_id, deepcopy(key)))
    # Accept feed_options as another name for request_options; the time limit
    # below reads its timeout from request_options.
    if "request_options" not in kwargs and "feed_options" in kwargs:
        kwargs["request_options"] = kwargs.pop("feed_options")
    deadline = prepare_item_deadline(kwargs, "read_items", started)
    inherited = kwargs.get("_item_operation_deadline")
    if inherited is not None:
        deadline = inherited if deadline is None else min(inherited, deadline)
    if deadline is not None:
        kwargs["_item_operation_deadline"] = deadline
    remaining_timeout(deadline)
    return snapshot, deadline


def normalize_read_items(items: Sequence, definition: Mapping[str, Any]) -> list[tuple[str, Any]]:
    """Shape each requested partition key to match the container's partition key definition.

    A single, non-hierarchical key becomes a scalar. A hierarchical key
    remains a list, even with one component. For a single system key, a
    missing value becomes the empty key.

    :param Sequence items: Checked (id, partition key) pairs.
    :param Mapping[str, Any] definition: The container's partition key paths, kind and systemKey flag.
    :return: The pairs with partition keys shaped for the container.
    :rtype: list[tuple[str, Any]]
    :raises ValueError: The container has no partition key paths, or a key has the wrong number of parts.
    """
    paths = definition.get("paths", [])
    if not paths:
        raise ValueError("read_items requires a partition key definition.")
    normalized = []
    for item_id, key in items:
        components = partition_key_components(key)
        if len(components) != len(paths):
            raise ValueError("read_items requires every component of the container's partition key.")
        if len(paths) == 1 and definition.get("kind") != "MultiHash":
            key = components[0]
            if definition.get("systemKey") and isinstance(key, _Undefined):
                key = _Empty()
        else:
            key = components
        normalized.append((item_id, key))
    return normalized


def index_requested_items(items: Sequence) -> dict[tuple, list[int]]:
    """Map each requested (id, partition key) to its positions in the request.

    :param Sequence items: (position, id, partition key) entries.
    :return: For each requested item, the list of positions where it was requested.
    :rtype: dict[tuple, list[int]]
    """
    indices: dict[tuple, list[int]] = {}
    for index, item_id, key in items:
        indices.setdefault((item_id, partition_key_identity(key)), []).append(index)
    return indices


def index_query_results(results: Sequence, indices: dict[tuple, list[int]], definition: Mapping) -> list:
    """Pair each returned item with the request positions it answers.

    The partition key is read from each returned item. An item requested more
    than once gets its own copy for each position. If the service returns the
    same item twice, the second copy is ignored.

    :param Sequence results: Items returned by the service.
    :param dict[tuple, list[int]] indices: Output of index_requested_items.
    :param Mapping definition: The container's partition key paths and systemKey flag.
    :return: (position, item) entries, not yet sorted.
    :rtype: list[tuple[int, Any]]
    :raises CosmosHttpResponseError: The service returned an item that was not requested.
    """
    indexed: list[tuple[int, Any]] = []
    seen = set()
    for item in results:
        components = [
            retrieve_partition_key(parse_paths([path]), item, definition.get("systemKey", False))
            for path in definition["paths"]
        ]
        identity = (item.get("id"), partition_key_identity(components))
        if identity not in indices:
            raise CosmosHttpResponseError(
                message="read_items received an item outside the requested ID/partition keys."
            )
        if identity not in seen:
            seen.add(identity)
            indexed.extend((index, deepcopy(item)) for index in indices[identity])
    return indexed


def complete_read_items_response(result: CosmosList, hook: Any, deadline: Optional[float]) -> CosmosList:
    """Check the time limit, then call the hook once with copies of the headers and items.

    :param CosmosList result: The finished read_items result, returned unchanged.
    :param callable or None hook: The caller's response hook, or None.
    :param float or None deadline: Monotonic deadline checked before calling the hook.
    :return: The original result.
    :rtype: ~azure.cosmos.CosmosList
    """
    remaining_timeout(deadline)
    if hook is not None:
        headers = result.get_response_headers()
        body = CosmosList(deepcopy(list(result)), response_headers=CaseInsensitiveDict(headers))
        call_response_hook(hook, CaseInsensitiveDict(headers), body)
    return result
