# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for
# license information.
# -------------------------------------------------------------------------
"""Validate and combine connection settings without changing the caller's policy."""
from __future__ import annotations

import logging
import string
from copy import copy
from typing import Any, Mapping, Optional

from .documents import ConnectionPolicy


_CLIENT_KEYWORDS = frozenset({
    "_fault_injection_rules", "availability_strategy", "connection_mode", "connection_policy",
    "enable_compact_utf8_item_writes", "enable_diagnostics_logging", "excluded_locations", "headers",
    "no_response_on_write", "preferred_locations", "priority", "retry_throttle_total",
    "throttle_retry_wait_threshold_seconds", "throughput_bucket", "timeout", "tracing_attributes",
    "user_agent_suffix", "utf8_decoding_mode",
})

_LOGGER = logging.getLogger("azure.cosmos")

_SUFFIX_CHARACTERS = frozenset(string.ascii_letters + string.digits + "-_.~")

# Each call checks these settings and lets its own options override them, which a
# client-wide header would skip.
_CALL_SETTING_HEADERS = frozenset({
    "x-ms-indexing-directive", "x-ms-max-item-count", "x-ms-cosmos-priority-level",
    "x-ms-cosmos-throughput-bucket", "x-ms-cosmos-intended-collection-rid", "x-ms-dedicatedgateway-max-age",
    "x-ms-offer-throughput", "x-ms-cosmos-offer-autopilot-settings", "x-ms-continuation", "content-type",
    "x-ms-cosmos-correlated-activityid", "x-ms-documentdb-disable-ru-per-minute-usage",
    "x-ms-documentdb-query-enablecrosspartition", "x-ms-documentdb-query-enable-scan",
    "x-ms-documentdb-script-enable-logging", "x-ms-cosmos-is-query-plan-request",
    "x-ms-offer-is-ru-per-minute-throughput-enabled", "x-ms-offer-type", "x-ms-cosmos-populateindexmetrics",
    "x-ms-documentdb-populatepartitionstatistics", "x-ms-cosmos-populatequeryadvice",
    "x-ms-documentdb-populatequerymetrics", "x-ms-documentdb-populatequotainfo", "x-ms-cosmos-query-version",
    "x-ms-documentdb-responsecontinuationtokenlimitinkb", "x-ms-cosmos-supported-query-features",
    "x-ms-session-token", "x-ms-activity-id",
})

_REMOVED_POLICY_FIELDS = (
    "ReadTimeout", "RecoveryReadTimeout", "DBAReadTimeout",
    "ProxyConfiguration", "SSLConfiguration", "DisableSSLVerification",
)


def _option_mappings(kwargs: Mapping[str, Any]) -> list[Mapping[str, Any]]:
    """Return the keywords and each nested option mapping they contain.

    :param kwargs: Client keyword arguments, including any nested option mappings.
    :type kwargs: typing.Mapping[str, typing.Any]
    :return: The keyword arguments followed by each nested mapping that was given.
    :rtype: list[typing.Mapping[str, typing.Any]]
    """
    nested = (kwargs.get("request_options"), kwargs.get("feed_options"), kwargs.get("options"))
    return [kwargs, *(options for options in nested if isinstance(options, Mapping))]


def reject_removed_options(kwargs: Mapping[str, Any]) -> None:
    """Reject removed client options, including those in nested options and connection policies.

    :param kwargs: Client keyword arguments, including nested option mappings.
    :type kwargs: typing.Mapping[str, typing.Any]
    :raises TypeError: A removed option was supplied.
    """
    for options in _option_mappings(kwargs):
        if "retry_write" in options:
            raise TypeError(
                "retry_write is not supported by this SDK; omit this keyword. "
                "The SDK chooses which write failures to retry."
            )
        for name in ("consistency_level", "consistencyLevel"):
            if name in options:
                raise TypeError(f"{name} has been removed; use read_consistency_strategy instead.")
        if "retry_throttle_backoff_max" in options:
            raise TypeError(
                "retry_throttle_backoff_max has been renamed; "
                "use throttle_retry_wait_threshold_seconds with the same value in seconds."
            )
        if "read_timeout" in options:
            raise TypeError("read_timeout has been removed; use timeout instead.")
        for name in ("raw_request_hook", "raw_response_hook"):
            if name in options:
                raise TypeError(
                    f"{name} has been removed; use response headers, results, tracing, or diagnostics."
                )
        for name in ("proxy_config", "proxies", "ssl_config", "connection_verify", "connection_cert", "transport"):
            if name in options:
                raise TypeError(
                    f"{name} has been removed; custom proxy, TLS, and transport settings are not supported."
                )
    policy = kwargs.get("connection_policy")
    if policy is not None:
        for name in _REMOVED_POLICY_FIELDS:
            if hasattr(policy, name):
                raise TypeError(f"connection_policy.{name} has been removed.")


