# The MIT License (MIT)
# Copyright (c) 2021 Microsoft Corporation

# Permission is hereby granted, free of charge, to any person obtaining a copy
# of this software and associated documentation files (the "Software"), to deal
# in the Software without restriction, including without limitation the rights
# to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
# copies of the Software, and to permit persons to whom the Software is
# furnished to do so, subject to the following conditions:

# The above copyright notice and this permission notice shall be included in all
# copies or substantial portions of the Software.

# THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
# IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
# FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
# AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
# LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
# OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
# SOFTWARE.

"""Create, read, update and delete items in the Azure Cosmos DB SQL API service.
"""
import asyncio  # pylint: disable=do-not-import-asyncio
from datetime import datetime
from typing import (Any, Mapping, Optional, Sequence, Union, Tuple, cast, overload,
                    Callable)
from typing_extensions import Literal

from azure.core import MatchConditions
from azure.core.async_paging import AsyncItemPaged
from azure.core.tracing.decorator import distributed_trace
from azure.core.tracing.decorator_async import distributed_trace_async  # type: ignore

from .._helpers._resource_conditions import check_conditions, reject_item_conditions, IF_NONE_MATCH
from .._backend._resource_request import budget, locked_async, resource_options, request_async as resource_request
from .._helpers._resource_throughput import throughput_operation_async as throughput_operation
from ._helpers._feed_paging import feed_pager
from ._helpers._change_feed import change_feed_pager
from .._helpers._feed_ranges import is_feed_range_subset
from ._helpers import _feed_ranges as feed_ranges
from ._cosmos_client_connection_async import CosmosClientConnection
from ._scripts import ScriptsProxy
from .. import _utils as utils
from .._base import (_build_properties_cache,
                     build_options as _build_options)

from .._cosmos_responses import CosmosDict, CosmosList, CosmosAsyncItemPaged
from .._global_secondary_index import _normalize_gsi_container_properties
from .._constants import _Constants as Constants
from .._session_token_helpers import get_latest_session_token
from ..exceptions import CosmosHttpResponseError
from ..offer import ThroughputProperties
from ..partition_key import (PartitionKeyType,
                             _return_undefined_or_empty_partition_key, NonePartitionKeyValue, NullPartitionKeyValue)

__all__ = ("ContainerProxy",)

# pylint: disable=protected-access,too-many-lines,line-too-long
# pylint: disable=missing-client-constructor-parameter-credential,missing-client-constructor-parameter-kwargs
# pylint: disable=too-many-public-methods
# pylint: disable=docstring-keyword-should-match-keyword-only
# cspell:ignore rerank reranker reranking


