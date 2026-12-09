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
    normalize_priority,
    reject_unsupported_header,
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
    :param Mapping[str, Any] default_headers: Client headers supplying the lowest-precedence page size.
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
    if count is not None and not builtin_int:
        raise TypeError(f"{operation} max_item_count must be an integer or None.")
    # The service backend rejects database and container page sizes above 2147483647.
    if count is not None and (count == 0 or count < -1 or count > 2_147_483_647):
        raise ValueError(f"{operation} max_item_count must be a positive integer up to 2147483647, -1, or None.")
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
        if "query" not in query:
            raise ValueError(f"{operation} requires the query specification to contain 'query'.")
        parameters = query.get("parameters")
        query = query.get("query")
    if not isinstance(query, str):
        raise TypeError(f"{operation} requires the SQL query to be a string.")
    if not query.strip():
        raise ValueError(f"{operation} requires a nonempty SQL query string.")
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
    return query, tuple(parameters or ())

# snake_case kwarg name -> internal option-dict key.
COMMON_OPTIONS: Dict[str, str] = {
    "read_consistency_strategy": "read_consistency_strategy",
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
    "max_item_count": "maxItemCount",
    "throughput_bucket": "throughputBucket",
    "excluded_locations": Constants.Kwargs.EXCLUDED_LOCATIONS,
    "availability_strategy": Constants.Kwargs.AVAILABILITY_STRATEGY,
    "max_integrated_cache_staleness_in_ms": "maxIntegratedCacheStaleness",
}


QUERY_OPTIONS = {
    "populate_query_metrics": "populateQueryMetrics",
    "populate_index_metrics": "populateIndexMetrics",
    "populate_query_advice": "populateQueryAdvice",
    "enable_scan_in_query": "enableScanInQuery",
}

