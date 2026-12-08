# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Type declarations for the operations in the compiled extension module."""

from typing import Any, Awaitable

from ._backend._item_request import PreparedRead
from ._backend._resource_request import PreparedResource
from ._backend._read_many import PreparedReadMany
from ._backend._write_request import PreparedWrite
from ._helpers._feed_request import PreparedFeed

_Response = tuple[int, int, dict[str, str], bytes, str | None]
_Result = _Response | tuple[_Response, dict[str, Any] | None]

class _CosmosRuntime:
    @property
    def id(self) -> int: ...
    @property
    def timeouts(self) -> tuple[float, float, float]: ...

class _DriverHandle: ...
class _ReadItemsCursor: ...
class _DriverTransportError(RuntimeError): ...
class _DriverResponseError(RuntimeError): ...
class _UnsupportedQueryFeatureError(RuntimeError): ...
class _ItemFeedCursor:
    @property
    def has_more(self) -> bool: ...
    @property
    def continuation_supported(self) -> bool: ...
    @property
    def can_retry_setup(self) -> bool: ...

def fetch_page_with_cursor(
    driver_handle: _DriverHandle, prepared: PreparedFeed, cursor: _ItemFeedCursor, *,
    timeout_seconds: float | None = None, include_attempts: bool = False,
) -> _Result: ...
def fetch_page_with_cursor_async(
    driver_handle: _DriverHandle, prepared: PreparedFeed, cursor: _ItemFeedCursor, *,
    timeout_seconds: float | None = None, include_attempts: bool = False,
) -> Awaitable[_Result]: ...

_ReadItemsPage = tuple[_ReadItemsCursor | None, list[str] | None, _Result | None]

def read_items(
    driver_handle: _DriverHandle, prepared: PreparedReadMany, *, cursor: _ReadItemsCursor | None = None,
    timeout_seconds: float | None = None, include_attempts: bool = False,
) -> _ReadItemsPage: ...
def read_items_async(
    driver_handle: _DriverHandle, prepared: PreparedReadMany, *, cursor: _ReadItemsCursor | None = None,
    timeout_seconds: float | None = None, include_attempts: bool = False,
) -> Awaitable[_ReadItemsPage]: ...

def execute_item_batch(
    driver_handle: _DriverHandle, prepared: PreparedWrite, *, timeout_seconds: float | None = None,
    include_attempts: bool = False,
) -> _Result: ...
def execute_item_batch_async(
    driver_handle: _DriverHandle, prepared: PreparedWrite, *, timeout_seconds: float | None = None,
    include_attempts: bool = False,
) -> Awaitable[_Result]: ...

def delete_all_items_by_partition_key(
    driver_handle: _DriverHandle, prepared: PreparedWrite, *, timeout_seconds: float | None = None,
    include_attempts: bool = False,
) -> _Result: ...
def delete_all_items_by_partition_key_async(
    driver_handle: _DriverHandle, prepared: PreparedWrite, *, timeout_seconds: float | None = None,
    include_attempts: bool = False,
) -> Awaitable[_Result]: ...

def read_feed_ranges(
    driver_handle: _DriverHandle, prepared: PreparedResource, *,
    timeout_seconds: float | None = None, include_attempts: bool = False,
) -> _Result: ...
def read_feed_ranges_async(
    driver_handle: _DriverHandle, prepared: PreparedResource, *,
    timeout_seconds: float | None = None, include_attempts: bool = False,
) -> Awaitable[_Result]: ...
def feed_range_from_partition_key(
    driver_handle: _DriverHandle, prepared: PreparedResource, *,
    timeout_seconds: float | None = None, include_attempts: bool = False,
) -> _Result: ...
def feed_range_from_partition_key_async(
    driver_handle: _DriverHandle, prepared: PreparedResource, *,
    timeout_seconds: float | None = None, include_attempts: bool = False,
) -> Awaitable[_Result]: ...
def is_feed_range_subset(
    driver_handle: _DriverHandle, prepared: PreparedResource, *,
    timeout_seconds: float | None = None, include_attempts: bool = False,
) -> _Result: ...
def is_feed_range_subset_async(
    driver_handle: _DriverHandle, prepared: PreparedResource, *,
    timeout_seconds: float | None = None, include_attempts: bool = False,
) -> Awaitable[_Result]: ...

