# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Build item read requests, and convert the partition key and options shared by all item operations."""
from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
import time
from typing import Any, ClassVar, Optional

from azure.core import MatchConditions

from .._base import _get_match_headers, validate_cache_staleness_value
from .._diagnostic_logging import record_excluded_locations, record_timeout
from .._helpers._arguments import validate_locations, validate_seconds
from .._helpers._resource_conditions import if_match_advice
from ..partition_key import NonePartitionKeyValue, NullPartitionKeyValue, _Empty, _Undefined
from .partition_key_input import BindingPartitionKey, UNDEFINED_PARTITION_KEY
from .request_settings import (
    HedgingSettings, ItemSettings, RequestSettings, ResourceSettings, reject_unsupported_header,
)


@dataclass(frozen=True)
class PreparedRead:
    protocol_version: ClassVar[int] = 4
    op: ClassVar[str] = "read_item"
    body_bytes: ClassVar[bytes] = b""
    container_link: str
    item_id: Optional[str]
    item_self_link: Optional[str]
    partition_key: BindingPartitionKey
    settings: RequestSettings
    headers: dict[str, str]


def resolve_item_target(item: str | Mapping[str, Any]) -> tuple[Optional[str], Optional[str]]:
    """Return the item ID or the saved item's self link, never both.

    :param item: The item ID, or an item dictionary. A dictionary's ``_self`` link is used when
        present; otherwise its ``id`` is used.
    :type item: str or Mapping[str, Any]
    :return: The item ID and the self link. Exactly one of them is set.
    :rtype: tuple[Optional[str], Optional[str]]
    :raises KeyError: The dictionary has neither ``_self`` nor ``id``.
    :raises TypeError: ``item`` is not a string or a dictionary, or ``_self`` or ``id`` is not a string.
    :raises ValueError: ``id`` is an empty string.
    """
    if isinstance(item, str):
        return _validate_item_id(item), None
    if not isinstance(item, Mapping):
        raise TypeError("Pass an item ID or an item dictionary.")
    missing = object()
    link = item.get("_self", missing)
    if link is not missing:
        if not isinstance(link, str):
            raise TypeError("An item's _self link must be a string.")
        return None, link
    item_id = item.get("id", missing)
    if item_id is missing:
        raise KeyError(
            "The item has no '_self' link or 'id'. Pass the item ID, or call create_item() "
            "with no_response=False to get the saved item back."
        )
    return _validate_item_id(item_id), None


def _validate_item_id(item_id: object) -> str:
    if not isinstance(item_id, str):
        raise TypeError("The item 'id' must be a string.")
    if not item_id:
        raise ValueError("The item 'id' must not be empty.")
    return item_id


def normalize_key_component(value):
    if value is NonePartitionKeyValue or isinstance(value, _Undefined) or (isinstance(value, Mapping) and not value):
        return UNDEFINED_PARTITION_KEY
    if value is NullPartitionKeyValue or isinstance(value, _Empty):
        return None
    if isinstance(value, str):
        text = str.__str__(value)
        if not text.isascii():
            text = text.encode("utf-16-le", "surrogatepass").decode("utf-16-le", "surrogatepass")
        return text
    if value is None or isinstance(value, bool):
        return value
    if isinstance(value, int):
        return int.__int__(value)
    if isinstance(value, float):
        return float.__float__(value)
    raise TypeError("Unsupported partition-key component type")


def binding_partition_key(value):
    if isinstance(value, _Empty):
        return BindingPartitionKey("empty_sentinel")
    if isinstance(value, Sequence) and not isinstance(value, (str, bytes)):
        if not value:
            return BindingPartitionKey("empty_sequence")
        return BindingPartitionKey("components", tuple(map(normalize_key_component, value)))
    return BindingPartitionKey("components", (normalize_key_component(value),))


def normalized_key(value):
    # NonePartitionKeyValue denotes an absent property; JSON null is a different key.
    if value is NonePartitionKeyValue:
        return _Undefined()
    return None if value is NullPartitionKeyValue else value


