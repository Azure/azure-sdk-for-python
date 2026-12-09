# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Prepare the request to read a single item."""
from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from functools import partial
import inspect
import time
from typing import Any, ClassVar, Optional

from azure.core import MatchConditions

from .._base import _get_match_headers, validate_cache_staleness_value
from .._availability_strategy_config import DEFAULT_THRESHOLD_MS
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


def _scalar(value):
    if isinstance(value, dict) and not value:
        return UNDEFINED_PARTITION_KEY
    if isinstance(value, str):
        text = str.__str__(value)
        if text.isascii():
            return text
        return text.encode("utf-16-le", "surrogatepass").decode("utf-16-le", "surrogatepass")
    if value is None or isinstance(value, bool):
        return value
    if isinstance(value, int):
        return int.__int__(value)
    if isinstance(value, float):
        return float.__float__(value)
    raise TypeError("Unsupported partition-key component type")


def binding_partition_key(value):
    if isinstance(value, _Undefined):
        return BindingPartitionKey("components", (UNDEFINED_PARTITION_KEY,))
    if isinstance(value, _Empty):
        return BindingPartitionKey("empty_sentinel")
    if isinstance(value, Sequence) and not isinstance(value, (str, bytes)):
        if not value:
            return BindingPartitionKey("empty_sequence")
        return BindingPartitionKey("components", tuple(
            None if isinstance(component, (_Undefined, _Empty)) else _scalar(component)
            for component in value
        ))
    return BindingPartitionKey("components", (_scalar(value),))


def normalized_key(value):
    # NonePartitionKeyValue denotes an absent property; JSON null is a different key.
    if value is NonePartitionKeyValue:
        return _Undefined()
    return None if value is NullPartitionKeyValue else value


def _hedging(value):
    if value is None:
        return None
    if isinstance(value, bool):
        return HedgingSettings(value, DEFAULT_THRESHOLD_MS if value else None)
    if not isinstance(value, dict) or value.keys() - {"threshold_ms"}:
        raise TypeError("availability_strategy must be a bool or a mapping with threshold_ms.")
    return HedgingSettings(True, value.get("threshold_ms", DEFAULT_THRESHOLD_MS))


_OPTIONS = {
    "access_condition": "accessCondition", "session_token": "sessionToken", "initial_headers": "initialHeaders",
    "priority": "priorityLevel", "throughput_bucket": "throughputBucket", "excluded_locations": "excludedLocations",
    "timeout": "timeout", "content_type": "contentType", "utf8_decoding_mode": "utf8DecodingMode",
    "read_consistency_strategy": "read_consistency_strategy", "availability_strategy": "availabilityStrategy",
    "max_integrated_cache_staleness_in_ms": "maxIntegratedCacheStaleness",
}


def _add_headers(headers, conditions, raw):
    if not isinstance(raw, Mapping):
        raise TypeError("initial_headers must be a mapping.")
    for name, value in raw.items():
        if not isinstance(name, str):
            raise TypeError("Request header names must be strings.")
        name = name.lower()
        reject_unsupported_header(name)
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


