# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for
# license information.
# -------------------------------------------------------------------------
"""List feed ranges, find the range for a partition key and check range containment.

The listing fetches ranges on first iteration and returns copies on later
iterations of the same pager.
"""

from __future__ import annotations

from contextlib import contextmanager
from copy import deepcopy
from dataclasses import replace
import threading
import time
from typing import (
    Any,
    Awaitable,
    Callable,
    Dict,
    Iterator,
    Mapping,
    Optional,
)

from azure.core.async_paging import AsyncList
from azure.core.utils import CaseInsensitiveDict

from .._backend.capabilities import OperationRouting
from .._backend.contracts import BackendResponse, PreparedRequest
from .._constants import _Constants as Constants
from .._cosmos_responses import CosmosAsyncItemPaged, CosmosItemPaged
from .._feed_ranges_rust_routing import (
    build_partition_key_range_request,
    build_feed_range_subset_request,
    build_read_feed_ranges_request,
    can_use_rust_partition_key_range,
    can_use_rust_read_feed_ranges,
    parse_partition_key_range_payload,
    parse_is_feed_range_subset_payload,
    parse_read_feed_ranges_payload,
    validate_read_feed_ranges_force_refresh,
)
from .._change_feed.feed_range_internal import FeedRangeInternalEpk
from .._helpers._response_parse import build_response_headers, parse_response_body, process_backend_response
from .._helpers._item_prep import prepare_item_deadline
from .._operation_deadline import remaining_timeout, run_with_deadline
from .._routing.routing_range import Range
from .._telemetry import trace_operation, trace_operation_async


class _FeedRangesResult:
    """Hold one pager's ranges, its response headers, and a lock for one fetch at a time."""

    def __init__(self, client_connection: Any) -> None:
        self.connection = client_connection
        self.ranges: Optional[list[dict[str, Any]]] = None
        self.headers = CaseInsensitiveDict()
        self._lock = threading.Lock()

    @contextmanager
    def guard_fetch(self, continuation_token: Optional[str]) -> Iterator[None]:
        """Allow one fetch at a time on this pager and reject continuation tokens.

        :param continuation_token: Token passed to by_page; must be None.
        :type continuation_token: str or None
        :return: A context manager that guards the fetch.
        :rtype: Iterator[None]
        :raises ValueError: A continuation token was passed.
        :raises RuntimeError: Another fetch is running on this pager, or the fetch ended without ranges.
        """
        if continuation_token is not None:
            raise ValueError("read_feed_ranges does not support continuation tokens.")
        if not self._lock.acquire(blocking=False):
            raise RuntimeError("read_feed_ranges does not support concurrent fetches on one result iterator.")
        try:
            yield
        # A StopIteration here would end the customer's loop silently with no ranges.
        except (StopIteration, StopAsyncIteration) as error:
            raise RuntimeError("read_feed_ranges ended without returning a range result.") from error
        finally:
            self._lock.release()

    def process_response(self, response: BackendResponse) -> list[dict[str, Any]]:
        """Read the ranges from the response and save its headers on this pager and the connection.

        :param response: Response returned for read_feed_ranges.
        :type response: ~azure.cosmos._backend.contracts.BackendResponse
        :return: The feed-range dictionaries.
        :rtype: list[dict[str, Any]]
        """
        headers = build_response_headers(response)
        self.connection.last_response_headers = deepcopy(headers)
        ranges = parse_read_feed_ranges_payload(parse_response_body(replace(response, headers=headers)))
        self.headers.clear()
        self.headers.update(deepcopy(headers))
        return ranges


def _tracing_kwargs(kwargs: Mapping[str, Any]) -> dict[str, Any]:
    """Return only the tracing keywords from the caller's keyword arguments.

    :param kwargs: The caller's keyword arguments.
    :type kwargs: Mapping[str, Any]
    :return: The tracing_options and tracing_attributes entries that are present.
    :rtype: dict[str, Any]
    """
    return {key: kwargs[key] for key in ("tracing_options", "tracing_attributes") if key in kwargs}


def _parse_subset_response(response: BackendResponse) -> bool:
    """Read the is_feed_range_subset result from the response.

    :param response: Response returned for is_feed_range_subset.
    :type response: ~azure.cosmos._backend.contracts.BackendResponse
    :return: True if the child range is inside the parent range.
    :rtype: bool
    """
    return parse_is_feed_range_subset_payload(
        process_backend_response(response, client_connection=None, response_hook=None)
    )


