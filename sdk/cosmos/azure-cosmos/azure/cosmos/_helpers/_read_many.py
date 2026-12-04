# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Read items by ID and partition key and return matches in request order."""

from __future__ import annotations

from copy import deepcopy
from dataclasses import replace
from typing import TYPE_CHECKING, Any, Generic, Optional, TypeVar

from azure.core.utils import CaseInsensitiveDict

from .._backend.capabilities import reject_removed_options, reject_unsupported_arguments
from .._backend.contracts import BackendPage, ContainerMetadata, PreparedPageRequest, ReadManyItem
from .._backend.cosmos_adapter import CosmosAdapter
from .._backend.partition_key_input import BindingPartitionKey
from .._cosmos_responses import CosmosList
from .._operation_deadline import remaining_timeout
from .._telemetry import RecordingOptions
from ._client_context import CosmosClientContext
from ._read_items import (
    complete_read_items_response,
    index_query_results,
    index_requested_items,
    normalize_read_items,
    partition_key_components,
    prepare_read_items,
)
from ._request_settings import (
    OPTION_HEADER_NAMES,
    build_customer_headers,
    build_request_headers_and_settings,
    compose_options_from_kwargs,
)
from ._response_parse import ResponseHeaderAccumulator, page_to_backend_response, process_backend_response
from ..partition_key import _Undefined

if TYPE_CHECKING:
    from ..aio._backend.cosmos_adapter import AsyncCosmosAdapter
    from .._rust import _ItemFeedCursor

_AdapterT = TypeVar("_AdapterT", "CosmosAdapter", "AsyncCosmosAdapter")

_READ_MANY_OPTIONS = frozenset({
    "timeout", "read_consistency_strategy", "sessionToken", "initialHeaders", "excludedLocations",
    "priorityLevel", "throughputBucket", "availabilityStrategy", "maxItemCount",
    "maxIntegratedCacheStaleness", "utf8DecodingMode",
})
_UNSUPPORTED_HEADERS = {
    "if-match", "if-none-match", "x-ms-documentdb-partitionkey", "x-ms-documentdb-partitionkeyrangeid",
    "x-ms-documentdb-isquery",
} | {
    header for option, header in OPTION_HEADER_NAMES.items()
    if option not in _READ_MANY_OPTIONS and option != "contentType"
}


