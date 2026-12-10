# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Validate the inputs shared by all iterators of an item feed."""
from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass, replace
import json
import os
from typing import ClassVar, Optional
from uuid import uuid4

from azure.core.utils import CaseInsensitiveDict

from .._backend._item_request import item_settings, validate_read_all_headers
from .._backend._read_many import _component, _sequence
from .._backend.partition_key_input import BindingPartitionKey
from .._backend.request_settings import QuerySettings, RequestSettings
from .._constants import _Constants
from .._routing.routing_range import Range
from ..exceptions import _cross_partition_disabled_error
from ._feed_options import validate_feed_options


@dataclass(frozen=True)
class QueryScope:
    feed_range: Optional[tuple[str, str]]
    allow_cross_partition: bool


@dataclass(frozen=True)
class PreparedFeed:
    protocol_version: ClassVar[int] = 4
    op: str
    container_link: str
    body_bytes: bytes
    partition_key: BindingPartitionKey
    query_scope: Optional[QueryScope]
    headers: dict
    settings: RequestSettings


def _feed_range(feed):
    if not isinstance(feed, dict):
        raise TypeError("feed_range must be a feed-range dictionary returned by the SDK.")
    if "Range" not in feed:
        raise ValueError("feed_range requires a Range.")
    bounds = feed["Range"]
    if not isinstance(bounds, dict):
        raise TypeError("feed_range Range must be a dictionary.")
    if not {"min", "max"} <= bounds.keys():
        raise ValueError("feed_range Range must contain min and max bounds.")
    low, high = bounds["min"], bounds["max"]
    if not isinstance(low, str) or not isinstance(high, str):
        raise TypeError("feed_range Range bounds must be strings.")
    left, right = bounds.get("isMinInclusive", True), bounds.get("isMaxInclusive", False)
    if not isinstance(left, bool) or not isinstance(right, bool):
        raise TypeError("feed_range Range inclusion flags must be Booleans.")
    if left and right and low == high:
        if any(c not in "0123456789abcdefABCDEF" for c in low):
            raise ValueError("feed_range point bounds must be hexadecimal.")
        interval = Range(low, high, True, True).to_normalized_range().to_dict()
        low, high, right = interval["min"], interval["max"], False
    if not left or right or low >= high:
        raise ValueError("feed_range requires a nonempty min-inclusive, max-exclusive Range.")
    return low, high


def _query_body(query, parameters, operation="query_items"):
    if isinstance(query, dict):
        if query.keys() - {"query", "parameters"} or "query" not in query or parameters is not None:
            raise ValueError("Supply query parameters once, with a query string or SQL query specification.")
        parameters = query.get("parameters")
        query = query["query"]
    if not isinstance(query, str):
        raise TypeError(f"{operation} requires the SQL query to be a string.")
    if not query.strip():
        raise ValueError(f"{operation} requires a nonempty SQL query string.")
    payload = {"query": query}
    if parameters is not None:
        if not isinstance(parameters, (list, tuple)):
            raise TypeError("Query parameters must be a list of name/value objects.")
        for parameter in parameters:
            if not isinstance(parameter, dict):
                raise TypeError("Each query parameter must be a dictionary with 'name' and 'value'.")
            if set(parameter) != {"name", "value"}:
                raise ValueError("Query parameters must be name/value objects with @-prefixed names.")
            if not isinstance(parameter["name"], str):
                raise TypeError("Query parameter names must be strings.")
            if not parameter["name"].startswith("@"):
                raise ValueError("Query parameters must be name/value objects with @-prefixed names.")
        if parameters:
            payload["parameters"] = parameters
    return json.dumps(payload, separators=(",", ":"), allow_nan=False).encode("utf-8")


def validate_token(op, token):
    if token is None:
        return
    if op == "read_all_items":
        raise ValueError("read_all_items does not support continuation tokens; continue using the same iterator.")
    if not isinstance(token, str):
        raise TypeError("query_items continuation token must be a string or None.")
    if token.startswith("cf1."):
        raise ValueError("query_items cannot use this continuation token; pass a token returned by query_items.")


