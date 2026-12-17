# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Explicit configuration retained for on-demand diagnostics."""

from __future__ import annotations

from collections.abc import Sequence
from itertools import islice
from math import isfinite
from typing import Any, Mapping, NamedTuple, Optional

from azure.core import MatchConditions

from ._backend.read_consistency import _STRATEGIES
from .documents import ConnectionPolicy


# Never copy an options mapping: it can contain credentials, headers, tokens and customer data.
_SCALARS = frozenset({
    "connection_timeout", "data_http_request_timeout", "metadata_http_request_timeout",
    "idle_connection_timeout", "max_idle_connections_per_endpoint", "proxy_allowed",
    "timeout", "throughput_bucket", "retry_throttle_total", "throttle_retry_wait_threshold_seconds",
    "no_response_on_write", "enable_compact_utf8_item_writes",
    "analytical_storage_ttl", "default_ttl", "disable_ru_per_minute_usage", "enable_automatic_id_generation",
    "enable_cross_partition_query", "enable_scan_in_query", "force_refresh", "indexing_directive",
    "is_start_from_beginning", "max_integrated_cache_staleness_in_ms", "max_item_count", "no_response",
    "offer_enable_ru_per_minute_throughput", "offer_throughput", "populate_index_metrics",
    "populate_partition_key_range_statistics", "populate_query_advice", "populate_query_metrics",
    "populate_quota_info", "return_properties", "continuation_token_limit", "throughput",
    "InferenceRequestTimeout", "MaxRetryAttemptCount", "MaxWaitTimeInSeconds",
    "return_documents", "top_k", "batch_size", "sort",
})
_CHOICES = {
    "priority": ("High", "Low"),
    "read_consistency_strategy": _STRATEGIES,
    "utf8_decoding_mode": ("Strict", "Lossy"),
    "timeout_scope": ("page", "operation"),
    "mode": ("LatestVersion", "AllVersionsAndDeletes"),
    "full_text_score_scope": ("Local", "Global"),
    "connection_mode": ("Gateway", 0),
    "document_type": ("string", "json"),
}
_REGION_OPTIONS = ("preferred_locations", "excluded_locations", "PreferredLocations", "ExcludedLocations")


class _Settings(NamedTuple):
    entries: tuple[tuple[str, Any], ...]

    @classmethod
    def freeze(cls, values: Mapping[str, Any]) -> _Settings:
        return cls(tuple((k, cls.freeze(v) if isinstance(v, dict) else v) for k, v in values.items()))

    def render(self) -> dict[str, Any]:
        return {k: v.render() if isinstance(v, _Settings) else v for k, v in self.entries}

    def for_operation(self, operation: str) -> dict[str, Any]:
        sections = self.render()
        client = sections.get("client_settings", {})
        policy = client.get("connection_policy", {})
        if operation == "semantic_rerank":
            sections.pop("runtime_settings", None)
            client = {}
            policy = {k: v for k, v in policy.items() if k == "InferenceRequestTimeout"}
        else:
            policy.pop("InferenceRequestTimeout", None)
        if policy:
            client["connection_policy"] = policy
        else:
            client.pop("connection_policy", None)
        if client:
            sections["client_settings"] = client
        else:
            sections.pop("client_settings", None)
        return sections


def _safe_scalar(name: str, value: Any) -> bool:
    # Only retain plain built-ins, not customer subclasses with arbitrary state or callbacks.
    # pylint: disable=unidiomatic-typecheck
    if name in _CHOICES:
        return type(value) in (str, int) and value in _CHOICES[name]
    if name not in _SCALARS:
        return False
    return (type(value) is bool or (type(value) is int and value.bit_length() <= 64)
            or (type(value) is float and isfinite(value)))


def _setting(name: str, value: Any) -> Any:
    # pylint: disable=unidiomatic-typecheck
    if _safe_scalar(name, value):
        return value
    if name == "availability_strategy":
        return _availability(value)
    if name == "match_condition" and isinstance(value, MatchConditions):
        return value.name
    if name == "options" and type(value) is dict:
        names = ("return_documents", "top_k", "batch_size", "sort", "document_type")
        return _explicit_settings({k: value[k] for k in names if k in value})
    return None


def _availability(value: Any) -> Any:
    # pylint: disable=unidiomatic-typecheck
    if type(value) is bool:
        return value
    if type(value) is dict:
        threshold = value.get("threshold_ms")
        if type(threshold) is int and 0 < threshold < 2**64:
            return {"threshold_ms": threshold}
        if not value:
            return {}
    return None


def _region_setting(name: str, value: Sequence[str]) -> dict[str, Any]:
    regions = tuple(islice(value, 17))
    # Retain plain strings only, never a customer-defined sequence or string subclass.
    # pylint: disable=unidiomatic-typecheck
    if not all(type(r) is str and len(r) <= 64 and r.replace(" ", "").replace("-", "").isalnum()
               for r in regions[:16]):
        return {}
    if len(regions) > 16:
        return {name: regions[:16], name + "_truncated": True}
    return {name: regions}


def _explicit_settings(options: Mapping[str, Any]) -> Optional[dict[str, Any]]:
    result = None
    for key, value in options.items():
        safe = _setting(key, value)
        if safe is not None or (value is None and key in _REGION_OPTIONS):
            if result is None:
                result = {}
            result[key] = safe
    return result


def _policy_settings(policy: ConnectionPolicy) -> dict[str, Any]:
    # Legacy policy objects initialize every field, unlike the client's explicit keywords.
    defaults = ConnectionPolicy()
    settings = _region_settings({
        key: getattr(policy, key) for key in ("PreferredLocations", "ExcludedLocations")
        if getattr(policy, key) != getattr(defaults, key)
    })
    if policy.InferenceRequestTimeout != defaults.InferenceRequestTimeout:
        settings.update(_explicit_settings({"InferenceRequestTimeout": policy.InferenceRequestTimeout}) or {})
    retry = _explicit_settings({
        key: getattr(policy.RetryOptions, key) for key in ("MaxRetryAttemptCount", "MaxWaitTimeInSeconds")
        if getattr(policy.RetryOptions, key) != getattr(defaults.RetryOptions, key)
    })
    if retry:
        settings["RetryOptions"] = retry
    return settings


def _region_settings(options: Mapping[str, Any]) -> dict[str, Any]:
    settings: dict[str, Any] = {}
    for name in _REGION_OPTIONS:
        if name not in options:
            continue
        value = options[name]
        if isinstance(value, Sequence) and not isinstance(value, (str, bytes)):
            settings.update(_region_setting(name, value))
    return settings


def _client_configuration(options: Mapping[str, Any]) -> _Settings:
    result: dict[str, Any] = {}
    runtime = options.get("runtime")
    if runtime is not None:
        pool = _explicit_settings(vars(runtime.connection_pool))
        if pool:
            result["runtime_settings"] = pool
    client = _explicit_settings(options) or {}
    client.update(_region_settings(options))
    policy = options.get("connection_policy")
    if policy is not None:
        nested = _policy_settings(policy)
        if nested:
            client["connection_policy"] = nested
    if client:
        result["client_settings"] = client
    return _Settings.freeze(result)