def _partition_key_range_parser(client_connection: Any) -> Callable[[BackendResponse], dict[str, Any]]:
    """Return a function that reads the feed range from a feed_range_from_partition_key response.

    :param client_connection: Connection that keeps the last response headers.
    :type client_connection: Any
    :return: The response-reading function.
    :rtype: Callable[[BackendResponse], dict[str, Any]]
    """
    def parse(response: BackendResponse) -> dict[str, Any]:
        return parse_partition_key_range_payload(
            process_backend_response(response, client_connection=client_connection, response_hook=None)
        )
    return parse


def _container_rid(
    client_connection: Any,
    container_link: str,
    properties: Mapping[str, Any],
) -> str:
    """Return the container resource ID used by the legacy routing map.

    :param client_connection: Connection that may hold a cached container resource ID.
    :type client_connection: Any
    :param str container_link: Container link in ``dbs/{db}/colls/{container}`` form.
    :param properties: Container properties that may already include the resource ID.
    :type properties: Mapping[str, Any]
    :return: The container resource ID.
    :rtype: str
    """
    rid = properties.get("_rid")
    if isinstance(rid, str):
        return rid
    # Some connections fill the cache instead of returning the properties.
    return client_connection._container_properties_cache[container_link]["_rid"]  # pylint: disable=protected-access


def read_feed_ranges(
    *,
    client_connection: Any,
    container_link: str,
    get_properties: Callable[[], Mapping[str, Any]],
    force_refresh: bool,
    kwargs: Mapping[str, Any],
    telemetry_owner: Any = None,
) -> CosmosItemPaged:
    """Return a pager that gets the container's feed ranges when iteration starts.

    The first iteration sends the request. Later iterations of the same pager
    return copies of that result. Only ``timeout`` is accepted in ``kwargs``;
    any other keyword, including ``tracing_options`` and ``tracing_attributes``,
    raises NotImplementedError when iteration starts.

    :keyword Any client_connection: Connection that sends the request and keeps the last response headers.
    :keyword str container_link: Container link made from database and container names.
    :keyword callable get_properties: Reads the container's properties. Used only by the legacy lookup.
    :keyword bool force_refresh: Whether to refresh the cached range information first.
    :keyword Mapping[str, Any] kwargs: The caller's keyword arguments, kept until iteration starts.
    :keyword Any telemetry_owner: Container object used for tracing the fetch.
    :return: A pager of feed-range dictionaries.
    :rtype: ~azure.core.paging.ItemPaged
    """
    validate_read_feed_ranges_force_refresh(force_refresh)
    kwargs = dict(kwargs)
    backend = client_connection._backend  # pylint: disable=protected-access
    supported = can_use_rust_read_feed_ranges(
        backend=backend, kwargs=kwargs
    )
    result = _FeedRangesResult(client_connection)

    def get_next(
        continuation_token: Optional[str],
    ) -> list[dict[str, Any]]:
        def run_legacy() -> list[dict[str, Any]]:
            if force_refresh:
                client_connection.refresh_routing_map_provider()
            properties = get_properties()
            feed_options: Dict[str, Any] = {
                Constants.ContainerRID: _container_rid(
                    client_connection, container_link, properties
                )
            }
            partition_key_ranges = (
                client_connection._routing_map_provider.get_overlapping_ranges(  # pylint: disable=protected-access
                    container_link,
                    [Range("", "FF", True, False)],
                    feed_options,
                    **kwargs,
                )
            )
            return [
                FeedRangeInternalEpk(
                    Range.PartitionKeyRangeToRange(partition_key_range)
                ).to_dict()
                for partition_key_range in partition_key_ranges
            ]

        @trace_operation(
            binding_operation="read_feed_ranges",
            operation_name="read_feed_ranges",
            name_of_span="ContainerProxy.read_feed_ranges.fetch",
        )
        def discover(_owner: Any, **_tracing_kwargs: Any) -> list[dict[str, Any]]:
            # The time limit starts on the first iteration, not when the pager is created.
            deadline = (
                prepare_item_deadline(dict(kwargs), "read_feed_ranges", time.monotonic()) if supported else None
            )
            ranges = backend.run_operation(
                build_request=lambda: build_read_feed_ranges_request(
                    container_link=container_link,
                    force_refresh=force_refresh,
                ),
                routing=OperationRouting("read_feed_ranges", supported),
                legacy_call=run_legacy,
                process_response=result.process_response,
                deadline=deadline,
            )
            values = deepcopy(ranges)
            remaining_timeout(deadline)
            result.ranges = ranges
            return values

        with result.guard_fetch(continuation_token):
            if result.ranges is None:
                return discover(
                    telemetry_owner,
                    **_tracing_kwargs(kwargs),
                )
            return deepcopy(result.ranges)

    def extract_data(feed_ranges_response: list[dict[str, Any]]):
        return None, iter(feed_ranges_response)

    return CosmosItemPaged(get_next, extract_data, response_headers=result.headers)


