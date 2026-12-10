# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for
# license information.
# -------------------------------------------------------------------------
"""Validate and combine connection settings without changing the caller's policy."""
from __future__ import annotations

from copy import copy
from typing import Any, Mapping, Optional

from .documents import ConnectionPolicy
from ._backend.capabilities import reject_removed_options


_CLIENT_KEYWORDS = frozenset({
    "_fault_injection_rules", "connection_mode", "connection_policy", "enable_compact_utf8_item_writes",
    "enable_diagnostics_logging", "excluded_locations", "headers", "logger", "logging_enable",
    "no_response_on_write", "preferred_locations", "priority", "retry_throttle_total",
    "throttle_retry_wait_threshold_seconds", "throughput_bucket", "timeout", "tracing_attributes",
    "user_agent_suffix", "utf8_decoding_mode",
})


def reject_unknown_client_keywords(kwargs: Mapping[str, Any]) -> None:
    """Reject unknown names after checking for removed or unsupported settings.

    :param kwargs: Client construction keywords to check.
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
            "To receive response headers, pass response_hook to each operation, "
            "for example read_item(..., response_hook=hook)."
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
