# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Convert per-call options to request headers and settings."""

from __future__ import annotations

from copy import deepcopy
from typing import Any, Collection, Dict, Mapping, Optional, Tuple

from azure.core import MatchConditions

from .._availability_strategy_config import (
    DEFAULT_THRESHOLD_MS, _validate_request_hedging_strategy, reject_threshold_steps,
)
from .._backend.request_settings import (
    HedgingSettings,
    ItemSettings,
    QuerySettings,
    RequestSettings,
    ResourceSettings,
    reject_trigger_header,
    reject_trigger_option,
)
from .._backend.capabilities import reject_removed_options
from .._constants import _Constants as Constants
from ..http_constants import HttpHeaders


# General retry settings. The SDK supports only the HTTP 429 retry settings on CosmosClient.
_RETRY_POLICY_OPTIONS = frozenset({
    "retry_total", "retry_connect", "retry_read", "retry_status",
    "retry_backoff_factor", "retry_backoff_max", "retry_on_methods",
})

# Known keyword names that feed operations do not support per call.
_UNSUPPORTED_FEED_KWARGS = _RETRY_POLICY_OPTIONS | frozenset({
    "connection_timeout", "stream", "proxy", "feed_range",
})


def reject_unknown_feed_kwargs(operation: str, names: Collection[str]) -> None:
    """Raise TypeError for keyword names the SDK does not know at all.

    Known names that are only unsupported per call, such as retry_total, are
    left for reject_unsupported_feed_options, which gives a more helpful message.

    :param str operation: Operation name used in the error.
    :param Collection[str] names: Unconsumed keyword names to classify.
    :return: None.
    :rtype: None
    :raises TypeError: A name is not a known keyword.
    """
    unknown = set(names) - _UNSUPPORTED_FEED_KWARGS
    if unknown:
        rejected = ", ".join(repr(name) for name in sorted(unknown))
        raise TypeError(f"{operation}() got unexpected keyword argument(s): {rejected}.")


def reject_unsupported_feed_options(
    operation: str, names: Collection[str], options: Mapping[str, Any],
) -> None:
    """Raise TypeError for any leftover keyword or unsupported per-call setting.

    Inside ``request_options``, only known unsupported settings such as
    ``retry_total`` are checked. When a setting has a client-level
    or runtime-level replacement, the message names it.

    :param str operation: Operation name used in the error.
    :param Collection[str] names: Unconsumed call keyword names.
    :param Mapping[str, Any] options: Internal options checked for unsupported per-call settings.
    :return: None.
    :rtype: None
    :raises TypeError: A keyword is unrecognized or a known setting cannot be used per call.
    """
    reject_unknown_feed_kwargs(operation, names)
    rejected = set(names) | (options.keys() & _UNSUPPORTED_FEED_KWARGS)
    if not rejected:
        return
    hints = {
        "connection_timeout": (
            "Set ConnectionPoolOptions.connection_timeout on a CosmosRuntime "
            "and pass runtime= to CosmosClient."
        ),
        "retry_total": (
            "For HTTP 429 retries, set retry_throttle_total on CosmosClient; "
            "general per-call retry control is not supported."
        ),
        "retry_backoff_max": (
            "For HTTP 429 retry waiting, set throttle_retry_wait_threshold_seconds "
            "on CosmosClient; this is not a general retry backoff limit."
        ),
        "proxy": (
            "Custom proxy settings are not supported; ConnectionPoolOptions.proxy_allowed "
            "on a CosmosRuntime controls use of the environment proxy."
        ),
    }
    detail = " ".join(hints[name] for name in sorted(rejected) if name in hints)
    rejected_names = ", ".join(repr(name) for name in sorted(rejected))
    raise TypeError(
        f"{operation}() does not support per-call option(s): {rejected_names}. "
        + (detail or "Remove these options.")
    )


