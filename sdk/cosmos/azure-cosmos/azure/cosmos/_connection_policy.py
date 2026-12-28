# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for
# license information.
# -------------------------------------------------------------------------
"""Validate and combine connection settings without changing the caller's policy."""
from __future__ import annotations

import string
from copy import copy
from functools import wraps
from inspect import signature
from typing import Any, Callable, Mapping, Optional, TypeVar

from .documents import ConnectionMode, ConnectionPolicy
from ._diagnostic_settings import _client_configuration
from ._helpers._arguments import validate_locations, validate_seconds


_Func = TypeVar("_Func", bound=Callable[..., Any])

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
    "DBAConnectionTimeout", "MaxBackoff", "InferenceRequestTimeout",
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
        if "enable_diagnostics_logging" in options:
            raise TypeError(
                "enable_diagnostics_logging was removed. Set the log level on azure.cosmos.diagnostics "
                "or your custom logger. Use diagnostics_handler on CosmosClient for every operation or page."
            )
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
                "use throttle_retry_wait_threshold_seconds with the threshold in seconds. "
                "In earlier versions, 0 meant a nonzero retry_backoff_max if set, otherwise the retry policy's "
                "threshold (30 seconds by default). In this version of the SDK, 0 sets the threshold to zero."
            )
        if "read_timeout" in options:
            raise TypeError(
                "read_timeout has been removed. There is no direct replacement for limiting how long "
                "to wait for response data. "
                "To limit one HTTP attempt, set data_http_request_timeout for data requests or "
                "metadata_http_request_timeout for metadata requests on the runtime's ConnectionPoolOptions. "
                "Use timeout to limit the whole operation, including retries and waits."
            )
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
    from ._backend.request_settings import HedgingSettings, reject_trigger_option, reject_unsupported_header

    reject_threshold_steps(strategy)
    HedgingSettings.from_strategy(strategy)
    disabled = kwargs.get("session_capturing_disabled")
    if disabled is not None and not isinstance(disabled, bool):
        raise TypeError("session_capturing_disabled must be a bool or None.")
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