class ContainerProxy:
    """An interface to interact with a specific DB Container.

    This class should not be instantiated directly. Instead, use the
    :func:`~azure.cosmos.aio.database.DatabaseProxy.get_container_client` method to get an existing
    container, or the :func:`~azure.cosmos.aio.database.DatabaseProxy.create_container` method to create a
    new container.

    A container in an Azure Cosmos DB SQL API database is a collection of
    documents, each of which is represented as an Item.

    :ivar str id: ID (name) of the container
    :ivar str session_token: The session token for the container.
    """

    def __init__(
        self,
        client_connection: CosmosClientConnection,
        database_link: str,
        id: str,
        properties: Optional[dict[str, Any]] = None
    ) -> None:
        self.client_connection = client_connection
        self.container_cache_lock = asyncio.Lock()
        self.id = id
        self.database_link = database_link
        self.container_link = "{}/colls/{}".format(database_link, self.id)
        self._is_system_key: Optional[bool] = None
        self._scripts: Optional[ScriptsProxy] = None
        if properties:
            self.client_connection._set_container_properties_cache(self.container_link,
                                                                   _build_properties_cache(properties,
                                                                                           self.container_link))

    def __repr__(self) -> str:
        return "<ContainerProxy [{}]>".format(self.container_link)[:1024]

    async def _get_properties_with_options(self, options: Optional[dict[str, Any]] = None) -> dict[str, Any]:
        kwargs = {}
        if options:
            if "excludedLocations" in options:
                kwargs['excluded_locations'] = options['excludedLocations']
            if Constants.OperationStartTime in options:
                kwargs[Constants.OperationStartTime] = options[Constants.OperationStartTime]
            if Constants.Kwargs.TIMEOUT in options:
                kwargs[Constants.Kwargs.TIMEOUT] = options[Constants.Kwargs.TIMEOUT]
            if Constants.Kwargs.READ_TIMEOUT in options:
                kwargs[Constants.Kwargs.READ_TIMEOUT] = options[Constants.Kwargs.READ_TIMEOUT]

        return await self._get_properties(**kwargs)

    async def _get_properties(self, **kwargs: Any) -> dict[str, Any]:
        if self.container_link not in self.client_connection._container_properties_cache:
            lock = self.client_connection.item_client.metadata_lock(self.container_link, self.container_cache_lock)
            async with locked_async(lock, kwargs.get("_resource_deadline")):
                if self.container_link not in self.client_connection._container_properties_cache:
                    await self.read(**kwargs)
        return self.client_connection._container_properties_cache[self.container_link]

    @property
    async def is_system_key(self) -> bool:
        if self._is_system_key is None:
            properties = await self._get_properties()
            self._is_system_key = (
                properties["partitionKey"]["systemKey"] if "systemKey" in properties["partitionKey"] else False
            )
        return self._is_system_key

    def __get_client_container_caches(self) -> dict[str, dict[str, Any]]:
        return self.client_connection._container_properties_cache

    @property
    def scripts(self) -> ScriptsProxy:
        if self._scripts is None:
            self._scripts = ScriptsProxy(self, self.client_connection, self.container_link)
        return self._scripts

    def _get_document_link(self, item_or_link: Union[str, Mapping[str, Any]]) -> str:
        if isinstance(item_or_link, str):
            return "{}/docs/{}".format(self.container_link, item_or_link)
        return item_or_link["_self"]

    def _get_conflict_link(self, conflict_or_link: Union[str, Mapping[str, Any]]) -> str:
        if isinstance(conflict_or_link, str):
            return "{}/conflicts/{}".format(self.container_link, conflict_or_link)
        return conflict_or_link["_self"]

    async def _set_partition_key(
        self,
        partition_key: PartitionKeyType
    ) -> PartitionKeyType:
        if partition_key == NonePartitionKeyValue:
            return _return_undefined_or_empty_partition_key(await self.is_system_key)
        if partition_key == NullPartitionKeyValue:
            return None
        return cast(Union[str, int, float, bool, list[Union[str, int, float, bool]]], partition_key)

    @distributed_trace_async
    @check_conditions(IF_NONE_MATCH)
    async def read(
        self,
        *,
        populate_partition_key_range_statistics: Optional[bool] = None,
        populate_quota_info: Optional[bool] = None,
        priority: Optional[Literal["High", "Low"]] = None,
        initial_headers: Optional[dict[str, str]] = None,
        response_hook: Optional[Callable[[Mapping[str, str], Optional[dict[str, Any]]], None]] = None,
        read_consistency_strategy: Optional[str] = None,
        **kwargs: Any
    ) -> CosmosDict:
        """Read the container properties.

        All optional arguments must be passed by keyword. Session/query-metrics
        options are rejected.
        Unsupported settings raise ``TypeError``.
        The response hook receives independent copies of the response headers
        and container properties, including nested values.

        :keyword str read_consistency_strategy: Read strategy override. None inherits the client default.
        :keyword bool populate_partition_key_range_statistics: Include partition key range
            statistics in the returned container properties.
        :keyword bool populate_quota_info: Include collection storage quota and usage response headers.
        :keyword dict[str, str] initial_headers: Initial headers to be sent as part of the request.
        :keyword response_hook: A response hook invoked after success with copied headers and properties,
            or ``None`` for the properties when the container is not modified (HTTP 304).
            Must be synchronous; non-callable values and async hooks are rejected before sending the request.
        :paramtype response_hook: Callable[[Mapping[str, str], Optional[dict[str, Any]]], None]
        :keyword Literal["High", "Low"] priority: Priority based execution allows users to set a priority for each
            request. Once the user has reached their provisioned throughput, low priority requests are throttled
            before high priority requests start getting throttled. Feature must first be enabled at the account level.
        :raises ~azure.cosmos.exceptions.CosmosHttpResponseError: Raised if the container couldn't be retrieved.
            This includes if the container does not exist.
        :raises TypeError: A positional argument, retired option, unsupported setting, or invalid hook is supplied.
            ``no_response`` and ``max_item_count`` are rejected for any value, including inside
            ``request_options`` or ``feed_options``: this reads one resource's properties.
        :returns: Container properties with response headers available through ``get_response_headers()``.
        :rtype: ~azure.cosmos.CosmosDict
        """
        if priority is not None:
            kwargs['priority'] = priority
        if initial_headers is not None:
            kwargs['initial_headers'] = initial_headers
        kwargs['response_hook'] = response_hook
        if read_consistency_strategy is not None:
            kwargs['read_consistency_strategy'] = read_consistency_strategy
        request_options = resource_options(kwargs)
        if populate_partition_key_range_statistics is not None:
            request_options["populatePartitionKeyRangeStatistics"] = populate_partition_key_range_statistics
        if populate_quota_info is not None:
            request_options["populateQuotaInfo"] = populate_quota_info
        _, deadline = budget(self.client_connection, kwargs, request_options)
        kwargs["_resource_deadline"] = deadline
        refresh_options = dict(request_options, _resource_deadline=deadline)
        container = await resource_request(self.client_connection, "read_container", self.container_link,
                                  None, request_options, kwargs)
        if not container:
            return container
        _normalize_gsi_container_properties(container)
        self.client_connection._set_container_properties_cache(self.container_link,  # pylint: disable=protected-access
                                                               _build_properties_cache(container, self.container_link))
        await self.client_connection.item_client.refresh_recreated_container_async(
            self.container_link, container.get("_rid"), refresh_options)
        return container
    @distributed_trace_async
    async def create_item(
        self,
        body: Mapping[str, Any],
        *,
        indexing_directive: Optional[int] = None,
        enable_automatic_id_generation: bool = False,
        session_token: Optional[str] = None,
        initial_headers: Optional[dict[str, str]] = None,
        priority: Optional[Literal["High", "Low"]] = None,
        no_response: Optional[bool] = None,
        throughput_bucket: Optional[int] = None,
        response_hook: Optional[Callable[[Mapping[str, str], dict[str, Any]], None]] = None,
        **kwargs: Any
    ) -> CosmosDict:
        """Create an item in the container.

        To update or replace an existing item, use the
        :func:`ContainerProxy.upsert_item` method.

        Only ``body`` may be positional. The caller's body is not modified.
        ``populate_query_metrics`` is rejected even when supplied as ``None``.
        ``etag`` and ``match_condition`` are rejected unless they are ``None``,
        which counts as not set. Automatically generated IDs are available
        in the returned item when a response body is requested.

        Options that belong to other operations, such as ``filter_predicate`` or
        ``max_item_count``, raise ``TypeError`` before any request is sent. This
        also applies to the same options passed in an options dictionary or as headers.

        :param Mapping[str, Any] body: A mapping representing the item to create.
        :keyword indexing_directive: Enumerates the possible values to indicate whether the document should
            be omitted from indexing. Possible values include: 0 for Default, 1 for Exclude, or 2 for Include.
        :paramtype indexing_directive: Union[int, ~azure.cosmos.documents.IndexingDirective]
        :keyword bool enable_automatic_id_generation: Enable automatic id generation if no id present.
        :keyword str session_token: Token for use with Session consistency.
        :keyword dict[str, str] initial_headers: Initial headers to be sent as part of the request.
        :keyword Sequence[str] excluded_locations: Excluded locations to be skipped from preferred locations. The locations
            in this list are specified as the names of the azure Cosmos locations like, 'West US', 'East US' and so on.
            If all preferred locations were excluded, primary/hub location will be used.
            This excluded_location will override existing excluded_locations in client level.
        :keyword response_hook: Called once on success with independent header and CosmosDict snapshots.
            The body is empty with ``no_response=True``; callback exceptions propagate without replay.
            Must be synchronous; async functions and async callable objects are rejected before dispatch.
        :paramtype response_hook: Callable[[Mapping[str, str], dict[str, Any]], None]
        :keyword Literal["High", "Low"] priority: Priority based execution allows users to set a priority for each
            request. Once the user has reached their provisioned throughput, low priority requests are throttled
            before high priority requests start getting throttled. Feature must first be enabled at the account level.
        :keyword bool no_response: Indicates whether service should be instructed to skip
            sending response payloads. When not specified explicitly here, the default value will be determined from
            client-level options.
        :keyword int throughput_bucket: The desired throughput bucket for the client.
        :keyword float timeout: Operation deadline in seconds. A value below one second is raised to one second.
        :raises TypeError: A retired keyword, invalid body type, non-string ID, or non-callable or async
            response hook was supplied, or an unsupported retry setting, connection timeout,
            or write-hedging strategy was supplied.
        :raises ValueError: The ID, JSON body, or timeout is invalid.
        :raises ~azure.cosmos.exceptions.CosmosResourceExistsError: The ID already exists in the logical partition.
        :returns: A CosmosDict containing the returned item, or an empty CosmosDict
            when write-response content is suppressed.
        :rtype: ~azure.cosmos.CosmosDict[str, Any]
        """
        return await self.client_connection.item_client.write_async(
            self, "create_item", response_hook,
            body=body, indexing_directive=indexing_directive,
            enable_automatic_id_generation=enable_automatic_id_generation, session_token=session_token,
            initial_headers=initial_headers, priority=priority, no_response=no_response,
            throughput_bucket=throughput_bucket, **kwargs,
        )

    @distributed_trace_async
    async def read_item(
        self,
        item: Union[str, Mapping[str, Any]],
        partition_key: PartitionKeyType,
        *,
        etag: Optional[str] = None,
        match_condition: Optional[MatchConditions] = None,
        session_token: Optional[str] = None,
        initial_headers: Optional[dict[str, str]] = None,
        max_integrated_cache_staleness_in_ms: Optional[int] = None,
        priority: Optional[Literal["High", "Low"]] = None,
        throughput_bucket: Optional[int] = None,
        availability_strategy: Optional[Union[bool, dict[str, Any]]] = None,
        response_hook: Optional[Callable[[Mapping[str, str], dict[str, Any]], None]] = None,
        read_consistency_strategy: Optional[str] = None,
        **kwargs: Any
    ) -> CosmosDict:
        """Get the item identified by `item`.

        :param item: The ID (name) or dict representing item to retrieve.
        :type item: Union[str, dict[str, Any]]
        :param partition_key: Partition key for the item to retrieve. If the partition key is set to None, it will try
            to fetch an item with a partition key of null. To learn more about using partition keys, see `here
            <https://github.com/Azure/azure-sdk-for-python/blob/main/sdk/cosmos/azure-cosmos/docs/PartitionKeys.md>`_.
        :type partition_key: ~azure.cosmos.partition_key.PartitionKeyType
        :keyword str etag: ETag for a conditional read.
        :keyword match_condition: Use IfModified with an ETag, or IfMissing for a wildcard condition.
        :paramtype match_condition: ~azure.core.MatchConditions
        :keyword str read_consistency_strategy: Read strategy override, or None to inherit the client default.
        :keyword float timeout: Operation deadline in seconds. A value below one second is raised to one second.
        :keyword bool logging_enable: Log response diagnostics at DEBUG, or INFO when the client
            enables diagnostics logging.
        :keyword ~logging.Logger logger: Logger to use for this read's diagnostics instead of the client's logger.
        :note: ``read_item`` does not support custom transport, proxy, or certificate settings.
            It verifies the server certificate even when ``connection_verify=False``.
        :keyword str session_token: Token for use with Session consistency.
        :keyword dict[str, str] initial_headers: Initial headers to be sent as part of the request.
        :keyword response_hook: Synchronous callback invoked once on success with independent headers and body.
        :paramtype response_hook: Callable[[Mapping[str, str], dict[str, Any]], None]
        :keyword int max_integrated_cache_staleness_in_ms: The max cache staleness for the integrated cache in
            milliseconds. For accounts configured to use the integrated cache, using Session or Eventual consistency,
            responses are guaranteed to be no staler than this value.
        :keyword Literal["High", "Low"] priority: Priority based execution allows users to set a priority for each
            request. Once the user has reached their provisioned throughput, low priority requests are throttled
            before high priority requests start getting throttled. Feature must first be enabled at the account level.
        :keyword int throughput_bucket: The desired throughput bucket for the client.
        :keyword Sequence[str] excluded_locations: Excluded locations to be skipped from preferred locations. The locations
            in this list are specified as the names of the azure Cosmos locations like, 'West US', 'East US' and so on.
            If all preferred locations were excluded, primary/hub location will be used.
            This excluded_location will override existing excluded_locations in client level.
        :keyword Union[bool, dict[str, Any]] availability_strategy: Enables an availability strategy by using cross-region request hedging.
            Use True, False, or a dict with ``threshold_ms``. If omitted, uses the client's setting; if that is
            not set either, hedging is on when the account has two or more regions it can read from.
        :raises ~azure.cosmos.exceptions.CosmosHttpResponseError: The given item couldn't be retrieved.
        :returns: A CosmosDict representing the retrieved item.
        :rtype: ~azure.cosmos.CosmosDict[str, Any]

        .. admonition:: Example:

            .. literalinclude:: ../samples/examples_async.py
                :start-after: [START update_item]
                :end-before: [END update_item]
                :language: python
                :dedent: 0
                :caption: Get an item from the database and update one of its properties:
                :name: update_item
        """
        return await self.client_connection.item_client.read_async(
            self, item, partition_key, response_hook, etag=etag, match_condition=match_condition,
            session_token=session_token, initial_headers=initial_headers, priority=priority,
            throughput_bucket=throughput_bucket, availability_strategy=availability_strategy,
            max_integrated_cache_staleness_in_ms=max_integrated_cache_staleness_in_ms,
            read_consistency_strategy=read_consistency_strategy, **kwargs,
        )

    @distributed_trace
    def read_all_items(
        self,
        *,
        max_item_count: Optional[int] = None,
        session_token: Optional[str] = None,
        initial_headers: Optional[dict[str, str]] = None,
        max_integrated_cache_staleness_in_ms: Optional[int] = None,
        priority: Optional[Literal["High", "Low"]] = None,
        throughput_bucket: Optional[int] = None,
        response_hook: Optional[Callable[[Mapping[str, str], dict[str, Any]], None]] = None,
        read_consistency_strategy: Optional[str] = None,
        **kwargs: Any
    ) -> AsyncItemPaged[dict[str, Any]]:
        """List all the items in the container.

        Metadata and pages are fetched lazily. All arguments are keyword-only.
        The iterator keeps its place across partitions. Continue using
        the same iterator: continuation tokens and resuming a new iterator are
        not supported. A new enumeration starts from the beginning. To save
        progress and resume later, use ``query_items`` to select all items instead.
        Unsupported settings raise ``TypeError``. Query metrics are
        not accepted, including an explicit ``populate_query_metrics=None``.

        :keyword str read_consistency_strategy: Read strategy override. None inherits the client default.
        :keyword float timeout: Time limit in seconds for each page fetch, including the container
            lookup, query planning and any empty pages the SDK reads first. Must be finite and at least
            one second. Time your code spends between pages does not count.
        :keyword int max_item_count: Requested page size, not a total result limit.
            Use a positive integer, -1 for a service-selected size, or None for the default.
        :keyword str session_token: Token for use with Session consistency.
        :keyword dict[str, str] initial_headers: Initial headers to be sent as part of the request.
        :keyword response_hook: Called once per fetched public page with independent
            headers and a deep copy of the Documents envelope. Callback failures
            make the iterator unusable; a new enumeration starts from the beginning.
        :paramtype response_hook: Callable[[Mapping[str, str], dict[str, Any]], None]
        :keyword int max_integrated_cache_staleness_in_ms: The max cache staleness for the integrated cache in
            milliseconds. For accounts configured to use the integrated cache, using Session or Eventual consistency,
            responses are guaranteed to be no staler than this value.
        :keyword Literal["High", "Low"] priority: Priority based execution allows users to set a priority for each
            request. Once the user has reached their provisioned throughput, low priority requests are throttled
            before high priority requests start getting throttled. Feature must first be enabled at the account level.
        :keyword int throughput_bucket: The desired throughput bucket for the client.
        :keyword Sequence[str] excluded_locations: Excluded locations to be skipped from preferred locations. The locations
            in this list are specified as the names of the azure Cosmos locations like, 'West US', 'East US' and so on.
            If all preferred locations were excluded, primary/hub location will be used.
            This excluded_location will override existing excluded_locations in client level.
        :raises TypeError: ``availability_strategy`` was passed, even as ``None`` or ``False``.
            This option is not supported here.
        :returns: An AsyncItemPaged of items (dicts).
        :rtype: AsyncItemPaged[dict[str, Any]]
        """
        if read_consistency_strategy is not None:
            kwargs["read_consistency_strategy"] = read_consistency_strategy
        if session_token is not None:
            kwargs['session_token'] = session_token
        if initial_headers is not None:
            kwargs['initial_headers'] = initial_headers
        if priority is not None:
            kwargs['priority'] = priority
        if throughput_bucket is not None:
            kwargs["throughput_bucket"] = throughput_bucket

        if response_hook is not None:
            kwargs["response_hook"] = response_hook
        if max_item_count is not None:
            kwargs["max_item_count"] = max_item_count
        if max_integrated_cache_staleness_in_ms is not None:
            kwargs["max_integrated_cache_staleness_in_ms"] = max_integrated_cache_staleness_in_ms
        return feed_pager(self, kwargs, "read_all_items")

    @distributed_trace_async
    async def read_items(
            self,
            items: Sequence[Tuple[str, PartitionKeyType]],
            *,
            read_consistency_strategy: Optional[str] = None,
            session_token: Optional[str] = None,
            initial_headers: Optional[dict[str, str]] = None,
            excluded_locations: Optional[list[str]] = None,
            priority: Optional[Literal["High", "Low"]] = None,
            throughput_bucket: Optional[int] = None,
            max_integrated_cache_staleness_in_ms: Optional[int] = None,
            availability_strategy: Optional[Union[bool, dict[str, Any]]] = None,
            **kwargs: Any
    ) -> CosmosList:
        """Reads multiple items from the container.

        Reads the items with the given ID and partition key pairs.
        Request count and RU cost depend on partition placement and grouping.

        :param items: A list of tuples, where each tuple contains an item's ID and partition key.
        :type items: Sequence[Tuple[str, PartitionKeyType]]
        :keyword str read_consistency_strategy: Read strategy override. None inherits the client default.
        :keyword str session_token: Token for use with Session consistency.
        :keyword dict[str, str] initial_headers: Initial headers to be sent as part of the request.
        :keyword Sequence[str] excluded_locations: Excluded locations to be skipped from preferred locations.
        :keyword Literal["High", "Low"] priority: Priority based execution allows users to set a priority for each
            request. Once the user has reached their provisioned throughput, low priority requests are throttled
            before high priority requests start getting throttled. Feature must first be enabled at the account level.
        :keyword int throughput_bucket: The desired throughput bucket for the client.
        :keyword int max_integrated_cache_staleness_in_ms: The oldest cached result, in milliseconds, that the
            integrated cache may return. It applies only when the request goes through a dedicated gateway with
            Session or Eventual consistency; a cache miss still reads from the service backend. ``0`` and ``None``
            send no limit.
        :keyword Union[bool, dict[str, Any]] availability_strategy: Enables an availability strategy by using cross-region request hedging.
            Only an item that is the sole requested item in its physical partition is hedged. Items that
            share a physical partition with other requested items are read together and are not hedged.
            Can be True (use client config if present, otherwise use default values: threshold_ms=500),
            False (disable hedging even if client has it enabled),
            or a dict with key ``threshold_ms`` to override the client's configured availability strategy.
            If not provided, uses the client's configured strategy.
        :keyword response_hook: Optional synchronous callback receiving independent header and CosmosList snapshots once
            after success if any items were requested, even if none were found. Empty input skips the callback.
        :keyword float timeout: Time limit in seconds for the whole operation, including the container
            lookup and all result pages.
            Outstanding async work is cancelled and drained on failure or cancellation.
        :raises ~azure.cosmos.exceptions.CosmosHttpResponseError: The read-many operation failed.
        :returns: A CosmosList containing the retrieved items. Items that were not found are omitted from the list.
            The items that are returned preserve their relative order from the input ``items`` sequence. Because
            missing items are omitted, the result may contain fewer entries than were requested, so callers should
            not index the result positionally against the input; match on ID and partition key.
            Repeated pairs produce one result per occurrence. Empty input performs no network calls.
        :rtype: ~azure.cosmos.CosmosList
        """
        client = getattr(self.client_connection, "item_client", None)
        if client is None:
            raise RuntimeError("read_items requires a container client created from a CosmosClient.")
        return await client.read_many_async(
            self, items, session_token=session_token, initial_headers=initial_headers, priority=priority,
            throughput_bucket=throughput_bucket, availability_strategy=availability_strategy,
            excluded_locations=excluded_locations, max_integrated_cache_staleness_in_ms=max_integrated_cache_staleness_in_ms,
            read_consistency_strategy=read_consistency_strategy, **kwargs,
        )

    @overload
    def query_items(
            self,
            query: str,
            *,
            continuation_token_limit: Optional[int] = None,
            enable_cross_partition_query: Optional[bool] = None,
            enable_scan_in_query: Optional[bool] = None,
            full_text_score_scope: Optional[Literal["Local", "Global"]] = None,
            initial_headers: Optional[dict[str, str]] = None,
            max_integrated_cache_staleness_in_ms: Optional[int] = None,
            max_item_count: Optional[int] = None,
            parameters: Optional[list[dict[str, object]]] = None,
            partition_key: PartitionKeyType,
            populate_index_metrics: Optional[bool] = None,
            populate_query_metrics: Optional[bool] = None,
            populate_query_advice: Optional[bool] = None,
            priority: Optional[Literal["High", "Low"]] = None,
            response_hook: Optional[Callable[[Mapping[str, str], dict[str, Any]], None]] = None,
            session_token: Optional[str] = None,
            throughput_bucket: Optional[int] = None,
            availability_strategy: Optional[Union[bool, dict[str, Any]]] = None,
            read_consistency_strategy: Optional[str] = None,
            **kwargs: Any
    ) -> CosmosAsyncItemPaged:
        """Return all results matching the given `query`.

        You can use any value for the container name in the FROM clause, but
        often the container name is used. In the examples below, the container
        name is "products," and is aliased as "p" for easier referencing in
        the WHERE clause.

        :keyword str read_consistency_strategy: Read strategy override. None inherits the client default.
        :param str query: The Azure Cosmos DB SQL query to execute.
        :keyword int continuation_token_limit: The size limit in kb of the response continuation token in the query
            response. Valid values are positive integers.
            A value of 0 is the same as not passing a value (default no limit).
        :keyword bool enable_cross_partition_query: Allows execution across partitions.
        :keyword bool enable_scan_in_query: Allow scan on the queries which couldn't be served as
            indexing was opted out on the requested paths.
        :keyword Sequence[str] excluded_locations: Excluded locations to be skipped from preferred locations. The locations
            in this list are specified as the names of the Azure Cosmos locations like, 'West US', 'East US' and so on.
            If all preferred locations were excluded, primary/hub location will be used.
            This excluded_location will override existing excluded_locations in client level.
        :keyword Literal["Local", "Global"] full_text_score_scope: Sets the scope for computing BM25 statistics used
            by FullTextScore in hybrid search queries. When set to "Global" (default), BM25 statistics are computed
            across all documents in the container. When set to "Local", statistics are computed only over the subset
            of documents within the partition key values specified in the query.
        :keyword dict[str, str] initial_headers: Initial headers to be sent as part of the request.
        :keyword int max_integrated_cache_staleness_in_ms: The max cache staleness for the integrated cache in
            milliseconds. For accounts configured to use the integrated cache, using Session or Eventual consistency,
            responses are guaranteed to be no staler than this value.
        :keyword int max_item_count: Max number of items to be returned in the enumeration operation.
        :keyword parameters: Optional array of parameters to the query.
            Each parameter is a dict() with 'name' and 'value' keys.
            Ignored if no query is provided.
        :paramtype parameters: [list[dict[str, object]]]
        :keyword partition_key: Partition key at which the query request is targeted. If the partition key is set to
            None, it will perform a cross partition query. To learn more about using partition keys, see `here
            <https://github.com/Azure/azure-sdk-for-python/blob/main/sdk/cosmos/azure-cosmos/docs/PartitionKeys.md>`_.
        :paramtype partition_key: ~azure.cosmos.partition_key.PartitionKeyType
        :keyword bool populate_index_metrics: Used to obtain the index metrics to understand how the query engine used
            existing indexes and how it could use potential new indexes. Please note that this option will incur
            overhead, so it should be enabled only when debugging slow queries.
        :keyword bool populate_query_metrics: Enable returning query metrics in response headers.
        :keyword bool populate_query_advice: Used to obtain the query advice to understand aspects of the query that can
            be optimized. Please note that this option will incur additional latency overhead, so it should be enabled
            when debugging queries.
        :keyword Literal["High", "Low"] priority: Priority based execution allows users to set a priority for each
            request. Once the user has reached their provisioned throughput, low priority requests are throttled
            before high priority requests start getting throttled. Feature must first be enabled at the account level.
        :keyword response_hook: A callable invoked with the response metadata.
        :paramtype response_hook: Callable[[Mapping[str, str], dict[str, Any]], None]
        :keyword str session_token: Token for use with Session consistency.
        :keyword int throughput_bucket: The desired throughput bucket for the client.
        :keyword Union[bool, dict[str, Any]] availability_strategy: Enables an availability strategy by using cross-region request hedging.
            Only queries with a complete ``partition_key`` are hedged. Queries across partitions, with
            ``feed_range``, or with part of a hierarchical partition key are not hedged.
            Can be True (use client config if present, otherwise use default values: threshold_ms=500),
            False (disable hedging even if client has it enabled),
            or a dict with key ``threshold_ms`` to override the client's configured availability strategy.
            If not provided, uses the client's configured strategy.
        :returns: An async iterable of query results; pages are fetched during iteration.
        :rtype: CosmosAsyncItemPaged

        .. admonition:: Example:

            .. literalinclude:: ../samples/examples_async.py
                :start-after: [START query_items]
                :end-before: [END query_items]
                :language: python
                :dedent: 0
                :caption: Get all products that have not been discontinued:

            .. literalinclude:: ../samples/examples_async.py
                :start-after: [START query_items_param]
                :end-before: [END query_items_param]
                :language: python
                :dedent: 0
                :caption: Parameterized query to get all products that have been discontinued:
        """
        ...

    @overload
    def query_items(
            self,
            query: str,
            *,
            continuation_token_limit: Optional[int] = None,
            enable_cross_partition_query: Optional[bool] = None,
            enable_scan_in_query: Optional[bool] = None,
            feed_range: dict[str, Any],
            full_text_score_scope: Optional[Literal["Local", "Global"]] = None,
            initial_headers: Optional[dict[str, str]] = None,
            max_integrated_cache_staleness_in_ms: Optional[int] = None,
            max_item_count: Optional[int] = None,
            parameters: Optional[list[dict[str, object]]] = None,
            populate_index_metrics: Optional[bool] = None,
            populate_query_metrics: Optional[bool] = None,
            populate_query_advice: Optional[bool] = None,
            priority: Optional[Literal["High", "Low"]] = None,
            response_hook: Optional[Callable[[Mapping[str, str], dict[str, Any]], None]] = None,
            session_token: Optional[str] = None,
            throughput_bucket: Optional[int] = None,
            availability_strategy: Optional[Union[bool, dict[str, Any]]] = None,
            read_consistency_strategy: Optional[str] = None,
            **kwargs: Any
    ) -> CosmosAsyncItemPaged:
        """Return all results matching the given `query`.

        You can use any value for the container name in the FROM clause, but
        often the container name is used. In the examples below, the container
        name is "products," and is aliased as "p" for easier referencing in
        the WHERE clause.

        :keyword str read_consistency_strategy: Read strategy override. None inherits the client default.
        :param str query: The Azure Cosmos DB SQL query to execute.
        :keyword int continuation_token_limit: The size limit in kb of the response continuation token in the query
            response. Valid values are positive integers.
            A value of 0 is the same as not passing a value (default no limit).
        :keyword bool enable_cross_partition_query: Allows execution across partitions.
        :keyword bool enable_scan_in_query: Allow scan on the queries which couldn't be served as
            indexing was opted out on the requested paths.
        :keyword list[str] excluded_locations: Excluded locations to be skipped from preferred locations. The locations
            in this list are specified as the names of the Azure Cosmos locations like, 'West US', 'East US' and so on.
            If all preferred locations were excluded, primary/hub location will be used.
            This excluded_location will override existing excluded_locations in client level.
        :keyword dict[str, Any] feed_range: The feed range that is used to define the scope.
        :keyword Literal["Local", "Global"] full_text_score_scope: Sets the scope for computing BM25 statistics used
            by FullTextScore in hybrid search queries. When set to "Global" (default), BM25 statistics are computed
            across all documents in the container. When set to "Local", statistics are computed only over the subset
            of documents within the partition key values specified in the query.
        :keyword dict[str, str] initial_headers: Initial headers to be sent as part of the request.
        :keyword int max_integrated_cache_staleness_in_ms: The max cache staleness for the integrated cache in
            milliseconds. For accounts configured to use the integrated cache, using Session or Eventual consistency,
            responses are guaranteed to be no staler than this value.
        :keyword int max_item_count: Max number of items to be returned in the enumeration operation.
        :keyword parameters: Optional array of parameters to the query.
            Each parameter is a dict() with 'name' and 'value' keys.
            Ignored if no query is provided.
        :paramtype parameters: [list[dict[str, object]]]
        :keyword bool populate_index_metrics: Used to obtain the index metrics to understand how the query engine used
            existing indexes and how it could use potential new indexes. Please note that this option will incur
            overhead, so it should be enabled only when debugging slow queries.
        :keyword bool populate_query_metrics: Enable returning query metrics in response headers.
        :keyword bool populate_query_advice: Used to obtain the query advice to understand aspects of the query that can
            be optimized. Please note that this option will incur additional latency overhead, so it should be enabled
            when debugging queries.
        :keyword Literal["High", "Low"] priority: Priority based execution allows users to set a priority for each
            request. Once the user has reached their provisioned throughput, low priority requests are throttled
            before high priority requests start getting throttled. Feature must first be enabled at the account level.
        :keyword response_hook: A callable invoked with the response metadata.
        :paramtype response_hook: Callable[[Mapping[str, str], dict[str, Any]], None]
        :keyword str session_token: Token for use with Session consistency.
        :keyword int throughput_bucket: The desired throughput bucket for the client.
        :keyword Union[bool, dict[str, Any]] availability_strategy: Enables an availability strategy by using cross-region request hedging.
            Only queries with a complete ``partition_key`` are hedged. Queries across partitions, with
            ``feed_range``, or with part of a hierarchical partition key are not hedged.
            Can be True (use client config if present, otherwise use default values: threshold_ms=500),
            False (disable hedging even if client has it enabled),
            or a dict with key ``threshold_ms`` to override the client's configured availability strategy.
            If not provided, uses the client's configured strategy.
        :returns: An Iterable of items (dicts).
        :rtype: CosmosAsyncItemPaged

        .. admonition:: Example:

            .. literalinclude:: ../samples/examples_async.py
                :start-after: [START query_items]
                :end-before: [END query_items]
                :language: python
                :dedent: 0
                :caption: Get all products that have not been discontinued:

            .. literalinclude:: ../samples/examples_async.py
                :start-after: [START query_items_param]
                :end-before: [END query_items_param]
                :language: python
                :dedent: 0
                :caption: Parameterized query to get all products that have been discontinued:
        """
        ...

    @overload
    def query_items(
            self,
            query: str,
            *,
            continuation_token_limit: Optional[int] = None,
            enable_cross_partition_query: Optional[bool] = None,
            enable_scan_in_query: Optional[bool] = None,
            full_text_score_scope: Optional[Literal["Local", "Global"]] = None,
            initial_headers: Optional[dict[str, str]] = None,
            max_integrated_cache_staleness_in_ms: Optional[int] = None,
            max_item_count: Optional[int] = None,
            parameters: Optional[list[dict[str, object]]] = None,
            populate_index_metrics: Optional[bool] = None,
            populate_query_metrics: Optional[bool] = None,
            populate_query_advice: Optional[bool] = None,
            priority: Optional[Literal["High", "Low"]] = None,
            response_hook: Optional[Callable[[Mapping[str, str], dict[str, Any]], None]] = None,
            session_token: Optional[str] = None,
            throughput_bucket: Optional[int] = None,
            availability_strategy: Optional[Union[bool, dict[str, Any]]] = None,
            read_consistency_strategy: Optional[str] = None,
            **kwargs: Any
    ) -> CosmosAsyncItemPaged:
        """Return all results matching the given `query`.

        You can use any value for the container name in the FROM clause, but
        often the container name is used. In the examples below, the container
        name is "products," and is aliased as "p" for easier referencing in
        the WHERE clause.

        :keyword str read_consistency_strategy: Read strategy override. None inherits the client default.
        :param str query: The Azure Cosmos DB SQL query to execute.
        :keyword int continuation_token_limit: The size limit in kb of the response continuation token in the query
            response. Valid values are positive integers.
            A value of 0 is the same as not passing a value (default no limit).
        :keyword bool enable_cross_partition_query: Allows execution across partitions.
        :keyword bool enable_scan_in_query: Allow scan on the queries which couldn't be served as
            indexing was opted out on the requested paths.
        :keyword Sequence[str] excluded_locations: Excluded locations to be skipped from preferred locations. The locations
            in this list are specified as the names of the Azure Cosmos locations like, 'West US', 'East US' and so on.
            If all preferred locations were excluded, primary/hub location will be used.
            This excluded_location will override existing excluded_locations in client level.
        :keyword Literal["Local", "Global"] full_text_score_scope: Sets the scope for computing BM25 statistics used
            by FullTextScore in hybrid search queries. When set to "Global" (default), BM25 statistics are computed
            across all documents in the container. When set to "Local", statistics are computed only over the subset
            of documents within the partition key values specified in the query.
        :keyword Dict[str, str] initial_headers: Initial headers to be sent as part of the request.
        :keyword int max_integrated_cache_staleness_in_ms: The max cache staleness for the integrated cache in
            milliseconds. For accounts configured to use the integrated cache, using Session or Eventual consistency,
            responses are guaranteed to be no staler than this value.
        :keyword int max_item_count: Max number of items to be returned in the enumeration operation.
        :keyword parameters: Optional array of parameters to the query.
            Each parameter is a dict() with 'name' and 'value' keys.
            Ignored if no query is provided.
        :paramtype parameters: [List[Dict[str, object]]]
        :keyword bool populate_index_metrics: Used to obtain the index metrics to understand how the query engine used
            existing indexes and how it could use potential new indexes. Please note that this option will incur
            overhead, so it should be enabled only when debugging slow queries.
        :keyword bool populate_query_metrics: Enable returning query metrics in response headers.
        :keyword bool populate_query_advice: Used to obtain the query advice to understand aspects of the query that can
            be optimized. Please note that this option will incur additional latency overhead, so it should be enabled
            when debugging queries.
        :keyword Literal["High", "Low"] priority: Priority based execution allows users to set a priority for each
            request. Once the user has reached their provisioned throughput, low priority requests are throttled
            before high priority requests start getting throttled. Feature must first be enabled at the account level.
        :keyword response_hook: A callable invoked with the response metadata.
        :paramtype response_hook: Callable[[Mapping[str, str], Dict[str, Any]], None]
        :keyword str session_token: Token for use with Session consistency.
        :keyword int throughput_bucket: The desired throughput bucket for the client.
        :keyword Union[bool, dict[str, Any]] availability_strategy: Enables an availability strategy by using cross-region request hedging.
            Only queries with a complete ``partition_key`` are hedged. Queries across partitions, with
            ``feed_range``, or with part of a hierarchical partition key are not hedged.
            Can be True (use client config if present, otherwise use default values: threshold_ms=500),
            False (disable hedging even if client has it enabled),
            or a dict with key ``threshold_ms`` to override the client's configured availability strategy.
            If not provided, uses the client's configured strategy.
        :returns: An Iterable of items (dicts).
        :rtype: CosmosAsyncItemPaged

        .. admonition:: Example:

            .. literalinclude:: ../samples/examples_async.py
                :start-after: [START query_items]
                :end-before: [END query_items]
                :language: python
                :dedent: 0
                :caption: Get all products that have not been discontinued:

            .. literalinclude:: ../samples/examples_async.py
                :start-after: [START query_items_param]
                :end-before: [END query_items_param]
                :language: python
                :dedent: 0
                :caption: Parameterized query to get all products that have been discontinued:
        """
        ...

    @distributed_trace
    def query_items(
        self,
        *args: Any,
        enable_cross_partition_query: Optional[bool] = None,
        read_consistency_strategy: Optional[str] = None,
        **kwargs: Any
    ) -> CosmosAsyncItemPaged:
        """Return all results matching the given `query`.

        Iteration keeps its query plan across pages. Save a page's continuation
        token after consuming that page, and resume with the same query,
        parameters and scope. Queries scoped to one complete partition key return
        the service's continuation tokens unchanged; broader queries return
        continuation tokens made by the SDK.
        ``continuation_token_limit`` is sent to the service; for example,
        ``1`` requests a 1,024-byte limit on service tokens. It does not limit
        the size of the SDK's own tokens for broader queries. The SDK does not
        shorten tokens or reject them because of their size.
        Some query shapes can be read to the end but cannot be resumed; for them, reading
        the page iterator's continuation token raises ``ValueError``.
        Unrecognized keywords and options that are not supported for queries raise ``TypeError``. A query shape the
        SDK cannot run raises ``RuntimeError``.

        You can use any value for the container name in the FROM clause, but
        often the container name is used. In the examples below, the container
        name is "products," and is aliased as "p" for easier referencing in
        the WHERE clause.

        :keyword str read_consistency_strategy: Read strategy override. None inherits the client default.
        :param Any args: args
        :keyword int continuation_token_limit: The size limit in kb of the response continuation token in the query
            response. Valid values are positive integers.
            A value of 0 is the same as not passing a value (default no limit).
        :keyword bool enable_cross_partition_query: Allows execution across partitions.
            If omitted or None, queries without a partition key or feed range enable this automatically.
            Explicit False is preserved. True does not override the supplied partition scope.
        :keyword bool enable_scan_in_query: Allow scan on the queries which couldn't be served as
            indexing was opted out on the requested paths.
        :keyword Sequence[str] excluded_locations: Excluded locations to be skipped from preferred locations. The locations
            in this list are specified as the names of the Azure Cosmos locations like, 'West US', 'East US' and so on.
            If all preferred locations were excluded, primary/hub location will be used.
            This excluded_location will override existing excluded_locations in client level.
        :keyword dict[str, Any] feed_range: The feed range that is used to define the scope.
        :keyword dict[str, str] initial_headers: Initial headers to be sent as part of the request.
        :keyword int max_integrated_cache_staleness_in_ms: The max cache staleness for the integrated cache in
            milliseconds. For accounts configured to use the integrated cache, using Session or Eventual consistency,
            responses are guaranteed to be no staler than this value.
        :keyword int max_item_count: Max number of items to be returned in the enumeration operation.
        :keyword parameters: Optional array of parameters to the query.
            Each parameter is a dict() with 'name' and 'value' keys.
            Ignored if no query is provided.
        :paramtype parameters: [list[dict[str, object]]]
        :keyword partition_key: Partition key to query. Omit it or pass ``None`` to leave the query unscoped by key.
        :paramtype partition_key: ~azure.cosmos.partition_key.PartitionKeyType
        :keyword Literal["Local", "Global"] full_text_score_scope: Sets the scope for computing BM25 statistics used
            by FullTextScore in hybrid search queries. When set to "Global" (default), BM25 statistics are computed
            across all documents in the container. When set to "Local", statistics are computed only over the subset
            of documents within the partition key values specified in the query.
        :keyword bool populate_index_metrics: Used to obtain the index metrics to understand how the query engine used
            existing indexes and how it could use potential new indexes. Please note that this option will incur
            overhead, so it should be enabled only when debugging slow queries.
        :keyword bool populate_query_advice: Used to obtain the query advice to understand aspects of the query that can
            be optimized. Please note that this option will incur additional latency overhead, so it should be enabled
            when debugging queries.
        :keyword bool populate_query_metrics: Enable returning query metrics in response headers.
        :keyword Literal["High", "Low"] priority: Priority based execution allows users to set a priority for each
            request. Once the user has reached their provisioned throughput, low priority requests are throttled
            before high priority requests start getting throttled. Feature must first be enabled at the account level.
        :keyword response_hook: A callable invoked with the response metadata.
        :paramtype response_hook: Callable[[Mapping[str, str], dict[str, Any]], None]
        :keyword str session_token: Token for use with Session consistency.
        :keyword int throughput_bucket: The desired throughput bucket for the client.
        :keyword Union[bool, dict[str, Any]] availability_strategy: Enables an availability strategy by using cross-region request hedging.
            Only queries with a complete ``partition_key`` are hedged. Queries across partitions, with
            ``feed_range``, or with part of a hierarchical partition key are not hedged.
            Can be True (use client config if present, otherwise use default values: threshold_ms=500),
            False (disable hedging even if client has it enabled),
            or a dict with key ``threshold_ms`` to override the client's configured availability strategy.
            If not provided, uses the client's configured strategy.
        :returns: An Iterable of items (dicts).
        :rtype: CosmosAsyncItemPaged

        .. admonition:: Example:

            .. literalinclude:: ../samples/examples_async.py
                :start-after: [START query_items]
                :end-before: [END query_items]
                :language: python
                :dedent: 0
                :caption: Get all products that have not been discontinued:

            .. literalinclude:: ../samples/examples_async.py
                :start-after: [START query_items_param]
                :end-before: [END query_items_param]
                :language: python
                :dedent: 0
                :caption: Parameterized query to get all products that have been discontinued:
        """
        if read_consistency_strategy is not None:
            kwargs["read_consistency_strategy"] = read_consistency_strategy
        original_positional_arg_names = ["query"]
        utils.add_args_to_kwargs(original_positional_arg_names, args, kwargs)
        if enable_cross_partition_query is not None:
            kwargs["enable_cross_partition_query"] = enable_cross_partition_query
        return feed_pager(self, kwargs, "query_items")

    @overload
    def query_items_change_feed(
            self,
            *,
            partition_key: PartitionKeyType,
            max_item_count: Optional[int] = None,
            start_time: Optional[Union[datetime, Literal["Now", "Beginning"]]] = None,
            priority: Optional[Literal["High", "Low"]] = None,
            mode: Optional[Literal["LatestVersion", "AllVersionsAndDeletes"]] = None,
            response_hook: Optional[Callable[[Mapping[str, str], dict[str, Any]], None]] = None,
            read_consistency_strategy: Optional[str] = None,
            **kwargs: Any
    ) -> AsyncItemPaged[dict[str, Any]]:
        """Read the changes for one partition key.

        :keyword partition_key: Read the changes for this partition key only. Pass None for items whose
            partition key is null, or NonePartitionKeyValue for items that have no partition key.
        :paramtype partition_key: ~azure.cosmos.partition_key.PartitionKeyType
        :keyword int max_item_count: The largest number of items to return in one page. It does not limit the total.
        :keyword start_time: Where a new feed starts. "Now" (the default) reads only future changes,
            "Beginning" reads from the start, and a datetime starts at that time. The SDK converts a datetime to UTC.
        :paramtype start_time: Union[~datetime.datetime, Literal["Now", "Beginning"]]
        :keyword str read_consistency_strategy: Read strategy for this call. None uses the client default.
        :keyword Literal["High", "Low"] priority: Priority based execution allows users to set a priority for each
            request. Once the user has reached their provisioned throughput, low priority requests are throttled
            before high priority requests start getting throttled. Feature must first be enabled at the account level.
        :keyword mode: "LatestVersion" (the default) returns the latest version of each changed item.
            "AllVersionsAndDeletes" returns every change, including deletes, and a new feed in this mode must
            start at "Now". When you resume from a continuation token, the token sets the mode.
        :paramtype mode: Literal["LatestVersion", "AllVersionsAndDeletes"]
        :keyword Sequence[str] excluded_locations: Regions to skip, such as 'West US' or 'East US'. They replace
            the client's excluded locations for this call. If every preferred region is excluded, the primary
            region is used.
        :keyword response_hook: A synchronous function that receives the headers and body of each page.
        :paramtype response_hook: Callable[[Mapping[str, str], dict[str, Any]], None]
        :returns: An AsyncItemPaged of items (dicts), or change records for AllVersionsAndDeletes.
        :rtype: AsyncItemPaged[dict[str, Any]]
        """
        ...

    @overload
    def query_items_change_feed(
            self,
            *,
            feed_range: dict[str, Any],
            max_item_count: Optional[int] = None,
            start_time: Optional[Union[datetime, Literal["Now", "Beginning"]]] = None,
            priority: Optional[Literal["High", "Low"]] = None,
            mode: Optional[Literal["LatestVersion", "AllVersionsAndDeletes"]] = None,
            response_hook: Optional[Callable[[Mapping[str, str], dict[str, Any]], None]] = None,
            read_consistency_strategy: Optional[str] = None,
            **kwargs: Any
    ) -> AsyncItemPaged[dict[str, Any]]:
        """Read the changes for one feed range.

        :keyword dict[str, Any] feed_range: Read the changes for this feed range only. Use a feed range returned by
            read_feed_ranges or feed_range_from_partition_key.
        :keyword int max_item_count: The largest number of items to return in one page. It does not limit the total.
        :keyword start_time: Where a new feed starts. "Now" (the default) reads only future changes,
            "Beginning" reads from the start, and a datetime starts at that time. The SDK converts a datetime to UTC.
        :paramtype start_time: Union[~datetime.datetime, Literal["Now", "Beginning"]]
        :keyword str read_consistency_strategy: Read strategy for this call. None uses the client default.
        :keyword Literal["High", "Low"] priority: Priority based execution allows users to set a priority for each
            request. Once the user has reached their provisioned throughput, low priority requests are throttled
            before high priority requests start getting throttled. Feature must first be enabled at the account level.
        :keyword mode: "LatestVersion" (the default) returns the latest version of each changed item.
            "AllVersionsAndDeletes" returns every change, including deletes, and a new feed in this mode must
            start at "Now". When you resume from a continuation token, the token sets the mode.
        :paramtype mode: Literal["LatestVersion", "AllVersionsAndDeletes"]
        :keyword Sequence[str] excluded_locations: Regions to skip, such as 'West US' or 'East US'. They replace
            the client's excluded locations for this call. If every preferred region is excluded, the primary
            region is used.
        :keyword response_hook: A synchronous function that receives the headers and body of each page.
        :paramtype response_hook: Callable[[Mapping[str, str], dict[str, Any]], None]
        :returns: An AsyncItemPaged of items (dicts), or change records for AllVersionsAndDeletes.
        :rtype: AsyncItemPaged[dict[str, Any]]
        """
        ...

    @overload
    def query_items_change_feed(
            self,
            *,
            continuation: str,
            max_item_count: Optional[int] = None,
            priority: Optional[Literal["High", "Low"]] = None,
            response_hook: Optional[Callable[[Mapping[str, str], dict[str, Any]], None]] = None,
            read_consistency_strategy: Optional[str] = None,
            **kwargs: Any
    ) -> AsyncItemPaged[dict[str, Any]]:
        """Resume reading changes from a continuation token.

        :keyword str continuation: A token returned by this method for the same container. The token sets the
            mode, start and scope, so those keywords are not needed.
        :keyword int max_item_count: The largest number of items to return in one page. It does not limit the total.
        :keyword str read_consistency_strategy: Read strategy for this call. None uses the client default.
        :keyword Literal["High", "Low"] priority: Priority based execution allows users to set a priority for each
            request. Once the user has reached their provisioned throughput, low priority requests are throttled
            before high priority requests start getting throttled. Feature must first be enabled at the account level.
        :keyword Sequence[str] excluded_locations: Regions to skip, such as 'West US' or 'East US'. They replace
            the client's excluded locations for this call. If every preferred region is excluded, the primary
            region is used.
        :keyword response_hook: A synchronous function that receives the headers and body of each page.
        :paramtype response_hook: Callable[[Mapping[str, str], dict[str, Any]], None]
        :returns: An AsyncItemPaged of items (dicts), or change records for AllVersionsAndDeletes.
        :rtype: AsyncItemPaged[dict[str, Any]]
        """
        ...

    @overload
    def query_items_change_feed(
            self,
            *,
            max_item_count: Optional[int] = None,
            start_time: Optional[Union[datetime, Literal["Now", "Beginning"]]] = None,
            priority: Optional[Literal["High", "Low"]] = None,
            mode: Optional[Literal["LatestVersion", "AllVersionsAndDeletes"]] = None,
            response_hook: Optional[Callable[[Mapping[str, str], dict[str, Any]], None]] = None,
            read_consistency_strategy: Optional[str] = None,
            **kwargs: Any
    ) -> AsyncItemPaged[dict[str, Any]]:
        """Read the changes for the whole container.

        :keyword int max_item_count: The largest number of items to return in one page. It does not limit the total.
        :keyword start_time: Where a new feed starts. "Now" (the default) reads only future changes,
            "Beginning" reads from the start, and a datetime starts at that time. The SDK converts a datetime to UTC.
        :paramtype start_time: Union[~datetime.datetime, Literal["Now", "Beginning"]]
        :keyword str read_consistency_strategy: Read strategy for this call. None uses the client default.
        :keyword Literal["High", "Low"] priority: Priority based execution allows users to set a priority for each
            request. Once the user has reached their provisioned throughput, low priority requests are throttled
            before high priority requests start getting throttled. Feature must first be enabled at the account level.
        :keyword mode: "LatestVersion" (the default) returns the latest version of each changed item.
            "AllVersionsAndDeletes" returns every change, including deletes, and a new feed in this mode must
            start at "Now". When you resume from a continuation token, the token sets the mode.
        :paramtype mode: Literal["LatestVersion", "AllVersionsAndDeletes"]
        :keyword Sequence[str] excluded_locations: Regions to skip, such as 'West US' or 'East US'. They replace
            the client's excluded locations for this call. If every preferred region is excluded, the primary
            region is used.
        :keyword response_hook: A synchronous function that receives the headers and body of each page.
        :paramtype response_hook: Callable[[Mapping[str, str], dict[str, Any]], None]
        :returns: An AsyncItemPaged of items (dicts), or change records for AllVersionsAndDeletes.
        :rtype: AsyncItemPaged[dict[str, Any]]
        """
        ...

    @distributed_trace
    @reject_item_conditions(
        hint="To resume a change feed, use continuation with a token returned by query_items_change_feed."
    )
    def query_items_change_feed(
            self,
            *,
            read_consistency_strategy: Optional[str] = None,
            **kwargs: Any
    ) -> AsyncItemPaged[dict[str, Any]]:
        """Read the changes made to items in this container.

        Changes are in order within a logical partition, but not across the whole container.
        Arguments are checked when you call this method; requests are sent only when you read pages.

        When the feed has caught up, ``by_page()`` returns an empty page with a new continuation token
        and then stops. To check for new changes later, start a new pager from that token. Save a token
        only after you finish processing its page. If reading a page fails with an error that can be
        retried, keep using the same iterator. Otherwise, start a new one from the last token you saved.

        The scope must be inside one physical partition. For example, reading a whole container that has
        more than one physical partition raises ValueError when pages are read. To read such a container,
        read each range returned by read_feed_ranges. Only tokens returned by this method can be used to
        resume; other tokens, such as those from version 4 of this SDK, raise ValueError.

        :keyword str continuation: A token returned by this method for the same container. The token sets the
            mode, start and scope, so those keywords are not needed.
        :keyword dict[str, Any] feed_range: Read the changes for this feed range only. Use a feed range returned by
            read_feed_ranges or feed_range_from_partition_key.
        :keyword partition_key: Read the changes for this partition key only. Pass None for items whose
            partition key is null, or NonePartitionKeyValue for items that have no partition key.
        :paramtype partition_key: ~azure.cosmos.partition_key.PartitionKeyType
        :keyword int max_item_count: The largest number of items to return in one page. It does not limit the total.
        :keyword start_time: Where a new feed starts. "Now" (the default) reads only future changes,
            "Beginning" reads from the start, and a datetime starts at that time. The SDK converts a datetime to UTC.
        :paramtype start_time: Union[~datetime.datetime, Literal["Now", "Beginning"]]
        :keyword str read_consistency_strategy: Read strategy for this call. None uses the client default.
        :keyword Literal["High", "Low"] priority: Priority based execution allows users to set a priority for each
            request. Once the user has reached their provisioned throughput, low priority requests are throttled
            before high priority requests start getting throttled. Feature must first be enabled at the account level.
        :keyword mode: "LatestVersion" (the default) returns the latest version of each changed item.
            "AllVersionsAndDeletes" returns every change, including deletes, and a new feed in this mode must
            start at "Now". When you resume from a continuation token, the token sets the mode.
        :paramtype mode: Literal["LatestVersion", "AllVersionsAndDeletes"]
        :keyword Sequence[str] excluded_locations: Regions to skip, such as 'West US' or 'East US'. They replace
            the client's excluded locations for this call. If every preferred region is excluded, the primary
            region is used.
        :keyword response_hook: A synchronous function that receives the headers and body of each page.
        :paramtype response_hook: Callable[[Mapping[str, str], dict[str, Any]], None]
        :keyword float timeout: Time limit in seconds for reading one page.
        :raises TypeError: max_integrated_cache_staleness_in_ms or availability_strategy is passed, even as None.
        :returns: An AsyncItemPaged of items (dicts), or change records for AllVersionsAndDeletes.
        :rtype: AsyncItemPaged[dict[str, Any]]
        """
        if read_consistency_strategy is not None:
            kwargs["read_consistency_strategy"] = read_consistency_strategy
        return change_feed_pager(self, kwargs)

    @distributed_trace_async
    async def upsert_item(
        self,
        body: Mapping[str, Any],
        *,
        session_token: Optional[str] = None,
        initial_headers: Optional[dict[str, str]] = None,
        etag: Optional[str] = None,
        match_condition: Optional[MatchConditions] = None,
        priority: Optional[Literal["High", "Low"]] = None,
        no_response: Optional[bool] = None,
        throughput_bucket: Optional[int] = None,
        response_hook: Optional[Callable[[Mapping[str, str], dict[str, Any]], None]] = None,
        **kwargs: Any
    ) -> CosmosDict:
        """Insert or update the specified item.

        If the item already exists in the container, it is replaced. If the item
        does not already exist, it is inserted.

        :param Mapping[str, Any] body: A dict-like object representing the item to update or insert.
        :keyword str session_token: Token for use with Session consistency.
        :keyword dict[str, str] initial_headers: Initial headers to be sent as part of the request.
        :keyword str etag: An ETag value, or the wildcard character (*). Used to check if the resource
            has changed, and act according to the condition specified by the `match_condition` parameter.
        :keyword match_condition: The match condition to use upon the etag.
        :paramtype match_condition: ~azure.core.MatchConditions
        :keyword response_hook: A callable invoked with the response metadata.
        :paramtype response_hook: Callable[[Mapping[str, str], dict[str, Any]], None]
        :keyword Literal["High", "Low"] priority: Priority based execution allows users to set a priority for each
            request. Once the user has reached their provisioned throughput, low priority requests are throttled
            before high priority requests start getting throttled. Feature must first be enabled at the account level.
        :keyword bool no_response: Indicates whether service should be instructed to skip
            sending response payloads. When not specified explicitly here, the default value will be determined from
            client-level options.
        :keyword int throughput_bucket: The desired throughput bucket for the client.
        :keyword float timeout: Operation deadline in seconds. A value below one second is raised to one second.
        :keyword Sequence[str] excluded_locations: Excluded locations to be skipped from preferred locations. The locations
            in this list are specified as the names of the azure Cosmos locations like, 'West US', 'East US' and so on.
            If all preferred locations were excluded, primary/hub location will be used.
            This excluded_location will override existing excluded_locations in client level.
        :raises ValueError: The item has no ``id`` or its ``id`` is an empty string.
        :raises ~azure.cosmos.exceptions.CosmosHttpResponseError: The given item could not be upserted.
        :raises TypeError: The body is not a mapping, or ``retry_write`` (even ``None``) or
            ``availability_strategy`` (even ``None`` or ``False``) was passed.
        :returns: A CosmosDict containing the returned item, or an empty CosmosDict
            when write-response content is suppressed.
        :rtype: ~azure.cosmos.CosmosDict[str, Any]
        """
        return await self.client_connection.item_client.write_async(
            self, "upsert_item", response_hook,
            body=body, session_token=session_token, initial_headers=initial_headers, etag=etag,
            match_condition=match_condition, priority=priority, no_response=no_response,
            throughput_bucket=throughput_bucket, **kwargs,
        )

    @distributed_trace_async
    async def semantic_rerank(
        self,
        *,
        context: str,
        documents: list[str],
        options: Optional[dict[str, Any]] = None
    ) -> CosmosDict:
        """ **provisional** Rerank a list of documents using semantic reranking.

        This method uses a semantic reranker to score and reorder the provided documents
        based on their relevance to the given reranking context.

        :keyword str context: The reranking context or query string to use for reranking the documents.
        :keyword list[str] documents: A list of documents (as strings) to be reranked.
        :keyword dict[str, Any] options: Optional dictionary of additional request options to customize the semantic reranking process.

         Supported options:
         * **return_documents** (bool): Whether to return the document text in the response. If False, only scores and indices are returned. Default is True.
         * **top_k** (int): Maximum number of documents to return in the reranked results. If not specified, all documents are returned.
         * **batch_size** (int): Number of documents to process in each batch. Used for optimizing performance with large document sets.
         * **sort** (bool): Whether to sort the results by relevance score in descending order. Default is True.
         * **document_type** (str): Type of documents being reranked. Supported values are "string" and "json".
         * **target_paths** (str): If document_type is "json", the list of JSON paths to extract text from for reranking. Comma-separated string.

        :returns: A CosmosDict containing the reranking results. The structure typically includes results list with reranked documents and their relevance scores. Each result contains index, relevance_score, and optionally document.
        :rtype: ~azure.cosmos.CosmosDict[str, Any]
        :raises ~azure.cosmos.exceptions.CosmosHttpResponseError: If the semantic reranking operation fails.
        """

        inference_service = self.client_connection._get_inference_service()
        if inference_service is None:
            raise CosmosHttpResponseError(
                message="Semantic reranking requires AAD credentials (inference service not initialized).",
                response=None
            )

        result = await inference_service.rerank(
            reranking_context=context,
            documents=documents,
            semantic_reranking_options=options
        )

        return result
    @distributed_trace_async
    async def replace_item(
        self,
        item: Union[str, Mapping[str, Any]],
        body: Union[Mapping[str, Any], str, bytes, bytearray],
        *,
        session_token: Optional[str] = None,
        initial_headers: Optional[dict[str, str]] = None,
        etag: Optional[str] = None,
        match_condition: Optional[MatchConditions] = None,
        priority: Optional[Literal["High", "Low"]] = None,
        no_response: Optional[bool] = None,
        throughput_bucket: Optional[int] = None,
        response_hook: Optional[Callable[[Mapping[str, str], dict[str, Any]], None]] = None,
        **kwargs: Any
    ) -> CosmosDict:
        """Replaces the specified item if it exists in the container.

        If the item does not already exist in the container, an exception is raised.

        :param item: The ID (name) or dict representing item to be replaced.
        :type item: Union[str, dict[str, Any]]
        :param body: A mapping representing the item to replace, or the item already encoded as
            JSON text in ``str``, ``bytes`` or ``bytearray``.
        :type body: Union[Mapping[str, Any], str, bytes, bytearray]
        :keyword str session_token: Token for use with Session consistency.
        :keyword dict[str, str] initial_headers: Initial headers to be sent as part of the request.
        :keyword str etag: An ETag value, or the wildcard character (*). Used to check if the resource
            has changed, and act according to the condition specified by the `match_condition` parameter.
        :keyword match_condition: The match condition to use upon the etag.
        :paramtype match_condition: ~azure.core.MatchConditions
        :keyword response_hook: A callable invoked with the response metadata.
        :paramtype response_hook: Callable[[Mapping[str, str], dict[str, Any]], None]
        :keyword Literal["High", "Low"] priority: Priority based execution allows users to set a priority for each
            request. Once the user has reached their provisioned throughput, low priority requests are throttled
            before high priority requests start getting throttled. Feature must first be enabled at the account level.
        :keyword bool no_response: Indicates whether service should be instructed to skip
            sending response payloads. When not specified explicitly here, the default value will be determined from
            client-level options.
        :keyword int throughput_bucket: The desired throughput bucket for the client.
        :keyword float timeout: Operation deadline in seconds. A value below one second is raised to one second.
        :keyword Sequence[str] excluded_locations: Excluded locations to be skipped from preferred locations. The locations
            in this list are specified as the names of the azure Cosmos locations like, 'West US', 'East US' and so on.
            If all preferred locations were excluded, primary/hub location will be used.
            This excluded_location will override existing excluded_locations in client level.
        :raises ~azure.cosmos.exceptions.CosmosHttpResponseError: The replace operation failed or the item with
            given id does not exist.
        :raises TypeError: The body is not a mapping or a JSON object encoded as ``str``, ``bytes``
            or ``bytearray``, or ``retry_write`` (even ``None``) or ``availability_strategy``
            (even ``None`` or ``False``) was passed.
        :raises ValueError: An encoded body is not valid JSON or is not a JSON object.
        :returns: A CosmosDict containing the returned item, or an empty CosmosDict
            when write-response content is suppressed.
        :rtype: ~azure.cosmos.CosmosDict[str, Any]
        """
        return await self.client_connection.item_client.write_async(
            self, "replace_item", response_hook,
            item=item, body=body, session_token=session_token, initial_headers=initial_headers, etag=etag,
            match_condition=match_condition, priority=priority, no_response=no_response,
            throughput_bucket=throughput_bucket, **kwargs,
        )
    @distributed_trace_async
    async def patch_item(
        self,
        item: Union[str, dict[str, Any]],
        partition_key: PartitionKeyType,
        patch_operations: list[dict[str, Any]],
        *,
        filter_predicate: Optional[str] = None,
        session_token: Optional[str] = None,
        etag: Optional[str] = None,
        match_condition: Optional[MatchConditions] = None,
        priority: Optional[Literal["High", "Low"]] = None,
        no_response: Optional[bool] = None,
        throughput_bucket: Optional[int] = None,
        response_hook: Optional[Callable[[Mapping[str, str], dict[str, Any]], None]] = None,
        **kwargs: Any
    ) -> CosmosDict:
        """ Patches the specified item with the provided operations if it
         exists in the container.

        ``etag`` with ``match_condition`` checks (If-Match) and ``filter_predicate``
        are supported. An If-None-Match condition raises ``TypeError``.
        One ``timeout`` covers the whole operation. The response hook gets its own
        copies of the headers and body, and it runs once, only after success.

        If the item does not already exist in the container, an exception is raised.

        :param item: The ID (name) or dict representing item to be patched.
        :type item: Union[str, dict[str, Any]]
        :param partition_key: Partition key of the item to patch. Pass ``None`` for a JSON null key.
        :type partition_key: ~azure.cosmos.partition_key.PartitionKeyType
        :param patch_operations: The list of patch operations to apply to the item.
        :type patch_operations: list[dict[str, Any]]
        :keyword str filter_predicate: conditional filter to apply to Patch operations.
        :keyword str session_token: Token for use with Session consistency.
        :keyword str etag: An ETag value, or the wildcard character (*). Used to check if the resource
            has changed, and act according to the condition specified by the `match_condition` parameter.
        :keyword ~azure.core.MatchConditions match_condition: The match condition to use upon the etag.
        :keyword response_hook: A callable invoked with the response metadata.
        :paramtype response_hook: Callable[[Mapping[str, str], dict[str, Any]], None]
        :keyword Literal["High", "Low"] priority: Priority based execution allows users to set a priority for each
            request. Once the user has reached their provisioned throughput, low priority requests are throttled
            before high priority requests start getting throttled. Feature must first be enabled at the account level.
        :keyword bool no_response: Indicates whether service should be instructed to skip
            sending response payloads. When not specified explicitly here, the default value will be determined from
            client-level options.
        :keyword int throughput_bucket: The desired throughput bucket for the client.
        :keyword float timeout: Operation deadline in seconds. A value below one second is raised to one second.
        :keyword Sequence[str] excluded_locations: Excluded locations to be skipped from preferred locations. The locations
            in this list are specified as the names of the azure Cosmos locations like, 'West US', 'East US' and so on.
            If all preferred locations were excluded, primary/hub location will be used.
            This excluded_location will override existing excluded_locations in client level.
        :raises ~azure.cosmos.exceptions.CosmosHttpResponseError: The patch operations failed or the item with
            given id does not exist.
        :raises TypeError: ``retry_write`` (even ``None``), or ``availability_strategy`` (even ``None``
            or ``False``) was passed.
        :returns: A CosmosDict containing the returned item, or an empty CosmosDict
            when write-response content is suppressed.
        :rtype: ~azure.cosmos.CosmosDict[str, Any]
        """
        return await self.client_connection.item_client.write_async(
            self, "patch_item", response_hook,
            item=item, partition_key=partition_key, patch_operations=patch_operations,
            filter_predicate=filter_predicate, session_token=session_token, etag=etag,
            match_condition=match_condition, priority=priority, no_response=no_response,
            throughput_bucket=throughput_bucket, **kwargs,
        )
    @distributed_trace_async
    async def delete_item(
        self,
        item: Union[str, Mapping[str, Any]],
        partition_key: PartitionKeyType,
        *,
        session_token: Optional[str] = None,
        initial_headers: Optional[dict[str, str]] = None,
        etag: Optional[str] = None,
        match_condition: Optional[MatchConditions] = None,
        priority: Optional[Literal["High", "Low"]] = None,
        throughput_bucket: Optional[int] = None,
        response_hook: Optional[Callable[[Mapping[str, str], None], None]] = None,
        **kwargs: Any
    ) -> None:
        """Delete the specified item from the container.

        If the item does not already exist in the container, an exception is raised.

        :param item: The ID (name) or dict representing item to be deleted.
        :type item: Union[str, dict[str, Any]]
        :param partition_key: Partition key of the item to delete. Pass ``None`` for a JSON null key.
        :type partition_key: ~azure.cosmos.partition_key.PartitionKeyType
        :keyword str session_token: Token for use with Session consistency.
        :keyword dict[str, str] initial_headers: Initial headers to be sent as part of the request.
        :keyword str etag: An ETag value, or the wildcard character (*). Used to check if the resource
            has changed, and act according to the condition specified by the `match_condition` parameter.
        :keyword match_condition: The match condition to use upon the etag.
        :paramtype match_condition: ~azure.core.MatchConditions
        :keyword Literal["High", "Low"] priority: Priority based execution allows users to set a priority for each
            request. Once the user has reached their provisioned throughput, low priority requests are throttled
            before high priority requests start getting throttled. Feature must first be enabled at the account level.
        :keyword Sequence[str] excluded_locations: Excluded locations to be skipped from preferred locations. The locations
            in this list are specified as the names of the azure Cosmos locations like, 'West US', 'East US' and so on.
            If all preferred locations were excluded, primary/hub location will be used.
            This excluded_location will override existing excluded_locations in client level.
        :keyword response_hook: A callable invoked with the response metadata.
        :paramtype response_hook: Callable[[Mapping[str, str], None], None]
        :keyword int throughput_bucket: The desired throughput bucket for the client.
        :keyword float timeout: Operation deadline in seconds. A value below one second is raised to one second.
        :raises TypeError: An option is not supported for delete, such as ``retry_write`` (even ``None``)
            or ``availability_strategy`` (even ``None`` or ``False``).
        :raises ~azure.cosmos.exceptions.CosmosHttpResponseError: The item wasn't deleted successfully.
        :raises ~azure.cosmos.exceptions.CosmosResourceNotFoundError: The item does not exist in the container.
        :return: None after the item is deleted.
        :rtype: None
        """
        return await self.client_connection.item_client.write_async(
            self, "delete_item", response_hook,
            item=item, partition_key=partition_key, session_token=session_token,
            initial_headers=initial_headers, etag=etag, match_condition=match_condition, priority=priority,
            throughput_bucket=throughput_bucket, **kwargs,
        )

    @distributed_trace_async
    @check_conditions()
    async def get_throughput(
            self,
            *,
            response_hook: Optional[Callable[[Mapping[str, Any], list[dict[str, Any]]], None]] = None,
            **kwargs: Any
    ) -> ThroughputProperties:
        """Get the ThroughputProperties object for this container.

        This reads dedicated container throughput, not shared database throughput.
        Missing dedicated throughput raises CosmosResourceNotFoundError. If the
        container was deleted and created again with the same name, the SDK reads
        the container once more to get its new identity and repeats the offer lookup.
        Unsupported options and an invalid response hook raise before any request is sent.
        The result retains the final offer-response headers; callback changes do
        not change the returned throughput or the customer app's input options.

        :keyword response_hook: A callable invoked with the response metadata.
        :paramtype response_hook: Callable[[dict[str, str], list[dict[str, Any]]], None]
        :raises ~azure.cosmos.exceptions.CosmosHttpResponseError: No throughput properties exist for the container
            or the throughput properties could not be retrieved.
        :raises TypeError: An unsupported option was supplied, or the response hook or an
            options dictionary is invalid.
        :returns: ThroughputProperties for the container.
        :rtype: ~azure.cosmos.offer.ThroughputProperties
        """
        return await throughput_operation(self, None, response_hook, kwargs)

    @distributed_trace_async
    @check_conditions()
    async def replace_throughput(
        self,
        throughput: Union[int, ThroughputProperties],
        *,
        response_hook: Optional[Callable[[Mapping[str, Any], CosmosDict], None]] = None,
        **kwargs: Any,
    ) -> ThroughputProperties:
        """Replace the container's throughput.

        This changes dedicated container throughput, not shared database capacity.
        Missing dedicated throughput raises CosmosResourceNotFoundError. A stale
        container identity can be refreshed once during offer lookup, before the
        write. Write failures are not replayed. Unsupported inputs fail before
        requests, and callback mutation cannot change the returned settings.

        :param throughput: The throughput to be set.
        :type throughput: Union[int, ~azure.cosmos.ThroughputProperties]
        :keyword response_hook: A callable invoked with the response metadata.
        :paramtype response_hook: Callable[[Mapping[str, Any], CosmosDict], None]
        :raises ~azure.cosmos.exceptions.CosmosHttpResponseError: No throughput properties exist for the container
            or the throughput properties could not be updated.
        :raises TypeError: A request option is unsupported, such as `priority` or `throughput_bucket`,
            or the response hook or an options dictionary is invalid.
        :raises ValueError: Manual and autoscale settings were combined or do not match the existing throughput mode,
            or neither a manual value nor a maximum autoscale throughput was set.
        :returns: ThroughputProperties for the container, updated with new throughput.
        :rtype: ~azure.cosmos.offer.ThroughputProperties
        """
        return await throughput_operation(self, throughput, response_hook, kwargs, replace=True)

    @distributed_trace
    def list_conflicts(
        self,
        *,
        max_item_count: Optional[int] = None,
        response_hook: Optional[Callable[[Mapping[str, Any], AsyncItemPaged[dict[str, Any]]], None]] = None,
        **kwargs: Any
    ) -> AsyncItemPaged[dict[str, Any]]:
        """List all the conflicts in the container.

        :keyword int max_item_count: Max number of items to be returned in the enumeration operation.
        :keyword response_hook: A callable invoked with the response metadata.
        :paramtype response_hook: Callable[[dict[str, str], AsyncItemPaged[dict[str, Any]]], None]
        :returns: An AsyncItemPaged of conflicts (dicts).
        :rtype: AsyncItemPaged[dict[str, Any]]
        """
        feed_options = _build_options(kwargs)
        if max_item_count is not None:
            feed_options["maxItemCount"] = max_item_count
        if self.container_link in self.__get_client_container_caches():
            feed_options[Constants.ContainerRID] = self.__get_client_container_caches()[self.container_link]["_rid"]

        result = self.client_connection.ReadConflicts(
            collection_link=self.container_link, feed_options=feed_options, **kwargs
        )
        if response_hook:
            response_hook(self.client_connection.last_response_headers, result)
        return result

    @distributed_trace
    def query_conflicts(
        self,
        query: str,
        *,
        parameters: Optional[list[dict[str, object]]] = None,
        partition_key: Optional[PartitionKeyType] = None,
        max_item_count: Optional[int] = None,
        response_hook: Optional[Callable[[Mapping[str, Any], AsyncItemPaged[dict[str, Any]]], None]] = None,
        **kwargs: Any
    ) -> AsyncItemPaged[dict[str, Any]]:
        """Return all conflicts matching a given `query`.

        :param str query: The Azure Cosmos DB SQL query to execute.
        :keyword parameters: Optional array of parameters to the query. Ignored if no query is provided.
        :paramtype parameters: list[dict[str, Any]]
        :keyword partition_key: Specifies the partition key value for the item. If the partition key is set to None,
            it will perform a cross partition query. To learn more about using partition keys, see `here
            <https://github.com/Azure/azure-sdk-for-python/blob/main/sdk/cosmos/azure-cosmos/docs/PartitionKeys.md>`_.
        :paramtype partition_key: ~azure.cosmos.partition_key.PartitionKeyType
        :keyword int max_item_count: Max number of items to be returned in the enumeration operation.
        :keyword response_hook: A callable invoked with the response metadata.
        :paramtype response_hook: Callable[[dict[str, str], AsyncItemPaged[dict[str, Any]]], None]
        :returns: An AsyncItemPaged of conflicts (dicts).
        :rtype: AsyncItemPaged[dict[str, Any]]
        """
        feed_options = _build_options(kwargs)
        if max_item_count is not None:
            feed_options["maxItemCount"] = max_item_count
        if partition_key is not None:
            feed_options["partitionKey"] = self._set_partition_key(partition_key)
        else:
            feed_options["enableCrossPartitionQuery"] = True
        if self.container_link in self.__get_client_container_caches():
            feed_options[Constants.ContainerRID] = self.__get_client_container_caches()[self.container_link]["_rid"]

        result = self.client_connection.QueryConflicts(
            collection_link=self.container_link,
            query=query if parameters is None else {"query": query, "parameters": parameters},
            options=feed_options,
            **kwargs
        )
        if response_hook:
            response_hook(self.client_connection.last_response_headers, result)
        return result

    @distributed_trace_async
    async def get_conflict(
        self,
        conflict: Union[str, Mapping[str, Any]],
        partition_key: PartitionKeyType,
        **kwargs: Any,
    ) -> CosmosDict:
        """Get the conflict identified by `conflict`.

        :param conflict: The ID (name) or dict representing the conflict to retrieve.
        :type conflict: Union[str, dict[str, Any]]
        :param partition_key: Partition key for the conflict to retrieve. If the partition key is set to None,
            it will try to fetch a conflict with a partition key of null. To learn more about using partition keys, see
            `here
            <https://github.com/Azure/azure-sdk-for-python/blob/main/sdk/cosmos/azure-cosmos/docs/PartitionKeys.md>`_.
        :type partition_key: ~azure.cosmos.partition_key.PartitionKeyType
        :keyword response_hook: A callable invoked with the response metadata.
        :paramtype response_hook: Callable[[dict[str, str], dict[str, Any]], None]
        :raises ~azure.cosmos.exceptions.CosmosHttpResponseError: The given conflict couldn't be retrieved.
        :returns: A CosmosDict representing the retrieved conflict.
        :rtype: ~azure.cosmos.CosmosDict[str, Any]
        """
        request_options = _build_options(kwargs)
        request_options["partitionKey"] = await self._set_partition_key(partition_key)
        await self._get_properties_with_options(request_options)
        request_options[Constants.ContainerRID] = self.__get_client_container_caches()[self.container_link]["_rid"]
        result = await self.client_connection.ReadConflict(
            conflict_link=self._get_conflict_link(conflict), options=request_options, **kwargs
        )
        return result

    @distributed_trace_async
    async def delete_conflict(
        self,
        conflict: Union[str, Mapping[str, Any]],
        partition_key: PartitionKeyType,
        **kwargs: Any,
    ) -> None:
        """Delete a specified conflict from the container.

        If the conflict does not already exist in the container, an exception is raised.

        :param conflict: The ID (name) or dict representing the conflict to retrieve.
        :type conflict: Union[str, dict[str, Any]]
        :param partition_key: Partition key for the conflict to delete. If the partition key is set to None, it will
            try to delete a conflict with a partition key value of null. To learn more about using partition keys, see
            `here
            <https://github.com/Azure/azure-sdk-for-python/blob/main/sdk/cosmos/azure-cosmos/docs/PartitionKeys.md>`_.
        :type partition_key: ~azure.cosmos.partition_key.PartitionKeyType
        :keyword response_hook: A callable invoked with the response metadata.
        :paramtype response_hook: Callable[[dict[str, str], None], None]
        :raises ~azure.cosmos.exceptions.CosmosHttpResponseError: The conflict wasn't deleted successfully.
        :raises ~azure.cosmos.exceptions.CosmosResourceNotFoundError: The conflict does not exist in the container.
        :rtype: None
        """
        request_options = _build_options(kwargs)
        request_options["partitionKey"] = await self._set_partition_key(partition_key)
        await self._get_properties_with_options(request_options)
        request_options[Constants.ContainerRID] = self.__get_client_container_caches()[self.container_link]["_rid"]

        await self.client_connection.DeleteConflict(
            conflict_link=self._get_conflict_link(conflict), options=request_options, **kwargs
        )

    @distributed_trace_async
    @reject_item_conditions()
    async def delete_all_items_by_partition_key(
        self,
        partition_key: PartitionKeyType,
        *,
        session_token: Optional[str] = None,
        throughput_bucket: Optional[int] = None,
        response_hook: Optional[Callable[[Mapping[str, str], None], None]] = None,
        **kwargs: Any
    ) -> None:
        """Start deleting all items that have the given partition key.

        The service deletes the items in the background, so they may still be readable for a while after this
        call returns. Items with other partition keys are not affected. The account must have the
        delete-by-partition-key feature turned on.

        :param partition_key: The full partition key of the items to delete, with every level of a hierarchical
            key. Pass ``None`` for a JSON null key.
        :type partition_key: ~azure.cosmos.partition_key.PartitionKeyType
        :keyword str session_token: Token for use with Session consistency.
        :keyword int throughput_bucket: The desired throughput bucket for the client.
        :keyword Sequence[str] excluded_locations: Regions to skip for this request, such as 'West US'. This list
            replaces the client's excluded regions for this request.
        :keyword response_hook: Called with the response headers and None after the service accepts the request.
        :paramtype response_hook: Callable[[Mapping[str, str], None], None]
        :raises TypeError: An option is not supported for this method, such as ``etag``, ``match_condition``,
            ``pre_trigger_include`` or ``no_response``, or a header sets the partition key or partition key
            range, or belongs to an option this method does not accept.
        :raises ValueError: ``partition_key`` is ``NonePartitionKeyValue`` and the container was created without
            a partition key. This SDK does not support such containers.
        :raises ~azure.cosmos.exceptions.CosmosHttpResponseError: The service did not accept the request.
        :return: None after the service accepts the request.
        :rtype: None
        """
        return await self.client_connection.item_client.write_async(
            self, "delete_all_items_by_partition_key", response_hook, partition_key=partition_key,
            session_token=session_token, throughput_bucket=throughput_bucket, **kwargs,
        )

    @distributed_trace_async
    async def execute_item_batch(
        self,
        batch_operations: Sequence[Union[Tuple[str, Tuple[Any, ...]], Tuple[str, Tuple[Any, ...], dict[str, Any]]]],
        partition_key: PartitionKeyType,
        *,
        session_token: Optional[str] = None,
        priority: Optional[Literal["High", "Low"]] = None,
        throughput_bucket: Optional[int] = None,
        response_hook: Optional[Callable[[Mapping[str, str], list[dict[str, Any]]], None]] = None,
        **kwargs: Any
    ) -> CosmosList:
        """ Executes the transactional batch for the specified partition key.

        :param batch_operations: The batch of operations to be executed.
        :type batch_operations: list[Tuple[Any]]
        :param partition_key: Partition key shared by all operations in the batch. Pass ``None`` for a JSON null key.
        :type partition_key: ~azure.cosmos.partition_key.PartitionKeyType
        :keyword str session_token: Token for use with Session consistency.
        :keyword Literal["High", "Low"] priority: Priority based execution allows users to set a priority for each
            request. Once the user has reached their provisioned throughput, low priority requests are throttled
            before high priority requests start getting throttled. Feature must first be enabled at the account level.
        :keyword Sequence[str] excluded_locations: Excluded locations to be skipped from preferred locations. The locations
            in this list are specified as the names of the azure Cosmos locations like, 'West US', 'East US' and so on.
            If all preferred locations were excluded, primary/hub location will be used.
            This excluded_location will override existing excluded_locations in client level.
        :keyword Callable response_hook: A synchronous callback that receives the headers and results of a
            successful batch.
        :keyword int throughput_bucket: The desired throughput bucket for the client.
        :raises TypeError: A create, upsert or replace body is not a mapping, or ``retry_write``
            (even ``None``) or ``availability_strategy`` (even ``None`` or ``False``) was passed.
        :returns: A CosmosList representing the items after the batch operations went through.
        :raises ~azure.cosmos.exceptions.CosmosHttpResponseError: The batch failed to execute.
        :raises ~azure.cosmos.exceptions.CosmosBatchOperationError: A transactional batch operation failed in the batch.
        :rtype: ~azure.cosmos.CosmosList[dict[str, Any]]
        """
        if session_token is not None:
            kwargs['session_token'] = session_token
        if priority is not None:
            kwargs['priority'] = priority
        if throughput_bucket is not None:
            kwargs["throughput_bucket"] = throughput_bucket
        return await self.client_connection.item_client.write_async(
            self, "execute_item_batch", response_hook, batch_operations=batch_operations,
            partition_key=partition_key, **kwargs,
        )

    @distributed_trace
    def read_feed_ranges(
            self,
            *,
            force_refresh: bool = False,
            **kwargs: Any
    ) -> CosmosAsyncItemPaged:
        """List the feed ranges of this container, to split query or change-feed work into parts.

        Use ``async for`` on the result; do not await this method. Nothing is read until you start iterating.
        Pass each feed range unchanged as the ``feed_range`` argument of a query or change-feed call.
        Calling ``by_page()`` again on the same result returns the same ranges without another request;
        call this method again to read them again.

        :keyword bool force_refresh: If True, read the latest ranges from the service instead of the ranges the
            client has saved. The default is False.
        :keyword float timeout: Time limit in seconds, counted from the start of iteration. The default is the
            client's time limit. Must be a number of at least 1.
        :keyword logger: Logger to use for this call.
        :paramtype logger: ~logging.Logger
        :keyword bool logging_enable: Turn on debug logging for this call.
        :returns: An iterable of feed-range dictionaries. ``get_response_headers()`` returns the headers of the
            response the ranges came from.
        :rtype: CosmosAsyncItemPaged
        :raises TypeError: ``force_refresh`` is not True or False, or an option is not supported.
        :raises ValueError: ``timeout`` is not valid, or a continuation token is passed to ``by_page``.
        :raises ~azure.cosmos.exceptions.CosmosClientTimeoutError: The time limit ran out.

        .. warning::
          The structure of the dict representation of a feed range may vary, including which keys
          are present. It therefore should only be treated as an opaque value.

        """
        return feed_ranges.read_feed_ranges(self, force_refresh, kwargs)

    async def get_latest_session_token(
            self,
            feed_ranges_to_session_tokens: list[Tuple[dict[str, Any], str]],
            target_feed_range: dict[str, Any]
    ) -> str:
        """ **provisional** This method is still in preview and may be subject to breaking changes.

        Combine session tokens that you saved yourself, for example when several clients or processes share
        work. You don't need this method if you use one CosmosClient, because the client keeps track of its own
        session tokens.

        This method only looks at the pairs whose feed range overlaps ``target_feed_range``. It does not contact
        the service and does not change the client. Pass the result as ``session_token`` on a later read or
        query. All feed ranges and tokens must come from this container; the method can't check this.

        Both simple tokens, such as ``0:54``, and vector tokens, such as ``0:1#54``, are supported. For the same
        partition, the token with more progress wins, and a vector token wins over a simple token.

        :param feed_ranges_to_session_tokens: Pairs of a feed range and the session token saved for it. Get the
            feed ranges from ``feed_range_from_partition_key`` or ``read_feed_ranges`` and pass them unchanged.
        :type feed_ranges_to_session_tokens: list[Tuple[dict[str, Any], str]]
        :param target_feed_range: The feed range to combine tokens for.
        :type target_feed_range: dict[str, Any]
        :returns: A session token. It may hold several comma-separated parts, one for each partition.
        :rtype: str
        :raises TypeError: An argument or pair has the wrong type.
        :raises ValueError: A feed range or token is not valid, no feed range overlaps the target, or two vector
            tokens of the same version list different regions.
        """
        return get_latest_session_token(feed_ranges_to_session_tokens, target_feed_range)

    @distributed_trace_async
    async def feed_range_from_partition_key(self, partition_key: PartitionKeyType) -> dict[str, Any]:
        """Get the feed range that holds the given partition key.

        :param partition_key: The partition key. Pass ``None`` for a JSON null key. For a hierarchical key, pass
            only the first levels to get the range that holds all keys starting with those levels.
        :type partition_key: PartitionKeyType
        :returns: The feed range for the partition key.
        :rtype: dict[str, Any]

        .. warning::
          The structure of the dict representation of a feed range may vary, including which keys
          are present. It therefore should only be treated as an opaque value.

        """
        partition_key_value = await self._set_partition_key(partition_key)
        return await feed_ranges.feed_range_from_partition_key(self, partition_key_value)

    @distributed_trace_async
    async def is_feed_range_subset(self, parent_feed_range: dict[str, Any], child_feed_range: dict[str, Any]) -> bool:
        """Check whether one feed range is fully inside another.

        :param parent_feed_range: The feed range that may hold the other.
        :type parent_feed_range: dict[str, Any]
        :param child_feed_range: The feed range to check.
        :type child_feed_range: dict[str, Any]
        :returns: True if every part of ``child_feed_range`` is inside ``parent_feed_range``.
        :rtype: bool
        :raises TypeError: A feed range is not a dictionary, or its values have the wrong type.
        :raises ValueError: A feed range does not have the form the SDK returns.

        .. warning::
          The structure of the dict representation of a feed range may vary, including which keys
          are present. It therefore should only be treated as an opaque value.

        """
        return is_feed_range_subset(parent_feed_range, child_feed_range)
