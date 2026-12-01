# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for
# license information.
# -------------------------------------------------------------------------
"""Validate client settings and create an adapter without acquiring a driver.

Tests can select a backend explicitly or through COSMOS_BACKEND. An explicit selection takes
precedence; a blank selection uses the default.
"""
from __future__ import annotations

import os
from typing import Any, Callable, Mapping, Optional, Sequence, TypeVar, Union

from .cosmos_backend import CosmosBackend
from .client_config import build_client_config
from .constants import (
    BACKEND_ENV_VAR,
    BACKEND_NAME_RUST,
    DEFAULT_BACKEND_NAME,
    VALID_BACKEND_NAMES,
)
from .credentials import resolve_credential
from .legacy import LEGACY_BACKEND
from .binding_adapter import BindingAdapter
from ..runtime import CosmosRuntime

_BackendT = TypeVar("_BackendT")
_LegacyBackendT = TypeVar("_LegacyBackendT")

def resolve_backend_name(explicit: Optional[str]) -> str:
    """Resolve the test-only backend selection, using the environment only for None.

    Ignore case and surrounding whitespace. Blank selects the default; unknown names and
    non-string values raise ValueError.

    :param explicit: Private backend selection, or None to consult the environment.
    :type explicit: str or None
    :return: Validated, normalized backend name.
    :rtype: str
    """
    raw = explicit if explicit is not None else os.environ.get(BACKEND_ENV_VAR)
    if raw is not None and not isinstance(raw, str):
        # Reject a non-string argument before strip() raises an unrelated error.
        raise ValueError(
            "Invalid backend {!r}. Expected one of {} as a string. "
            "Set the constructor kwarg _backend=, or the {} environment variable.".format(
                raw, VALID_BACKEND_NAMES, BACKEND_ENV_VAR
            )
        )
    choice = raw.strip().lower() if raw is not None else ""
    if not choice:
        return DEFAULT_BACKEND_NAME
    if choice not in VALID_BACKEND_NAMES:
        raise ValueError(
            "Invalid backend {!r}. Expected one of {}. "
            "Set the constructor kwarg _backend=, or the {} environment variable.".format(
                raw, VALID_BACKEND_NAMES, BACKEND_ENV_VAR
            )
        )
    return choice


def _make_backend(
    explicit: Optional[str],
    *,
    rust_backend_type: Callable[..., _BackendT],
    legacy_backend: _LegacyBackendT,
    allow_async_credential: bool = False,
    url: Optional[str] = None,
    credential: Any = None,
    runtime: Optional[CosmosRuntime] = None,
    operation_timeout: Optional[float] = None,
    preferred_locations: Optional[Sequence[str]] = None,
    excluded_locations: Optional[Sequence[str]] = None,
    throttling_max_retry_count: Optional[int] = None,
    throttling_max_retry_wait_time_seconds: Optional[float] = None,
    availability_strategy: Any = None,
    user_agent_suffix: Optional[str] = None,
    consistency_level: Optional[str] = None,
    utf8_decoding_mode: Optional[str] = None,
    fault_injection_rules: Any = None,
    headers: Optional[Mapping[str, str]] = None,
) -> Union[_BackendT, _LegacyBackendT]:
    """Create the selected adapter without acquiring a driver or binding a credential to an event
    loop.

    The native backend requires a nonempty endpoint; it checks URL syntax during driver
    acquisition.

    :param explicit: Private backend selection, or None to consult the environment.
    :type explicit: str or None
    :keyword rust_backend_type: Constructor for the sync or async adapter.
    :paramtype rust_backend_type: typing.Callable
    :keyword legacy_backend: Test-only original implementation, returned when tests select it.
    :paramtype legacy_backend: typing.Any
    :keyword allow_async_credential: Whether the selected adapter supports asynchronous credentials.
    :paramtype allow_async_credential: bool
    :keyword url: Account endpoint URL.
    :paramtype url: str or None
    :keyword credential: Account key, master-key mapping, or token credential.
    :paramtype credential: typing.Any
    :keyword runtime: Explicit runtime, or None to use the default when the driver handle is created.
    :paramtype runtime: ~azure.cosmos.runtime.CosmosRuntime or None
    :keyword operation_timeout: Default time limit in seconds for each operation, or None.
    :paramtype operation_timeout: float or None
    :keyword preferred_locations: Ordered preferred region names, or None.
    :paramtype preferred_locations: typing.Sequence[str] or None
    :keyword excluded_locations: Region names to exclude, or None.
    :paramtype excluded_locations: typing.Sequence[str] or None
    :keyword throttling_max_retry_count: Maximum throttle retries, or None for the default.
    :paramtype throttling_max_retry_count: int or None
    :keyword throttling_max_retry_wait_time_seconds: Threshold in seconds for total wait time across HTTP 429 retries,
        or None to leave it unset. The SDK may wait longer for one final retry.
    :paramtype throttling_max_retry_wait_time_seconds: float or None
    :keyword availability_strategy: Cross-region hedging configuration or enablement flag.
    :paramtype availability_strategy: typing.Any
    :keyword user_agent_suffix: Optional application label appended to the User-Agent.
    :paramtype user_agent_suffix: str or None
    :keyword consistency_level: Requested Python consistency name, or None for the account default.
    :paramtype consistency_level: str or None
    :keyword utf8_decoding_mode: Strict or Lossy response decoding, or None for the default.
    :paramtype utf8_decoding_mode: str or None
    :keyword fault_injection_rules: Internal test-only fault rule mappings, or None.
    :paramtype fault_injection_rules: typing.Any
    :keyword headers: Default application request headers, or None.
    :paramtype headers: typing.Mapping[str, str] or None
    :return: The new adapter, or the test-only original implementation.
    :rtype: typing.Any
    """
    name = resolve_backend_name(explicit)
    if name == BACKEND_NAME_RUST:
        if not url:
            raise ValueError("The account endpoint URL must not be empty.")
        # The async adapter links an async credential to its event loop on first use.
        master_key, token_credential = resolve_credential(credential, allow_async=allow_async_credential)
        return rust_backend_type(
            endpoint=url,
            master_key=master_key,
            token_credential=token_credential,
            runtime=runtime,
            client_config=build_client_config(
                preferred_locations,
                excluded_locations=excluded_locations,
                throttling_max_retry_count=throttling_max_retry_count,
                throttling_max_retry_wait_time_seconds=throttling_max_retry_wait_time_seconds,
                availability_strategy=availability_strategy,
                user_agent_suffix=user_agent_suffix,
                consistency_level=consistency_level,
                utf8_decoding_mode=utf8_decoding_mode,
                fault_injection_rules=fault_injection_rules,
                headers=headers,
                operation_timeout_seconds=operation_timeout,
            ),
        )
    if runtime is not None:
        raise ValueError("runtime is supported only by the Rust backend.")
    if utf8_decoding_mode is not None:
        raise ValueError("utf8_decoding_mode is supported only by the Rust backend.")
    return legacy_backend


