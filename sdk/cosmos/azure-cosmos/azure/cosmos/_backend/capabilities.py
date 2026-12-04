# The MIT License (MIT)
# Copyright (c) Microsoft Corporation. All rights reserved.
"""Validate operation arguments and routing support before sending requests."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping, Optional

from . import operations as ops
from .read_consistency import validate_read_consistency_strategy

_NOT_A_READ = object()

GET_OR_CREATE_DATABASE = "create_database_if_not_exists"
GET_OR_CREATE_CONTAINER = "create_container_if_not_exists"
REPLACE_THROUGHPUT = "replace_throughput"
REPLACE_DATABASE_THROUGHPUT = "replace_database_throughput"
GET_DATABASE_THROUGHPUT = "get_database_throughput"
GET_CONTAINER_THROUGHPUT = "get_container_throughput"


def reject_removed_options(kwargs: Mapping[str, Any]) -> None:
    """Reject removed options, including those in nested options and connection policies.

    :param kwargs: Operation keyword arguments, including nested option mappings.
    :type kwargs: typing.Mapping[str, typing.Any]
    """
    for options in (kwargs, kwargs.get("request_options"), kwargs.get("feed_options"), kwargs.get("options")):
        if not isinstance(options, Mapping):
            continue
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
        for name in (
            "ReadTimeout", "RecoveryReadTimeout", "DBAReadTimeout",
            "ProxyConfiguration", "SSLConfiguration", "DisableSSLVerification",
        ):
            if hasattr(policy, name):
                raise TypeError(f"connection_policy.{name} has been removed.")


def prepare_operation_kwargs(
    proxy: Any, kwargs: dict[str, Any], *, strategy: Any = None, headers: Any = None,
    inherit_timeout: bool = True, read_consistency_strategy: Any = _NOT_A_READ,
    item_options_supported: bool = True,
) -> None:
    """Validate operation options and apply the client timeout when inheritance is enabled.

    :param proxy: The client, database or container object that received the call.
    :type proxy: typing.Any
    :param kwargs: Operation keyword arguments validated and updated in place.
    :type kwargs: dict[str, typing.Any]
    :keyword strategy: Availability strategy to check.
    :paramtype strategy: typing.Any
    :keyword headers: Initial headers to check.
    :paramtype headers: typing.Any
    :keyword read_consistency_strategy: Optional override on a supported read; omitted on other operations.
    :paramtype read_consistency_strategy: str or None
    :keyword inherit_timeout: Whether to add the client's default timeout when the call did not set one.
    :paramtype inherit_timeout: bool
    :keyword item_options_supported: False for database, container and client calls, which reject
        retry_write and availability_strategy unless they are left unset.
    :paramtype item_options_supported: bool
    """
    reject_removed_options(kwargs)
    if not item_options_supported:
        remove_unset_item_options(kwargs)
    if read_consistency_strategy is _NOT_A_READ:
        for options in (kwargs, kwargs.get("request_options"), kwargs.get("feed_options"), kwargs.get("options")):
            if isinstance(options, Mapping) and "read_consistency_strategy" in options:
                raise TypeError("read_consistency_strategy is supported only on read operations.")
    elif read_consistency_strategy is not None:
        kwargs["read_consistency_strategy"] = read_consistency_strategy
    context = getattr(proxy, "_client_context", None)
    reject_unsupported_arguments(kwargs, strategy=strategy, headers=headers)
    if inherit_timeout and context is not None:
        context.defaults.apply_timeout(kwargs)


def remove_unset_item_options(kwargs: dict[str, Any]) -> None:
    """Check retry_write and availability_strategy on a call that is not an item operation.

    availability_strategy applies only to item reads and queries, and retry_write
    is not supported. On these calls, None (and False for availability_strategy)
    means "not set" and is removed; any other value raises TypeError. The caller's
    request_options and feed_options are copied, not changed.

    :param kwargs: Operation keyword arguments, updated in place.
    :type kwargs: dict[str, typing.Any]
    """
    def unset(name: str, value: Any) -> bool:
        if name == "retry_write":
            if value is not None:
                raise TypeError(
                    "retry_write is not supported; omit this option or pass None. "
                    "The SDK chooses which write failures to retry."
                )
            return True
        if name in ("availability_strategy", "availabilityStrategy"):
            if value is not None and value is not False:
                raise TypeError(
                    "availability_strategy applies only to item reads and queries; "
                    "omit this option or pass None or False."
                )
            return True
        return False

    for name in [name for name, value in kwargs.items() if unset(name, value)]:
        del kwargs[name]
    for container in ("request_options", "feed_options"):
        options = kwargs.get(container)
        if isinstance(options, Mapping):
            removed = [name for name, value in options.items() if unset(name, value)]
            if removed:
                kwargs[container] = {name: value for name, value in options.items() if name not in removed}


def reject_unsupported_arguments(
    kwargs: Mapping[str, Any], *, strategy: Any = None, headers: Any = None,
) -> None:
    """Reject unsupported request options and headers before client setup or execution.

    :param kwargs: Operation options, including nested request and feed options.
    :type kwargs: typing.Mapping[str, typing.Any]
    :keyword strategy: Availability strategy to check for unsupported threshold steps.
    :paramtype strategy: typing.Any
    :keyword headers: Initial overrides to check for unsupported trigger and consistency headers.
    :paramtype headers: typing.Any
    """
    from .._availability_strategy_config import THRESHOLD_STEPS_ERROR, reject_threshold_steps
    from .request_settings import reject_unsupported_header, reject_trigger_option

    reject_threshold_steps(strategy)
    for options in (
        kwargs, kwargs.get("request_options"), kwargs.get("feed_options"), {"initial_headers": headers},
    ):
        if not isinstance(options, Mapping):
            continue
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
            if name == "read_consistency_strategy":
                validate_read_consistency_strategy(value)
            if name in ("initial_headers", "initialHeaders", "headers") and isinstance(value, Mapping):
                for header in value:
                    if not isinstance(header, str):
                        raise TypeError("Request header names must be strings.")
                    reject_unsupported_header(header)


@dataclass(frozen=True)
class OpCapability:
    operations: frozenset[str]
    unsupported_message: Optional[str] = None
    unsupported_error_type: type[Exception] = NotImplementedError


CAPABILITIES: dict[str, OpCapability] = {
    ops.OP_EXECUTE_ITEM_BATCH: OpCapability(
        frozenset({ops.OP_EXECUTE_ITEM_BATCH}),
        unsupported_error_type=TypeError,
    ),
    GET_CONTAINER_THROUGHPUT: OpCapability(
        frozenset({ops.OP_GET_THROUGHPUT}),
        unsupported_error_type=TypeError,
        unsupported_message=(
            "The container throughput read does not support the supplied request options."
        ),
    ),
    GET_DATABASE_THROUGHPUT: OpCapability(
        frozenset({ops.OP_GET_THROUGHPUT}),
        unsupported_error_type=TypeError,
        unsupported_message=(
            "The database throughput read does not support the supplied request options."
        ),
    ),
    REPLACE_DATABASE_THROUGHPUT: OpCapability(
        frozenset({ops.OP_GET_THROUGHPUT, ops.OP_REPLACE_THROUGHPUT}),
        unsupported_error_type=TypeError,
        unsupported_message="The database throughput replacement does not support the supplied request options.",
    ),
    REPLACE_THROUGHPUT: OpCapability(
        frozenset({ops.OP_GET_THROUGHPUT, ops.OP_REPLACE_THROUGHPUT}),
        unsupported_error_type=TypeError,
        unsupported_message=(
            "The throughput replacement does not support the supplied request options."
        ),
    ),
    ops.OP_CREATE_DATABASE: OpCapability(
        frozenset({ops.OP_CREATE_DATABASE}),
    ),
    ops.OP_READ_DATABASE: OpCapability(
        frozenset({ops.OP_READ_DATABASE}),
        unsupported_error_type=TypeError,
        unsupported_message=(
            "DatabaseProxy.read() does not support the supplied request options."
        ),
    ),
    ops.OP_DELETE_DATABASE: OpCapability(
        frozenset({ops.OP_DELETE_DATABASE}),
        unsupported_error_type=TypeError,
        unsupported_message=(
            "delete_database() does not support the supplied request options."
        ),
    ),
    ops.OP_CREATE_CONTAINER: OpCapability(
        frozenset({ops.OP_CREATE_CONTAINER}),
        unsupported_error_type=TypeError,
        unsupported_message=(
            "create_container() does not support the supplied request options."
        ),
    ),
    ops.OP_READ_CONTAINER: OpCapability(
        frozenset({ops.OP_READ_CONTAINER}),
        unsupported_error_type=TypeError,
        unsupported_message=(
            "ContainerProxy.read() does not support the supplied request options."
        ),
    ),
    ops.OP_DELETE_CONTAINER: OpCapability(
        frozenset({ops.OP_DELETE_CONTAINER}),
        unsupported_error_type=TypeError,
        unsupported_message=(
            "delete_container() does not support the supplied request options."
        ),
    ),
    ops.OP_REPLACE_CONTAINER: OpCapability(
        frozenset({ops.OP_REPLACE_CONTAINER}),
        unsupported_error_type=TypeError,
        unsupported_message=(
            "replace_container() does not support the supplied request options."
        ),
    ),
    ops.OP_CREATE_ITEM: OpCapability(
        frozenset({ops.OP_CREATE_ITEM}),
    ),
    ops.OP_READ_ITEM: OpCapability(
        frozenset({ops.OP_READ_ITEM}),
    ),
    ops.OP_READ_ITEMS: OpCapability(
        frozenset({ops.OP_READ_ITEMS}),
    ),
    ops.OP_READ_ALL_ITEMS: OpCapability(
        frozenset({ops.OP_READ_ALL_ITEMS}),
    ),
    ops.OP_UPSERT_ITEM: OpCapability(
        frozenset({ops.OP_UPSERT_ITEM}),
        unsupported_error_type=TypeError,
    ),
    ops.OP_REPLACE_ITEM: OpCapability(
        frozenset({ops.OP_REPLACE_ITEM}),
        unsupported_error_type=TypeError,
    ),
    ops.OP_DELETE_ITEM: OpCapability(
        frozenset({ops.OP_DELETE_ITEM}),
        unsupported_error_type=TypeError,
    ),
    ops.OP_DELETE_PARTITION: OpCapability(
        frozenset({ops.OP_DELETE_PARTITION}),
        unsupported_error_type=TypeError,
    ),
    ops.OP_PATCH_ITEM: OpCapability(
        frozenset({ops.OP_PATCH_ITEM}),
        unsupported_error_type=TypeError,
    ),
    ops.OP_LIST_DATABASES: OpCapability(
        frozenset({ops.OP_LIST_DATABASES}),
        unsupported_message=(
            "list_databases() does not support the supplied request options. "
            "Configure connection and HTTP-request limits through CosmosRuntime; "
            "a read inactivity timeout is not supported."
        ),
    ),
    ops.OP_QUERY_DATABASES: OpCapability(
        frozenset({ops.OP_QUERY_DATABASES}),
        unsupported_message=(
            "query_databases() does not support the supplied query mode or request options. "
            "Configure connection and HTTP-request limits through CosmosRuntime; "
            "a read inactivity timeout is not supported."
        ),
    ),
    ops.OP_LIST_CONTAINERS: OpCapability(
        frozenset({ops.OP_LIST_CONTAINERS}),
        unsupported_message=(
            "list_containers() does not support the supplied request options. "
            "Configure connection and HTTP-request limits through CosmosRuntime; "
            "a read inactivity timeout is not supported."
        ),
    ),
    ops.OP_QUERY_CONTAINERS: OpCapability(
        frozenset({ops.OP_QUERY_CONTAINERS}),
        unsupported_message=(
            "query_containers() does not support the supplied query mode or request options. "
            "Configure connection and HTTP-request limits through CosmosRuntime; "
            "a read inactivity timeout is not supported."
        ),
    ),
    ops.OP_QUERY_ITEMS_CHANGE_FEED: OpCapability(
        frozenset({ops.OP_QUERY_ITEMS_CHANGE_FEED}),
    ),
    ops.OP_GET_THROUGHPUT: OpCapability(
        frozenset({ops.OP_GET_THROUGHPUT}),
    ),
    ops.OP_READ_FEED_RANGES: OpCapability(
        frozenset({ops.OP_READ_FEED_RANGES}),
        unsupported_error_type=TypeError,
        unsupported_message=(
            "read_feed_ranges() supports only force_refresh and timeout for this range lookup."
        ),
    ),
    ops.OP_FEED_RANGE_FROM_PARTITION_KEY: OpCapability(
        frozenset({ops.OP_FEED_RANGE_FROM_PARTITION_KEY}),
        unsupported_error_type=TypeError,
    ),
    ops.OP_IS_FEED_RANGE_SUBSET: OpCapability(
        frozenset({ops.OP_IS_FEED_RANGE_SUBSET}),
    ),
    ops.OP_QUERY_ITEMS: OpCapability(
        frozenset({ops.OP_QUERY_ITEMS}),
        unsupported_error_type=TypeError,
    ),
    GET_OR_CREATE_DATABASE: OpCapability(
        frozenset({ops.OP_CREATE_DATABASE, ops.OP_READ_DATABASE}),
        unsupported_message=(
            "create_database_if_not_exists() does not support the supplied request options."
        ),
    ),
    GET_OR_CREATE_CONTAINER: OpCapability(
        frozenset({ops.OP_CREATE_CONTAINER, ops.OP_READ_CONTAINER}),
        unsupported_error_type=TypeError,
        unsupported_message=(
            "create_container_if_not_exists() requires request options supported by both the read and create steps."
        ),
    ),
}


@dataclass(frozen=True)
class OperationRouting:
    """Validate a Rust operation's support, not a service region or replica.

    ``capability`` can name a multi-step call whose rules differ from those of
    one step. For example, get-or-create must support both reading and creating.
    """

    op: str
    supported: bool = True
    capability: Optional[str] = None
    unsupported_message: Optional[str] = None

    @property
    def policy(self) -> OpCapability:
        key = self.capability or self.op
        policy = CAPABILITIES.get(key)
        if policy is None or self.op not in policy.operations:
            raise NotImplementedError(
                f"The SDK does not support this operation: {self.op!r}."
            )
        return policy

    def raise_if_unsupported(self) -> None:
        """Raise if this operation does not support the options in this request."""
        policy = self.policy
        if self.supported:
            return
        raise policy.unsupported_error_type(
            self.unsupported_message
            or policy.unsupported_message
            or f"{self.capability or self.op} does not support the supplied request options."
        )