def normalize_metadata_page_size(
    options: Dict[str, Any], default_headers: Mapping[str, Any], *, operation: str,
) -> None:
    """Validate the effective page size and store it as a typed option.

    :param dict[str, Any] options: Working options updated with the effective typed page size.
    :param Mapping[str, Any] default_headers: Connection headers supplying the lowest-precedence page size.
    :keyword str operation: Operation name used in validation errors.
    :return: None.
    :rtype: None
    """
    initial = build_customer_headers(options.get("initialHeaders"))
    page_size_header = HttpHeaders.PageSize
    raw_count = initial.get(
        page_size_header,
        build_customer_headers(default_headers).get(page_size_header),
    )
    # Raw option headers override initial headers; a typed count overrides both.
    for key in tuple(options):
        if isinstance(key, str) and key.lower() == page_size_header:
            raw_count = str(options.pop(key))
    count = options.get("maxItemCount")
    if count is None and raw_count is not None:
        try:
            count = int(raw_count)
        except ValueError as error:
            raise ValueError(f"{operation} x-ms-max-item-count must be an integer.") from error
    # Exact builtin integers are required: accepting bool or subclasses changes the existing validation contract.
    builtin_int = type(count) is int  # pylint: disable=unidiomatic-typecheck
    if count is not None and (not builtin_int or count == 0 or count < -1 or count >= 2**63):
        raise ValueError(f"{operation} max_item_count must be a positive i64 integer, -1, or None.")
    if count is not None:
        options["maxItemCount"] = count
    if "initialHeaders" in options:
        initial.pop(page_size_header, None)
        options["initialHeaders"] = initial


def normalize_query_specification(
    query: Any, parameters: Any, *, operation: str,
) -> Tuple[str, tuple[dict[str, Any], ...]]:
    """Validate and snapshot SQL text and parameter values owned by the caller.

    :param Any query: SQL string or a query/parameters specification dictionary.
    :param Any parameters: Optional sequence of parameter name/value dictionaries.
    :keyword str operation: Operation name used in validation errors.
    :return: Nonempty SQL text and an owned tuple of parameter dictionaries.
    :rtype: tuple[str, tuple[dict, ...]]
    """
    query, parameters = deepcopy(query), deepcopy(parameters)
    if isinstance(query, dict):
        if set(query) - {"query", "parameters"} or parameters is not None:
            raise ValueError("Supply query parameters once, with a query string or SQL query specification.")
        parameters = query.get("parameters")
        query = query.get("query")
    if not isinstance(query, str) or not query.strip():
        raise ValueError(f"{operation} requires a nonempty SQL query string.")
    if parameters is not None and (
        not isinstance(parameters, (list, tuple))
        or any(
            not isinstance(parameter, dict)
            or set(parameter) != {"name", "value"}
            or not isinstance(parameter["name"], str)
            or not parameter["name"].startswith("@")
            for parameter in parameters
        )
    ):
        raise ValueError("Query parameters must be name/value objects with @-prefixed names.")
    return query, tuple(parameters or ())

# snake_case kwarg name -> internal option-dict key.
COMMON_OPTIONS: Dict[str, str] = {
    "utf8_decoding_mode": "utf8DecodingMode",
    "initial_headers": "initialHeaders",
    "pre_trigger_include": "preTriggerInclude",
    "post_trigger_include": "postTriggerInclude",
    "access_condition": "accessCondition",
    "session_token": "sessionToken",
    "offer_enable_ru_per_minute_throughput": "offerEnableRUPerMinuteThroughput",
    "disable_ru_per_minute_usage": "disableRUPerMinuteUsage",
    "continuation": "continuation",
    "content_type": "contentType",
    "is_query_plan_request": "isQueryPlanRequest",
    "supported_query_features": "supportedQueryFeatures",
    "query_version": "queryVersion",
    "priority": "priorityLevel",
    "no_response": "responsePayloadOnWriteDisabled",
    "retry_write": Constants.Kwargs.RETRY_WRITE,
    "max_item_count": "maxItemCount",
    "throughput_bucket": "throughputBucket",
    "excluded_locations": Constants.Kwargs.EXCLUDED_LOCATIONS,
    "availability_strategy": Constants.Kwargs.AVAILABILITY_STRATEGY,
    "max_integrated_cache_staleness_in_ms": "maxIntegratedCacheStaleness",
}