def read_settings(kwargs: dict[str, Any], hook, default_headers, client_headers=None):  # pylint: disable=too-many-branches,too-many-statements,too-many-locals
    """Check the read options before doing any network work.

    :param kwargs: The keyword arguments passed to read_item. Options that are used are removed.
    :type kwargs: dict[str, Any]
    :param hook: The response hook, or None.
    :type hook: Callable or None
    :param default_headers: The client's default request headers.
    :type default_headers: Mapping[str, str]
    :param client_headers: Raw headers configured on the client.
    :type client_headers: Mapping[str, str] or None
    :return: The request headers, the request settings, and the deadline (None when there is no timeout).
    :rtype: tuple[dict[str, str], RequestSettings, float or None]
    """
    started = time.monotonic()
    if hook is not None:
        candidate = hook
        while isinstance(candidate, partial):
            candidate = candidate.func
        if not callable(hook) or any(
            inspect.iscoroutinefunction(f) or inspect.isasyncgenfunction(f)
            for f in (candidate, getattr(candidate, "__call__", None))
        ):
            raise TypeError("read_item response_hook must be a synchronous callable.")

    options = dict(kwargs.pop("request_options", kwargs.pop("feed_options", None)) or {})
    for key in ("connection_timeout", "retry_write"):
        if key in kwargs or key in options:
            raise TypeError(f"read_item() does not support per-call {key}.")
    for key in ("tracing_options", "tracing_attributes", "logger", "logging_enable"):
        kwargs.pop(key, None)
    headers: dict[str, str] = {}
    conditions: list[tuple[str, str]] = []
    nested_headers = options.pop("initialHeaders", None)
    if nested_headers is not None:
        _add_headers(headers, conditions, nested_headers)
        if kwargs.get("initial_headers") is not None:
            headers.clear()
    _add_condition(conditions, options.pop("accessCondition", None))
    if kwargs.get("etag") is not None and kwargs.get("match_condition") in (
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
    for key, name in _OPTIONS.items():
        if key in kwargs and (kwargs[key] is not None or key == "timeout"):
            value = kwargs.pop(key)
            options[name] = value
        else:
            kwargs.pop(key, None)
    if kwargs:
        raise TypeError(f"read_item() does not support option {next(iter(kwargs))!r}.")
    options.pop("partitionKey", None)  # The public argument always wins.
    explicit_headers = options.pop("initialHeaders", None)
    if explicit_headers is not None:
        _add_headers(headers, conditions, explicit_headers)
    _add_condition(conditions, options.pop("accessCondition", None))
    for name in tuple(options):
        if isinstance(name, str) and (name.lower().startswith("x-ms-") or name.lower() in (
            "prefer", "if-match", "if-none-match",
        )):
            _add_headers(headers, conditions, {name: options.pop(name)})
    for name, value in (client_headers or {}).items():
        name = name.lower()
        if name not in ("x-ms-activity-id", "x-ms-session-token"):
            headers.setdefault(name, value)
    unknown = options.keys() - set(_OPTIONS.values()) - {"correlatedActivityId"}
    if unknown:
        raise TypeError(f"read_item() does not support request option {next(iter(unknown))!r}.")
    for name, val in conditions:
        if name != "if-none-match":
            raise TypeError("read_item() does not support If-Match.")
        if not isinstance(val, str):
            raise TypeError("An If-None-Match value must be a string.")
        if not val:
            raise ValueError("An If-None-Match value must not be empty.")
        if val != conditions[0][1]:
            raise TypeError("read_item() received conflicting If-None-Match values.")

    def named(option, header):
        value = options.get(option)
        if value:
            headers.pop(header, None)
            return value
        return None

    priority = named("priorityLevel", "x-ms-cosmos-priority-level")
    bucket_header = "x-ms-cosmos-throughput-bucket"
    bucket = options.get("throughputBucket")
    if bucket is not None:
        headers.pop(bucket_header, None)
    elif bucket_header not in headers:
        bucket = default_headers.get(bucket_header)
    max_age = options.get("maxIntegratedCacheStaleness")
    if max_age is not None:
        validate_cache_staleness_value(max_age)
        headers.pop("x-ms-dedicatedgateway-max-age", None)
        # A value of 0 sends no header, as in earlier versions.
        if type(max_age) is int and max_age == 0:  # pylint: disable=unidiomatic-typecheck
            max_age = None
    regions = options.get("excludedLocations")
    if isinstance(regions, str):
        raise TypeError("excluded_locations must be a sequence of region strings.")
    timeout = options.get("timeout")
    if timeout is not None:
        if isinstance(timeout, bool) or not isinstance(timeout, (float, int)):
            raise TypeError("timeout must be a number of seconds.")
        if not 0 <= timeout < 2**64:
            raise ValueError("timeout must be finite, not negative and less than 2**64.")
        # A timeout below one second, including zero, is raised to one second.
        timeout = max(timeout, 1)
    settings = RequestSettings(
        priority=priority or (default_headers.get("x-ms-cosmos-priority-level")
                              if "x-ms-cosmos-priority-level" not in headers else None),
        throughput_bucket=bucket,
        activity_id=headers.pop("x-ms-activity-id", None),
        correlated_activity_id=named("correlatedActivityId", "x-ms-cosmos-correlated-activityid"),
        session_token=named("sessionToken", "x-ms-session-token") or headers.pop("x-ms-session-token", None),
        excluded_locations=tuple(regions) if regions is not None else None,
        hedging=_hedging(options.get("availabilityStrategy")),
        timeout_seconds=timeout,
        read_consistency_strategy=options.get("read_consistency_strategy"),
        utf8_decoding_mode=options.get("utf8DecodingMode"),
        item=ItemSettings(if_none_match=conditions[0][1] if conditions else None, max_staleness_ms=max_age),
        resource=ResourceSettings(content_type=named("contentType", "content-type")),
    )
    return headers, settings, started + timeout if timeout is not None else None