_OPTIONS = {
    "access_condition": "accessCondition", "session_token": "sessionToken", "initial_headers": "initialHeaders",
    "session_capturing_disabled": "session_capturing_disabled",
    "priority": "priorityLevel", "throughput_bucket": "throughputBucket", "excluded_locations": "excludedLocations",
    "timeout": "timeout", "content_type": "contentType", "utf8_decoding_mode": "utf8DecodingMode",
    "read_consistency_strategy": "read_consistency_strategy", "availability_strategy": "availabilityStrategy",
    "max_integrated_cache_staleness_in_ms": "maxIntegratedCacheStaleness",
}


_MULTI_ITEM_UNSUPPORTED_HEADERS = frozenset({
    "x-ms-indexing-directive", "x-ms-cosmos-intended-collection-rid",
    "x-ms-offer-throughput", "x-ms-cosmos-offer-autopilot-settings", "x-ms-continuation",
    "x-ms-documentdb-disable-ru-per-minute-usage", "x-ms-documentdb-query-enablecrosspartition",
    "x-ms-documentdb-query-enable-scan", "x-ms-documentdb-script-enable-logging", "x-ms-cosmos-is-query-plan-request",
    "x-ms-offer-is-ru-per-minute-throughput-enabled", "x-ms-offer-type", "x-ms-cosmos-populateindexmetrics",
    "x-ms-documentdb-populatepartitionstatistics", "x-ms-cosmos-populatequeryadvice",
    "x-ms-documentdb-populatequerymetrics", "x-ms-documentdb-populatequotainfo", "x-ms-cosmos-query-version",
    "x-ms-documentdb-responsecontinuationtokenlimitinkb", "x-ms-cosmos-supported-query-features",
})
_RESERVED_FEED_HEADERS = frozenset({
    "x-ms-continuation", "x-ms-documentdb-partitionkey", "x-ms-documentdb-partitionkeyrangeid",
    "x-ms-documentdb-query-enablecrosspartition", "x-ms-documentdb-isquery", "x-ms-cosmos-is-query-plan-request",
    "x-ms-start-epk", "x-ms-end-epk", "x-ms-cosmos-query-version", "x-ms-cosmos-supported-query-features",
    "x-ms-documentdb-responsecontinuationtokenlimitinkb",
})

_RANGE_ROUTING_HEADERS = frozenset({"x-ms-start-epk", "x-ms-end-epk", "x-ms-read-key-type"})
_READ_MANY_UNSUPPORTED_HEADERS = _MULTI_ITEM_UNSUPPORTED_HEADERS | _RANGE_ROUTING_HEADERS | {
    "if-none-match", "if-match", "x-ms-documentdb-partitionkey", "x-ms-documentdb-partitionkeyrangeid",
    "x-ms-documentdb-isquery", "x-ms-cosmos-correlated-activityid",
}
_BATCH_UNSUPPORTED_HEADERS = _MULTI_ITEM_UNSUPPORTED_HEADERS | {"x-ms-max-item-count"}

# Keep operation-specific headers off the driver defaults. Otherwise a request with
# no custom headers of its own can inherit a header that Python already filtered out.
HEADERS_SET_PER_REQUEST = _RESERVED_FEED_HEADERS | _READ_MANY_UNSUPPORTED_HEADERS | _BATCH_UNSUPPORTED_HEADERS | {
    "x-ms-activity-id", "x-ms-session-token", "x-ms-dedicatedgateway-max-age", "x-ms-cosmos-priority-level",
    "x-ms-cosmos-throughput-bucket", "content-type",
}


def operation_timeout(timeout, name="timeout"):
    """Validate the initial timeout. Zero means one second; any other value is used as given.

    :param timeout: The timeout in seconds, or None for no timeout.
    :type timeout: float or int or None
    :param str name: The option name to use in error messages.
    :return: The initial time limit in seconds, or None.
    :rtype: float or int or None
    :raises TypeError: The timeout is not a number.
    :raises ValueError: The timeout is out of range.
    """
    if timeout is None:
        return None
    validate_seconds(timeout, name)
    return 1 if timeout == 0 else timeout