def compose_options_from_kwargs(kwargs: Dict[str, Any]) -> Dict[str, Any]:
    """Pop every recognised kwarg out of ``kwargs`` into a fresh options dict.

    Handles only the kwarg-name -> option-key translation. Does not
    stamp timing fields, does not handle ``etag`` / ``match_condition``
    (``compose_item_options`` handles those), and does not
    pull ``timeout``.

    A pre-existing ``request_options`` dict in ``kwargs`` is consumed
    as the starting point; kwarg shortcuts override entries from it.

    :param kwargs: Caller's ``**kwargs``. **Mutated:** every recognised
        key (and ``request_options``) is popped.
    :type kwargs: Dict[str, Any]
    :returns: A new dict keyed by internal option-key names.
    :rtype: Dict[str, Any]
    """
    reject_removed_options(kwargs)
    options: Dict[str, Any] = dict(kwargs.pop("request_options", {}) or {})
    for kwarg_name, option_key in COMMON_OPTIONS.items():
        if kwarg_name in kwargs:
            options[option_key] = kwargs.pop(kwarg_name)
    return options


def get_match_headers(kwargs: Dict[str, Any]) -> Tuple[Optional[str], Optional[str]]:
    """Turn etag, match_condition, if_match and if_none_match into If-Match and If-None-Match values.

    The condition keywords are removed from kwargs. For example,
    etag='"v1"' with match_condition=MatchConditions.IfNotModified returns ('"v1"', None).

    :param dict[str, Any] kwargs: Working keywords from which condition and ETag arguments are consumed.
    :return: If-Match and If-None-Match values, each None when absent.
    :rtype: tuple[str or None, str or None]
    """
    if_match = kwargs.pop("if_match", None)
    if_none_match = kwargs.pop("if_none_match", None)
    match_condition = kwargs.pop("match_condition", None)
    if match_condition == MatchConditions.IfNotModified:
        if_match = kwargs.pop("etag", None)
        if not if_match:
            raise ValueError("'match_condition' specified without 'etag'.")
    elif match_condition == MatchConditions.IfPresent:
        if_match = "*"
    elif match_condition == MatchConditions.IfModified:
        if_none_match = kwargs.pop("etag", None)
        if not if_none_match:
            raise ValueError("'match_condition' specified without 'etag'.")
    elif match_condition == MatchConditions.IfMissing:
        if_none_match = "*"
    elif match_condition is None:
        etag = kwargs.pop("etag", None)
        if etag is not None:
            raise ValueError("'etag' specified without 'match_condition'.")
    else:
        raise TypeError("Invalid match condition: {}".format(match_condition))
    return if_match, if_none_match


def compose_item_options(kwargs: Dict[str, Any]) -> Dict[str, Any]:
    """Build the internal options for one call, including its match condition and timeout.

    Supplied option mappings are copied. Consumed keywords are removed from
    kwargs itself, so callers pass a copy when the original must stay unchanged.

    :param dict[str, Any] kwargs: Working call keywords consumed during option and condition normalization.
    :return: Internal item options, including normalized access conditions and timeout.
    :rtype: dict[str, Any]
    """
    reject_removed_options(kwargs)
    feed_options = kwargs.pop("feed_options", {})
    if "request_options" not in kwargs:
        kwargs["request_options"] = feed_options
    options = compose_options_from_kwargs(kwargs)
    for key in (Constants.Kwargs.TIMEOUT,):
        if key in kwargs:
            options[key] = kwargs[key]
    if_match, if_none_match = get_match_headers(kwargs)
    if if_match:
        options["accessCondition"] = {"type": "IfMatch", "condition": if_match}
    if if_none_match:
        options["accessCondition"] = {"type": "IfNoneMatch", "condition": if_none_match}
    return options