def feed_range_from_partition_key(
    *,
    client_connection: Any,
    container_link: str,
    partition_key_value: Any,
    get_legacy_epk_range: Callable[[Any], Range],
) -> dict[str, Any]:
    """Return the feed range that holds one partition key.

    :keyword Any client_connection: Connection that sends the request and keeps the last response headers.
    :keyword str container_link: Container link made from database and container names.
    :keyword Any partition_key_value: The partition key value.
    :keyword callable get_legacy_epk_range: Used only by the legacy lookup.
    :return: The feed-range dictionary for the partition key.
    :rtype: dict[str, Any]
    """
    backend = client_connection._backend  # pylint: disable=protected-access
    return backend.run_operation(
        build_request=lambda: build_partition_key_range_request(
            container_link=container_link,
            partition_key_value=partition_key_value,
        ),
        routing=OperationRouting(
            "feed_range_from_partition_key",
            can_use_rust_partition_key_range(
                backend=backend
            ),
        ),
        legacy_call=lambda: FeedRangeInternalEpk(
            get_legacy_epk_range(partition_key_value)
        ).to_dict(),
        process_response=_partition_key_range_parser(client_connection),
    )


def is_feed_range_subset(
    *,
    client_connection: Any,
    parent_feed_range: dict[str, Any],
    child_feed_range: dict[str, Any],
) -> bool:
    """Check whether the child feed range lies inside the parent feed range.

    :keyword Any client_connection: Connection that runs the operation.
    :keyword dict[str, Any] parent_feed_range: The feed range that may contain the child.
    :keyword dict[str, Any] child_feed_range: The feed range to check.
    :return: True if the child range is inside the parent range.
    :rtype: bool
    """
    backend = client_connection._backend  # pylint: disable=protected-access

    def run_legacy() -> bool:
        parent = FeedRangeInternalEpk.from_json(parent_feed_range)
        child = FeedRangeInternalEpk.from_json(child_feed_range)
        return child.get_normalized_range().is_subset(parent.get_normalized_range())

    return backend.run_operation(
        build_request=lambda: build_feed_range_subset_request(
            parent_feed_range=parent_feed_range,
            child_feed_range=child_feed_range,
        ),
        routing=OperationRouting("is_feed_range_subset"),
        legacy_call=run_legacy,
        process_response=_parse_subset_response,
    )