_FLAGS = {
    "populate_query_metrics": ("populateQueryMetrics", "populate_query_metrics"),
    "populate_index_metrics": ("populateIndexMetrics", "populate_index_metrics"),
    "populate_query_advice": ("populateQueryAdvice", "populate_query_advice"),
    "enable_scan_in_query": ("enableScanInQuery", "enable_scan"),
}
_COMMON = {
    "maxItemCount", "sessionToken", "initialHeaders", "priorityLevel", "throughputBucket",
    "excludedLocations", "timeout", "continuation", "read_consistency_strategy", "utf8DecodingMode",
    "maxIntegratedCacheStaleness",
}
_PUBLIC_NAMES = {
    "partitionKeyRangeId": "partition_key_range_id", "responsePayloadOnWriteDisabled": "no_response",
    "contentType": "content_type", **{internal: name for name, (internal, _) in _FLAGS.items()},
}
_COMMON_KEYWORDS = {
    "read_consistency_strategy", "utf8_decoding_mode", "session_token", "initial_headers", "priority",
    "throughput_bucket", "excluded_locations", "timeout", "tracing_options", "tracing_attributes",
    "logger", "logging_enable",
}


def _reject_options(operation, unknown):
    if unknown:
        names = ", ".join(sorted(repr(_PUBLIC_NAMES.get(key, key)) for key in unknown))
        raise TypeError(f"{operation} does not support these options: {names}.")


def _query_scope(kwargs, take):
    value = take("partition_key", "partitionKey")
    feed = kwargs.pop("feed_range", None)
    if feed is not None and value is not None:
        raise ValueError("'feed_range' and 'partition_key' are exclusive parameters, please only set one of them.")
    cross = take("enable_cross_partition_query", "enableCrossPartitionQuery")
    if cross is not None and not isinstance(cross, bool):
        raise TypeError("enable_cross_partition_query must be a bool or None.")
    key = BindingPartitionKey("cross_partition")
    if value is not None:
        parts = tuple(map(_component, value)) if _sequence(value) else (_component(value),)
        if parts:
            key = BindingPartitionKey("components", parts)
        elif cross is not True:
            raise _cross_partition_disabled_error()
    return key, QueryScope(_feed_range(feed) if feed is not None else None, cross is not False)


def _query_settings(kwargs, take, source):
    fields = {}
    for name, (internal, field) in _FLAGS.items():
        label = name if kwargs.get(name) is not None else f"{source}[{internal!r}]"
        value = take(name, internal)
        if value is not None and not isinstance(value, bool):
            raise TypeError(f"query_items {label} must be a bool or None.")
        fields[field] = value or None
    limit = take("continuation_token_limit", "responseContinuationTokenLimitInKb")
    if limit is not None and type(limit) is not int:  # pylint: disable=unidiomatic-typecheck
        raise TypeError("continuation_token_limit must be an integer.")
    if limit is not None and limit < 0:
        raise ValueError("continuation_token_limit must be a nonnegative integer.")
    score = take("full_text_score_scope", "fullTextScoreScope")
    if score is not None and not isinstance(score, str):
        raise TypeError("full_text_score_scope must be a string or None.")
    if score is not None and score not in ("Local", "Global"):
        raise ValueError("full_text_score_scope must be 'Local' or 'Global'.")
    return QuerySettings(
        **fields, continuation_limit_kb=limit or None, full_text_score_scope=score,
        hybrid_search_max_items=os.getenv(_Constants.HS_MAX_ITEMS_CONFIG, str(_Constants.HS_MAX_ITEMS_CONFIG_DEFAULT)),
        vector_search_max_items=os.getenv(_Constants.MAX_ITEM_BUFFER_VS_CONFIG,
                                          str(_Constants.MAX_ITEM_BUFFER_VS_CONFIG_DEFAULT)),
    )


def _page_size(operation, count, raw_count):
    name = "max_item_count"
    if count is None and raw_count is not None:
        name = "x-ms-max-item-count"
        try:
            count = int(raw_count)
        except ValueError as exc:
            raise ValueError(f"{name} must be an integer.") from exc
    if count is not None:
        if type(count) is not int:  # pylint: disable=unidiomatic-typecheck
            raise TypeError(f"{operation} {name} must be an integer or None.")
        if not (count == -1 or 1 <= count <= 4_294_967_295):
            raise ValueError(f"{operation} {name} must be positive (at most 4294967295) or -1.")
    return count


