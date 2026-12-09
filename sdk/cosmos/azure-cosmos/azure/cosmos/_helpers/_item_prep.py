# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Validate item arguments, set the operation deadline and prepare patch bodies."""

from __future__ import annotations

import time
from typing import Any, Mapping, Optional

from azure.core import MatchConditions

from .._backend.capabilities import option_mappings, reject_query_metrics
from ._request_settings import (
    COMMON_OPTIONS, OPTION_HEADER_NAMES, build_customer_headers,
    get_match_headers, validate_operation_timeout, reject_unsupported_feed_options,
)
from ._response_parse import validate_response_hook_is_synchronous
from ._wire_encoding import serialize_body_to_bytes


_CREATE_ITEM_OPTIONS = frozenset({
    "partitionKey", "indexingDirective", "sessionToken", "initialHeaders",
    "priorityLevel", "responsePayloadOnWriteDisabled", "throughputBucket",
    "excludedLocations", "timeout", "contentType", "utf8DecodingMode",
    "correlatedActivityId", "availabilityStrategy",
})
_CREATE_ITEM_KWARGS = frozenset({
    "container_link", "body", "indexing_directive", "enable_automatic_id_generation",
    "request_options", "feed_options", "timeout", "response_hook",
    "tracing_options", "tracing_attributes", "logger", "logging_enable",
}) | frozenset(name for name, option in COMMON_OPTIONS.items() if option in _CREATE_ITEM_OPTIONS)
_CREATE_ITEM_UNSUPPORTED_HEADERS = frozenset({
    "if-match", "if-none-match",
}) | frozenset(header for option, header in OPTION_HEADER_NAMES.items() if option not in _CREATE_ITEM_OPTIONS)
_READ_ITEM_OPTIONS = frozenset({
    "partitionKey", "accessCondition", "sessionToken", "initialHeaders",
    "priorityLevel", "throughputBucket", "excludedLocations", "timeout",
    "contentType", "utf8DecodingMode", "read_consistency_strategy", "correlatedActivityId",
    "availabilityStrategy", "maxIntegratedCacheStaleness",
})
_READ_ITEM_KWARGS = frozenset({
    "container_link", "item_id", "_item_self_link", "_item_operation_deadline",
    "request_options", "feed_options", "timeout", "response_hook",
    "if_match", "if_none_match", "etag", "match_condition",
    "tracing_options", "tracing_attributes", "logger", "logging_enable",
}) | frozenset(name for name, option in COMMON_OPTIONS.items() if option in _READ_ITEM_OPTIONS)
_READ_ITEM_UNSUPPORTED_HEADERS = frozenset(
    header for option, header in OPTION_HEADER_NAMES.items() if option not in _READ_ITEM_OPTIONS
)
_WRITE_OPTIONS = (_READ_ITEM_OPTIONS - {"maxIntegratedCacheStaleness", "read_consistency_strategy"}) | {
    "responsePayloadOnWriteDisabled"
}
_WRITE_KWARGS = (_READ_ITEM_KWARGS - {
    "max_integrated_cache_staleness_in_ms", "read_consistency_strategy", "item_id", "_item_self_link"
}) | {
    "body", "no_response",
}
_WRITE_UNSUPPORTED_HEADERS = frozenset(
    header for option, header in OPTION_HEADER_NAMES.items() if option not in _WRITE_OPTIONS
)
_PATCH_IF_NONE_MATCH_ERROR = "patch_item does not support If-None-Match."
_DELETE_PARTITION_OPTIONS = frozenset({
    "partitionKey", "sessionToken", "initialHeaders", "priorityLevel", "throughputBucket",
    "excludedLocations", "timeout", "correlatedActivityId", "accessCondition",
})
_ITEM_ARGUMENT_RULES = {
    "delete_all_items_by_partition_key": (
        _DELETE_PARTITION_OPTIONS,
        {"container_link", "request_options", "feed_options", "timeout", "response_hook",
         "tracing_options", "tracing_attributes", "logger", "logging_enable",
         "etag", "match_condition", "if_match", "if_none_match"}
        | {name for name, option in COMMON_OPTIONS.items() if option in _DELETE_PARTITION_OPTIONS},
        {"x-ms-documentdb-partitionkey", "x-ms-documentdb-partitionkeyrangeid"}
        | {header for option, header in OPTION_HEADER_NAMES.items() if option not in _DELETE_PARTITION_OPTIONS},
    ),
    "create_item": (_CREATE_ITEM_OPTIONS, _CREATE_ITEM_KWARGS, _CREATE_ITEM_UNSUPPORTED_HEADERS),
    "read_item": (_READ_ITEM_OPTIONS, _READ_ITEM_KWARGS, _READ_ITEM_UNSUPPORTED_HEADERS),
    "upsert_item": (_WRITE_OPTIONS, _WRITE_KWARGS, _WRITE_UNSUPPORTED_HEADERS),
    "replace_item": (_WRITE_OPTIONS, _WRITE_KWARGS | {"item_id", "_item_self_link"}, _WRITE_UNSUPPORTED_HEADERS),
    "patch_item": (
        _WRITE_OPTIONS | {"filterPredicate"},
        (_WRITE_KWARGS - {"body"}) | {"item_id", "_item_self_link", "patch_operations", "filter_predicate"},
        _WRITE_UNSUPPORTED_HEADERS,
    ),
    "delete_item": (_WRITE_OPTIONS, (_WRITE_KWARGS - {"body"}) | {"item_id", "_item_self_link"},
                    _WRITE_UNSUPPORTED_HEADERS),
}