def read_feed_ranges_async(
    *,
    client_connection: Any,
    container_link: str,
    get_properties: Callable[[], Awaitable[Mapping[str, Any]]],
    force_refresh: bool,
    kwargs: Mapping[str, Any],
    telemetry_owner: Any = None,
) -> CosmosAsyncItemPaged:
    """Return an async pager that fetches the container's ranges on first iteration.

    :keyword Any client_connection: Connection that sends the request and keeps the last response headers.
    :keyword str container_link: Container link made from database and container names.
    :keyword callable get_properties: Awaits the container's properties. Used only by the legacy lookup.
    :keyword bool force_refresh: Whether to refresh the cached range information first.
    :keyword Mapping[str, Any] kwargs: The caller's keyword arguments, kept until iteration starts.
    :keyword Any telemetry_owner: Container object used for tracing the fetch.
    :return: An async pager of feed-range dictionaries.
    :rtype: ~azure.core.async_paging.AsyncItemPaged
    """
    validate_read_feed_ranges_force_refresh(force_refresh)
    kwargs = dict(kwargs)
    backend = client_connection._backend  # pylint: disable=protected-access
    supported = can_use_rust_read_feed_ranges(
        backend=backend, kwargs=kwargs
    )
    result = _FeedRangesResult(client_connection)

    async def get_next(
        continuation_token: Optional[str],
    ) -> list[dict[str, Any]]:
        def build_request() -> PreparedRequest:
            return build_read_feed_ranges_request(
                container_link=container_link,
                force_refresh=force_refresh,
            )

        async def run_legacy() -> list[dict[str, Any]]:
            if force_refresh:
                await client_connection.refresh_routing_map_provider()
            properties = await get_properties()
            feed_options: Dict[str, Any] = {
                Constants.ContainerRID: _container_rid(
                    client_connection, container_link, properties
                )
            }
            partition_key_ranges = (
                await client_connection._routing_map_provider.get_overlapping_ranges(  # pylint: disable=protected-access
                    container_link,
                    [Range("", "FF", True, False)],
                    feed_options,
                    **kwargs,
                )
            )
            return [
                FeedRangeInternalEpk(
                    Range.PartitionKeyRangeToRange(partition_key_range)
                ).to_dict()
                for partition_key_range in partition_key_ranges
            ]

        @trace_operation_async(
            binding_operation="read_feed_ranges",
            operation_name="read_feed_ranges",
            name_of_span="ContainerProxy.read_feed_ranges.fetch",
        )
        async def discover(_owner: Any, **_tracing_kwargs: Any) -> list[dict[str, Any]]:
            # The time limit starts on the first iteration, not when the pager is created.
            deadline = (
                prepare_item_deadline(dict(kwargs), "read_feed_ranges", time.monotonic()) if supported else None
            )
            ranges = await run_with_deadline(
                lambda: backend.run_operation(
                    build_request=build_request,
                    routing=OperationRouting("read_feed_ranges", supported),
                    legacy_call=run_legacy,
                    process_response=result.process_response,
                    deadline=deadline,
                ),
                deadline,
            )
            values = deepcopy(ranges)
            remaining_timeout(deadline)
            result.ranges = ranges
            return values

        with result.guard_fetch(continuation_token):
            if result.ranges is None:
                return await discover(
                    telemetry_owner,
                    **_tracing_kwargs(kwargs),
                )
            return deepcopy(result.ranges)

    async def extract_data(feed_ranges_response: list[dict[str, Any]]):
        return None, AsyncList(feed_ranges_response)

    return CosmosAsyncItemPaged(get_next, extract_data, response_headers=result.headers)


async def feed_range_from_partition_key_async(
    *,
    client_connection: Any,
    container_link: str,
    partition_key_value: Any,
    get_legacy_epk_range: Callable[[Any], Awaitable[Range]],
) -> dict[str, Any]:
    """Return the feed range that contains the partition key.

    :keyword Any client_connection: Connection that sends the request and keeps the last response headers.
    :keyword str container_link: Container link made from database and container names.
    :keyword Any partition_key_value: The partition key value.
    :keyword callable get_legacy_epk_range: Used only by the legacy lookup.
    :return: The feed-range dictionary for the partition key.
    :rtype: dict[str, Any]
    """
    backend = client_connection._backend  # pylint: disable=protected-access

    def build_request() -> PreparedRequest:
        return build_partition_key_range_request(
            container_link=container_link,
            partition_key_value=partition_key_value,
        )

    async def run_legacy() -> dict[str, Any]:
        return FeedRangeInternalEpk(
            await get_legacy_epk_range(partition_key_value)
        ).to_dict()

    return await backend.run_operation(
        build_request=build_request,
        routing=OperationRouting(
            "feed_range_from_partition_key",
            can_use_rust_partition_key_range(
                backend=backend
            ),
        ),
        legacy_call=run_legacy,
        process_response=_partition_key_range_parser(client_connection),
    )


async def is_feed_range_subset_async(
    *,
    client_connection: Any,
    parent_feed_range: dict[str, Any],
    child_feed_range: dict[str, Any],
) -> bool:
    """Return whether the parent range contains the child range.

    :keyword Any client_connection: Connection that runs the operation.
    :keyword dict[str, Any] parent_feed_range: The feed range that may contain the child.
    :keyword dict[str, Any] child_feed_range: The feed range to check.
    :return: True if the child range is inside the parent range.
    :rtype: bool
    """
    backend = client_connection._backend  # pylint: disable=protected-access

    def build_request() -> PreparedRequest:
        return build_feed_range_subset_request(
            parent_feed_range=parent_feed_range,
            child_feed_range=child_feed_range,
        )

    async def run_legacy() -> bool:
        parent = FeedRangeInternalEpk.from_json(parent_feed_range)
        child = FeedRangeInternalEpk.from_json(child_feed_range)
        return child.get_normalized_range().is_subset(parent.get_normalized_range())

    return await backend.run_operation(
        build_request=build_request,
        routing=OperationRouting("is_feed_range_subset"),
        legacy_call=run_legacy,
        process_response=_parse_subset_response,
    )
