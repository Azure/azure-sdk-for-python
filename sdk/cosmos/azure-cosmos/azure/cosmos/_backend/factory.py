# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for
# license information.
# -------------------------------------------------------------------------
"""Validate client settings and create the Rust adapter without acquiring a driver."""
from __future__ import annotations

from typing import Any, Callable, Mapping, Optional, Sequence, TypeVar

from .client_config import build_client_config
from .credentials import resolve_credential
from .binding_adapter import BindingAdapter
from ..runtime import CosmosRuntime

_BackendT = TypeVar("_BackendT")


def _make_backend(
    *,
    rust_backend_type: Callable[..., _BackendT],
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
    read_consistency_strategy: Optional[str] = None,
    utf8_decoding_mode: Optional[str] = None,
    fault_injection_rules: Any = None,
    headers: Optional[Mapping[str, str]] = None,
) -> _BackendT:
    """Create the Rust adapter without acquiring a driver or binding a credential to an event
    loop.

    The endpoint must not be empty. The driver checks the URL format when it is first
    created.

    :keyword rust_backend_type: Constructor for the sync or async adapter.
    :paramtype rust_backend_type: typing.Callable
    :keyword allow_async_credential: Whether the adapter accepts asynchronous credentials.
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
    :keyword read_consistency_strategy: Default strategy for reads, or None to leave it unset.
    :paramtype read_consistency_strategy: str or None
    :keyword utf8_decoding_mode: Strict or Lossy response decoding, or None for the default.
    :paramtype utf8_decoding_mode: str or None
    :keyword fault_injection_rules: Internal test-only fault rule mappings, or None.
    :paramtype fault_injection_rules: typing.Any
    :keyword headers: Default application request headers, or None.
    :paramtype headers: typing.Mapping[str, str] or None
    :return: The new Rust adapter.
    :rtype: typing.Any
    """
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
            read_consistency_strategy=read_consistency_strategy,
            utf8_decoding_mode=utf8_decoding_mode,
            fault_injection_rules=fault_injection_rules,
            headers=headers,
            operation_timeout_seconds=operation_timeout,
        ),
    )


def make_backend(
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
    read_consistency_strategy: Optional[str] = None,
    utf8_decoding_mode: Optional[str] = None,
    fault_injection_rules: Any = None,
    headers: Optional[Mapping[str, str]] = None,
) -> BindingAdapter:
    """Create the sync client's adapter.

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
    :keyword read_consistency_strategy: Default strategy for reads, or None to leave it unset.
    :paramtype read_consistency_strategy: str or None
    :keyword utf8_decoding_mode: Strict or Lossy response decoding, or None for the default.
    :paramtype utf8_decoding_mode: str or None
    :keyword fault_injection_rules: Internal test-only fault rule mappings, or None.
    :paramtype fault_injection_rules: typing.Any
    :keyword headers: Default application request headers, or None.
    :paramtype headers: typing.Mapping[str, str] or None
    :return: The sync adapter; no driver handle is created yet.
    :rtype: ~azure.cosmos._backend.binding_adapter.BindingAdapter
    """
    return _make_backend(
        rust_backend_type=BindingAdapter,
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
        read_consistency_strategy=read_consistency_strategy,
        utf8_decoding_mode=utf8_decoding_mode,
        fault_injection_rules=fault_injection_rules,
        headers=headers,
    )