def reject_unsupported_client_arguments(kwargs: Mapping[str, Any], *, strategy: Any = None) -> None:
    """Reject client settings the SDK does not support, before the client is set up.

    This covers the user agent and span naming settings, threshold_steps_ms, trigger
    options and headers, headers that cannot be set for the whole client, and an
    invalid user_agent_suffix.

    :param kwargs: Client keyword arguments, including nested option mappings.
    :type kwargs: typing.Mapping[str, typing.Any]
    :keyword strategy: An availability strategy passed outside kwargs, to check for threshold_steps_ms.
    :paramtype strategy: typing.Any
    :raises TypeError: An unsupported setting was supplied.
    :raises ValueError: user_agent_suffix is too long or has an unsupported character.
    """
    # pylint: disable=import-outside-toplevel
    from ._availability_strategy_config import THRESHOLD_STEPS_ERROR, reject_threshold_steps
    from ._backend.request_settings import reject_trigger_option, reject_unsupported_header

    reject_threshold_steps(strategy)
    for options in _option_mappings(kwargs):
        if "network_span_namer" in options:
            raise TypeError(
                "network_span_namer is not supported by this SDK; omit this keyword. "
                "The SDK cannot pass the HTTP request to this callback."
            )
        for name, value in options.items():
            if name in ("user_agent", "user_agent_overwrite", "user_agent_use_env"):
                raise TypeError(
                    f"{name} is not supported by this SDK because the SDK sets "
                    "the user agent itself. Omit this keyword; use user_agent_suffix "
                    "to add an application label."
                )
            if name == "threshold_steps_ms":
                raise TypeError(THRESHOLD_STEPS_ERROR)
            reject_trigger_option(name)
            if isinstance(name, str):
                reject_unsupported_header(name)
            if name in ("availability_strategy", "availabilityStrategy"):
                reject_threshold_steps(value)
            if name in ("initial_headers", "initialHeaders", "headers") and isinstance(value, Mapping):
                for header in value:
                    if not isinstance(header, str):
                        raise TypeError("Request header names must be strings.")
                    reject_unsupported_header(header)
    _check_client_headers(kwargs.get("headers"))
    _check_user_agent_suffix(kwargs.get("user_agent_suffix"))


def _check_client_headers(headers: Any) -> None:
    """Reject client-wide headers that would skip the checks each call makes.

    :param headers: The client's headers keyword, or None.
    :type headers: typing.Any
    :raises TypeError: The headers are not text, or a header cannot be set for the whole client.
    """
    if headers is None:
        return
    if not isinstance(headers, Mapping) or not all(
        isinstance(name, str) and isinstance(value, str) for name, value in headers.items()
    ):
        raise TypeError("headers must be a mapping of header names to string values.")
    for name in headers:
        lowered = name.lower()
        # A condition compares one resource's ETag, so it cannot apply to every request.
        if lowered in ("if-match", "if-none-match"):
            raise TypeError(f"{name} cannot be a client-wide header; give the condition on each call that needs it.")
        if lowered in _CALL_SETTING_HEADERS:
            hint = {
                "x-ms-cosmos-priority-level": "use the client's priority keyword or set it on each call",
                "x-ms-cosmos-throughput-bucket": "use the client's throughput_bucket keyword or set it on each call",
            }.get(lowered, "set it with the matching option on each call that needs it")
            raise TypeError(f"{name} cannot be a client-wide header; {hint}.")


def _check_user_agent_suffix(suffix: Any) -> None:
    """Reject a user_agent_suffix that is too long or has a character the SDK does not allow.

    :param suffix: The client's user_agent_suffix keyword, or None.
    :type suffix: typing.Any
    :raises TypeError: The suffix is not a string.
    :raises ValueError: The suffix is too long or has an unsupported character.
    """
    if suffix is None:
        return
    if not isinstance(suffix, str):
        raise TypeError("user_agent_suffix must be a string or None.")
    if len(suffix) > 25 or not _SUFFIX_CHARACTERS.issuperset(suffix):
        raise ValueError(
            f'user_agent_suffix "{suffix}" is not valid: it must be at most 25 characters and contain '
            "only alphanumeric, '-', '_', '.', or '~' characters."
        )