PUBLIC_FEED_OPTION_NAMES = {key: name for name, key in (COMMON_OPTIONS | QUERY_OPTIONS).items()}
PUBLIC_FEED_OPTION_NAMES.update({
    "partitionKeyRangeId": "partition_key_range_id",
    "responseContinuationTokenLimitInKb": "continuation_token_limit",
    "correlatedActivityId": "correlated_activity_id",
})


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
_NON_WIRE_INTERNAL_OPTION_KEYS = frozenset(
    {
        Constants.OperationStartTime,
        Constants.TimeoutScope,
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
    TypeError for a value that is not a number and ValueError for a number
    outside the supported range, naming the operation when one is supplied.

    :param timeout: The timeout to validate, in seconds, or None.
    :type timeout: Any
    :param str operation: Optional operation name for the error message.
    :raises TypeError: The timeout is not None, an int, or a float.
    :raises ValueError: The timeout is not finite, is below 1, or is too large.
    """
    raise_for_unsupported_timeout(timeout, f"{operation} timeout" if operation else "timeout")


def raise_for_unsupported_timeout(timeout: Any, name: str = "timeout") -> None:
    """Raise if a timeout is not None or a supported number of seconds.

    :param timeout: The timeout to validate, in seconds, or None.
    :type timeout: Any
    :param str name: Setting name used in the error message.
    :raises TypeError: The timeout is a bool or is not an int or float.
    :raises ValueError: The timeout is not finite, is below 1, or is too large.
    """
    if is_supported_operation_timeout(timeout):
        return
    if isinstance(timeout, bool) or not isinstance(timeout, (int, float)):
        raise TypeError(f"{name} must be None or a number of seconds, not {type(timeout).__name__}.")
    raise ValueError(f"{name} must be a finite number of seconds >= 1 and < 2**64 after conversion to float.")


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
    "read_consistency_strategy": ("", "read_consistency_strategy"),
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
        "x-ms-activity-id": ("", "activity_id"),
    }
)


_CONDITION_HEADERS = ("if-match", "if-none-match")


def build_customer_headers(
    initial_headers: Optional[Mapping[str, Any]],
    *,
    keep_unset_conditions: bool = False,
) -> dict[str, str]:
    """Return a copy of initial_headers with lowercase names and text values.

    When two names differ only in case, the later one wins. An If-Match or
    If-None-Match header set to None means "not set", so it is left out rather
    than sent as the text "None".

    :param initial_headers: Customer headers, or None.
    :type initial_headers: Mapping[str, Any] or None
    :keyword bool keep_unset_conditions: Keep If-Match and If-None-Match headers set
        to None, for a call that rejects those headers by name whatever their value.
    :return: Headers keyed by lowercase name.
    :rtype: dict[str, str]
    :raises TypeError: initial_headers is not a mapping, a name is not a string,
        or a name is a trigger or consistency header.
    """
    if initial_headers is None:
        return {}
    if not isinstance(initial_headers, Mapping):
        raise TypeError("initial_headers must be a mapping or None.")
    result: dict[str, str] = {}
    for name, value in initial_headers.items():
        if not isinstance(name, str):
            raise TypeError("Request header names must be strings")
        reject_unsupported_header(name)
        if value is None and name.lower() in _CONDITION_HEADERS and not keep_unset_conditions:
            result.pop(name.lower(), None)
            continue
        result[name.lower()] = str(value)
    return result


def build_request_headers_and_settings(  # pylint: disable=too-many-statements,too-many-branches
    options: Mapping[str, Any],
) -> tuple[dict[str, str], RequestSettings]:
    """Return request headers and typed settings without changing the options mapping.

    Known options become fields, such as maxItemCount -> settings.query.max_item_count.
    A named option set to a value, including False, always beats a raw header for
    the same setting, whichever comes first; the raw header is dropped. None counts
    as not set, and so do 0 and "" on options that skip empty values, such as
    throughputBucket. An unknown option raises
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
    # Settings last given by a raw header key. A later raw key with the same
    # name in a different case replaces them; a named option does not.
    from_raw_keys: set[tuple[str, str]] = set()
    # Settings a named option turned off with False. No raw header may turn them
    # back on. Other empty values, such as 0 or "", count as not set.
    named_off: set[tuple[str, str]] = set()
    for key, value in options.items():
        reject_trigger_option(key)
        if isinstance(key, str):
            reject_unsupported_header(key)
        if key in ("partitionKey", "disableAutomaticIdGeneration") or (
            key in _NON_WIRE_INTERNAL_OPTION_KEYS
        ):
            continue
        if key == "initialHeaders":
            for name, text in build_customer_headers(value).items():
                target = _HEADER_FIELDS.get(name)
                if target and (target[1] in groups[target[0]] or target in named_off):
                    continue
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
                if value is None and name in _CONDITION_HEADERS:
                    # Not set, so it is not sent as the text "None".
                    headers.pop(name, None)
                    continue
                prior = _HEADER_FIELDS.get(name)
                if prior and (
                    (prior[1] in groups[prior[0]] and prior not in from_raw_keys) or prior in named_off
                ):
                    continue
                if name in ("x-ms-activity-id", "x-ms-session-token"):
                    groups[""][_HEADER_FIELDS[name][1]] = str(value)
                    from_raw_keys.add(_HEADER_FIELDS[name])
                    headers.pop(name, None)
                    continue
                headers[name] = str(value)
                continue
            raise TypeError(f"Unknown request option: {key}")
        if value is None:
            continue
        if key in _TRUTHY_GATED_OPTION_KEYS and not value:
            if value is False:
                named_off.add(target)
                groups[target[0]].pop(target[1], None)
                from_raw_keys.discard(target)
                headers.pop(OPTION_HEADER_NAMES.get(key, ""), None)
            continue
        if key == "availabilityStrategy":
            value = _hedging_settings(value)
        elif key == "priorityLevel":
            value = normalize_priority(value)
        elif key == "excludedLocations":
            if isinstance(value, str):
                raise TypeError(
                    "excluded_locations must be a sequence of region strings"
                )
            value = tuple(value)
        groups[target[0]][target[1]] = value
        from_raw_keys.discard(target)
        wire_name = OPTION_HEADER_NAMES.get(key, "")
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
    if not isinstance(value, Mapping):
        raise TypeError("accessCondition must be a dictionary with 'type' and 'condition'.")
    if value.get("type") not in ("IfMatch", "IfNoneMatch"):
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
    call's value wins. Options the resource does not use are removed:
    sessionToken unless resource_type is "docs", the container rid when
    resource_type is "dbs", and contentType always.

    :param Mapping[str, Any] options: Internal options for the call.
    :param Mapping[str, Any] default_headers: Client default headers.
    :keyword str resource_type: Service resource type, such as "docs", "colls" or "dbs".
    :return: Customer headers and typed request settings.
    :rtype: tuple[dict[str, str], RequestSettings]
    """
    initial = build_customer_headers(default_headers)
    initial.update(build_customer_headers(options.get("initialHeaders")))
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