def _add_headers(headers, conditions, raw, operation, unsupported_headers):
    if not isinstance(raw, Mapping):
        raise TypeError("initial_headers must be a mapping.")
    for name, value in raw.items():
        if not isinstance(name, str):
            raise TypeError("Request header names must be strings.")
        name = name.lower()
        reject_unsupported_header(name)
        if name in unsupported_headers:
            raise TypeError(f"{operation}() does not support header {name!r}.")
        if name in ("if-match", "if-none-match"):
            if value is not None:
                conditions.append((name, value))
        else:
            headers[name] = str(value)


def _add_condition(conditions, value):
    if value is None:
        return
    if not isinstance(value, Mapping) or value.get("type") not in ("IfMatch", "IfNoneMatch"):
        raise ValueError("accessCondition requires type IfMatch or IfNoneMatch.")
    conditions.append(("if-match" if value["type"] == "IfMatch" else "if-none-match", value.get("condition")))


def check_conditions(operation, conditions):
    """Check the If-Match and If-None-Match values collected for one call and
    return the value to send, or None.

    Reads accept only If-None-Match. Writes other than create accept only
    If-Match, and the value must not be blank. Every value must be the same.

    :param str operation: Name of the item operation.
    :param conditions: Header names and values supplied for this request.
    :type conditions: list[tuple[str, str]]
    :return: The agreed header value, or None if no condition was supplied.
    :rtype: str or None
    """
    is_read = operation == "read_item"
    allowed = "if-none-match" if is_read else "if-match"
    for name, value in conditions:
        if is_read and name == "if-match":
            raise TypeError(
                "read_item() does not support If-Match conditions "
                "(MatchConditions.IfNotModified or MatchConditions.IfPresent). "
                "To check the version you read, compare the returned _etag with your saved ETag. "
                "To prevent overwriting a newer version, pass the saved ETag with "
                "MatchConditions.IfNotModified on the write itself."
            )
        if operation in ("create_item", "execute_item_batch", "delete_all_items_by_partition_key") or name != allowed:
            message = f"{operation}() does not support {name.title()} conditions."
            if operation in ("upsert_item", "replace_item", "patch_item", "delete_item"):
                message = f"{message} {if_match_advice(operation)}"
            raise TypeError(message)
        if not isinstance(value, str):
            raise TypeError(f"An {name.title()} value must be a string.")
        if not (value if is_read else value.strip()):
            raise ValueError(f"An {name.title()} value must not be empty.")
        if value != conditions[0][1]:
            raise TypeError(f"{operation}() received conflicting {name.title()} values.")
    return conditions[0][1] if conditions else None


def _operation_options(operation):
    change_feed = operation == "query_items_change_feed"
    feed = operation == "query_items" or change_feed
    is_read = operation in ("read_item", "read_items") or feed
    supported = _OPTIONS if is_read else {
        key: value for key, value in _OPTIONS.items()
        if key not in ("availability_strategy", "read_consistency_strategy", "max_integrated_cache_staleness_in_ms")
    }
    unsupported_headers: frozenset[str] = frozenset()
    if feed:
        excluded = ("access_condition", "content_type")
        if change_feed:
            excluded += ("availability_strategy", "max_integrated_cache_staleness_in_ms")
        supported = {k: v for k, v in supported.items() if k not in excluded}
        unsupported_headers = _RANGE_ROUTING_HEADERS if change_feed else _RESERVED_FEED_HEADERS
    if operation == "read_items":
        supported = {key: value for key, value in supported.items() if key not in ("access_condition", "content_type")}
        unsupported_headers = _READ_MANY_UNSUPPORTED_HEADERS
    if not is_read:
        # Neither a new item nor a partition-wide delete can match an individual item's ETag.
        unsupported_headers = frozenset({"x-ms-dedicatedgateway-max-age"})
        if operation in ("create_item", "delete_all_items_by_partition_key"):
            unsupported_headers |= {"if-match", "if-none-match"}
        if operation == "delete_all_items_by_partition_key":
            # The partition_key argument picks the partition, so routing headers and headers for
            # options that do not apply to this operation are rejected. The request has no body
            # and returns none, so content type and text decoding options do not apply either.
            supported = {
                key: value for key, value in supported.items() if key not in ("content_type", "utf8_decoding_mode")
            }
            unsupported_headers |= _MULTI_ITEM_UNSUPPORTED_HEADERS | {
                "x-ms-max-item-count", "x-ms-documentdb-partitionkey", "x-ms-documentdb-partitionkeyrangeid",
                "x-ms-start-epk", "x-ms-end-epk", "content-type",
            }
        elif operation == "execute_item_batch":
            unsupported_headers |= _BATCH_UNSUPPORTED_HEADERS
        elif operation == "patch_item":
            # The client builds the patch body, so it also sets the content type.
            supported = {key: value for key, value in supported.items() if key != "content_type"}
            unsupported_headers |= {"content-type"}
    return is_read, supported, unsupported_headers