class ReadManyRequest(Generic[_AdapterT]):  # pylint: disable=too-many-instance-attributes
    """One read_items call: the checked inputs, the page cursor, and the rows received so far.

    The constructor checks the items and options. initialize runs once the
    container's partition key definition is known; consume is called for each
    page; finish builds the result.
    """

    def __init__(
        self, context: CosmosClientContext[_AdapterT], container_link: str, items: Any, kwargs: dict[str, Any]
    ) -> None:
        reject_removed_options(kwargs)
        reject_unsupported_arguments(kwargs)
        self._client_context: CosmosClientContext[_AdapterT] = context
        self.adapter: _AdapterT = context.adapter
        self.container_link = container_link
        context.defaults.apply_timeout(kwargs)
        self.items, self.deadline = prepare_read_items(items, kwargs)
        kwargs.pop("_item_operation_deadline", None)
        self.hook = kwargs.pop("response_hook", None)
        # The public read_items decorator already used these tracing and logging options.
        RecordingOptions.take(kwargs)
        for headers in (kwargs.get("initial_headers"), kwargs["request_options"].get("initialHeaders")):
            for name in build_customer_headers(headers, keep_unset_conditions=True):
                if name in _UNSUPPORTED_HEADERS:
                    raise TypeError(f"read_items does not support initial_headers option '{name}'.")
        options = deepcopy(compose_options_from_kwargs(kwargs))
        # None means retry_write is not set.
        if "retry_write" in options and options["retry_write"] is None:
            del options["retry_write"]
        if "timeout" in kwargs:
            options["timeout"] = kwargs.pop("timeout")
        if kwargs or set(options) - _READ_MANY_OPTIONS:
            names = sorted(set(kwargs) | (set(options) - _READ_MANY_OPTIONS))
            raise TypeError(f"read_items does not support these options: {', '.join(names)}")
        count = options.get("maxItemCount")
        # Only a plain int is accepted; bool and int subclasses are rejected.
        builtin_int = type(count) is int  # pylint: disable=unidiomatic-typecheck
        if count is not None and not builtin_int:
            raise TypeError("read_items max_item_count must be an integer or None.")
        if count is not None and (count == 0 or count < -1):
            raise ValueError("read_items max_item_count must be a positive integer, -1, or None.")
        cache = options.get("maxIntegratedCacheStaleness")
        if cache is not None and (isinstance(cache, bool) or not isinstance(cache, int)):
            raise TypeError("read_items cache staleness must be an integer or None.")
        if cache is not None and cache < 0:
            raise ValueError("read_items cache staleness must be a nonnegative integer or None.")
        context.defaults.apply_to_options(options)
        self.headers, self.settings = build_request_headers_and_settings(options)
        self.cursor: Optional[_ItemFeedCursor] = None
        self.selection: tuple[ReadManyItem, ...] = ()
        self.definition: dict[str, Any] = {}
        self.indices: dict[tuple, list[int]] = {}
        self.rows: list[dict[str, Any]] = []
        self.accumulated = ResponseHeaderAccumulator()
        self.has_charge = False

    def initialize(self, metadata: ContainerMetadata) -> None:
        """Shape the requested keys for the container, then open the page cursor.

        :param ContainerMetadata metadata: The container's partition key definition.
        :rtype: None
        """
        self.definition = {
            "paths": metadata.partition_key_paths,
            "kind": metadata.partition_key_kind,
            "systemKey": metadata.system_key,
        }
        items = normalize_read_items(self.items, self.definition)
        self.indices = index_requested_items([(index, item_id, key) for index, (item_id, key) in enumerate(items)])
        self.selection = tuple(
            ReadManyItem(
                item_id,
                BindingPartitionKey("components", tuple(
                    Ellipsis if isinstance(value, _Undefined) else value for value in partition_key_components(key)
                )),
            )
            for item_id, key in items
        )
        remaining_timeout(self.deadline)
        self.cursor = self.adapter.create_item_feed_cursor()

    def consume(self, page: BackendPage) -> bool:
        """Check one page, add its rows and request charge, and say whether more pages follow.

        :param BackendPage page: One page returned for this read_items call.
        :return: True when another page should be fetched.
        :rtype: bool
        """
        envelope = process_backend_response(
            page_to_backend_response(page), response_state=self._client_context.response_state
        )
        rows = envelope.get("Documents")
        if not isinstance(rows, list) or any(not isinstance(row, dict) for row in rows):
            raise ValueError("read_items received an invalid Documents response.")
        headers = envelope.get_response_headers()
        self.has_charge = self.has_charge or "x-ms-request-charge" in headers
        self.accumulated(headers, None)
        self.rows.extend(rows)
        if not isinstance(page.has_more, bool):
            raise RuntimeError("The read_items response did not indicate whether more pages are available.")
        remaining_timeout(self.deadline)
        return page.has_more

    def prepared(self) -> PreparedPageRequest:
        """Build the request for the next page, with the time that is left.

        :return: The page request.
        :rtype: ~azure.cosmos._backend.contracts.PreparedPageRequest
        """
        remaining = remaining_timeout(self.deadline)
        settings = self.settings if remaining is None else replace(self.settings, timeout_seconds=remaining)
        return PreparedPageRequest(
            op="read_items",
            container_link=self.container_link,
            read_many_items=self.selection,
            headers=self.headers,
            settings=settings,
            cursor=self.cursor,
        )

    def finish(self) -> CosmosList:
        """Sort the rows into request order, record the headers, and call the hook.

        The result carries only the total request charge as a header. The hook
        is not called when no items were requested.

        :return: The items found, in request order.
        :rtype: ~azure.cosmos.CosmosList
        """
        indexed = index_query_results(self.rows, self.indices, self.definition) if self.items else []
        indexed.sort(key=lambda entry: entry[0])
        headers = CaseInsensitiveDict()
        if self.has_charge:
            headers["x-ms-request-charge"] = str(self.accumulated.charge)
        result = CosmosList([item for _, item in indexed], response_headers=headers)
        self._client_context.response_state.last_response_headers = CaseInsensitiveDict(headers)
        return complete_read_items_response(result, self.hook if self.items else None, self.deadline)


def _fetch_page(request: ReadManyRequest[CosmosAdapter]) -> bool:
    """Fetch and add one page; look up the container first if this is the first page.

    :param ReadManyRequest request: The read_items call in progress.
    :return: True when another page should be fetched.
    :rtype: bool
    """
    if request.cursor is None:
        # Resolve the container before the first page, so a lookup failure is logged and traced.
        request.initialize(
            request.adapter.get_container_metadata(request.container_link, deadline=request.deadline, op="read_items")
        )
    pages = request.adapter.execute_pages(request.prepared(), deadline=request.deadline)
    try:
        page = next(pages)
    except StopIteration as error:
        raise RuntimeError("read_items ended before the expected page was returned.") from error
    finally:
        close = getattr(pages, "close", None)
        if close is not None:
            close()
    return request.consume(page)


def read_items(
    context: Optional[CosmosClientContext[CosmosAdapter]],
    container_link: str,
    items: Any,
    kwargs: dict[str, Any],
) -> CosmosList:
    """Read many items by (id, partition key) and return them in request order.

    :param context: The client context of the container, or None for a hand-built container.
    :type context: CosmosClientContext or None
    :param str container_link: Link of the container to read from.
    :param Any items: Sequence of (id, partition key) pairs.
    :param dict[str, Any] kwargs: The caller's read_items keywords.
    :return: The items found, in request order; missing items are left out.
    :rtype: ~azure.cosmos.CosmosList
    """
    if context is None:
        raise RuntimeError("read_items requires a container client created from a CosmosClient.")
    request = ReadManyRequest(context, container_link, items, kwargs)
    try:
        if request.items:
            while _fetch_page(request):
                pass
        return request.finish()
    finally:
        request.cursor = None