# These options are skipped when their value is empty, for example 0, "" or False.
# So throughput_bucket=0 and indexing_directive=IndexingDirective.Default send nothing.
# Earlier versions of the SDK skipped the same options.
_TRUTHY_GATED_OPTION_KEYS = frozenset(
    {
        "autoUpgradePolicy",
        "consistencyLevel",
        "containerRID",
        "continuation",
        "contentType",
        "correlatedActivityId",
        "disableRUPerMinuteUsage",
        "enableCrossPartitionQuery",
        "enableScanInQuery",
        "enableScriptLogging",
        "indexingDirective",
        "isQueryPlanRequest",
        "maxIntegratedCacheStaleness",
        "maxItemCount",
        "offerEnableRUPerMinuteThroughput",
        "offerThroughput",
        "offerType",
        "populateIndexMetrics",
        "populatePartitionKeyRangeStatistics",
        "populateQueryAdvice",
        "populateQueryMetrics",
        "populateQuotaInfo",
        "priorityLevel",
        "queryVersion",
        "responseContinuationTokenLimitInKb",
        "sessionToken",
        "supportedQueryFeatures",
        "throughputBucket",
    }
)


# SDK bookkeeping keys that can appear in an options dictionary but are not
# service settings, so they are never sent:
#   * operationStartTime -- when the operation started.
#   * timeoutScope -- how a time limit was applied. The time limit itself is the
#     timeout option, which becomes settings.timeout_seconds.
#   * retry_write -- how many times to retry a write. It is a retry setting, not a header.
_NON_WIRE_INTERNAL_OPTION_KEYS = frozenset(
    {
        Constants.OperationStartTime,
        Constants.TimeoutScope,
        Constants.Kwargs.RETRY_WRITE,
    }
)


OPTION_HEADER_NAMES = {
    "indexingDirective": "x-ms-indexing-directive",
    "maxItemCount": "x-ms-max-item-count",
    "priorityLevel": "x-ms-cosmos-priority-level",
    "throughputBucket": "x-ms-cosmos-throughput-bucket",
    "containerRID": "x-ms-cosmos-intended-collection-rid",
    "maxIntegratedCacheStaleness": "x-ms-dedicatedgateway-max-age",
    "offerThroughput": "x-ms-offer-throughput",
    "autoUpgradePolicy": "x-ms-cosmos-offer-autopilot-settings",
    "continuation": "x-ms-continuation",
    "contentType": "content-type",
    "correlatedActivityId": "x-ms-cosmos-correlated-activityid",
    "disableRUPerMinuteUsage": "x-ms-documentdb-disable-ru-per-minute-usage",
    "enableCrossPartitionQuery": "x-ms-documentdb-query-enablecrosspartition",
    "enableScanInQuery": "x-ms-documentdb-query-enable-scan",
    "enableScriptLogging": "x-ms-documentdb-script-enable-logging",
    "isQueryPlanRequest": "x-ms-cosmos-is-query-plan-request",
    "offerEnableRUPerMinuteThroughput": "x-ms-offer-is-ru-per-minute-throughput-enabled",
    "offerType": "x-ms-offer-type",
    "populateIndexMetrics": "x-ms-cosmos-populateindexmetrics",
    "populatePartitionKeyRangeStatistics": "x-ms-documentdb-populatepartitionstatistics",
    "populateQueryAdvice": "x-ms-cosmos-populatequeryadvice",
    "populateQueryMetrics": "x-ms-documentdb-populatequerymetrics",
    "populateQuotaInfo": "x-ms-documentdb-populatequotainfo",
    "queryVersion": "x-ms-cosmos-query-version",
    "responseContinuationTokenLimitInKb": "x-ms-documentdb-responsecontinuationtokenlimitinkb",
    "supportedQueryFeatures": "x-ms-cosmos-supported-query-features",
    "sessionToken": "x-ms-session-token",
}

