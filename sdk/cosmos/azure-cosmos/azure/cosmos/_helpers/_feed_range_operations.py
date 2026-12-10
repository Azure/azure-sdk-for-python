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
    Callable,
    Iterator,
    Mapping,
    Optional,
)

from azure.core.async_paging import AsyncList
from azure.core.utils import CaseInsensitiveDict

from ._client_context import CosmosClientContext
from .._backend.capabilities import OperationRouting
from .._backend.contracts import BackendResponse, PreparedRequest
from .._cosmos_responses import CosmosAsyncItemPaged, CosmosItemPaged
from .._feed_range_requests import (
    build_partition_key_range_request,
    build_feed_range_subset_request,
    build_read_feed_ranges_request,
    is_read_feed_ranges_supported,
    parse_partition_key_range_payload,
    parse_is_feed_range_subset_payload,
    parse_read_feed_ranges_payload,
    validate_read_feed_ranges_force_refresh,
)
from .._helpers._response_parse import build_response_headers, parse_response_body, process_backend_response
from .._helpers._item_prep import prepare_item_deadline
from .._helpers._request_settings import validate_operation_timeout
from .._operation_deadline import remaining_timeout, run_with_deadline
from .._telemetry import trace_operation, trace_operation_async


class _FeedRangesResult:
    """Hold one pager's ranges, its response headers, and a lock for one fetch at a time."""

    def __init__(self) -> None:
        self.ranges: Optional[list[dict[str, Any]]] = None
        self.headers = CaseInsensitiveDict()
        self._lock = threading.Lock()

    @contextmanager
    def guard_fetch(self, continuation_token: Optional[str]) -> Iterator[None]:
        """Allow one fetch at a time on this pager and reject continuation tokens.

        :param continuation_token: Token passed to by_page; must be None.
        :type continuation_token: str or None
        :return: A context manager that guards one fetch.
        :rtype: contextlib.AbstractContextManager[None]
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
        """Read the ranges from the response and keep the headers on this pager.

        :param response: Response returned for read_feed_ranges.
        :type response: ~azure.cosmos._backend.contracts.BackendResponse
        :return: The feed-range dictionaries.
        :rtype: list[dict[str, Any]]
        """
        headers = build_response_headers(response)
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
        process_backend_response(response)
    )


def _partition_key_range_parser(client_context: CosmosClientContext) -> Callable[[BackendResponse], dict[str, Any]]:
    """Return a function that reads the feed range from a feed_range_from_partition_key response.

    :param client_context: Client context that owns the historical header view.
    :type client_context: CosmosClientContext
    :return: The response-reading function.
    :rtype: Callable[[BackendResponse], dict[str, Any]]
    """
    def parse(response: BackendResponse) -> dict[str, Any]:
        return parse_partition_key_range_payload(
            process_backend_response(response, response_state=client_context.response_state)
        )
    return parse


def read_feed_ranges(
    *,
    client_context: CosmosClientContext,
    container_link: str,
    force_refresh: bool,
    kwargs: Mapping[str, Any],
    telemetry_owner: Any = None,
) -> CosmosItemPaged:
    """Return a pager that gets the container's feed ranges when iteration starts.

    The first iteration sends the request. Later iterations of the same pager
    return copies of that result. Only ``timeout`` is accepted in ``kwargs``;
    any other keyword, including ``tracing_options`` and ``tracing_attributes``,
    raises TypeError when this function is called.

    :keyword CosmosClientContext client_context: The owning client's context.
    :keyword str container_link: Container link made from database and container names.
    :keyword bool force_refresh: Whether to refresh the cached range information first.
    :keyword Mapping[str, Any] kwargs: The caller's keyword arguments, kept until iteration starts.
    :keyword Any telemetry_owner: Container object used for tracing the fetch.
    :return: A pager of feed-range dictionaries.
    :rtype: ~azure.core.paging.ItemPaged
    """
    validate_read_feed_ranges_force_refresh(force_refresh)
    kwargs = dict(kwargs)
    adapter = client_context.adapter
    supported = is_read_feed_ranges_supported(
        kwargs=kwargs
    )
    OperationRouting("read_feed_ranges", supported).raise_if_unsupported()
    validate_operation_timeout(kwargs.get("timeout"), "read_feed_ranges")
    result = _FeedRangesResult()

    def get_next(
        continuation_token: Optional[str],
    ) -> list[dict[str, Any]]:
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
            ranges = adapter.run_operation(
                build_request=lambda: build_read_feed_ranges_request(
                    container_link=container_link,
                    force_refresh=force_refresh,
                ),
                routing=OperationRouting("read_feed_ranges", supported),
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
    client_context: CosmosClientContext,
    container_link: str,
    partition_key_value: Any,
) -> dict[str, Any]:
    """Return the feed range that holds one partition key.

    :keyword CosmosClientContext client_context: The owning client's context.
    :keyword str container_link: Container link made from database and container names.
    :keyword Any partition_key_value: The partition key value.
    :return: The feed-range dictionary for the partition key.
    :rtype: dict[str, Any]
    """
    adapter = client_context.adapter
    return adapter.run_operation(
        build_request=lambda: build_partition_key_range_request(
            container_link=container_link,
            partition_key_value=partition_key_value,
        ),
        routing=OperationRouting("feed_range_from_partition_key"),
        process_response=_partition_key_range_parser(client_context),
    )


def is_feed_range_subset(
    *,
    client_context: CosmosClientContext,
    parent_feed_range: dict[str, Any],
    child_feed_range: dict[str, Any],
) -> bool:
    """Check whether the child feed range lies inside the parent feed range.

    :keyword CosmosClientContext client_context: The owning client's context.
    :keyword dict[str, Any] parent_feed_range: The feed range that may contain the child.
    :keyword dict[str, Any] child_feed_range: The feed range to check.
    :return: True if the child range is inside the parent range.
    :rtype: bool
    """
    adapter = client_context.adapter

    return adapter.run_operation(
        build_request=lambda: build_feed_range_subset_request(
            parent_feed_range=parent_feed_range,
            child_feed_range=child_feed_range,
        ),
        routing=OperationRouting("is_feed_range_subset"),
        process_response=_parse_subset_response,
    )


def read_feed_ranges_async(
    *,
    client_context: CosmosClientContext,
    container_link: str,
    force_refresh: bool,
    kwargs: Mapping[str, Any],
    telemetry_owner: Any = None,
) -> CosmosAsyncItemPaged:
    """Return an async pager that fetches the container's ranges on first iteration.

    :keyword CosmosClientContext client_context: The owning client's context.
    :keyword str container_link: Container link made from database and container names.
    :keyword bool force_refresh: Whether to refresh the cached range information first.
    :keyword Mapping[str, Any] kwargs: The caller's keyword arguments, kept until iteration starts.
    :keyword Any telemetry_owner: Container object used for tracing the fetch.
    :return: An async pager of feed-range dictionaries.
    :rtype: ~azure.core.async_paging.AsyncItemPaged
    """
    validate_read_feed_ranges_force_refresh(force_refresh)
    kwargs = dict(kwargs)
    adapter = client_context.adapter
    supported = is_read_feed_ranges_supported(
        kwargs=kwargs
    )
    OperationRouting("read_feed_ranges", supported).raise_if_unsupported()
    validate_operation_timeout(kwargs.get("timeout"), "read_feed_ranges")
    result = _FeedRangesResult()

    async def get_next(
        continuation_token: Optional[str],
    ) -> list[dict[str, Any]]:
        def build_request() -> PreparedRequest:
            return build_read_feed_ranges_request(
                container_link=container_link,
                force_refresh=force_refresh,
            )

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
                lambda: adapter.run_operation(
                    build_request=build_request,
                    routing=OperationRouting("read_feed_ranges", supported),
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
    client_context: CosmosClientContext,
    container_link: str,
    partition_key_value: Any,
) -> dict[str, Any]:
    """Return the feed range that contains the partition key.

    :keyword CosmosClientContext client_context: The owning client's context.
    :keyword str container_link: Container link made from database and container names.
    :keyword Any partition_key_value: The partition key value.
    :return: The feed-range dictionary for the partition key.
    :rtype: dict[str, Any]
    """
    adapter = client_context.adapter

    def build_request() -> PreparedRequest:
        return build_partition_key_range_request(
            container_link=container_link,
            partition_key_value=partition_key_value,
        )

    return await adapter.run_operation(
        build_request=build_request,
        routing=OperationRouting("feed_range_from_partition_key"),
        process_response=_partition_key_range_parser(client_context),
    )


async def is_feed_range_subset_async(
    *,
    client_context: CosmosClientContext,
    parent_feed_range: dict[str, Any],
    child_feed_range: dict[str, Any],
) -> bool:
    """Return whether the parent range contains the child range.

    :keyword CosmosClientContext client_context: The owning client's context.
    :keyword dict[str, Any] parent_feed_range: The feed range that may contain the child.
    :keyword dict[str, Any] child_feed_range: The feed range to check.
    :return: True if the child range is inside the parent range.
    :rtype: bool
    """
    adapter = client_context.adapter

    def build_request() -> PreparedRequest:
        return build_feed_range_subset_request(
            parent_feed_range=parent_feed_range,
            child_feed_range=child_feed_range,
        )

    return await adapter.run_operation(
        build_request=build_request,
        routing=OperationRouting("is_feed_range_subset"),
        process_response=_parse_subset_response,
    )