def _read_all_scope(kwargs, supplied):
    if "partition_key" in kwargs or any("partitionKey" in opts for opts in supplied):
        raise TypeError("read_all_items reads the whole container; use query_items with partition_key instead.")
    for opts in supplied:
        validate_token("read_all_items", opts.get("continuation"))
        _reject_options("read_all_items", opts.keys() - _COMMON)
        validate_read_all_headers(opts.get("initialHeaders"))
    return b"", BindingPartitionKey("cross_partition"), None, QuerySettings()


def _cache_staleness(options, cache, operation):
    if cache is not None:
        if type(cache) is not int:  # pylint: disable=unidiomatic-typecheck
            raise TypeError(f"{operation} cache staleness must be an integer or None.")
        if cache < 0:
            raise ValueError(f"{operation} cache staleness must be a nonnegative integer or None.")
        options["maxIntegratedCacheStaleness"] = cache


class FeedConfig:
    def __init__(self, proxy, kwargs, operation):
        self.operation = operation
        supplied = validate_feed_options(operation, kwargs)
        self.connection = proxy.client_connection
        self.client = getattr(self.connection, "item_client", None)
        if self.client is None:
            raise RuntimeError(f"{operation} requires a container client created from a CosmosClient.")
        self.tracing = {
            key: deepcopy(kwargs[key]) if key in ("tracing_options", "tracing_attributes") else kwargs[key]
            for key in ("tracing_options", "tracing_attributes", "logger", "logging_enable") if key in kwargs
        }
        self.hook = kwargs.pop("response_hook", None)
        source = "request_options" if "request_options" in kwargs else "feed_options"
        options = deepcopy(dict(kwargs.pop("request_options", kwargs.pop("feed_options", None)) or {}))

        def take(public, internal):
            nested, explicit = options.pop(internal, None), kwargs.pop(public, None)
            return nested if explicit is None else explicit

        self.token = take("continuation", "continuation")
        validate_token(operation, self.token)
        if operation == "query_items":
            body = _query_body(kwargs.pop("query", None), kwargs.pop("parameters", None))
            key, scope = _query_scope(kwargs, take)
            query = _query_settings(kwargs, take, source)
            options["correlatedActivityId"] = str(uuid4())
            strategy_option = take("availability_strategy", "availabilityStrategy")
            if strategy_option is True:
                strategy = getattr(self.connection, "availability_strategy", None)
                if strategy is not None:
                    strategy_option = {"threshold_ms": strategy.threshold_ms}
            if strategy_option is not None:
                options["availabilityStrategy"] = strategy_option
        else:
            body, key, scope, query = _read_all_scope(kwargs, supplied)
        count = take("max_item_count", "maxItemCount")
        nested_timeout = options.pop("timeout", None)
        timeout = kwargs.pop("timeout", nested_timeout)
        kwargs["timeout"] = self.client._default_timeout if timeout is None else timeout
        _cache_staleness(options, take("max_integrated_cache_staleness_in_ms", "maxIntegratedCacheStaleness"),
                         operation)
        allowed = _COMMON | ({"availabilityStrategy", "correlatedActivityId"} if operation == "query_items" else set())
        _reject_options(operation, (options.keys() - allowed) | (kwargs.keys() - _COMMON_KEYWORDS))
        kwargs["request_options"] = options
        defaults = CaseInsensitiveDict(self.connection.default_headers)
        bucket_header = "x-ms-cosmos-throughput-bucket"
        if bucket_header in defaults:
            defaults[bucket_header] = int(defaults[bucket_header])
        headers, settings, _ = item_settings(kwargs, self.hook, defaults, operation=operation,
                                            client_headers=self.client._config["headers"])
        count = _page_size(operation, count, headers.pop("x-ms-max-item-count", None))
        self.timeout = settings.timeout_seconds
        self.prepared = PreparedFeed(operation, proxy.container_link, body, key, scope, headers,
                                     replace(settings, query=replace(query, max_item_count=count)))
        clear = getattr(self.hook, "clear", None)
        if callable(clear):
            clear()