def item_settings(  # pylint: disable=too-many-branches,too-many-statements
    kwargs: dict[str, Any], default_headers, *, operation="read_item", started=None, client_headers=None,
    client_strategy=None,
):
    """Check the request options shared by item reads and writes before doing any network work.

    :param kwargs: The keyword arguments passed to the item operation. Options that are used are removed.
    :type kwargs: dict[str, Any]
    :param default_headers: The client's default request headers.
    :type default_headers: Mapping[str, str]
    :keyword str operation: The name of the item operation, such as "read_item" or "create_item".
    :keyword started: When the operation started, from time.monotonic(), or None to use the current time.
    :paramtype started: float or None
    :keyword client_headers: The headers set on the client for every request, or None.
    :paramtype client_headers: Mapping[str, str] or None
    :keyword client_strategy: The client's hedging strategy to reuse when the request specifies True.
    :paramtype client_strategy: CrossRegionHedgingStrategy or None
    :return: The request headers, the request settings, and the deadline (None when there is no timeout).
    :rtype: tuple[dict[str, str], RequestSettings, float or None]
    """
    if started is None:
        started = time.monotonic()
    is_read, supported, unsupported_headers = _operation_options(operation)

    options = dict(kwargs.pop("request_options", kwargs.pop("feed_options", None)) or {})
    for key in ("connection_timeout", "retry_write"):
        if key in kwargs or key in options:
            raise TypeError(f"{operation}() does not support per-call {key}.")
    for key in ("tracing_options", "tracing_attributes"):
        kwargs.pop(key, None)
    headers: dict[str, str] = {}
    conditions: list[tuple[str, str]] = []
    nested_headers = options.pop("initialHeaders", None)
    if nested_headers is not None:
        _add_headers(headers, conditions, nested_headers, operation, unsupported_headers)
        if kwargs.get("initial_headers") is not None:
            headers.clear()
    _add_condition(conditions, options.pop("accessCondition", None))
    if is_read and kwargs.get("etag") is not None and kwargs.get("match_condition") in (
        MatchConditions.IfPresent, MatchConditions.IfMissing,
    ):
        raise TypeError("read_item() etag cannot be combined with IfPresent or IfMissing.")
    for key in ("if_match", "if_none_match"):
        if kwargs.get(key) is not None:
            conditions.append((key.replace("_", "-"), kwargs[key]))
    if_match, if_none_match = _get_match_headers(kwargs)
    kwargs.pop("etag", None)
    for name, val in (("if-match", if_match), ("if-none-match", if_none_match)):
        if val is not None:
            conditions.append((name, val))
    for key, name in supported.items():
        if key in kwargs and (kwargs[key] is not None or key == "timeout"):
            value = kwargs.pop(key)
            options[name] = value
        else:
            kwargs.pop(key, None)
    if kwargs:
        raise TypeError(f"{operation}() does not support option {next(iter(kwargs))!r}.")
    options.pop("partitionKey", None)  # The public argument always wins.
    explicit_headers = options.pop("initialHeaders", None)
    if explicit_headers is not None:
        _add_headers(headers, conditions, explicit_headers, operation, unsupported_headers)
    _add_condition(conditions, options.pop("accessCondition", None))
    for name in tuple(options):
        if isinstance(name, str) and (name.lower().startswith("x-ms-") or name.lower() in (
            "prefer", "if-match", "if-none-match",
        )):
            _add_headers(headers, conditions, {name: options.pop(name)}, operation, unsupported_headers)
    # Client-wide headers come last, so a header set for this request wins. They go through
    # the same rules below, so a request option still replaces the matching client header.
    for name, value in (client_headers or {}).items():
        name = name.lower()
        if name not in ("x-ms-activity-id", "x-ms-session-token") and name not in unsupported_headers:
            headers.setdefault(name, value)
    unknown = options.keys() - set(supported.values()) - {"correlatedActivityId"}
    if unknown:
        raise TypeError(f"{operation}() does not support request option {next(iter(unknown))!r}.")
    if operation in ("read_items", "query_items") and conditions:
        raise TypeError(f"{operation} does not support conditional headers.")
    if is_read:
        condition = check_conditions(operation, conditions)
    else:
        # prepare_write has already checked the conditions from every source,
        # including a feed_options that request_options hides.
        condition = conditions[0][1] if conditions else None

    if options.get("availabilityStrategy") is True and client_strategy is not None:
        options["availabilityStrategy"] = {"threshold_ms": client_strategy.threshold_ms}
    settings = _build_item_settings(options, headers, default_headers, operation, is_read, condition)
    if settings.excluded_locations is not None:
        record_excluded_locations(settings.excluded_locations)
    timeout = settings.timeout_seconds
    record_timeout(timeout)
    return headers, settings, started + timeout if timeout is not None else None