def reject_item_connection_timeout(operation: str, arguments: Mapping[str, Any]) -> None:
    """Check all supplied options before request_options can hide a feed_options value.

    :param str operation: Item operation name used in the error message.
    :param Mapping[str, Any] arguments: The call's keywords, including the option mappings.
    :raises TypeError: A connection timeout was supplied.
    """
    for options in option_mappings(arguments):
        if "connection_timeout" in options:
            reject_unsupported_feed_options(operation, {"connection_timeout"}, {})


def validate_item_arguments(operation: str, arguments: Mapping[str, Any]) -> None:
    """Reject keyword, option and header names that the item operation does not accept.

    Only names are checked here. When both ``request_options`` and ``feed_options`` are
    given, both are checked for a connection timeout and query metrics. Other options come from ``request_options``.
    Option names that start with ``x-ms-`` and the headers ``prefer``,
    ``if-match`` and ``if-none-match`` are allowed unless the operation does
    not accept them.

    :param str operation: Item operation whose argument names are checked.
    :param Mapping[str, Any] arguments: The call's keywords, including the option mappings.
    :return: None.
    :rtype: None
    :raises TypeError: A name is not accepted by the operation.
    """
    reject_item_connection_timeout(operation, arguments)
    reject_query_metrics(arguments, operation)
    allowed_options, allowed_kwargs, unsupported_headers = _ITEM_ARGUMENT_RULES[operation]
    reject_unsupported_feed_options(operation, arguments.keys() - allowed_kwargs, {})
    options = dict(arguments.get("request_options", arguments.get("feed_options")) or {})
    unsupported = set()
    for name in options:
        if not isinstance(name, str):
            raise TypeError(f"{operation}() request option names must be strings.")
        if name in allowed_options:
            continue
        if name.lower() not in unsupported_headers and (
            name.lower().startswith("x-ms-") or name.lower() in ("prefer", "if-match", "if-none-match")
        ):
            continue
        unsupported.add(name)
    reject_unsupported_feed_options(operation, unsupported, {})
    for headers in (arguments.get("initial_headers"), options.get("initialHeaders")):
        for name in build_customer_headers(headers, keep_unset_conditions=True):
            if name in unsupported_headers:
                raise TypeError(f"{operation}() does not support initial_headers option '{name}'.")


