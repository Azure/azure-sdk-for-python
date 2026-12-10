# The MIT License (MIT)
# Copyright (c) Microsoft Corporation. All rights reserved.
# This file only lists signatures for type checkers and editors; Python never runs it.
# pylint: disable=unused-argument
"""Type declarations for the native Cosmos DB extension.

Keep these signatures in sync with the extension. Prepared requests carry the requested timeout;
the timeout_seconds keyword supplies only the remaining operation budget. Asynchronous operations
return awaitables.
"""

from typing import Any, Awaitable
from ._backend.contracts import PreparedRequest
from .runtime import ConnectionPoolOptions

def _validate_runtime_configuration(config: Any = None) -> None:
    """Validate client settings without starting a runtime.

    :param config: Client configuration to check, or None.
    :type config: Any
    :raises ValueError: connection_timeout_seconds, read_timeout_seconds or proxy_allowed
        is set, or fault_injection_rules is not empty in a build without test probes.
    """
    ...

def _runtime_configuration() -> tuple[float, float, float] | None:
    """Inspect the default runtime for tests without initializing it.

    Return connection, data-request and metadata-request timeouts in seconds,
    or None if the default runtime has not been initialized.
    """
    ...

class _CosmosRuntime:
    """A runtime with a process-unique ID.

    The timeouts tuple gives connect, data-request, and metadata-request timeouts in seconds.
    """

    @property
    def id(self) -> int: ...
    @property
    def timeouts(self) -> tuple[float, float, float]: ...

class _DriverHandle:
    """An owning handle to an account driver.

    Releasing the acquisition does not invalidate references already using the handle.
    """

class _AsyncOperationProbe:
    """Test-only probe for the lifecycle of an asynchronous item read.

    A test-probes build accepts the probe via _debug_lifecycle. Its status is created, scheduled,
    running, completed, or dropped.
    """

    def __init__(self) -> None: ...
    @property
    def status(self) -> str: ...

def acquire_driver_handle(
    endpoint: str, master_key: str | None = None, config: Any = None,
    credential: Any = None, runtime: _CosmosRuntime | None = None,
) -> _DriverHandle:
    """Acquire a handle to the driver shared by matching endpoint, credentials, settings, and runtime.

    :param str endpoint: Account endpoint URL.
    :param master_key: Account key. Give exactly one of master_key and credential.
    :type master_key: str or None
    :param config: Client settings.
    :type config: Any
    :param credential: Token credential. Give exactly one of master_key and credential.
    :type credential: Any
    :param runtime: Runtime to use. None uses the shared default runtime.
    :type runtime: _CosmosRuntime or None
    :return: The driver handle.
    :rtype: _DriverHandle
    """
    ...

def release_driver_handle(driver_handle: _DriverHandle) -> None:
    """Release this acquisition at most once. In-flight operations keep their driver.

    :param driver_handle: Handle returned by acquire_driver_handle.
    :type driver_handle: _DriverHandle
    """
    ...

def execute_item_batch(
    driver_handle: _DriverHandle, prepared: PreparedRequest, *,
    timeout_seconds: float | None = None, include_attempts: bool = False,
) -> tuple[Any, ...]: ...

def execute_item_batch_async(
    driver_handle: _DriverHandle, prepared: PreparedRequest, *,
    timeout_seconds: float | None = None, include_attempts: bool = False,
) -> Awaitable[tuple[Any, ...]]: ...

def delete_all_items_by_partition_key(
    driver_handle: _DriverHandle, prepared: PreparedRequest, *,
    timeout_seconds: float | None = None, include_attempts: bool = False,
) -> tuple[Any, ...]: ...

def delete_all_items_by_partition_key_async(
    driver_handle: _DriverHandle, prepared: PreparedRequest, *,
    timeout_seconds: float | None = None, include_attempts: bool = False,
) -> Awaitable[tuple[Any, ...]]: ...

def _create_runtime(options: ConnectionPoolOptions | None = None) -> _CosmosRuntime: ...
def _create_runtime_async(options: ConnectionPoolOptions | None = None) -> Awaitable[_CosmosRuntime]: ...