# The SDK always sets these headers itself. A custom value in initial_headers
# would be replaced without warning, so callers reject it instead.
HEADERS_THE_DRIVER_WOULD_SILENTLY_OVERWRITE = frozenset(
    {
        "accept",
        "cache-control",
        "user-agent",
        "x-ms-version",
    }
)


# Protocol headers the SDK creates for every request. Client default values for
# these headers are dropped, not sent. This list adds authorization, x-ms-date
# and content-type to the list above.
HEADERS_THE_DRIVER_REGENERATES = frozenset(
    {
        "accept",
        "authorization",
        "cache-control",
        "content-type",
        "user-agent",
        "x-ms-date",
        "x-ms-version",
    }
)


def driver_owned_header_names(request_options: Mapping[str, Any]) -> list[str]:
    """Return the initialHeaders names that the SDK always sets itself, sorted.

    :param Mapping[str, Any] request_options: Internal options containing optional initialHeaders.
    :return: The matching header names as the customer wrote them.
    :rtype: list[str]
    """
    initial_headers = request_options.get("initialHeaders")
    if not isinstance(initial_headers, Mapping):
        return []
    return sorted(
        name for name in initial_headers
        if isinstance(name, str) and name.lower() in HEADERS_THE_DRIVER_WOULD_SILENTLY_OVERWRITE
    )


def overrides_driver_owned_header(request_options: Mapping[str, Any]) -> bool:
    """Return whether initialHeaders sets a header that the SDK always sets itself.

    Callers use this result to reject the call instead of replacing the
    customer's value without warning. Each caller chooses its own error.

    :param Mapping[str, Any] request_options: Internal options containing optional initialHeaders.
    :return: Whether any customer header would be replaced by the SDK.
    :rtype: bool
    """
    return bool(driver_owned_header_names(request_options))


def is_supported_operation_timeout(timeout: Any) -> bool:
    """Accept None or finite numeric seconds with ``1 <= float(timeout) < 2**64``.

    :param Any timeout: Candidate timeout in seconds.
    :return: Whether the value is None or a supported non-boolean numeric duration.
    :rtype: bool
    """
    if timeout is None:
        return True
    if isinstance(timeout, bool) or not isinstance(timeout, (int, float)):
        return False
    try:
        seconds = float(timeout)
    except OverflowError:
        return False
    # These comparisons also reject NaN and infinity.
    return 1.0 <= seconds < 2**64


def validate_operation_timeout(timeout: Any, operation: str = "") -> None:
    """Accept None or a finite timeout in seconds with ``1 <= float(timeout) < 2**64``.

    Only integers and floats are accepted as durations, not booleans. Raise
    ValueError for invalid values, naming the operation when one is supplied.

    :param timeout: The timeout value to validate, in seconds.
    :type timeout: Any
    :param operation: The name of the operation, used in the error message.
    :type operation: str
    """
    if not is_supported_operation_timeout(timeout):
        prefix = f"{operation} timeout" if operation else "timeout"
        raise ValueError(
            f"{prefix} must be None or a finite number of seconds >= 1 and < 2**64 after conversion to float."
        )


def apply_no_response_on_write_default(
    options: Dict[str, Any], no_response_on_write_default: bool
) -> None:
    """Apply the client-level ``no_response_on_write`` default when no override is supplied.

    A per-call ``no_response`` always wins. The client-level default takes
    effect only when the call passes no per-call value and that default is
    truthy, so an explicit per-call ``no_response=False`` still returns the
    document body. When it applies, this sets the
    ``responsePayloadOnWriteDisabled`` option, which suppresses the write
    response body.

    :param options: The internal options dict. **Mutated** when the default
        applies.
    :type options: Dict[str, Any]
    :param no_response_on_write_default: The client-level
        default supplied by the caller.
    :type no_response_on_write_default: bool
    :return: None.
    :rtype: None
    """
    if no_response_on_write_default and "responsePayloadOnWriteDisabled" not in options:
        options["responsePayloadOnWriteDisabled"] = True