def prepare_item_deadline(
    kwargs: dict[str, Any], method: str, started: float
) -> Optional[float]:
    """Copy the request options and return the deadline for the whole call.

    ``timeout`` comes from the keyword, or from the request options when the
    keyword is not given. The deadline is ``started`` plus the timeout, in
    seconds of ``time.monotonic()``. The caller's options dictionary is
    copied, so it is never changed.

    :param dict[str, Any] kwargs: Working keywords; receives the copied options and the timeout.
    :param str method: Operation name used in timeout errors.
    :param float started: Monotonic operation start time in seconds.
    :return: The deadline, or None when there is no timeout.
    :rtype: float or None
    :raises ValueError: The timeout is not None or a number of seconds from 1 up to 2**64.
    """
    options = dict(kwargs.get("request_options") or {})
    kwargs["request_options"] = options
    timeout = kwargs.get("timeout", options.get("timeout"))
    validate_operation_timeout(timeout, method)
    if timeout is None:
        return None
    kwargs["timeout"] = timeout
    return started + float(timeout)


def prepare_create_item_kwargs(
    kwargs: dict[str, Any], *, response_hook: Any = None
) -> Optional[float]:
    """Check the ``create_item`` keywords and return the deadline for the call.

    ``populate_query_metrics`` is rejected whenever it is given, even as None.
    ``etag`` and ``match_condition`` are rejected whenever they reach this check;
    the public method has already removed them if they were None. The response
    hook must be a synchronous callable.

    :param dict[str, Any] kwargs: Working keywords; receives a copy of the request options.
    :keyword callable or None response_hook: The caller's response callback.
    :return: The deadline, or None when there is no timeout.
    :rtype: float or None
    :raises TypeError: A rejected keyword is given, or the hook is not a synchronous callable.
    """
    for name in ("populate_query_metrics", "etag", "match_condition"):
        if name in kwargs:
            raise TypeError(f"create_item() does not accept '{name}'.")
    if response_hook is not None and not callable(response_hook):
        raise TypeError("create_item response_hook must be callable.")
    validate_response_hook_is_synchronous(response_hook, "create_item")
    if "request_options" not in kwargs:
        kwargs["request_options"] = kwargs.get("feed_options")
    return prepare_item_deadline(kwargs, "create_item", time.monotonic())


def prepare_replace_item_kwargs(kwargs: dict[str, Any]) -> None:
    """Set the ``replace_item`` deadline once, so every step of the call shares it.

    If ``_item_operation_deadline`` is already set, it is kept.

    :param dict[str, Any] kwargs: Working keywords; receives ``_item_operation_deadline`` when there is a timeout.
    :return: None.
    :rtype: None
    """
    if "_item_operation_deadline" not in kwargs:
        if "request_options" not in kwargs:
            kwargs["request_options"] = kwargs.get("feed_options")
        deadline = prepare_item_deadline(kwargs, "replace_item", time.monotonic())
        if deadline is not None:
            kwargs["_item_operation_deadline"] = deadline


def prepare_item_target(kwargs: dict[str, Any], item: Any) -> None:
    """Record the ``_self`` link when the item is given as a dict.

    A string identifies the item directly. For item properties, use the
    ``_self`` link; a missing link raises KeyError.

    :param dict[str, Any] kwargs: Working keywords; receives ``_item_self_link`` for a dict item.
    :param str or Mapping[str, Any] item: The item id, or the item's properties.
    :return: None.
    :rtype: None
    :raises TypeError: The keywords already hold ``document_link`` or ``_item_self_link``.
    """
    if "document_link" in kwargs or "_item_self_link" in kwargs:
        raise TypeError("Item addressing must be supplied through the item argument.")
    if not isinstance(item, str):
        kwargs["_item_self_link"] = item["_self"]