class _ItemFeedCursor:
    """A cursor that retains feed progress between page fetches."""

    def __init__(self) -> None:
        """Create an empty feed cursor without acquiring a driver handle or fetching a page."""
        ...
    @property
    def has_more(self) -> bool:
        """Report whether the cursor's recorded progress indicates more results.

        A new cursor starts with False; that does not establish that the feed
        is empty before its first fetch.
        """
        ...
    @property
    def continuation_supported(self) -> bool:
        """Return False if the cursor has marked continuation tokens as unsupported.

        False does not mean iteration is finished. A new cursor starts with
        True, before a query plan has established whether a token is available.
        """
        ...
    @property
    def can_retry_setup(self) -> bool:
        """Return whether the cursor is idle and execution has not started.

        The caller must also check the error before retrying setup.
        """
        ...

def fetch_page_with_cursor(
    driver_handle: _DriverHandle, prepared: PreparedRequest, cursor: _ItemFeedCursor, *,
    timeout_seconds: float | None = None, include_attempts: bool = False,
) -> tuple[Any, ...]: ...
def fetch_page_with_cursor_async(
    driver_handle: _DriverHandle, prepared: PreparedRequest, cursor: _ItemFeedCursor, *,
    timeout_seconds: float | None = None, include_attempts: bool = False,
) -> Awaitable[tuple[Any, ...]]: ...

def get_container_metadata(
    driver_handle: _DriverHandle, container_link: str, *, timeout_seconds: float | None = None,
    include_attempts: bool = False,
) -> tuple[Any, ...]: ...
def get_container_metadata_async(
    driver_handle: _DriverHandle, container_link: str, *, timeout_seconds: float | None = None,
    include_attempts: bool = False,
) -> Awaitable[tuple[Any, ...]]: ...

# Test-probes builds also accept include_fault_diagnostics for these operations.
def create_item(
    driver_handle: _DriverHandle, prepared: PreparedRequest, *, timeout_seconds: float | None = None,
    include_attempts: bool = False,
) -> tuple[Any, ...]: ...
def create_item_async(
    driver_handle: _DriverHandle, prepared: PreparedRequest, *, timeout_seconds: float | None = None,
    include_attempts: bool = False,
) -> Awaitable[tuple[Any, ...]]: ...
def read_item(
    driver_handle: _DriverHandle, prepared: PreparedRequest, *, timeout_seconds: float | None = None,
    include_attempts: bool = False,
) -> tuple[Any, ...]: ...
def read_item_async(
    driver_handle: _DriverHandle, prepared: PreparedRequest, *, timeout_seconds: float | None = None,
    include_attempts: bool = False,
) -> Awaitable[tuple[Any, ...]]:
    """Read one item asynchronously. A test-probes build also accepts a lifecycle probe via
    _debug_lifecycle.

    :param driver_handle: Acquired driver used for the read.
    :type driver_handle: _DriverHandle
    :param prepared: Prepared item request containing identity, partition key and settings.
    :type prepared: ~azure.cosmos._backend.contracts.PreparedRequest
    :keyword timeout_seconds: Time left in the operation's time limit, in seconds, or None for no limit.
    :paramtype timeout_seconds: float or None
    :keyword bool include_attempts: Whether to include attempt details in the response diagnostics.
    """
    ...