def stamp_container_rid(
    options: Dict[str, Any],
    container_rid: str,
) -> None:
    """Store the container's resource ID (rid) under ``Constants.ContainerRID`` if absent.

    Idempotent: if the caller has already set ``Constants.ContainerRID``,
    the existing value is preserved. Later conversion puts this option in
    typed request settings; this helper does not create an HTTP header.

    :param options: The internal options dict. Mutated in place.
    :type options: Dict[str, Any]
    :param container_rid: The container's resource ID (rid), already looked up.
    :type container_rid: str
    :rtype: None
    """
    if Constants.ContainerRID in options:
        return
    options[Constants.ContainerRID] = container_rid


# Internal option key -> (settings group, field name). "" is the top-level group.
# This table reads request_options keys; it does not list header names.
OPTION_FIELDS = {
    "utf8DecodingMode": ("", "utf8_decoding_mode"),
    "priorityLevel": ("", "priority"),
    "throughputBucket": ("", "throughput_bucket"),
    "sessionToken": ("", "session_token"),
    "correlatedActivityId": ("", "correlated_activity_id"),
    "consistencyLevel": ("", "consistency_level"),
    "responsePayloadOnWriteDisabled": ("", "no_response"),
    "excludedLocations": ("", "excluded_locations"),
    "timeout": ("", "timeout_seconds"),
    "availabilityStrategy": ("", "hedging"),
    "indexingDirective": ("item", "indexing_directive"),
    "maxIntegratedCacheStaleness": ("item", "max_staleness_ms"),
    "maxItemCount": ("query", "max_item_count"),
    "continuation": ("query", "continuation"),
    "enableCrossPartitionQuery": ("query", "enable_cross_partition"),
    "enableScanInQuery": ("query", "enable_scan"),
    "populateIndexMetrics": ("query", "populate_index_metrics"),
    "populateQueryMetrics": ("query", "populate_query_metrics"),
    "populateQueryAdvice": ("query", "populate_query_advice"),
    "isQueryPlanRequest": ("query", "is_query_plan"),
    "supportedQueryFeatures": ("query", "supported_features"),
    "queryVersion": ("query", "version"),
    "responseContinuationTokenLimitInKb": ("query", "continuation_limit_kb"),
    "containerRID": ("resource", "container_rid"),
    "offerThroughput": ("resource", "offer_throughput"),
    "autoUpgradePolicy": ("resource", "autoscale_settings"),
    "offerType": ("resource", "offer_type"),
    "offerEnableRUPerMinuteThroughput": ("resource", "enable_ru_per_minute"),
    "disableRUPerMinuteUsage": ("resource", "disable_ru_per_minute"),
    "enableScriptLogging": ("resource", "enable_script_logging"),
    "populatePartitionKeyRangeStatistics": (
        "resource",
        "populate_partition_statistics",
    ),
    "populateQuotaInfo": ("resource", "populate_quota_info"),
    "contentType": ("resource", "content_type"),
}
_HEADER_FIELDS = {wire: OPTION_FIELDS[key] for key, wire in OPTION_HEADER_NAMES.items()}
_HEADER_FIELDS.update(
    {
        "if-match": ("item", "if_match"),
        "if-none-match": ("item", "if_none_match"),
        "x-ms-consistency-level": ("", "consistency_level"),
        "x-ms-activity-id": ("", "activity_id"),
    }
)