def make_backend(
    explicit: Optional[str],
    *,
    url: Optional[str] = None,
    credential: Any = None,
    runtime: Optional[CosmosRuntime] = None,
    operation_timeout: Optional[float] = None,
    preferred_locations: Optional[Sequence[str]] = None,
    excluded_locations: Optional[Sequence[str]] = None,
    throttling_max_retry_count: Optional[int] = None,
    throttling_max_retry_wait_time_seconds: Optional[float] = None,
    availability_strategy: Any = None,
    user_agent_suffix: Optional[str] = None,
    consistency_level: Optional[str] = None,
    utf8_decoding_mode: Optional[str] = None,
    fault_injection_rules: Any = None,
    headers: Optional[Mapping[str, str]] = None,
) -> CosmosBackend:
    """Create the sync client's adapter.

    :param explicit: Private backend selection, or None to consult the environment.
    :type explicit: str or None
    :keyword url: Account endpoint URL.
    :paramtype url: str or None
    :keyword credential: Account key, master-key mapping, or synchronous token credential.
    :paramtype credential: typing.Any
    :keyword runtime: Explicit runtime, or None to use the default when the driver handle is created.
    :paramtype runtime: ~azure.cosmos.runtime.CosmosRuntime or None
    :keyword operation_timeout: Default time limit in seconds for each operation, or None.
    :paramtype operation_timeout: float or None
    :keyword preferred_locations: Ordered preferred region names, or None.
    :paramtype preferred_locations: typing.Sequence[str] or None
    :keyword excluded_locations: Region names to exclude, or None.
    :paramtype excluded_locations: typing.Sequence[str] or None
    :keyword throttling_max_retry_count: Maximum throttle retries, or None for the default.
    :paramtype throttling_max_retry_count: int or None
    :keyword throttling_max_retry_wait_time_seconds: Threshold in seconds for total wait time across HTTP 429 retries,
        or None to leave it unset. The SDK may wait longer for one final retry.
    :paramtype throttling_max_retry_wait_time_seconds: float or None
    :keyword availability_strategy: Cross-region hedging configuration or enablement flag.
    :paramtype availability_strategy: typing.Any
    :keyword user_agent_suffix: Optional application label appended to the User-Agent.
    :paramtype user_agent_suffix: str or None
    :keyword consistency_level: Requested Python consistency name, or None for the account default.
    :paramtype consistency_level: str or None
    :keyword utf8_decoding_mode: Strict or Lossy response decoding, or None for the default.
    :paramtype utf8_decoding_mode: str or None
    :keyword fault_injection_rules: Internal test-only fault rule mappings, or None.
    :paramtype fault_injection_rules: typing.Any
    :keyword headers: Default application request headers, or None.
    :paramtype headers: typing.Mapping[str, str] or None
    :return: The sync adapter; no driver handle is created yet.
    :rtype: ~azure.cosmos._backend.cosmos_backend.CosmosBackend
    """
    return _make_backend(
        explicit,
        rust_backend_type=BindingAdapter,
        legacy_backend=LEGACY_BACKEND,
        url=url,
        credential=credential,
        runtime=runtime,
        operation_timeout=operation_timeout,
        preferred_locations=preferred_locations,
        excluded_locations=excluded_locations,
        throttling_max_retry_count=throttling_max_retry_count,
        throttling_max_retry_wait_time_seconds=throttling_max_retry_wait_time_seconds,
        availability_strategy=availability_strategy,
        user_agent_suffix=user_agent_suffix,
        consistency_level=consistency_level,
        utf8_decoding_mode=utf8_decoding_mode,
        fault_injection_rules=fault_injection_rules,
        headers=headers,
    )