# Test-probes builds also accept include_fault_diagnostics for upsert.
def upsert_item(
    driver_handle: _DriverHandle, prepared: PreparedRequest, *,
    timeout_seconds: float | None = None, include_attempts: bool = False,
) -> tuple[Any, ...]: ...
def upsert_item_async(
    driver_handle: _DriverHandle, prepared: PreparedRequest, *,
    timeout_seconds: float | None = None, include_attempts: bool = False,
) -> Awaitable[tuple[Any, ...]]: ...
# Remaining operations: (driver_handle, prepared, *, timeout_seconds, include_attempts).
def replace_item(
    driver_handle: _DriverHandle, prepared: PreparedRequest, *,
    timeout_seconds: float | None = None, include_attempts: bool = False,
) -> tuple[Any, ...]: ...
def replace_item_async(
    driver_handle: _DriverHandle, prepared: PreparedRequest, *,
    timeout_seconds: float | None = None, include_attempts: bool = False,
) -> Awaitable[tuple[Any, ...]]: ...
def patch_item(
    driver_handle: _DriverHandle, prepared: PreparedRequest, *,
    timeout_seconds: float | None = None, include_attempts: bool = False,
) -> tuple[Any, ...]: ...
def patch_item_async(
    driver_handle: _DriverHandle, prepared: PreparedRequest, *,
    timeout_seconds: float | None = None, include_attempts: bool = False,
) -> Awaitable[tuple[Any, ...]]: ...
def delete_item(
    driver_handle: _DriverHandle, prepared: PreparedRequest, *,
    timeout_seconds: float | None = None, include_attempts: bool = False,
) -> tuple[Any, ...]: ...
def delete_item_async(
    driver_handle: _DriverHandle, prepared: PreparedRequest, *,
    timeout_seconds: float | None = None, include_attempts: bool = False,
) -> Awaitable[tuple[Any, ...]]: ...
def read_feed_ranges(
    driver_handle: _DriverHandle, prepared: PreparedRequest, *,
    timeout_seconds: float | None = None, include_attempts: bool = False,
) -> tuple[Any, ...]: ...
def read_feed_ranges_async(
    driver_handle: _DriverHandle, prepared: PreparedRequest, *,
    timeout_seconds: float | None = None, include_attempts: bool = False,
) -> Awaitable[tuple[Any, ...]]: ...
def feed_range_from_partition_key(
    driver_handle: _DriverHandle, prepared: PreparedRequest, *,
    timeout_seconds: float | None = None, include_attempts: bool = False,
) -> tuple[Any, ...]: ...
def feed_range_from_partition_key_async(
    driver_handle: _DriverHandle, prepared: PreparedRequest, *,
    timeout_seconds: float | None = None, include_attempts: bool = False,
) -> Awaitable[tuple[Any, ...]]: ...
def is_feed_range_subset(
    driver_handle: _DriverHandle, prepared: PreparedRequest, *,
    timeout_seconds: float | None = None, include_attempts: bool = False,
) -> tuple[Any, ...]: ...
def is_feed_range_subset_async(
    driver_handle: _DriverHandle, prepared: PreparedRequest, *,
    timeout_seconds: float | None = None, include_attempts: bool = False,
) -> Awaitable[tuple[Any, ...]]: ...
def get_throughput(
    driver_handle: _DriverHandle, prepared: PreparedRequest, *,
    timeout_seconds: float | None = None, include_attempts: bool = False,
) -> tuple[Any, ...]: ...
def get_throughput_async(
    driver_handle: _DriverHandle, prepared: PreparedRequest, *,
    timeout_seconds: float | None = None, include_attempts: bool = False,
) -> Awaitable[tuple[Any, ...]]: ...
def replace_throughput(
    driver_handle: _DriverHandle, prepared: PreparedRequest, *,
    timeout_seconds: float | None = None, include_attempts: bool = False,
) -> tuple[Any, ...]: ...
def replace_throughput_async(
    driver_handle: _DriverHandle, prepared: PreparedRequest, *,
    timeout_seconds: float | None = None, include_attempts: bool = False,
) -> Awaitable[tuple[Any, ...]]: ...
def create_database(
    driver_handle: _DriverHandle, prepared: PreparedRequest, *,
    timeout_seconds: float | None = None, include_attempts: bool = False,
) -> tuple[Any, ...]: ...
def create_database_async(
    driver_handle: _DriverHandle, prepared: PreparedRequest, *,
    timeout_seconds: float | None = None, include_attempts: bool = False,
) -> Awaitable[tuple[Any, ...]]: ...
def read_database(
    driver_handle: _DriverHandle, prepared: PreparedRequest, *,
    timeout_seconds: float | None = None, include_attempts: bool = False,
) -> tuple[Any, ...]: ...
def read_database_async(
    driver_handle: _DriverHandle, prepared: PreparedRequest, *,
    timeout_seconds: float | None = None, include_attempts: bool = False,
) -> Awaitable[tuple[Any, ...]]: ...
def delete_database(
    driver_handle: _DriverHandle, prepared: PreparedRequest, *,
    timeout_seconds: float | None = None, include_attempts: bool = False,
) -> tuple[Any, ...]: ...
def delete_database_async(
    driver_handle: _DriverHandle, prepared: PreparedRequest, *,
    timeout_seconds: float | None = None, include_attempts: bool = False,
) -> Awaitable[tuple[Any, ...]]: ...
def list_databases(
    driver_handle: _DriverHandle, prepared: PreparedRequest, *,
    timeout_seconds: float | None = None, include_attempts: bool = False,
) -> tuple[Any, ...]: ...
def list_databases_async(
    driver_handle: _DriverHandle, prepared: PreparedRequest, *,
    timeout_seconds: float | None = None, include_attempts: bool = False,
) -> Awaitable[tuple[Any, ...]]: ...
def query_databases(
    driver_handle: _DriverHandle, prepared: PreparedRequest, *,
    timeout_seconds: float | None = None, include_attempts: bool = False,
) -> tuple[Any, ...]: ...
def query_databases_async(
    driver_handle: _DriverHandle, prepared: PreparedRequest, *,
    timeout_seconds: float | None = None, include_attempts: bool = False,
) -> Awaitable[tuple[Any, ...]]: ...
def create_container(
    driver_handle: _DriverHandle, prepared: PreparedRequest, *,
    timeout_seconds: float | None = None, include_attempts: bool = False,
) -> tuple[Any, ...]: ...
def create_container_async(
    driver_handle: _DriverHandle, prepared: PreparedRequest, *,
    timeout_seconds: float | None = None, include_attempts: bool = False,
) -> Awaitable[tuple[Any, ...]]: ...
def read_container(
    driver_handle: _DriverHandle, prepared: PreparedRequest, *,
    timeout_seconds: float | None = None, include_attempts: bool = False,
) -> tuple[Any, ...]: ...
def read_container_async(
    driver_handle: _DriverHandle, prepared: PreparedRequest, *,
    timeout_seconds: float | None = None, include_attempts: bool = False,
) -> Awaitable[tuple[Any, ...]]: ...
def replace_container(
    driver_handle: _DriverHandle, prepared: PreparedRequest, *,
    timeout_seconds: float | None = None, include_attempts: bool = False,
) -> tuple[Any, ...]: ...
def replace_container_async(
    driver_handle: _DriverHandle, prepared: PreparedRequest, *,
    timeout_seconds: float | None = None, include_attempts: bool = False,
) -> Awaitable[tuple[Any, ...]]: ...
def delete_container(
    driver_handle: _DriverHandle, prepared: PreparedRequest, *,
    timeout_seconds: float | None = None, include_attempts: bool = False,
) -> tuple[Any, ...]: ...
def delete_container_async(
    driver_handle: _DriverHandle, prepared: PreparedRequest, *,
    timeout_seconds: float | None = None, include_attempts: bool = False,
) -> Awaitable[tuple[Any, ...]]: ...
def list_containers(
    driver_handle: _DriverHandle, prepared: PreparedRequest, *,
    timeout_seconds: float | None = None, include_attempts: bool = False,
) -> tuple[Any, ...]: ...
def list_containers_async(
    driver_handle: _DriverHandle, prepared: PreparedRequest, *,
    timeout_seconds: float | None = None, include_attempts: bool = False,
) -> Awaitable[tuple[Any, ...]]: ...
def query_containers(
    driver_handle: _DriverHandle, prepared: PreparedRequest, *,
    timeout_seconds: float | None = None, include_attempts: bool = False,
) -> tuple[Any, ...]: ...
def query_containers_async(
    driver_handle: _DriverHandle, prepared: PreparedRequest, *,
    timeout_seconds: float | None = None, include_attempts: bool = False,
) -> Awaitable[tuple[Any, ...]]: ...

class _DriverTransportError(RuntimeError):
    """A transport failure with no HTTP response. The request may still have reached the service."""

class _DriverResponseError(RuntimeError):
    """A service error response from a container metadata lookup, with the response tuple in
    args[0].
    """

class _UnsupportedQueryFeatureError(RuntimeError):
    """A query feature the native extension cannot execute."""

# Request settings are available in every build.
def _request_settings_schema() -> dict[str, list[str]]: ...
# Test-build-only exports, absent unless built with test-probes.
def _debug_operation_count() -> int: ...
def _debug_attempt_count() -> int: ...
def _debug_retry_count() -> int: ...
def _debug_fault_injection_rule_hit_count(driver_handle: _DriverHandle, rule_id: str) -> int: ...
def _debug_set_fault_injection_rule_enabled(driver_handle: _DriverHandle, rule_id: str, enabled: bool) -> None: ...
def _debug_cached_account_regions(driver_handle: _DriverHandle) -> tuple[list[str], list[str]] | None: ...
def _create_in_memory_emulator_runtime(endpoint: str) -> _CosmosRuntime: ...

__python_commit__: str
__rust_driver_commit__: str