def build_customer_headers(
    initial_headers: Optional[Mapping[str, Any]],
) -> dict[str, str]:
    """Return a copy of initial_headers with lowercase names and text values.

    When two names differ only in case, the later one wins.

    :param initial_headers: Customer headers, or None.
    :type initial_headers: Mapping[str, Any] or None
    :return: Headers keyed by lowercase name.
    :rtype: dict[str, str]
    :raises TypeError: initial_headers is not a mapping, a name is not a string,
        or a name is a trigger header.
    """
    if initial_headers is None:
        return {}
    if not isinstance(initial_headers, Mapping):
        raise TypeError("initial_headers must be a mapping or None.")
    result = {}
    for name, value in initial_headers.items():
        if not isinstance(name, str):
            raise TypeError("Request header names must be strings")
        reject_trigger_header(name)
        result[name.lower()] = str(value)
    return result


def build_request_headers_and_settings(
    options: Mapping[str, Any],
) -> tuple[dict[str, str], RequestSettings]:
    """Return request headers and typed settings without changing the options mapping.

    Known options become fields, such as maxItemCount -> settings.query.max_item_count.
    Explicit headers retain their existing precedence; an unknown option raises
    rather than silently disappearing.

    :param Mapping[str, Any] options: Internal options to translate in insertion order.
    :return: Customer headers and typed service settings with their precedence resolved.
    :rtype: tuple[dict[str, str], RequestSettings]
    """
    reject_removed_options(options)
    headers: dict[str, str] = {}
    groups: dict[str, dict[str, Any]] = {
        "": {},
        "item": {},
        "query": {},
        "resource": {},
    }
    for key, value in options.items():
        reject_trigger_option(key)
        if isinstance(key, str):
            reject_trigger_header(key)
        if key in ("partitionKey", "disableAutomaticIdGeneration") or (
            key in _NON_WIRE_INTERNAL_OPTION_KEYS
        ):
            continue
        if key == "initialHeaders":
            for name, text in build_customer_headers(value).items():
                target = _HEADER_FIELDS.get(name)
                if target and name not in ("x-ms-activity-id", "x-ms-session-token"):
                    groups[target[0]].pop(target[1], None)
                headers[name] = text
            continue
        if key == "accessCondition":
            _apply_access_condition(value, headers, groups)
            continue
        target = OPTION_FIELDS.get(key)
        if target is None:
            if isinstance(key, str) and (
                key.lower().startswith("x-ms-")
                or key.lower()
                in (
                    "if-match",
                    "if-none-match",
                    "prefer",
                )
            ):
                name = key.lower()
                prior = _HEADER_FIELDS.get(name)
                if name in ("x-ms-activity-id", "x-ms-session-token"):
                    groups[""][
                        "activity_id" if name == "x-ms-activity-id" else "session_token"
                    ] = str(value)
                    headers.pop(name, None)
                    continue
                if prior:
                    groups[prior[0]].pop(prior[1], None)
                headers[name] = str(value)
                continue
            raise TypeError(f"Unknown request option: {key}")
        if value is None:
            continue
        if key in _TRUTHY_GATED_OPTION_KEYS and not value:
            continue
        if key == "availabilityStrategy":
            value = _hedging_settings(value)
        elif key == "excludedLocations":
            if isinstance(value, str):
                raise TypeError(
                    "excluded_locations must be a sequence of region strings"
                )
            value = tuple(value)
        groups[target[0]][target[1]] = value
        wire_name = OPTION_HEADER_NAMES.get(
            key, "x-ms-consistency-level" if key == "consistencyLevel" else ""
        )
        headers.pop(wire_name, None)
    for name in ("x-ms-activity-id", "x-ms-session-token"):
        target = _HEADER_FIELDS[name]
        if target[1] in groups[target[0]]:
            headers.pop(name, None)
    return headers, RequestSettings(
        **groups[""],
        item=ItemSettings(**groups["item"]),
        query=QuerySettings(**groups["query"]),
        resource=ResourceSettings(**groups["resource"]),
    )