def prepare_read_item_kwargs(
    kwargs: dict[str, Any], partition_key: Any, *, response_hook: Any = None
) -> Optional[float]:
    """Check the ``read_item`` keywords and return the deadline for the call.

    This runs before the SDK reads the container's details. It turns ``etag``
    and ``match_condition`` into an If-Match or If-None-Match condition, stores
    the partition key in a copy of the request options, and sets
    ``_item_operation_deadline``.

    :param dict[str, Any] kwargs: Working keywords; receives the copied options and the deadline.
    :param Any partition_key: The partition key from the caller.
    :keyword callable or None response_hook: The caller's response callback.
    :return: The deadline, or None when there is no timeout.
    :rtype: float or None
    :raises TypeError: A rejected keyword is given, or the hook is not a synchronous callable.
    """
    if "populate_query_metrics" in kwargs:
        raise TypeError("read_item() does not accept 'populate_query_metrics'.")
    if kwargs.get("etag") is not None and kwargs.get("match_condition") in (
        MatchConditions.IfPresent, MatchConditions.IfMissing,
    ):
        raise TypeError("read_item() etag cannot be combined with IfPresent or IfMissing.")
    if response_hook is not None and not callable(response_hook):
        raise TypeError("read_item response_hook must be callable.")
    validate_response_hook_is_synchronous(response_hook, "read_item")
    if "request_options" not in kwargs:
        kwargs["request_options"] = kwargs.get("feed_options")
    options = dict(kwargs.get("request_options") or {})
    if_match, if_none_match = get_match_headers(kwargs)
    kwargs.pop("etag", None)
    if if_match:
        options["accessCondition"] = {"type": "IfMatch", "condition": if_match}
    if if_none_match:
        options["accessCondition"] = {"type": "IfNoneMatch", "condition": if_none_match}
    options["partitionKey"] = partition_key
    kwargs["request_options"] = options
    deadline = prepare_item_deadline(kwargs, "read_item", time.monotonic())
    if deadline is not None:
        kwargs["_item_operation_deadline"] = deadline
    return deadline


def build_patch_operations_payload(
    patch_operations: Any, *, filter_predicate: Optional[str] = None
) -> dict[str, Any]:
    """Build the patch request body: ``{"operations": [...]}`` plus an optional ``"condition"``.

    The service names the increment operation ``"incr"``. An operation given
    as ``"increment"`` is sent as ``"incr"``. The caller's operation
    dictionaries are not changed.

    :param list[dict] patch_operations: A non-empty list of patch operation dictionaries.
    :keyword str or None filter_predicate: SQL condition the item must match for the patch to run.
    :return: The patch body.
    :rtype: dict[str, Any]
    """
    if not isinstance(patch_operations, list):
        raise TypeError("patch_operations must be a list of operation dictionaries.")
    if not patch_operations:
        raise ValueError("patch_operations must not be empty.")
    translated = []
    for operation in patch_operations:
        if not isinstance(operation, dict):
            raise TypeError("Each patch operation must be a dictionary.")
        if operation.get("op") == "increment":
            operation = {**operation, "op": "incr"}
        translated.append(operation)
    payload: dict[str, Any] = {"operations": translated}
    if filter_predicate is not None:
        if not isinstance(filter_predicate, str):
            raise TypeError("patch_item filter_predicate must be a string.")
        payload["condition"] = filter_predicate
    return payload


def serialize_patch_body(
    patch_operations: Any, *, compact_utf8: bool = False,
    filter_predicate: Optional[str] = None,
) -> bytes:
    """Build the patch body and encode it as UTF-8 JSON bytes.

    The bytes are made before the request is started, so changes the customer
    app makes to its operation list afterwards do not affect the request.

    :param list[dict] patch_operations: A non-empty list of patch operation dictionaries.
    :keyword bool compact_utf8: Write non-ASCII characters as UTF-8 instead of ``\\uXXXX`` escapes.
    :keyword str or None filter_predicate: SQL condition the item must match for the patch to run.
    :return: The encoded patch body.
    :rtype: bytes
    :raises ValueError: A value is NaN or infinity.
    """
    return serialize_body_to_bytes(
        build_patch_operations_payload(patch_operations, filter_predicate=filter_predicate),
        ensure_ascii=not compact_utf8,
        allow_nan=False,
    )