def _request_settings_schema() -> dict[str, list[str]]: ...
def _create_runtime(options: Any = None) -> _CosmosRuntime: ...
def _create_runtime_async(options: Any = None) -> Awaitable[_CosmosRuntime]: ...
def _runtime_configuration() -> tuple[float, float, float] | None: ...
def _validate_runtime_configuration(config: Any = None) -> None: ...
def acquire_driver_handle(
    endpoint: str, master_key: str | None = None, config: Any = None, credential: Any = None,
    runtime: _CosmosRuntime | None = None,
) -> _DriverHandle: ...
def release_driver_handle(driver_handle: _DriverHandle) -> None: ...
def refresh_container_if_recreated(
    driver_handle: _DriverHandle, container_link: str, rid: str, timeout_seconds: float | None = None,
    excluded_locations: list[str] | None = None,
) -> bool: ...
def refresh_container_if_recreated_async(
    driver_handle: _DriverHandle, container_link: str, rid: str, timeout_seconds: float | None = None,
    excluded_locations: list[str] | None = None,
) -> Awaitable[bool]: ...
def read_item(
    driver_handle: _DriverHandle, prepared: PreparedRead, *, timeout_seconds: float | None = None,
    include_attempts: bool = False,
) -> _Result: ...
def read_item_async(
    driver_handle: _DriverHandle, prepared: PreparedRead, *, timeout_seconds: float | None = None,
    include_attempts: bool = False,
) -> Awaitable[_Result]: ...
def create_item(
    driver_handle: _DriverHandle, prepared: PreparedWrite, *, timeout_seconds: float | None = None,
    include_attempts: bool = False,
) -> _Result: ...
def create_item_async(
    driver_handle: _DriverHandle, prepared: PreparedWrite, *, timeout_seconds: float | None = None,
    include_attempts: bool = False,
) -> Awaitable[_Result]: ...
def replace_item(
    driver_handle: _DriverHandle, prepared: PreparedWrite, *, timeout_seconds: float | None = None,
    include_attempts: bool = False,
) -> _Result: ...
def replace_item_async(
    driver_handle: _DriverHandle, prepared: PreparedWrite, *, timeout_seconds: float | None = None,
    include_attempts: bool = False,
) -> Awaitable[_Result]: ...
def upsert_item(
    driver_handle: _DriverHandle, prepared: PreparedWrite, *, timeout_seconds: float | None = None,
    include_attempts: bool = False,
) -> _Result: ...
def upsert_item_async(
    driver_handle: _DriverHandle, prepared: PreparedWrite, *, timeout_seconds: float | None = None,
    include_attempts: bool = False,
) -> Awaitable[_Result]: ...
def patch_item(
    driver_handle: _DriverHandle, prepared: PreparedWrite, *, timeout_seconds: float | None = None,
    include_attempts: bool = False,
) -> _Result: ...
def patch_item_async(
    driver_handle: _DriverHandle, prepared: PreparedWrite, *, timeout_seconds: float | None = None,
    include_attempts: bool = False,
) -> Awaitable[_Result]: ...
def delete_item(
    driver_handle: _DriverHandle, prepared: PreparedWrite, *, timeout_seconds: float | None = None,
    include_attempts: bool = False,
) -> _Result: ...
def delete_item_async(
    driver_handle: _DriverHandle, prepared: PreparedWrite, *, timeout_seconds: float | None = None,
    include_attempts: bool = False,
) -> Awaitable[_Result]: ...