def _build_item_settings(options, headers, default_headers, operation, is_read, condition):
    def named(option, header):
        value = options.get(option)
        if value:
            headers.pop(header, None)
            return value
        return None

    priority = named("priorityLevel", "x-ms-cosmos-priority-level")
    if not priority and "x-ms-cosmos-priority-level" not in headers:
        priority = default_headers.get("x-ms-cosmos-priority-level")
    # Leave str subclasses unchanged so RequestSettings can reject them.
    if type(priority) is str:  # pylint: disable=unidiomatic-typecheck
        priority = {"high": "High", "low": "Low"}.get(priority.lower(), priority)
    bucket_header = "x-ms-cosmos-throughput-bucket"
    bucket = options.get("throughputBucket")
    if bucket is not None:
        headers.pop(bucket_header, None)
    elif bucket_header not in headers:
        bucket = default_headers.get(bucket_header)
        if bucket is not None and operation in ("query_items", "query_items_change_feed"):
            bucket = int(bucket)
    max_age = options.get("maxIntegratedCacheStaleness")
    if max_age is not None:
        validate_cache_staleness_value(max_age)
        headers.pop("x-ms-dedicatedgateway-max-age", None)
        # A value of 0 sends no header, as in earlier versions.
        if max_age == 0:
            max_age = None
    regions = options.get("excludedLocations")
    validate_locations(regions, "excluded_locations")
    timeout = operation_timeout(options.get("timeout"), f"{operation} timeout")
    return RequestSettings(
        priority=priority,
        throughput_bucket=bucket,
        activity_id=headers.pop("x-ms-activity-id", None),
        correlated_activity_id=named("correlatedActivityId", "x-ms-cosmos-correlated-activityid"),
        session_token=named("sessionToken", "x-ms-session-token") or headers.pop("x-ms-session-token", None),
        session_capturing_disabled=options.get("session_capturing_disabled"),
        excluded_locations=tuple(regions) if regions is not None else None,
        hedging=HedgingSettings.from_strategy(options.get("availabilityStrategy")),
        timeout_seconds=timeout,
        read_consistency_strategy=options.get("read_consistency_strategy"),
        utf8_decoding_mode=options.get("utf8DecodingMode"),
        item=ItemSettings(
            if_match=condition if not is_read else None,
            if_none_match=condition if is_read else None, max_staleness_ms=max_age,
        ),
        resource=ResourceSettings(content_type=named("contentType", "content-type")),
    )