def prepare_patch_item_kwargs(kwargs: dict[str, Any]) -> None:
    """Check the ``patch_item`` conditions and set the deadline for the call.

    ``etag`` and ``match_condition`` become an If-Match value. Any form of
    If-None-Match is rejected, because the SDK does not support it for patch.

    :param dict[str, Any] kwargs: Working keywords; receives ``if_match`` and ``_item_operation_deadline``.
    :return: None.
    :rtype: None
    :raises TypeError: The response hook is not a synchronous callable, an If-None-Match condition is given,
        or the If-Match value is not a string.
    :raises ValueError: The If-Match value is blank, or ``match_condition`` has no ``etag``.
    """
    hook = kwargs.get("response_hook")
    if hook is not None and not callable(hook):
        raise TypeError("patch_item response_hook must be callable.")
    validate_response_hook_is_synchronous(hook, "patch_item")
    if_match, if_none_match = get_match_headers(kwargs)
    kwargs.pop("etag", None)
    if if_none_match is not None:
        raise TypeError(_PATCH_IF_NONE_MATCH_ERROR)
    if if_match is not None:
        if not isinstance(if_match, str):
            raise TypeError("patch_item If-Match must be an ETag string.")
        if not if_match.strip():
            raise ValueError("patch_item If-Match must be a non-empty ETag string.")
        kwargs["if_match"] = if_match
    if "_item_operation_deadline" not in kwargs:
        deadline = prepare_item_deadline(kwargs, "patch_item", time.monotonic())
        if deadline is not None:
            kwargs["_item_operation_deadline"] = deadline


def apply_patch_item_options(options: dict[str, Any]) -> None:
    """Collect every If-Match given in the patch options into one condition.

    If-Match can come from ``access_condition``, ``initial_headers`` or the
    options themselves. All given values must be the same non-empty string;
    the result is stored once as ``accessCondition`` and the header copies are
    removed. Any If-None-Match is rejected.

    :param dict[str, Any] options: Working request options; updated in place.
    :return: None.
    :rtype: None
    :raises ValueError: An If-Match value is blank, or two values differ.
    :raises TypeError: An If-None-Match condition is given, an If-Match value is not a string,
        or ``access_condition`` or ``initial_headers`` is not a mapping.
    """
    matches: list[Any] = []
    condition = options.get("accessCondition")
    if condition is not None:
        if not isinstance(condition, Mapping):
            raise TypeError("patch_item access_condition must be a mapping.")
        kind = condition.get("type")
        if kind == "IfNoneMatch":
            raise TypeError(_PATCH_IF_NONE_MATCH_ERROR)
        if kind != "IfMatch":
            raise ValueError("patch_item access_condition must specify IfMatch.")
        if condition.get("condition") is None:
            raise ValueError("patch_item access_condition must include a 'condition' ETag.")
        matches.append(condition.get("condition"))

    initial = options.get("initialHeaders")
    if initial is not None and not isinstance(initial, Mapping):
        raise TypeError("patch_item initial_headers must be a mapping.")
    initial = dict(initial or {})
    for headers in (initial, options):
        for name in list(headers):
            if not isinstance(name, str):
                raise TypeError("Request header names must be strings.")
            if name.lower() == "if-none-match":
                raise TypeError(_PATCH_IF_NONE_MATCH_ERROR)
            if name.lower() == "if-match":
                value = headers.pop(name)
                # None means "not set", as for the other condition forms.
                if value is not None:
                    matches.append(value)
    if matches:
        if any(not isinstance(value, str) for value in matches):
            raise TypeError("patch_item If-Match must be an ETag string.")
        if any(not value.strip() for value in matches):
            raise ValueError("patch_item If-Match must be a non-empty ETag string.")
        if any(value != matches[0] for value in matches[1:]):
            raise ValueError("patch_item received conflicting If-Match conditions.")
        options["accessCondition"] = {"type": "IfMatch", "condition": matches[0]}
    if "initialHeaders" in options:
        options["initialHeaders"] = initial