def _apply_access_condition(
    value: Any, headers: dict[str, str], groups: dict[str, dict[str, Any]],
) -> None:
    """Apply a typed condition after validating its shape.

    :param Any value: Access-condition mapping, or None to leave settings unchanged.
    :param dict[str, str] headers: Headers from which the overridden condition is removed.
    :param dict[str, dict[str, Any]] groups: Typed setting groups receiving the item condition.
    :return: None.
    :rtype: None
    """
    if value is None:
        return
    if not isinstance(value, Mapping) or value.get("type") not in ("IfMatch", "IfNoneMatch"):
        raise ValueError("accessCondition requires type IfMatch or IfNoneMatch")
    name = "if_match" if value["type"] == "IfMatch" else "if_none_match"
    if not isinstance(value.get("condition"), str):
        raise TypeError("accessCondition requires a string condition")
    groups["item"][name] = value["condition"]
    headers.pop(name.replace("_", "-"), None)


def _hedging_settings(value: Any) -> HedgingSettings:
    """Turn the availability_strategy option into hedging settings.

    :param Any value: Boolean hedging switch or explicit strategy configuration.
    :return: Disabled hedging, default-threshold hedging, or the validated configured threshold.
    :rtype: ~azure.cosmos._backend.request_settings.HedgingSettings
    """
    reject_threshold_steps(value)
    value = _validate_request_hedging_strategy(value)
    if value is False:
        return HedgingSettings(False)
    if value is True:
        return HedgingSettings(True, DEFAULT_THRESHOLD_MS)
    return HedgingSettings(True, getattr(value, "threshold_ms", None))


def prepare_service_request_settings(
    options: Mapping[str, Any],
    default_headers: Mapping[str, Any],
    *,
    resource_type: str,
) -> tuple[dict[str, str], RequestSettings]:
    """Return headers and settings for a query, offer or throughput request.

    Client default headers are merged with the call's initial headers, and the
    call's value wins. Protocol headers the SDK creates are dropped. Options the
    resource does not use are removed: sessionToken unless resource_type is
    "docs", the container rid when resource_type is "dbs", and contentType always.

    :param Mapping[str, Any] options: Internal options for the call.
    :param Mapping[str, Any] default_headers: Client default headers.
    :keyword str resource_type: Service resource type, such as "docs", "colls" or "dbs".
    :return: Customer headers and typed request settings.
    :rtype: tuple[dict[str, str], RequestSettings]
    """
    initial = build_customer_headers(default_headers)
    initial.update(build_customer_headers(options.get("initialHeaders")))
    initial = {
        key: value
        for key, value in initial.items()
        if key not in HEADERS_THE_DRIVER_REGENERATES
    }
    normalized = {"initialHeaders": initial}
    normalized.update(
        (key, value) for key, value in options.items() if key != "initialHeaders"
    )
    if resource_type != "docs":
        normalized.pop("sessionToken", None)
    if resource_type == "dbs":
        normalized.pop(Constants.ContainerRID, None)
    normalized.pop("contentType", None)
    return build_request_headers_and_settings(normalized)


def account_request_settings(
    options: Mapping[str, Any],
    kwargs: Optional[Mapping[str, Any]],
) -> tuple[dict[str, str], RequestSettings]:
    """Return headers and settings for a database or container request.

    Use only the keyword timeout, ignoring any timeout in the options.
    A missing or None keyword leaves the request without a per-call timeout.

    :param Mapping[str, Any] options: Internal options for the call.
    :param kwargs: Call keywords, or None.
    :type kwargs: Mapping[str, Any] or None
    :return: Customer headers and typed request settings.
    :rtype: tuple[dict[str, str], RequestSettings]
    :raises TypeError: An option the SDK removed is present.
    """
    reject_removed_options(options)
    reject_removed_options(kwargs or {})
    normalized = dict(options)
    normalized.pop("timeout", None)
    timeout = (kwargs or {}).get("timeout")
    if timeout is not None:
        normalized["timeout"] = timeout
    return build_request_headers_and_settings(normalized)