def validate_client_keywords(*, is_async: bool, credential_error: str) -> Callable[[_Func], _Func]:
    """Preserve migration guidance for retired settings before Python binds the arguments.

    :keyword bool is_async: Whether the decorated method belongs to the async client.
    :keyword str credential_error: The error message raised when ``credential`` is passed to a method
        that does not accept it.
    :returns: A decorator that checks the keywords passed to the client.
    :rtype: Callable
    """
    def decorate(method: _Func) -> _Func:
        parameters = signature(method).parameters

        @wraps(method)
        def validate(*args, **kwargs):
            unknown = kwargs.keys() - parameters.keys()
            if unknown:
                from ._backend.runtime_settings import validate_client_runtime_settings

                if "credential" in unknown:
                    raise TypeError(credential_error)
                unexpected = {name: value for name, value in kwargs.items() if name in unknown}
                reject_removed_options(unexpected)
                reject_unsupported_connection_options(unexpected, is_async=is_async)
                validate_client_runtime_settings(unexpected)
                reject_unsupported_client_arguments(unexpected)
                raise TypeError(f"CosmosClient() got an unexpected keyword argument {sorted(unknown)[0]!r}")
            result = method(*args, **kwargs)
            # The factory passes defaults to __init__; only its outer arguments were supplied by the app.
            client = args[0] if method.__name__ == "__init__" else result
            connection = getattr(client, "client_connection", None)
            if connection is not None:
                connection.diagnostic_settings = _client_configuration(kwargs)
            return result

        return validate  # type: ignore[return-value]
    return decorate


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
    if "logging_enable" in kwargs:
        raise TypeError(
            "logging_enable is not supported on CosmosClient. Set the log level on azure.cosmos.diagnostics "
            "or your custom logger. For response headers, call get_response_headers()."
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
    if policy is not None and hasattr(policy, "RetryNonIdempotentWrites"):
        raise TypeError(
            "connection_policy.RetryNonIdempotentWrites is not supported; omit this field. "
            "The SDK chooses which write failures to retry."
        )
    if policy is not None and hasattr(policy, "ConnectionRetryConfiguration"):
        raise TypeError(
            "connection_policy.ConnectionRetryConfiguration is not supported by this SDK; "
            "omit this field. The SDK retries failed connections itself."
        )
    if "retry_fixed_interval" in kwargs or (
        policy is not None and hasattr(policy.RetryOptions, "FixedRetryIntervalInMilliseconds")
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
        if policy is not None and hasattr(policy, attribute):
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


def build_connection_policy(kwargs: dict[str, Any]) -> ConnectionPolicy:
    """Apply the resolved client settings to a private copy of the policy.

    :param kwargs: Resolved client settings. Policy options are removed from this dictionary.
    :type kwargs: dict[str, Any]
    :return: The client's copy of the connection policy.
    :rtype: ~azure.cosmos.documents.ConnectionPolicy
    """
    policy = copy_connection_policy(kwargs.pop("connection_policy", None))
    policy.ConnectionMode = kwargs.pop("connection_mode", policy.ConnectionMode)
    policy.PreferredLocations = copy(kwargs.pop("preferred_locations", policy.PreferredLocations))
    policy.ExcludedLocations = copy(kwargs.pop("excluded_locations", policy.ExcludedLocations))
    policy.ResponsePayloadOnWriteDisabled = kwargs.pop("no_response_on_write", policy.ResponsePayloadOnWriteDisabled)
    retry = policy.RetryOptions
    # pylint: disable=protected-access
    retry._max_retry_attempt_count = kwargs.pop("retry_throttle_total", retry.MaxRetryAttemptCount)
    retry._max_wait_time_in_seconds = kwargs.pop("throttle_retry_wait_threshold_seconds", retry.MaxWaitTimeInSeconds)
    return policy


def resolve_connection_policy_kwargs(kwargs: Mapping[str, Any]) -> dict[str, Any]:
    """Combine client keywords with supported ConnectionPolicy fields.

    Region keywords take precedence over policy values, even when set to None.
    Retry keywords treat None as unspecified. Only nondefault policy values
    are added to the result.

    :param kwargs: Client options, including an optional connection_policy.
    :type kwargs: Mapping[str, Any]
    :return: Copied options with supported policy values merged without mutating the input.
    :rtype: dict[str, Any]
    :raises TypeError: A policy, region, or retry setting has the wrong type, or a removed option is used.
    :raises ValueError: A region name is blank, the connection mode is unsupported, or a retry setting is out of range.
    """
    reject_removed_options(kwargs)
    resolved = dict(kwargs)
    stock = ConnectionPolicy()
    policy = kwargs.get("connection_policy")
    if policy is None:
        policy = stock
    elif not isinstance(policy, ConnectionPolicy):
        raise TypeError("connection_policy must be a ConnectionPolicy object or None.")

    mode = kwargs.get("connection_mode", policy.ConnectionMode)
    gateway = isinstance(mode, int) and not isinstance(mode, bool) and mode == ConnectionMode.Gateway
    if mode != "Gateway" and not gateway:
        raise ValueError("Only Gateway is supported for connection_mode.")

    for keyword, attribute in (
        ("preferred_locations", "PreferredLocations"),
        ("excluded_locations", "ExcludedLocations"),
    ):
        value = resolved.get(keyword, getattr(policy, attribute))
        validate_locations(value, keyword)
        if keyword not in resolved and value != getattr(stock, attribute):
            resolved[keyword] = value

    for keyword, attribute in (
        ("retry_throttle_total", "MaxRetryAttemptCount"),
        ("throttle_retry_wait_threshold_seconds", "MaxWaitTimeInSeconds"),
    ):
        value = resolved.get(keyword)
        setting = keyword
        if value is None:
            value = getattr(policy.RetryOptions, attribute)
            setting = f"connection_policy.RetryOptions.{attribute}"
        if value is None:
            continue
        if keyword == "retry_throttle_total":
            if isinstance(value, bool) or not isinstance(value, int):
                raise TypeError(f"{setting} must be an integer.")
            if not 0 <= value < 2**32:
                raise ValueError(f"{setting} must be between 0 and 4294967295.")
        else:
            validate_seconds(value, setting)
        if value != getattr(stock.RetryOptions, attribute):
            resolved[keyword] = value
    return resolved
