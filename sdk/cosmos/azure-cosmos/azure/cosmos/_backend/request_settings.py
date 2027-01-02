# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Immutable settings for item, query, and resource requests.

Validate field types and ranges here; operation-specific checks belong to the caller.
"""
from __future__ import annotations

from dataclasses import dataclass, field, fields
import math
from typing import Any, ClassVar, Literal, NoReturn, Optional, Union
from .._availability_strategy_config import DEFAULT_THRESHOLD_MS
from .partition_key_input import BindingPartitionKey
from .read_consistency import validate_read_consistency_strategy


def validate_utf8_decoding_mode(value: Optional[str]) -> None:
    if value is not None:
        # Only an exact str is accepted; subclasses are rejected.
        if type(value) is not str:  # pylint: disable=unidiomatic-typecheck
            raise TypeError("utf8_decoding_mode must be a string or None.")
        if value not in ("Strict", "Lossy"):
            raise ValueError("utf8_decoding_mode must be 'Strict' or 'Lossy'.")


_TRIGGER_ERROR = "{} is not supported: triggers are excluded from this SDK."


def reject_unsupported_header(name: str, *, supports_read_consistency: bool = True) -> None:
    lowered = name.lower()
    if lowered in ("x-ms-documentdb-is-upsert", "x-ms-documentdb-isquery"):
        raise TypeError(f"{name} is not supported; the method determines the operation.")
    if lowered in ("x-ms-consistency-level", "x-ms-cosmos-read-consistency-strategy"):
        if not supports_read_consistency:
            raise TypeError(f"Omit {name}; this operation has no per-call replacement.")
        raise TypeError(f"{name} is not supported; use read_consistency_strategy instead.")
    if lowered == "x-ms-cosmos-intended-collection-rid":
        raise TypeError("x-ms-cosmos-intended-collection-rid is not supported.")
    if lowered in (
        "x-ms-documentdb-pre-trigger-include",
        "x-ms-documentdb-post-trigger-include",
        "x-ms-documentdb-pre-trigger-exclude",
        "x-ms-documentdb-post-trigger-exclude",
    ):
        raise TypeError(_TRIGGER_ERROR.format(name))


def reject_trigger_option(name: Any) -> None:
    if name in ("preTriggerInclude", "postTriggerInclude", "pre_trigger_include", "post_trigger_include"):
        raise TypeError(_TRIGGER_ERROR.format(name))


@dataclass(frozen=True)
class _ValidatedSettings:
    def _invalid_type(self, name: str) -> NoReturn:
        raise TypeError(f"{type(self).__name__}.{name} has an invalid value type")

    def _check_type(self, name: str, value: Any, expected: type, *, optional: bool = True) -> None:
        # Only the exact type is accepted, so bool is not taken as int and subclasses are rejected.
        # pylint: disable-next=unidiomatic-typecheck
        if (value is not None or not optional) and type(value) is not expected:
            self._invalid_type(name)

    def _check_strings(self, name: str, value: Any) -> None:
        if value is not None and (
            # Only exact str items are accepted; subclasses are rejected.
            # pylint: disable-next=unidiomatic-typecheck
            not isinstance(value, tuple) or any(type(item) is not str for item in value)
        ):
            self._invalid_type(name)

    def _check_number(self, name: str, value: Any) -> None:
        # Exact numeric types intentionally exclude bool and numeric subclasses.
        # pylint: disable-next=unidiomatic-typecheck
        if type(value) is not int and (type(value) is not float or not math.isfinite(value)):
            self._invalid_type(name)


_THRESHOLD_MS_ERROR = "threshold_ms must be a whole number of milliseconds from 1 to 2**64 - 1."


@dataclass(frozen=True)
class HedgingSettings(_ValidatedSettings):
    enabled: bool
    threshold_ms: Optional[int] = None

    @classmethod
    def from_strategy(cls, value: Any) -> HedgingSettings | None:
        if value is None:
            return None
        if isinstance(value, bool):
            return cls(value, DEFAULT_THRESHOLD_MS if value else None)
        if not isinstance(value, dict):
            raise TypeError("availability_strategy must be a bool or a dict with threshold_ms.")
        for key in value:
            if key != "threshold_ms":
                raise TypeError(f"availability_strategy does not support {key!r}; use threshold_ms only.")
        return cls(True, value.get("threshold_ms", DEFAULT_THRESHOLD_MS))

    def __post_init__(self) -> None:
        self._check_type("enabled", self.enabled, bool, optional=False)
        # Only an exact int is accepted, so True is not taken as 1 ms.
        # pylint: disable-next=unidiomatic-typecheck
        if self.threshold_ms is not None and type(self.threshold_ms) is not int:
            raise TypeError(_THRESHOLD_MS_ERROR)
        if self.enabled:
            if self.threshold_ms is None or not 0 < self.threshold_ms < 2**64:
                raise ValueError(_THRESHOLD_MS_ERROR)
        elif self.threshold_ms is not None:
            raise ValueError("Disabled hedging must not specify threshold_ms")


@dataclass(frozen=True)
class ItemSettings(_ValidatedSettings):
    if_match: Optional[str] = None
    if_none_match: Optional[str] = None
    indexing_directive: Optional[Union[int, str]] = None
    max_staleness_ms: Optional[int] = None

    def __post_init__(self) -> None:
        self._check_type("if_match", self.if_match, str)
        self._check_type("if_none_match", self.if_none_match, str)
        if self.indexing_directive is not None and type(self.indexing_directive) not in (int, str):
            self._invalid_type("indexing_directive")
        self._check_type("max_staleness_ms", self.max_staleness_ms, int)


@dataclass(frozen=True)
# azure.cosmos._rust reads these fields directly; do not rename them.
class QuerySettings(_ValidatedSettings):  # pylint: disable=too-many-instance-attributes
    max_item_count: Optional[int] = None
    continuation: Optional[str] = None
    is_query: Optional[bool] = None
    enable_cross_partition: Optional[bool] = None
    enable_scan: Optional[bool] = None
    populate_index_metrics: Optional[bool] = None
    populate_query_metrics: Optional[bool] = None
    populate_query_advice: Optional[bool] = None
    is_query_plan: Optional[bool] = None
    supported_features: Optional[str] = None
    version: Optional[str] = None
    continuation_limit_kb: Optional[int] = None
    max_buffered_query_window: Optional[int] = None
    full_text_score_scope: Optional[Literal["Local", "Global"]] = None
    query_plan_mode: Optional[Literal["LocalPreferred", "GatewayOnly"]] = None

    def __post_init__(self) -> None:
        self._check_type("max_item_count", self.max_item_count, int)
        self._check_type("continuation", self.continuation, str)
        self._check_type("is_query", self.is_query, bool)
        self._check_type("enable_cross_partition", self.enable_cross_partition, bool)
        self._check_type("enable_scan", self.enable_scan, bool)
        self._check_type("populate_index_metrics", self.populate_index_metrics, bool)
        self._check_type("populate_query_metrics", self.populate_query_metrics, bool)
        self._check_type("populate_query_advice", self.populate_query_advice, bool)
        self._check_type("is_query_plan", self.is_query_plan, bool)
        self._check_type("supported_features", self.supported_features, str)
        self._check_type("version", self.version, str)
        self._check_type("continuation_limit_kb", self.continuation_limit_kb, int)
        self._check_type("max_buffered_query_window", self.max_buffered_query_window, int)
        self._check_type("full_text_score_scope", self.full_text_score_scope, str)
        self._check_type("query_plan_mode", self.query_plan_mode, str)
        if self.full_text_score_scope is not None and self.full_text_score_scope not in ("Local", "Global"):
            self._invalid_type("full_text_score_scope")
        if self.max_buffered_query_window is not None and not 0 <= self.max_buffered_query_window < 2**64:
            raise ValueError("max_buffered_query_window must be a nonnegative u64")


@dataclass(frozen=True)
class ResourceSettings(_ValidatedSettings):
    container_rid: Optional[str] = None
    offer_throughput: Optional[int] = None
    autoscale_settings: Optional[str] = None
    offer_type: Optional[str] = None
    enable_ru_per_minute: Optional[bool] = None
    disable_ru_per_minute: Optional[bool] = None
    enable_script_logging: Optional[bool] = None
    populate_partition_statistics: Optional[bool] = None
    populate_quota_info: Optional[bool] = None
    content_type: Optional[str] = None

    def __post_init__(self) -> None:
        self._check_type("container_rid", self.container_rid, str)
        self._check_type("offer_throughput", self.offer_throughput, int)
        self._check_type("autoscale_settings", self.autoscale_settings, str)
        self._check_type("offer_type", self.offer_type, str)
        self._check_type("enable_ru_per_minute", self.enable_ru_per_minute, bool)
        self._check_type("disable_ru_per_minute", self.disable_ru_per_minute, bool)
        self._check_type("enable_script_logging", self.enable_script_logging, bool)
        self._check_type("populate_partition_statistics", self.populate_partition_statistics, bool)
        self._check_type("populate_quota_info", self.populate_quota_info, bool)
        self._check_type("content_type", self.content_type, str)


@dataclass(frozen=True)
# azure.cosmos._rust reads these fields directly; do not rename them.
class RequestSettings(_ValidatedSettings):  # pylint: disable=too-many-instance-attributes
    """Typed request settings with the requested timeout, not the time remaining."""

    protocol_version: ClassVar[int] = 4
    priority: Optional[Literal["High", "Low"]] = None
    throughput_bucket: Optional[int] = None
    activity_id: Optional[str] = None
    correlated_activity_id: Optional[str] = None
    session_token: Optional[str] = None
    session_capturing_disabled: Optional[bool] = None
    no_response: Optional[bool] = None
    excluded_locations: Optional[tuple[str, ...]] = None
    hedging: Optional[HedgingSettings] = None
    timeout_seconds: Optional[float] = None
    read_consistency_strategy: Optional[str] = None
    utf8_decoding_mode: Optional[Literal["Strict", "Lossy"]] = None
    item: ItemSettings = field(default_factory=ItemSettings)
    query: QuerySettings = field(default_factory=QuerySettings)
    resource: ResourceSettings = field(default_factory=ResourceSettings)

    def __post_init__(self) -> None:
        if self.priority is not None:
            # Only an exact str is accepted; subclasses are rejected.
            if type(self.priority) is not str:  # pylint: disable=unidiomatic-typecheck
                raise TypeError("priority must be a string or None.")
            if self.priority not in ("High", "Low"):
                raise ValueError("priority must be 'High' or 'Low'.")
        self._check_type("throughput_bucket", self.throughput_bucket, int)
        self._check_type("activity_id", self.activity_id, str)
        self._check_type("correlated_activity_id", self.correlated_activity_id, str)
        self._check_type("session_token", self.session_token, str)
        self._check_type("session_capturing_disabled", self.session_capturing_disabled, bool)
        self._check_type("no_response", self.no_response, bool)
        self._check_strings("excluded_locations", self.excluded_locations)
        if self.hedging is not None and not isinstance(self.hedging, HedgingSettings):
            self._invalid_type("hedging")
        if self.timeout_seconds is not None:
            self._check_number("timeout_seconds", self.timeout_seconds)
        validate_read_consistency_strategy(self.read_consistency_strategy)
        validate_utf8_decoding_mode(self.utf8_decoding_mode)
        if not isinstance(self.item, ItemSettings):
            self._invalid_type("item")
        if not isinstance(self.query, QuerySettings):
            self._invalid_type("query")
        if not isinstance(self.resource, ResourceSettings):
            self._invalid_type("resource")
        if self.timeout_seconds is not None and not 0 <= self.timeout_seconds < 2**64:
            raise ValueError("timeout_seconds must be finite, not negative and less than 2**64")
        if self.throughput_bucket is not None and not 0 <= self.throughput_bucket < 2**32:
            raise ValueError("throughput_bucket must be an unsigned 32-bit integer")


def _request_settings_schema() -> dict[str, tuple[str, ...]]:
    """Return the field names used to check compatibility with the compiled module.

    :return: Mapping from settings class names to ordered dataclass field names.
    :rtype: dict[str, tuple[str, ...]]
    """
    return {
        cls.__name__: tuple(member.name for member in fields(cls))
        for cls in (
            RequestSettings, ItemSettings, QuerySettings, ResourceSettings, HedgingSettings, BindingPartitionKey
        )
    }


def binding_settings_contract_error(extension: Any) -> Optional[str]:
    """Return an error message if the compiled module's settings fields are missing or don't match, otherwise None.

    :param extension: Compiled module to check.
    :type extension: typing.Any
    :return: Compatibility error message, or None if the schemas agree.
    :rtype: str or None
    """
    message = (
        "The installed azure-cosmos package could not verify support for request settings. "
        "Reinstall the package and try again."
    )
    exported = getattr(extension, "_request_settings_schema", None)
    if exported is None:
        return message
    actual = exported()
    expected = _request_settings_schema()
    if actual.keys() != expected.keys() or any(set(actual[name]) != set(fields) for name, fields in expected.items()):
        return message
    return None