def reject_unknown_client_keywords(kwargs: Mapping[str, Any]) -> None:
    """Reject unknown names after checking for removed or unsupported settings.

    :param kwargs: Resolved client construction options.
    :type kwargs: Mapping[str, Any]
    :raises TypeError: A keyword is not a known client setting.
    """
    for name in kwargs:
        if name not in _CLIENT_KEYWORDS:
            raise TypeError(f"CosmosClient() got an unexpected keyword argument {name!r}")


def reject_unsupported_connection_options(kwargs: Mapping[str, Any], *, is_async: bool = False) -> None:
    """Reject client connection settings that the SDK does not support.

    :param kwargs: Resolved client construction options.
    :type kwargs: Mapping[str, Any]
    :keyword bool is_async: Whether the options are for the async client.
    :raises TypeError: An unsupported setting was supplied.
    """
    if "resource_token_expiry_seconds" in kwargs:
        raise TypeError("resource_token_expiry_seconds is not supported; omit this keyword.")
    if "connection_retry_policy" in kwargs:
        raise TypeError(
            "connection_retry_policy is not supported by this SDK; omit this keyword. "
            "The SDK retries failed connections itself and does not run custom retry policies."
        )
    for keyword in ("retry_connect", "retry_read"):
        if keyword in kwargs:
            raise TypeError(
                f"{keyword} is not supported by this SDK; omit this keyword. "
                "The SDK has no connection or read retry count setting."
            )
    for keyword in ("retry_mode", "retry_backoff_factor"):
        if keyword in kwargs:
            raise TypeError(
                f"{keyword} is not supported by this SDK; omit this keyword. "
                "The SDK has no connection-retry delay setting."
            )
    # Earlier SDK versions applied these two to both throttle retries and connection
    # retries. This SDK has no connection-retry setting, so accepting them would apply only half.
    for keyword, replacement in (
        ("retry_total", "retry_throttle_total"),
        ("retry_backoff_max", "throttle_retry_wait_threshold_seconds"),
    ):
        if keyword in kwargs:
            raise TypeError(
                f"{keyword} is not supported by this SDK; omit this keyword. "
                f"Use {replacement} to configure throttle (429) retries."
            )
    # Earlier sync clients accepted this with a warning but never used its values.
    if "retry_options" in kwargs:
        raise TypeError(
            "retry_options is not supported by this SDK; omit this keyword. "
            "Use retry_throttle_total and throttle_retry_wait_threshold_seconds "
            "to configure throttle (429) retries."
        )
    # Earlier clients accepted this but did not call it for operations.
    if "response_hook" in kwargs:
        raise TypeError(
            "response_hook is not supported on CosmosClient; omit this keyword. "
            "To read response headers, call get_response_headers() on each operation's result or pager."
        )
    # These options turn on a log line for each response, which this SDK does not write.
    for keyword in ("logger", "logging_enable"):
        if keyword in kwargs:
            raise TypeError(
                f"{keyword} is not supported on CosmosClient in this version of the SDK; omit this keyword. "
                "The SDK does not log each response. To read response headers, such as the request charge, "
                "call get_response_headers() on each operation's result or pager."
            )
    for keyword in ("retry_status", "retry_on_status_codes"):
        if keyword in kwargs:
            raise TypeError(
                f"{keyword} is not supported by this SDK; omit this keyword. "
                "The SDK chooses which status codes to retry."
            )
    hedging_keyword = "availability_strategy_max_concurrency" if is_async else "availability_strategy_executor"
    if hedging_keyword in kwargs:
        raise TypeError(
            f"{hedging_keyword} is not supported by this SDK; omit this keyword. "
            "The SDK manages requests to other regions itself."
        )
    policy = kwargs.get("connection_policy")
    if policy is not None and policy.ConnectionRetryConfiguration is not None:
        raise TypeError(
            "connection_policy.ConnectionRetryConfiguration is not supported by this SDK; "
            "leave this field at None. The SDK retries failed connections itself."
        )
    if "retry_fixed_interval" in kwargs or (
        policy is not None and policy.RetryOptions.FixedRetryIntervalInMilliseconds is not None
    ):
        raise TypeError(
            "Fixed throttle retry intervals are not supported by this SDK; "
            "omit retry_fixed_interval and leave "
            "connection_policy.RetryOptions.FixedRetryIntervalInMilliseconds unset."
        )
    for keyword, attribute in (
        ("enable_endpoint_discovery", "EnableEndpointDiscovery"),
        ("multiple_write_locations", "UseMultipleWriteLocations"),
    ):
        if keyword in kwargs:
            raise TypeError(
                f"{keyword} is not supported by this SDK; "
                "the SDK chooses regions from the account settings."
            )
        if policy is not None and (
            attribute in vars(policy)
            or any(
                attribute in cls.__dict__
                for cls in type(policy).__mro__
                if cls is not ConnectionPolicy
            )
        ):
            raise TypeError(
                f"connection_policy.{attribute} is not supported by this SDK; "
                "leave this field unset; the SDK chooses regions from the account settings."
            )