def get_throughput(
    driver_handle: _DriverHandle, prepared: PreparedResource, *,
    timeout_seconds: float | None = None, include_attempts: bool = False,
) -> _Result: ...
def get_throughput_async(
    driver_handle: _DriverHandle, prepared: PreparedResource, *,
    timeout_seconds: float | None = None, include_attempts: bool = False,
) -> Awaitable[_Result]: ...
def replace_throughput(
    driver_handle: _DriverHandle, prepared: PreparedResource, *,
    timeout_seconds: float | None = None, include_attempts: bool = False,
) -> _Result: ...
def replace_throughput_async(
    driver_handle: _DriverHandle, prepared: PreparedResource, *,
    timeout_seconds: float | None = None, include_attempts: bool = False,
) -> Awaitable[_Result]: ...
def create_database(
    driver_handle: _DriverHandle, prepared: PreparedResource, *,
    timeout_seconds: float | None = None, include_attempts: bool = False,
) -> _Result: ...
def create_database_async(
    driver_handle: _DriverHandle, prepared: PreparedResource, *,
    timeout_seconds: float | None = None, include_attempts: bool = False,
) -> Awaitable[_Result]: ...
def read_database(
    driver_handle: _DriverHandle, prepared: PreparedResource, *,
    timeout_seconds: float | None = None, include_attempts: bool = False,
) -> _Result: ...
def read_database_async(
    driver_handle: _DriverHandle, prepared: PreparedResource, *,
    timeout_seconds: float | None = None, include_attempts: bool = False,
) -> Awaitable[_Result]: ...
def delete_database(
    driver_handle: _DriverHandle, prepared: PreparedResource, *,
    timeout_seconds: float | None = None, include_attempts: bool = False,
) -> _Result: ...
def delete_database_async(
    driver_handle: _DriverHandle, prepared: PreparedResource, *,
    timeout_seconds: float | None = None, include_attempts: bool = False,
) -> Awaitable[_Result]: ...
def list_databases(
    driver_handle: _DriverHandle, prepared: PreparedResource, *,
    timeout_seconds: float | None = None, include_attempts: bool = False,
) -> _Result: ...
def list_databases_async(
    driver_handle: _DriverHandle, prepared: PreparedResource, *,
    timeout_seconds: float | None = None, include_attempts: bool = False,
) -> Awaitable[_Result]: ...
def query_databases(
    driver_handle: _DriverHandle, prepared: PreparedResource, *,
    timeout_seconds: float | None = None, include_attempts: bool = False,
) -> _Result: ...
def query_databases_async(
    driver_handle: _DriverHandle, prepared: PreparedResource, *,
    timeout_seconds: float | None = None, include_attempts: bool = False,
) -> Awaitable[_Result]: ...
def create_container(
    driver_handle: _DriverHandle, prepared: PreparedResource, *,
    timeout_seconds: float | None = None, include_attempts: bool = False,
) -> _Result: ...
def create_container_async(
    driver_handle: _DriverHandle, prepared: PreparedResource, *,
    timeout_seconds: float | None = None, include_attempts: bool = False,
) -> Awaitable[_Result]: ...
def read_container(
    driver_handle: _DriverHandle, prepared: PreparedResource, *,
    timeout_seconds: float | None = None, include_attempts: bool = False,
) -> _Result: ...
def read_container_async(
    driver_handle: _DriverHandle, prepared: PreparedResource, *,
    timeout_seconds: float | None = None, include_attempts: bool = False,
) -> Awaitable[_Result]: ...
def replace_container(
    driver_handle: _DriverHandle, prepared: PreparedResource, *,
    timeout_seconds: float | None = None, include_attempts: bool = False,
) -> _Result: ...
def replace_container_async(
    driver_handle: _DriverHandle, prepared: PreparedResource, *,
    timeout_seconds: float | None = None, include_attempts: bool = False,
) -> Awaitable[_Result]: ...
def delete_container(
    driver_handle: _DriverHandle, prepared: PreparedResource, *,
    timeout_seconds: float | None = None, include_attempts: bool = False,
) -> _Result: ...
def delete_container_async(
    driver_handle: _DriverHandle, prepared: PreparedResource, *,
    timeout_seconds: float | None = None, include_attempts: bool = False,
) -> Awaitable[_Result]: ...
def list_containers(
    driver_handle: _DriverHandle, prepared: PreparedResource, *,
    timeout_seconds: float | None = None, include_attempts: bool = False,
) -> _Result: ...
def list_containers_async(
    driver_handle: _DriverHandle, prepared: PreparedResource, *,
    timeout_seconds: float | None = None, include_attempts: bool = False,
) -> Awaitable[_Result]: ...
def query_containers(
    driver_handle: _DriverHandle, prepared: PreparedResource, *,
    timeout_seconds: float | None = None, include_attempts: bool = False,
) -> _Result: ...
def query_containers_async(
    driver_handle: _DriverHandle, prepared: PreparedResource, *,
    timeout_seconds: float | None = None, include_attempts: bool = False,
) -> Awaitable[_Result]: ...

# Source commits this extension was built from. "unknown" when not recorded.
__python_commit__: str
__driver_commit__: str