def take_diagnostics_logging(kwargs: dict[str, Any]) -> Any:
    """Remove ``enable_diagnostics_logging`` from the client options, warning when it is turned on.

    The setting logs semantic reranking requests only. The warning, written once for each client,
    tells callers that other operations are not logged.

    :param dict kwargs: The client options.
    :return: The setting's value, or False when it was not given.
    :rtype: Any
    """
    enabled = kwargs.pop("enable_diagnostics_logging", False)
    if enabled:
        _LOGGER.warning(
            "enable_diagnostics_logging logs only semantic reranking requests in this version of the SDK. "
            "Other operations are not logged."
        )
    return enabled


def copy_connection_policy(policy: Optional[ConnectionPolicy]) -> ConnectionPolicy:
    """Copy the policy and the fields changed during client construction.

    The region lists and retry options are shallow copies: changes to these
    fields do not affect the original policy, but nested values remain shared.

    :param policy: Customer-supplied policy, or None to use default settings.
    :type policy: ~azure.cosmos.documents.ConnectionPolicy or None
    :return: Policy with independent copies of the fields changed by client construction.
    :rtype: ~azure.cosmos.documents.ConnectionPolicy
    :raises TypeError: policy is not a ConnectionPolicy or None, or uses a removed option.
    """
    if policy is None:
        return ConnectionPolicy()
    if not isinstance(policy, ConnectionPolicy):
        raise TypeError("connection_policy must be a ConnectionPolicy object or None.")
    reject_removed_options({"connection_policy": policy})
    result = copy(policy)
    result.PreferredLocations = copy(policy.PreferredLocations)
    result.ExcludedLocations = copy(policy.ExcludedLocations)
    result.RetryOptions = copy(policy.RetryOptions)
    return result


def resolve_retry_option(
    kwargs: Mapping[str, Any], throttle_keyword: str, generic_keyword: str, default: Any
) -> Any:
    """Choose the throttle setting, then the generic retry setting, then the default.

    A value of zero is an explicit setting, not a request for the default.

    :param kwargs: Client options containing the candidate retry settings.
    :type kwargs: Mapping[str, Any]
    :param str throttle_keyword: Preferred throttle-specific option name.
    :param str generic_keyword: Fallback generic retry option name.
    :param default: Value used when both options are absent or None.
    :type default: Any
    :return: First non-None option value, or the supplied default.
    :rtype: Any
    """
    value = kwargs.get(throttle_keyword)
    if value is None:
        value = kwargs.get(generic_keyword)
    return default if value is None else value


def resolve_connection_policy_kwargs(kwargs: Mapping[str, Any]) -> dict[str, Any]:
    """Combine client keywords with supported ConnectionPolicy fields.

    Region keywords take precedence over policy values, even when set to None.
    Retry keywords treat None as unspecified. Only nondefault policy values
    are added to the result.

    :param kwargs: Client options, including an optional connection_policy.
    :type kwargs: Mapping[str, Any]
    :return: Copied options with supported policy values merged without mutating the input.
    :rtype: dict[str, Any]
    :raises TypeError: connection_policy is not a ConnectionPolicy or None, or a removed option is used.
    """
    reject_removed_options(kwargs)
    resolved = dict(kwargs)
    stock = ConnectionPolicy()
    policy = kwargs.get("connection_policy")
    if policy is None:
        policy = stock
    elif not isinstance(policy, ConnectionPolicy):
        raise TypeError("connection_policy must be a ConnectionPolicy object or None.")

    for keyword, attribute in (
        ("preferred_locations", "PreferredLocations"),
        ("excluded_locations", "ExcludedLocations"),
    ):
        value = getattr(policy, attribute)
        if keyword not in resolved and value != getattr(stock, attribute):
            resolved[keyword] = value

    for throttle_keyword, generic_keyword, attribute in (
        ("retry_throttle_total", "retry_total", "MaxRetryAttemptCount"),
        ("throttle_retry_wait_threshold_seconds", "retry_backoff_max", "MaxWaitTimeInSeconds"),
    ):
        policy_value = getattr(policy.RetryOptions, attribute)
        default = None if policy_value == getattr(stock.RetryOptions, attribute) else policy_value
        value = resolve_retry_option(kwargs, throttle_keyword, generic_keyword, default)
        if value is not None:
            resolved[throttle_keyword] = value
    return resolved
