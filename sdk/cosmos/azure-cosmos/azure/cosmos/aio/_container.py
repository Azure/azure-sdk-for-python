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
                    TYPE_CHECKING)
from uuid import UUID
from typing_extensions import Literal

from azure.core import MatchConditions
from azure.core.tracing.decorator import distributed_trace
from azure.core.tracing.decorator_async import distributed_trace_async  # type: ignore

from .._helpers._arguments import call_options, UNSET, Unset
from .._helpers._resource_conditions import resource_arguments, reject_item_conditions, IF_NONE_MATCH
from .._backend._resource_request import budget, locked_async, resource_options, request_async as resource_request
from .._backend.item_client import _remaining
from .._helpers._resource_throughput import AsyncThroughputPoller, throughput_operation_async as throughput_operation
from ._helpers._feed_paging import feed_pager
from ._helpers._change_feed import change_feed_pager
from .._helpers._feed_ranges import is_feed_range_subset
from ._helpers import _feed_ranges as feed_ranges
from ._cosmos_client_connection_async import CosmosClientConnection
from .._base import _build_properties_cache

from .._cosmos_responses import CosmosDict, CosmosList, CosmosAsyncItemPaged
from .._global_secondary_index import _normalize_gsi_container_properties
from .._session_token_helpers import get_latest_session_token
from ..offer import ThroughputProperties
from ..partition_key import (PartitionKeyType,
                             _return_undefined_or_empty_partition_key, NonePartitionKeyValue, NullPartitionKeyValue)
from .._helpers._removed_attributes import (
    REMOVED_ASYNC_CONTAINER_ATTRIBUTES,
    DELETE_HEADERS,
    PAGER_HEADERS,
    RESULT_HEADERS,
    THROUGHPUT_HEADERS,
    missing_attribute,
    validate_operation_keywords,
)

__all__ = ("ContainerProxy",)

# pylint: disable=protected-access,too-many-lines,line-too-long
# pylint: disable=missing-client-constructor-parameter-credential,missing-client-constructor-parameter-kwargs
# pylint: disable=too-many-public-methods
# pylint: disable=docstring-keyword-should-match-keyword-only


class ContainerProxy:
    """An interface to interact with a specific DB Container.

    This class should not be instantiated directly. Instead, use the
    :func:`~azure.cosmos.aio.database.DatabaseProxy.get_container_client` method to get an existing
    container, or the :func:`~azure.cosmos.aio.database.DatabaseProxy.create_container` method to create a
    new container.

    A container in an Azure Cosmos DB SQL API database is a collection of
    documents, each of which is represented as an Item.

    :param client_connection: The connection of the client that owns this container.
    :type client_connection: CosmosClientConnection
    :param str database_link: The URL path of the database that holds the container.
    :param str id: ID (name) of the container.
    :param properties: The container's properties, if already known.
    :type properties: dict[str, Any] or None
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
        if properties:
            self.client_connection._set_container_properties_cache(self.container_link,
                                                                   _build_properties_cache(properties,
                                                                                           self.container_link))

    def __repr__(self) -> str:
        return "<ContainerProxy [{}]>".format(self.container_link)[:1024]

    if not TYPE_CHECKING:
        # Hidden from type checkers so they still report misspelled attribute names.
        def __getattr__(self, name):
            raise missing_attribute(self, name, REMOVED_ASYNC_CONTAINER_ATTRIBUTES)

    async def _get_properties(self, **kwargs: Any) -> dict[str, Any]:
        if self.container_link not in self.client_connection._container_properties_cache:
            lock = self.client_connection.item_client.metadata_lock(self.container_link, self.container_cache_lock)
            async with locked_async(lock, kwargs.get("_resource_deadline")):
                if self.container_link not in self.client_connection._container_properties_cache:
                    await self._read(**kwargs)
        return self.client_connection._container_properties_cache[self.container_link]

    async def _set_partition_key(
        self,
        partition_key: PartitionKeyType,
        *,
        deadline: Optional[float] = None,
    ) -> PartitionKeyType:
        if partition_key == NonePartitionKeyValue:
            properties = await self._get_properties(_resource_deadline=deadline)
            return _return_undefined_or_empty_partition_key(properties["partitionKey"].get("systemKey", False))
        if partition_key == NullPartitionKeyValue:
            return None
        return cast(Union[str, int, float, bool, list[Union[str, int, float, bool]]], partition_key)

    @validate_operation_keywords(RESULT_HEADERS)
    @distributed_trace_async
    async def read(  # pylint: disable=unused-argument
        self,
        *,
        populate_partition_key_range_statistics: Optional[bool] = None,
        populate_quota_info: Optional[bool] = None,
        priority: Optional[Literal["High", "Low"]] = None,
        initial_headers: Optional[dict[str, str]] = None,
        read_consistency_strategy: Optional[str] = None,
        etag: Optional[str] = None,
        match_condition: Optional[MatchConditions] = None,
        if_none_match: Optional[str] = None,
        access_condition: Optional[Mapping[str, str]] = None,
        availability_strategy: Optional[Union[bool, dict[str, Any]]] = None,
        content_type: Optional[str] = None,
        throughput_bucket: Optional[int] = None,
        excluded_locations: Optional[Sequence[str]] = None,
        timeout: Optional[float] = None,
        tracing_options: Optional[Mapping[str, Any]] = None,
        tracing_attributes: Optional[Mapping[str, Any]] = None,
    ) -> CosmosDict:
        """Read the container properties.

        All optional arguments must be passed by keyword. Session/query-metrics
        options are rejected.
        Unsupported settings raise ``TypeError``.

        :keyword str read_consistency_strategy: Read strategy override. None inherits the client default.
        :keyword bool populate_partition_key_range_statistics: Include partition key range
            statistics in the returned container properties.
        :keyword bool populate_quota_info: Include collection storage quota and usage response headers.
        :keyword dict[str, str] initial_headers: Initial headers to be sent as part of the request.
        :keyword Literal["High", "Low"] priority: Priority based execution allows users to set a priority for each
            request. Once the user has reached their provisioned throughput, low priority requests are throttled
            before high priority requests start getting throttled. Feature must first be enabled at the account level.
        :keyword str etag: Container ETag used with ``match_condition`` for a conditional read.
        :keyword ~azure.core.MatchConditions match_condition: Use ``IfModified`` with ``etag`` to read the container
            only if it has changed. If it has not changed, the result is an empty dict.
        :keyword str content_type: Content-Type request header. ``None`` leaves it unset.
        :keyword int throughput_bucket: The throughput bucket to use for this request.
        :keyword Sequence[str] excluded_locations: Excluded locations to be skipped from preferred locations. The
            locations in this list are specified as the names of the azure Cosmos locations like, 'West US', 'East
            US' and so on. If all preferred locations were excluded, primary/hub location will be used. This
            excluded_location will override existing excluded_locations in client level.
        :raises ~azure.cosmos.exceptions.CosmosHttpResponseError: Raised if the container couldn't be retrieved.
            This includes if the container does not exist.
        :raises TypeError: A positional argument, retired option, or unsupported setting is supplied.
            ``no_response`` and ``max_item_count`` are rejected for any value, because this call reads the
            properties of a single resource.
        :returns: Container properties with response headers available through ``get_response_headers()``.
        :rtype: ~azure.cosmos.CosmosDict
        """
        kwargs = resource_arguments("read", IF_NONE_MATCH,
            initial_headers=initial_headers, etag=etag, match_condition=match_condition,
            if_none_match=if_none_match, access_condition=access_condition,
            availability_strategy=availability_strategy, content_type=content_type,
            throughput_bucket=throughput_bucket, excluded_locations=excluded_locations, timeout=timeout,
        )
        if priority is not None:
            kwargs["priority"] = priority
        if read_consistency_strategy is not None:
            kwargs["read_consistency_strategy"] = read_consistency_strategy
        if populate_partition_key_range_statistics is not None:
            kwargs["populate_partition_key_range_statistics"] = populate_partition_key_range_statistics
        if populate_quota_info is not None:
            kwargs["populate_quota_info"] = populate_quota_info
        return await self._read(**kwargs)

    async def _read(self, **kwargs):
        statistics = kwargs.pop("populate_partition_key_range_statistics", None)
        quota = kwargs.pop("populate_quota_info", None)
        request_options = resource_options(kwargs)
        if statistics is not None:
            request_options["populatePartitionKeyRangeStatistics"] = statistics
        if quota is not None:
            request_options["populateQuotaInfo"] = quota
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
        _remaining(deadline)
        return container

    @validate_operation_keywords(RESULT_HEADERS, ignore_if_none=("etag", "match_condition"))
    @distributed_trace_async
    async def create_item(  # pylint: disable=unused-argument
        self,
        body: Mapping[str, Any],
        *,
        indexing_directive: Optional[int] = None,
        session_token: Optional[str] = None,
        session_capturing_disabled: Optional[bool] = None,
        initial_headers: Optional[dict[str, str]] = None,
        priority: Optional[Literal["High", "Low"]] = None,
        no_response: Optional[bool] = None,
        throughput_bucket: Optional[int] = None,
        partition_key: Union[PartitionKeyType, Unset] = UNSET,
        content_type: Optional[str] = None,
        utf8_decoding_mode: Optional[Literal["Strict", "Lossy"]] = None,
        excluded_locations: Optional[Sequence[str]] = None,
        timeout: Optional[float] = None,
        tracing_options: Optional[Mapping[str, Any]] = None,
        tracing_attributes: Optional[Mapping[str, Any]] = None,
    ) -> CosmosDict:
        """Create an item in the container.

        To update or replace an existing item, use the
        :func:`ContainerProxy.upsert_item` method.

        Only ``body`` may be positional. The caller's body is not modified.
        ``populate_query_metrics`` is rejected even when supplied as ``None``.
        ``etag`` and ``match_condition`` are rejected unless they are ``None``,
        which counts as not set. The body must contain a non-empty string ``id``.

        Options that belong to other operations, such as ``filter_predicate`` or
        ``max_item_count``, raise ``TypeError`` before any request is sent. This
        also applies to the same options passed in an options dictionary or as headers.

        :param Mapping[str, Any] body: A mapping representing the item to create.
        :keyword indexing_directive: Enumerates the possible values to indicate whether the document should
            be omitted from indexing. Possible values include: 0 for Default, 1 for Exclude, or 2 for Include.
        :paramtype indexing_directive: Union[int, ~azure.cosmos.documents.IndexingDirective]
        :keyword str session_token: Token for use with Session consistency.
        :keyword bool session_capturing_disabled: If True, do not send a saved session token or save the one in the
            response. A ``session_token`` you pass works the same either way. None inherits the client setting.
        :keyword dict[str, str] initial_headers: Initial headers to be sent as part of the request.
        :keyword Sequence[str] excluded_locations: Excluded locations to be skipped from preferred locations. The locations
            in this list are specified as the names of the azure Cosmos locations like, 'West US', 'East US' and so on.
            If all preferred locations were excluded, primary/hub location will be used.
            This excluded_location will override existing excluded_locations in client level.
        :keyword Literal["High", "Low"] priority: Priority based execution allows users to set a priority for each
            request. Once the user has reached their provisioned throughput, low priority requests are throttled
            before high priority requests start getting throttled. Feature must first be enabled at the account level.
        :keyword bool no_response: Set to ``False`` to return the saved item or ``True`` to skip it.
            If neither the call nor the client specifies a value, this operation omits the saved item.
            The environment variable ``AZURE_COSMOS_CONTENT_RESPONSE_ON_WRITE`` can change this default.
        :keyword int throughput_bucket: The throughput bucket to use for this request.
        :keyword float timeout: Operation deadline in seconds.
            Fractions of a second are allowed: 0.25 is 250 ms.
            Zero means no time is left, so the call raises ``CosmosClientTimeoutError`` without sending a request.
        :keyword str content_type: Content-Type request header. ``None`` or an empty string leaves it unset.
        :keyword Literal["Strict", "Lossy"] utf8_decoding_mode: What to do when text in the response isn't valid
            UTF-8. ``"Strict"`` (the default) fails the operation. ``"Lossy"`` replaces each invalid sequence with
            the Unicode replacement character (U+FFFD).
        :raises TypeError: A retired keyword, invalid body type, or non-string ID was supplied,
            or an unsupported retry setting, connection timeout, or write-hedging strategy was supplied.
        :raises ValueError: The ID, JSON body, or timeout is invalid.
        :raises ~azure.cosmos.exceptions.CosmosResourceExistsError: The ID already exists in the logical partition.
        :returns: A CosmosDict containing the returned item, or an empty CosmosDict
            when write-response content is suppressed.
        :rtype: ~azure.cosmos.CosmosDict[str, Any]
        """
        kwargs = call_options(
            session_capturing_disabled=session_capturing_disabled,
            content_type=content_type, utf8_decoding_mode=utf8_decoding_mode,
            excluded_locations=excluded_locations, timeout=timeout,
        )
        if partition_key is not UNSET:
            kwargs["partition_key"] = partition_key
        return await self.client_connection.item_client.write_async(
            self, "create_item",
            body=body, indexing_directive=indexing_directive,
            session_token=session_token,
            initial_headers=initial_headers, priority=priority, no_response=no_response,
            throughput_bucket=throughput_bucket, **kwargs,
        )

    @validate_operation_keywords(RESULT_HEADERS)
    @distributed_trace_async
    async def read_item(  # pylint: disable=unused-argument
        self,
        item: Union[str, Mapping[str, Any]],
        partition_key: PartitionKeyType,
        *,
        etag: Optional[str] = None,
        match_condition: Optional[MatchConditions] = None,
        session_token: Optional[str] = None,
        session_capturing_disabled: Optional[bool] = None,
        initial_headers: Optional[dict[str, str]] = None,
        max_integrated_cache_staleness_in_ms: Optional[int] = None,
        priority: Optional[Literal["High", "Low"]] = None,
        throughput_bucket: Optional[int] = None,
        availability_strategy: Optional[Union[bool, dict[str, Any]]] = None,
        read_consistency_strategy: Optional[str] = None,
        if_none_match: Optional[str] = None,
        access_condition: Optional[Mapping[str, str]] = None,
        content_type: Optional[str] = None,
        utf8_decoding_mode: Optional[Literal["Strict", "Lossy"]] = None,
        excluded_locations: Optional[Sequence[str]] = None,
        timeout: Optional[float] = None,
        tracing_options: Optional[Mapping[str, Any]] = None,
        tracing_attributes: Optional[Mapping[str, Any]] = None,
    ) -> CosmosDict:
        """Get the item identified by `item`.

        :param item: Pass the item ID or a dictionary. If the dictionary contains ``_self``, the client uses
            that link and ignores ``id``. Otherwise, ``id`` must be a nonempty string. If both fields are
            missing, the client raises ``KeyError``. Pass the partition key separately.
        :type item: Union[str, dict[str, Any]]
        :param partition_key: Pass the item's partition key value, not the path. For a hierarchical
            key, pass every value in the order defined by the container. For example, for
            ``/customerId`` followed by ``/region``, pass ``["C101", "East"]``.
            Use ``None`` or ``NullPartitionKeyValue`` for a field set to JSON ``null``.
            Use ``NonePartitionKeyValue`` for a missing field. Import these classes from
            ``azure.cosmos.partition_key`` and pass them without parentheses.
        :type partition_key: ~azure.cosmos.partition_key.PartitionKeyType
        :keyword str etag: The saved item's ``_etag`` value. Pass it with
            ``MatchConditions.IfModified`` to get the item only if it has changed.
        :keyword match_condition: Use ``MatchConditions.IfModified`` with ``etag`` to check
            for changes. Use ``MatchConditions.IfMissing`` without ``etag`` to check whether
            the item exists without retrieving its contents. Omit both arguments for an
            ordinary read.
        :paramtype match_condition: ~azure.core.MatchConditions
        :keyword str read_consistency_strategy: Read strategy override, or None to inherit the client default.
        :keyword float timeout: Operation deadline in seconds.
            Fractions of a second are allowed: 0.25 is 250 ms.
            Zero means no time is left, so the call raises ``CosmosClientTimeoutError`` without sending a request.
        :note: ``read_item`` does not support custom transport, proxy, or certificate settings.
        :keyword str session_token: Token for use with Session consistency.
        :keyword bool session_capturing_disabled: If True, do not send a saved session token or save the one in the
            response. A ``session_token`` you pass works the same either way. None inherits the client setting.
        :keyword dict[str, str] initial_headers: Initial headers to be sent as part of the request.
        :keyword int max_integrated_cache_staleness_in_ms: The max cache staleness for the integrated cache in
            milliseconds. For accounts configured to use the integrated cache, using Session or Eventual consistency,
            responses are guaranteed to be no staler than this value.
        :keyword Literal["High", "Low"] priority: Priority based execution allows users to set a priority for each
            request. Once the user has reached their provisioned throughput, low priority requests are throttled
            before high priority requests start getting throttled. Feature must first be enabled at the account level.
        :keyword int throughput_bucket: The throughput bucket to use for this request.
        :keyword Sequence[str] excluded_locations: Excluded locations to be skipped from preferred locations. The locations
            in this list are specified as the names of the azure Cosmos locations like, 'West US', 'East US' and so on.
            If all preferred locations were excluded, primary/hub location will be used.
            This excluded_location will override existing excluded_locations in client level.
        :keyword Union[bool, dict[str, Any]] availability_strategy: Enables an availability strategy by using cross-region request hedging.
            Omit ``availability_strategy`` to use the client's setting. If neither the client nor the read
            specifies a strategy, hedging is on when at least two regions can serve the read. ``True`` uses
            the client's configured delay, or 500 ms if none is configured. ``{}`` sets a 500 ms delay.
            Pass ``{"threshold_ms": 100}`` to wait 100 ms or ``False`` to disable hedging for this read.
        :keyword str content_type: Content-Type request header. ``None`` or an empty string leaves it unset.
        :keyword Literal["Strict", "Lossy"] utf8_decoding_mode: What to do when text in the response isn't valid
            UTF-8. ``"Strict"`` (the default) fails the operation. ``"Lossy"`` replaces each invalid sequence with
            the Unicode replacement character (U+FFFD).
        :raises ~azure.cosmos.exceptions.CosmosHttpResponseError: The given item couldn't be retrieved.
        :returns: The item, or an empty ``CosmosDict`` with response headers if the item
            hasn't changed (``IfModified``) or exists (``IfMissing``).
        :raises ~azure.cosmos.exceptions.CosmosResourceNotFoundError: The item doesn't exist.
        :raises TypeError: The read condition is unsupported, or ``etag`` is supplied with
            ``MatchConditions.IfMissing``.
        :raises ValueError: ``etag`` is supplied without ``match_condition``, or
            ``MatchConditions.IfModified`` is supplied without a nonempty ``etag``.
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
        kwargs = call_options(
            session_capturing_disabled=session_capturing_disabled,
            if_none_match=if_none_match, access_condition=access_condition, content_type=content_type,
            utf8_decoding_mode=utf8_decoding_mode, excluded_locations=excluded_locations, timeout=timeout,
        )
        return await self.client_connection.item_client.read_async(
            self, item, partition_key, etag=etag, match_condition=match_condition,
            session_token=session_token, initial_headers=initial_headers, priority=priority,
            throughput_bucket=throughput_bucket, availability_strategy=availability_strategy,
            max_integrated_cache_staleness_in_ms=max_integrated_cache_staleness_in_ms,
            read_consistency_strategy=read_consistency_strategy, **kwargs,
        )

    @validate_operation_keywords(RESULT_HEADERS)
    @distributed_trace_async
    async def read_items(  # pylint: disable=unused-argument
            self,
            items: Sequence[Tuple[str, PartitionKeyType]],
            *,
            max_fan_out: Optional[int] = None,
            read_consistency_strategy: Optional[str] = None,
            session_token: Optional[str] = None,
            session_capturing_disabled: Optional[bool] = None,
            initial_headers: Optional[dict[str, str]] = None,
            excluded_locations: Optional[Sequence[str]] = None,
            priority: Optional[Literal["High", "Low"]] = None,
            throughput_bucket: Optional[int] = None,
            max_integrated_cache_staleness_in_ms: Optional[int] = None,
            availability_strategy: Optional[Union[bool, dict[str, Any]]] = None,
            max_item_count: Optional[int] = None,
            utf8_decoding_mode: Optional[Literal["Strict", "Lossy"]] = None,
            timeout: Optional[float] = None,
            tracing_options: Optional[Mapping[str, Any]] = None,
            tracing_attributes: Optional[Mapping[str, Any]] = None,
    ) -> CosmosList:
        """Reads multiple items from the container.

        Reads the items with the given ID and partition key pairs.
        For a hierarchical partition key, supply the complete key or a nonempty prefix.
        A prefix contains the first one or more values in the order defined by the container.
        For example, if the key is ``/customerId`` followed by ``/region``, ``("42", ["A"])``
        returns every order with ID ``42`` for customer A across regions. ``("42", ["A", "East"])``
        selects only the East order. If several selections match the same item, it appears only once.

        Request count and RU cost depend on partition placement and grouping.

        :param items: A sequence of pairs, each containing an item ID and a partition key or prefix.
        :type items: Sequence[Tuple[str, PartitionKeyType]]
        :keyword int max_fan_out: Maximum number of physical partitions this read can cover when it starts.
            Only partitions that could hold the requested items count. If the read needs more than the limit, it
            fails before reading any items. If a partition splits during the read, the read continues on the new
            partitions, even if that exceeds the limit. This does not limit how many requests run at once.
            ``None`` or ``0`` uses the default of 100.
        :keyword str read_consistency_strategy: Read strategy override. None inherits the client default.
        :keyword str session_token: Token for use with Session consistency.
        :keyword bool session_capturing_disabled: If True, do not send a saved session token or save the one in the
            response. A ``session_token`` you pass works the same either way. None inherits the client setting.
        :keyword dict[str, str] initial_headers: Initial headers to be sent as part of the request.
        :keyword Sequence[str] excluded_locations: Excluded locations to be skipped from preferred locations.
        :keyword Literal["High", "Low"] priority: Priority based execution allows users to set a priority for each
            request. Once the user has reached their provisioned throughput, low priority requests are throttled
            before high priority requests start getting throttled. Feature must first be enabled at the account level.
        :keyword int throughput_bucket: The throughput bucket to use for this request.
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
        :keyword int max_item_count: Sets the requested page size, not the total number of results.
            ``read_items()`` fetches all pages and returns one list. A smaller page size can mean more requests
            and a higher request charge. To reduce how many orders your app loads at once, pass smaller groups
            of ``(id, partition_key)`` pairs in separate calls.
        :keyword float timeout: Time limit in seconds for the whole operation, including the container
            lookup and all result pages.
            Outstanding async work is cancelled and drained on failure or cancellation.
        :keyword Literal["Strict", "Lossy"] utf8_decoding_mode: What to do when text in the response isn't valid
            UTF-8. ``"Strict"`` (the default) fails the operation. ``"Lossy"`` replaces each invalid sequence with
            the Unicode replacement character (U+FFFD).
        :raises ~azure.cosmos.exceptions.CosmosHttpResponseError: The read-many operation failed.
        :returns: A CosmosList containing the retrieved items. Items that were not found are omitted from the list.
            Result order is not guaranteed.
            Match results by ID and partition key, not by position. Empty input performs no network calls.
        :rtype: ~azure.cosmos.CosmosList
        """
        kwargs = call_options(
            session_capturing_disabled=session_capturing_disabled,
            max_item_count=max_item_count, utf8_decoding_mode=utf8_decoding_mode, timeout=timeout,
        )
        client = getattr(self.client_connection, "item_client", None)
        if client is None:
            raise RuntimeError("read_items requires a container client created from a CosmosClient.")
        return await client.read_many_async(
            self, items, max_fan_out=max_fan_out, session_token=session_token,
            initial_headers=initial_headers, priority=priority,
            throughput_bucket=throughput_bucket, availability_strategy=availability_strategy,
            excluded_locations=excluded_locations, max_integrated_cache_staleness_in_ms=max_integrated_cache_staleness_in_ms,
            read_consistency_strategy=read_consistency_strategy, **kwargs,
        )

    @overload
    def query_items(  # pylint: disable=too-many-locals
            self,
            query: Union[str, dict[str, Any]],
            *,
            continuation_token_limit: Optional[int] = None,
            enable_scan_in_query: Optional[bool] = None,
            max_fan_out: Optional[int] = None,
            max_buffered_query_window: Optional[int] = None,
            query_plan_mode: Optional[Literal["LocalPreferred", "GatewayOnly"]] = None,
            full_text_score_scope: Optional[Literal["Local", "Global"]] = None,
            initial_headers: Optional[dict[str, str]] = None,
            max_integrated_cache_staleness_in_ms: Optional[int] = None,
            max_item_count: Optional[int] = None,
            parameters: Optional[Union[list[dict[str, object]], tuple[dict[str, object], ...]]] = None,
            partition_key: PartitionKeyType,
            populate_index_metrics: Optional[bool] = None,
            populate_query_metrics: Optional[bool] = None,
            populate_query_advice: Optional[bool] = None,
            priority: Optional[Literal["High", "Low"]] = None,
            session_token: Optional[str] = None,
            session_capturing_disabled: Optional[bool] = None,
            throughput_bucket: Optional[int] = None,
            availability_strategy: Optional[Union[bool, dict[str, Any]]] = None,
            read_consistency_strategy: Optional[str] = None,
            continuation: Optional[str] = None,
            utf8_decoding_mode: Optional[Literal["Strict", "Lossy"]] = None,
            excluded_locations: Optional[Sequence[str]] = None,
            timeout: Optional[float] = None,
            tracing_options: Optional[Mapping[str, Any]] = None,
            tracing_attributes: Optional[Mapping[str, Any]] = None,
    ) -> CosmosAsyncItemPaged:
        """Return all results matching the given `query`.

        You can use any value for the container name in the FROM clause, but
        often the container name is used. In the examples below, the container
        name is "products," and is aliased as "p" for easier referencing in
        the WHERE clause.

        :keyword str read_consistency_strategy: Read strategy override. None inherits the client default.
        :param query: A nonempty SQL string or a dictionary with ``query`` and optional
            ``parameters``. Pass ``parameters`` separately only with a SQL string.
        :type query: Union[str, dict[str, Any]]
        :keyword int continuation_token_limit: The size limit in kb of the response continuation token in the query
            response. Valid values are positive integers.
            A value of 0 is the same as not passing a value (default no limit).
        :keyword int max_fan_out: Maximum number of physical partitions a query may read when it starts.
            The default is 100. Passing ``None`` or ``0`` uses the default. This does not limit how many
            requests run at once.
        :keyword int max_buffered_query_window: For cross-partition queries that hold results in memory,
            such as vector and hybrid searches, the maximum number of rows to skip plus rows to return.
            For cross-partition ``GROUP BY``, this limits the number of groups instead. The default is
            1,000. ``None`` uses the default; ``0`` sets the limit to zero. This does not set the page size.
        :keyword str query_plan_mode: For cross-partition queries, ``LocalPreferred`` (the default) tries
            to prepare the query locally and asks the gateway if needed. ``GatewayOnly`` always requests
            the query plan from the gateway.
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
        :keyword parameters: Query parameters with ``name`` and ``value`` keys.
        :paramtype parameters: Union[list[dict[str, object]], tuple[dict[str, object], ...]]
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
        :keyword str session_token: Token for use with Session consistency.
        :keyword bool session_capturing_disabled: If True, do not send a saved session token or save the one in the
            response. A ``session_token`` you pass works the same either way. None inherits the client setting.
        :keyword int throughput_bucket: The throughput bucket to use for this request.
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
    def query_items(  # pylint: disable=too-many-locals
            self,
            query: Union[str, dict[str, Any]],
            *,
            continuation_token_limit: Optional[int] = None,
            enable_scan_in_query: Optional[bool] = None,
            feed_range: dict[str, Any],
            max_fan_out: Optional[int] = None,
            max_buffered_query_window: Optional[int] = None,
            query_plan_mode: Optional[Literal["LocalPreferred", "GatewayOnly"]] = None,
            full_text_score_scope: Optional[Literal["Local", "Global"]] = None,
            initial_headers: Optional[dict[str, str]] = None,
            max_integrated_cache_staleness_in_ms: Optional[int] = None,
            max_item_count: Optional[int] = None,
            parameters: Optional[Union[list[dict[str, object]], tuple[dict[str, object], ...]]] = None,
            populate_index_metrics: Optional[bool] = None,
            populate_query_metrics: Optional[bool] = None,
            populate_query_advice: Optional[bool] = None,
            priority: Optional[Literal["High", "Low"]] = None,
            session_token: Optional[str] = None,
            session_capturing_disabled: Optional[bool] = None,
            throughput_bucket: Optional[int] = None,
            availability_strategy: Optional[Union[bool, dict[str, Any]]] = None,
            read_consistency_strategy: Optional[str] = None,
            continuation: Optional[str] = None,
            utf8_decoding_mode: Optional[Literal["Strict", "Lossy"]] = None,
            excluded_locations: Optional[Sequence[str]] = None,
            timeout: Optional[float] = None,
            tracing_options: Optional[Mapping[str, Any]] = None,
            tracing_attributes: Optional[Mapping[str, Any]] = None,
    ) -> CosmosAsyncItemPaged:
        """Return all results matching the given `query`.

        You can use any value for the container name in the FROM clause, but
        often the container name is used. In the examples below, the container
        name is "products," and is aliased as "p" for easier referencing in
        the WHERE clause.

        :keyword str read_consistency_strategy: Read strategy override. None inherits the client default.
        :param query: A nonempty SQL string or a dictionary with ``query`` and optional
            ``parameters``. Pass ``parameters`` separately only with a SQL string.
        :type query: Union[str, dict[str, Any]]
        :keyword int continuation_token_limit: The size limit in kb of the response continuation token in the query
            response. Valid values are positive integers.
            A value of 0 is the same as not passing a value (default no limit).
        :keyword int max_fan_out: Maximum number of physical partitions a query may read when it starts.
            The default is 100. Passing ``None`` or ``0`` uses the default. This does not limit how many
            requests run at once.
        :keyword int max_buffered_query_window: For cross-partition queries that hold results in memory,
            such as vector and hybrid searches, the maximum number of rows to skip plus rows to return.
            For cross-partition ``GROUP BY``, this limits the number of groups instead. The default is
            1,000. ``None`` uses the default; ``0`` sets the limit to zero. This does not set the page size.
        :keyword str query_plan_mode: For cross-partition queries, ``LocalPreferred`` (the default) tries
            to prepare the query locally and asks the gateway if needed. ``GatewayOnly`` always requests
            the query plan from the gateway.
        :keyword bool enable_scan_in_query: Allow scan on the queries which couldn't be served as
            indexing was opted out on the requested paths.
        :keyword Sequence[str] excluded_locations: Regions to skip for this query, such as ``["West US"]``.
            These replace the client's exclusions. If all preferred regions are excluded, the client
            uses the primary region.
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
        :keyword parameters: Query parameters with ``name`` and ``value`` keys.
        :paramtype parameters: Union[list[dict[str, object]], tuple[dict[str, object], ...]]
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
        :keyword str session_token: Token for use with Session consistency.
        :keyword bool session_capturing_disabled: If True, do not send a saved session token or save the one in the
            response. A ``session_token`` you pass works the same either way. None inherits the client setting.
        :keyword int throughput_bucket: The throughput bucket to use for this request.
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
    def query_items(  # pylint: disable=too-many-locals
            self,
            query: Union[str, dict[str, Any]],
            *,
            continuation_token_limit: Optional[int] = None,
            enable_scan_in_query: Optional[bool] = None,
            max_fan_out: Optional[int] = None,
            max_buffered_query_window: Optional[int] = None,
            query_plan_mode: Optional[Literal["LocalPreferred", "GatewayOnly"]] = None,
            full_text_score_scope: Optional[Literal["Local", "Global"]] = None,
            initial_headers: Optional[dict[str, str]] = None,
            max_integrated_cache_staleness_in_ms: Optional[int] = None,
            max_item_count: Optional[int] = None,
            parameters: Optional[Union[list[dict[str, object]], tuple[dict[str, object], ...]]] = None,
            populate_index_metrics: Optional[bool] = None,
            populate_query_metrics: Optional[bool] = None,
            populate_query_advice: Optional[bool] = None,
            priority: Optional[Literal["High", "Low"]] = None,
            session_token: Optional[str] = None,
            session_capturing_disabled: Optional[bool] = None,
            throughput_bucket: Optional[int] = None,
            availability_strategy: Optional[Union[bool, dict[str, Any]]] = None,
            read_consistency_strategy: Optional[str] = None,
            continuation: Optional[str] = None,
            utf8_decoding_mode: Optional[Literal["Strict", "Lossy"]] = None,
            excluded_locations: Optional[Sequence[str]] = None,
            timeout: Optional[float] = None,
            tracing_options: Optional[Mapping[str, Any]] = None,
            tracing_attributes: Optional[Mapping[str, Any]] = None,
    ) -> CosmosAsyncItemPaged:
        """Return all results matching the given `query`.

        You can use any value for the container name in the FROM clause, but
        often the container name is used. In the examples below, the container
        name is "products," and is aliased as "p" for easier referencing in
        the WHERE clause.

        :keyword str read_consistency_strategy: Read strategy override. None inherits the client default.
        :param query: A nonempty SQL string or a dictionary with ``query`` and optional
            ``parameters``. Pass ``parameters`` separately only with a SQL string.
        :type query: Union[str, dict[str, Any]]
        :keyword int continuation_token_limit: The size limit in kb of the response continuation token in the query
            response. Valid values are positive integers.
            A value of 0 is the same as not passing a value (default no limit).
        :keyword int max_fan_out: Maximum number of physical partitions a query may read when it starts.
            The default is 100. Passing ``None`` or ``0`` uses the default. This does not limit how many
            requests run at once.
        :keyword int max_buffered_query_window: For cross-partition queries that hold results in memory,
            such as vector and hybrid searches, the maximum number of rows to skip plus rows to return.
            For cross-partition ``GROUP BY``, this limits the number of groups instead. The default is
            1,000. ``None`` uses the default; ``0`` sets the limit to zero. This does not set the page size.
        :keyword str query_plan_mode: For cross-partition queries, ``LocalPreferred`` (the default) tries
            to prepare the query locally and asks the gateway if needed. ``GatewayOnly`` always requests
            the query plan from the gateway.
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
        :keyword parameters: Query parameters with ``name`` and ``value`` keys.
        :paramtype parameters: Union[list[dict[str, object]], tuple[dict[str, object], ...]]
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
        :keyword str session_token: Token for use with Session consistency.
        :keyword bool session_capturing_disabled: If True, do not send a saved session token or save the one in the
            response. A ``session_token`` you pass works the same either way. None inherits the client setting.
        :keyword int throughput_bucket: The throughput bucket to use for this request.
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

    @validate_operation_keywords(PAGER_HEADERS)
    @distributed_trace
    def query_items(  # pylint: disable=unused-argument, too-many-locals
        self,
        query: Union[str, dict[str, Any]],
        *,
        continuation_token_limit: Optional[int] = None,
        enable_scan_in_query: Optional[bool] = None,
        max_fan_out: Optional[int] = None,
        max_buffered_query_window: Optional[int] = None,
        query_plan_mode: Optional[Literal["LocalPreferred", "GatewayOnly"]] = None,
        full_text_score_scope: Optional[Literal['Local', 'Global']] = None,
        initial_headers: Optional[dict[str, str]] = None,
        max_integrated_cache_staleness_in_ms: Optional[int] = None,
        max_item_count: Optional[int] = None,
        parameters: Optional[Union[list[dict[str, object]], tuple[dict[str, object], ...]]] = None,
        partition_key: PartitionKeyType = None,
        populate_index_metrics: Optional[bool] = None,
        populate_query_metrics: Optional[bool] = None,
        populate_query_advice: Optional[bool] = None,
        priority: Optional[Literal['High', 'Low']] = None,
        session_token: Optional[str] = None,
        session_capturing_disabled: Optional[bool] = None,
        throughput_bucket: Optional[int] = None,
        availability_strategy: Optional[Union[bool, dict[str, Any]]] = None,
        feed_range: Optional[dict[str, Any]] = None,
        read_consistency_strategy: Optional[str] = None,
        continuation: Optional[str] = None,
        utf8_decoding_mode: Optional[Literal["Strict", "Lossy"]] = None,
        excluded_locations: Optional[Sequence[str]] = None,
        timeout: Optional[float] = None,
        tracing_options: Optional[Mapping[str, Any]] = None,
        tracing_attributes: Optional[Mapping[str, Any]] = None,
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

        :param query: A nonempty SQL string or a dictionary with ``query`` and optional
            ``parameters``. Pass ``parameters`` separately only with a SQL string.
        :type query: Union[str, dict[str, Any]]
        :keyword str read_consistency_strategy: Read strategy override. None inherits the client default.
        :keyword int continuation_token_limit: The size limit in kb of the response continuation token in the query
            response. Valid values are positive integers.
            A value of 0 is the same as not passing a value (default no limit).
        :keyword int max_fan_out: Maximum number of physical partitions a query may read when it starts.
            The default is 100. Passing ``None`` or ``0`` uses the default. This does not limit how many
            requests run at once.
        :keyword int max_buffered_query_window: For cross-partition queries that hold results in memory,
            such as vector and hybrid searches, the maximum number of rows to skip plus rows to return.
            For cross-partition ``GROUP BY``, this limits the number of groups instead. The default is
            1,000. ``None`` uses the default; ``0`` sets the limit to zero. This does not set the page size.
        :keyword str query_plan_mode: For cross-partition queries, ``LocalPreferred`` (the default) tries
            to prepare the query locally and asks the gateway if needed. ``GatewayOnly`` always requests
            the query plan from the gateway.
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
        :keyword parameters: Query parameters with ``name`` and ``value`` keys.
        :paramtype parameters: Union[list[dict[str, object]], tuple[dict[str, object], ...]]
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
        :keyword str session_token: Token for use with Session consistency.
        :keyword bool session_capturing_disabled: If True, do not send a saved session token or save the one in the
            response. A ``session_token`` you pass works the same either way. None inherits the client setting.
        :keyword int throughput_bucket: The throughput bucket to use for this request.
        :keyword Union[bool, dict[str, Any]] availability_strategy: Enables an availability strategy by using cross-region request hedging.
            Only queries with a complete ``partition_key`` are hedged. Queries across partitions, with
            ``feed_range``, or with part of a hierarchical partition key are not hedged.
            Can be True (use client config if present, otherwise use default values: threshold_ms=500),
            False (disable hedging even if client has it enabled),
            or a dict with key ``threshold_ms`` to override the client's configured availability strategy.
            If not provided, uses the client's configured strategy.
        :keyword str continuation: A continuation token saved from an earlier page of the same listing or query.
            Pass it unchanged to resume after that page. Omit it or pass ``None`` to start from the beginning.
            An empty or whitespace-only string raises ``ValueError``.
        :keyword Literal["Strict", "Lossy"] utf8_decoding_mode: What to do when text in the response isn't valid
            UTF-8. ``"Strict"`` (the default) fails the operation. ``"Lossy"`` replaces each invalid sequence with
            the Unicode replacement character (U+FFFD).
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
        kwargs = call_options(
            session_capturing_disabled=session_capturing_disabled,
            max_fan_out=max_fan_out, max_buffered_query_window=max_buffered_query_window,
            query_plan_mode=query_plan_mode, query=query,
            continuation_token_limit=continuation_token_limit, enable_scan_in_query=enable_scan_in_query,
            full_text_score_scope=full_text_score_scope, initial_headers=initial_headers,
            max_integrated_cache_staleness_in_ms=max_integrated_cache_staleness_in_ms,
            max_item_count=max_item_count, parameters=parameters, partition_key=partition_key,
            populate_index_metrics=populate_index_metrics, populate_query_metrics=populate_query_metrics,
            populate_query_advice=populate_query_advice, priority=priority, session_token=session_token,
            throughput_bucket=throughput_bucket, availability_strategy=availability_strategy,
            feed_range=feed_range, read_consistency_strategy=read_consistency_strategy, continuation=continuation,
            utf8_decoding_mode=utf8_decoding_mode, excluded_locations=excluded_locations, timeout=timeout,
            tracing_options=tracing_options, tracing_attributes=tracing_attributes,
        )
        return feed_pager(self, kwargs)

    @overload
    def query_items_change_feed(
            self,
            *,
            partition_key: PartitionKeyType,
            max_fan_out: Optional[int] = None,
            max_item_count: Optional[int] = None,
            start_time: Optional[Union[datetime, Literal["Now", "Beginning"]]] = None,
            priority: Optional[Literal["High", "Low"]] = None,
            mode: Optional[Literal["LatestVersion", "AllVersionsAndDeletes"]] = None,
            read_consistency_strategy: Optional[str] = None,
            partition_key_range_id: Optional[str] = None,
            is_start_from_beginning: Optional[bool] = None,
            session_token: Optional[str] = None,
            session_capturing_disabled: Optional[bool] = None,
            continuation: Optional[str] = None,
            utf8_decoding_mode: Optional[Literal["Strict", "Lossy"]] = None,
            throughput_bucket: Optional[int] = None,
            initial_headers: Optional[dict[str, str]] = None,
            excluded_locations: Optional[Sequence[str]] = None,
            timeout: Optional[float] = None,
            tracing_options: Optional[Mapping[str, Any]] = None,
            tracing_attributes: Optional[Mapping[str, Any]] = None,
    ) -> CosmosAsyncItemPaged:
        """Read the changes for one partition key.

        :keyword partition_key: Read the changes for this partition key only. Pass None for items whose
            partition key is null, or NonePartitionKeyValue for items that have no partition key.
        :paramtype partition_key: ~azure.cosmos.partition_key.PartitionKeyType
        :keyword str continuation: A token saved after processing a page from this container. The token restores
            the original mode and partition key or feed range. Passing a different mode, partition key or feed
            range raises ``ValueError``.
        :keyword int max_fan_out: Maximum number of physical partitions a new feed can cover. ``None`` and ``0``
            use the default of 100. This does not limit concurrent requests. Resuming from a continuation
            token skips this check.
        :keyword int max_item_count: The largest number of items to return in one page. It does not limit the total.
        :keyword start_time: Where a new feed starts. "Now" (the default) reads only future changes,
            "Beginning" reads from the start, and a datetime starts at that time.
            Pass a datetime with a time zone, such as ``datetime.now(timezone.utc)``. Without one, the client uses
            the local time zone of the machine running your app. This can skip or repeat hours of changes. Don't
            use ``datetime.utcnow()``, because its result has no time zone.
        :paramtype start_time: Union[~datetime.datetime, Literal["Now", "Beginning"]]
        :keyword str read_consistency_strategy: Read strategy for this call. None uses the client default.
        :keyword bool session_capturing_disabled: If True, do not send saved session tokens or save the ones in the
            responses, for every page. A ``session_token`` you pass works the same either way.
            None inherits the client setting.
        :keyword Literal["High", "Low"] priority: Priority based execution allows users to set a priority for each
            request. Once the user has reached their provisioned throughput, low priority requests are throttled
            before high priority requests start getting throttled. Feature must first be enabled at the account level.
        :keyword mode: "LatestVersion" (the default) returns the latest version of each changed item.
            "AllVersionsAndDeletes" returns every change, including deletes, and a new feed in this mode must
            start at "Now".
        :paramtype mode: Literal["LatestVersion", "AllVersionsAndDeletes"]
        :keyword Sequence[str] excluded_locations: Regions to skip, such as 'West US' or 'East US'. They replace
            the client's excluded locations for this call. If every preferred region is excluded, the primary
            region is used.
        :returns: An asynchronous iterator of change records. In ``LatestVersion`` mode, ``change["current"]``
            contains the item. Direct iteration skips empty pages. ``by_page()`` returns them and continues polling.
            If the same range returns three empty pages in a row without moving forward, direct iteration raises
            ``DecodeError``. To resume, pass ``error.continuation_token`` as ``continuation`` to a new
            ``query_items_change_feed`` call.
        :rtype: CosmosAsyncItemPaged
        """
        ...

    @overload
    def query_items_change_feed(
            self,
            *,
            feed_range: dict[str, Any],
            max_fan_out: Optional[int] = None,
            max_item_count: Optional[int] = None,
            start_time: Optional[Union[datetime, Literal["Now", "Beginning"]]] = None,
            priority: Optional[Literal["High", "Low"]] = None,
            mode: Optional[Literal["LatestVersion", "AllVersionsAndDeletes"]] = None,
            read_consistency_strategy: Optional[str] = None,
            partition_key_range_id: Optional[str] = None,
            is_start_from_beginning: Optional[bool] = None,
            session_token: Optional[str] = None,
            session_capturing_disabled: Optional[bool] = None,
            continuation: Optional[str] = None,
            utf8_decoding_mode: Optional[Literal["Strict", "Lossy"]] = None,
            throughput_bucket: Optional[int] = None,
            initial_headers: Optional[dict[str, str]] = None,
            excluded_locations: Optional[Sequence[str]] = None,
            timeout: Optional[float] = None,
            tracing_options: Optional[Mapping[str, Any]] = None,
            tracing_attributes: Optional[Mapping[str, Any]] = None,
    ) -> CosmosAsyncItemPaged:
        """Read the changes for one feed range.

        :keyword dict[str, Any] feed_range: Read the changes for this feed range only. Use a feed range returned by
            read_feed_ranges or feed_range_from_partition_key.
        :keyword str continuation: A token saved after processing a page from this container. The token restores
            the original mode and partition key or feed range. Passing a different mode, partition key or feed
            range raises ``ValueError``.
        :keyword int max_fan_out: Maximum number of physical partitions a new feed can cover. ``None`` and ``0``
            use the default of 100. This does not limit concurrent requests. Resuming from a continuation
            token skips this check.
        :keyword int max_item_count: The largest number of items to return in one page. It does not limit the total.
        :keyword start_time: Where a new feed starts. "Now" (the default) reads only future changes,
            "Beginning" reads from the start, and a datetime starts at that time.
            Pass a datetime with a time zone, such as ``datetime.now(timezone.utc)``. Without one, the client uses
            the local time zone of the machine running your app. This can skip or repeat hours of changes. Don't
            use ``datetime.utcnow()``, because its result has no time zone.
        :paramtype start_time: Union[~datetime.datetime, Literal["Now", "Beginning"]]
        :keyword str read_consistency_strategy: Read strategy for this call. None uses the client default.
        :keyword bool session_capturing_disabled: If True, do not send saved session tokens or save the ones in the
            responses, for every page. A ``session_token`` you pass works the same either way.
            None inherits the client setting.
        :keyword Literal["High", "Low"] priority: Priority based execution allows users to set a priority for each
            request. Once the user has reached their provisioned throughput, low priority requests are throttled
            before high priority requests start getting throttled. Feature must first be enabled at the account level.
        :keyword mode: "LatestVersion" (the default) returns the latest version of each changed item.
            "AllVersionsAndDeletes" returns every change, including deletes, and a new feed in this mode must
            start at "Now".
        :paramtype mode: Literal["LatestVersion", "AllVersionsAndDeletes"]
        :keyword Sequence[str] excluded_locations: Regions to skip, such as 'West US' or 'East US'. They replace
            the client's excluded locations for this call. If every preferred region is excluded, the primary
            region is used.
        :returns: An asynchronous iterator of change records. In ``LatestVersion`` mode, ``change["current"]``
            contains the item. Direct iteration skips empty pages. ``by_page()`` returns them and continues polling.
            If the same range returns three empty pages in a row without moving forward, direct iteration raises
            ``DecodeError``. To resume, pass ``error.continuation_token`` as ``continuation`` to a new
            ``query_items_change_feed`` call.
        :rtype: CosmosAsyncItemPaged
        """
        ...

    @overload
    def query_items_change_feed(
            self,
            *,
            continuation: str,
            max_fan_out: Optional[int] = None,
            max_item_count: Optional[int] = None,
            priority: Optional[Literal["High", "Low"]] = None,
            read_consistency_strategy: Optional[str] = None,
            partition_key_range_id: Optional[str] = None,
            is_start_from_beginning: Optional[bool] = None,
            session_token: Optional[str] = None,
            session_capturing_disabled: Optional[bool] = None,
            utf8_decoding_mode: Optional[Literal["Strict", "Lossy"]] = None,
            throughput_bucket: Optional[int] = None,
            initial_headers: Optional[dict[str, str]] = None,
            excluded_locations: Optional[Sequence[str]] = None,
            timeout: Optional[float] = None,
            tracing_options: Optional[Mapping[str, Any]] = None,
            tracing_attributes: Optional[Mapping[str, Any]] = None,
    ) -> CosmosAsyncItemPaged:
        """Resume reading changes from a continuation token.

        :keyword str continuation: A token saved after processing a page from this container. The token restores
            the original mode and partition key or feed range. Passing a different mode, partition key or feed
            range raises ``ValueError``.
        :keyword int max_fan_out: Maximum number of physical partitions a new feed can cover. ``None`` and ``0``
            use the default of 100. This does not limit concurrent requests. Resuming from a continuation
            token skips this check.
        :keyword int max_item_count: The largest number of items to return in one page. It does not limit the total.
        :keyword str read_consistency_strategy: Read strategy for this call. None uses the client default.
        :keyword bool session_capturing_disabled: If True, do not send saved session tokens or save the ones in the
            responses, for every page. A ``session_token`` you pass works the same either way.
            None inherits the client setting.
        :keyword Literal["High", "Low"] priority: Priority based execution allows users to set a priority for each
            request. Once the user has reached their provisioned throughput, low priority requests are throttled
            before high priority requests start getting throttled. Feature must first be enabled at the account level.
        :keyword Sequence[str] excluded_locations: Regions to skip, such as 'West US' or 'East US'. They replace
            the client's excluded locations for this call. If every preferred region is excluded, the primary
            region is used.
        :returns: An asynchronous iterator of change records. In ``LatestVersion`` mode, ``change["current"]``
            contains the item. Direct iteration skips empty pages. ``by_page()`` returns them and continues polling.
            If the same range returns three empty pages in a row without moving forward, direct iteration raises
            ``DecodeError``. To resume, pass ``error.continuation_token`` as ``continuation`` to a new
            ``query_items_change_feed`` call.
        :rtype: CosmosAsyncItemPaged
        """
        ...

    @overload
    def query_items_change_feed(
            self,
            *,
            max_fan_out: Optional[int] = None,
            max_item_count: Optional[int] = None,
            start_time: Optional[Union[datetime, Literal["Now", "Beginning"]]] = None,
            priority: Optional[Literal["High", "Low"]] = None,
            mode: Optional[Literal["LatestVersion", "AllVersionsAndDeletes"]] = None,
            read_consistency_strategy: Optional[str] = None,
            partition_key_range_id: Optional[str] = None,
            is_start_from_beginning: Optional[bool] = None,
            session_token: Optional[str] = None,
            session_capturing_disabled: Optional[bool] = None,
            continuation: Optional[str] = None,
            utf8_decoding_mode: Optional[Literal["Strict", "Lossy"]] = None,
            throughput_bucket: Optional[int] = None,
            initial_headers: Optional[dict[str, str]] = None,
            excluded_locations: Optional[Sequence[str]] = None,
            timeout: Optional[float] = None,
            tracing_options: Optional[Mapping[str, Any]] = None,
            tracing_attributes: Optional[Mapping[str, Any]] = None,
    ) -> CosmosAsyncItemPaged:
        """Read the changes for the whole container.

        :keyword str continuation: A token saved after processing a page from this container. The token restores
            the original mode and partition key or feed range. Passing a different mode, partition key or feed
            range raises ``ValueError``.
        :keyword int max_fan_out: Maximum number of physical partitions a new feed can cover. ``None`` and ``0``
            use the default of 100. This does not limit concurrent requests. Resuming from a continuation
            token skips this check.
        :keyword int max_item_count: The largest number of items to return in one page. It does not limit the total.
        :keyword start_time: Where a new feed starts. "Now" (the default) reads only future changes,
            "Beginning" reads from the start, and a datetime starts at that time.
            Pass a datetime with a time zone, such as ``datetime.now(timezone.utc)``. Without one, the client uses
            the local time zone of the machine running your app. This can skip or repeat hours of changes. Don't
            use ``datetime.utcnow()``, because its result has no time zone.
        :paramtype start_time: Union[~datetime.datetime, Literal["Now", "Beginning"]]
        :keyword str read_consistency_strategy: Read strategy for this call. None uses the client default.
        :keyword bool session_capturing_disabled: If True, do not send saved session tokens or save the ones in the
            responses, for every page. A ``session_token`` you pass works the same either way.
            None inherits the client setting.
        :keyword Literal["High", "Low"] priority: Priority based execution allows users to set a priority for each
            request. Once the user has reached their provisioned throughput, low priority requests are throttled
            before high priority requests start getting throttled. Feature must first be enabled at the account level.
        :keyword mode: "LatestVersion" (the default) returns the latest version of each changed item.
            "AllVersionsAndDeletes" returns every change, including deletes, and a new feed in this mode must
            start at "Now".
        :paramtype mode: Literal["LatestVersion", "AllVersionsAndDeletes"]
        :keyword Sequence[str] excluded_locations: Regions to skip, such as 'West US' or 'East US'. They replace
            the client's excluded locations for this call. If every preferred region is excluded, the primary
            region is used.
        :returns: An asynchronous iterator of change records. In ``LatestVersion`` mode, ``change["current"]``
            contains the item. Direct iteration skips empty pages. ``by_page()`` returns them and continues polling.
            If the same range returns three empty pages in a row without moving forward, direct iteration raises
            ``DecodeError``. To resume, pass ``error.continuation_token`` as ``continuation`` to a new
            ``query_items_change_feed`` call.
        :rtype: CosmosAsyncItemPaged
        """
        ...

    @validate_operation_keywords(PAGER_HEADERS)
    @distributed_trace
    @reject_item_conditions(
        hint="To resume a change feed, use continuation with a token returned by query_items_change_feed."
    )
    def query_items_change_feed(  # pylint: disable=unused-argument
            self,
            *,
            read_consistency_strategy: Optional[str] = None,
            max_fan_out: Optional[int] = None,
            partition_key: Union[PartitionKeyType, Unset] = UNSET,
            max_item_count: Optional[int] = None,
            start_time: Optional[Union[datetime, Literal['Now', 'Beginning']]] = None,
            priority: Optional[Literal['High', 'Low']] = None,
            mode: Optional[Literal['LatestVersion', 'AllVersionsAndDeletes']] = None,
            feed_range: Optional[dict[str, Any]] = None,
            continuation: Optional[str] = None,
            partition_key_range_id: Optional[str] = None,
            is_start_from_beginning: Optional[bool] = None,
            session_token: Optional[str] = None,
            session_capturing_disabled: Optional[bool] = None,
            utf8_decoding_mode: Optional[Literal["Strict", "Lossy"]] = None,
            throughput_bucket: Optional[int] = None,
            initial_headers: Optional[dict[str, str]] = None,
            excluded_locations: Optional[Sequence[str]] = None,
            timeout: Optional[float] = None,
            tracing_options: Optional[Mapping[str, Any]] = None,
            tracing_attributes: Optional[Mapping[str, Any]] = None,
    ) -> CosmosAsyncItemPaged:
        """Read the changes made to items in this container.

        Changes are in order within a logical partition, but not across the whole container.
        Arguments are checked when you call this method; requests are sent only when you read pages.

        Save a token only after you finish processing its page. If reading a page fails with an error that can be
        retried, keep using the same iterator. Otherwise, start a new one from the last token you saved.

        :keyword dict[str, Any] feed_range: Read the changes for this feed range only. Use a feed range returned by
            read_feed_ranges or feed_range_from_partition_key.
        :keyword partition_key: Read the changes for this partition key only. Pass None for items whose
            partition key is null, or NonePartitionKeyValue for items that have no partition key.
        :paramtype partition_key: ~azure.cosmos.partition_key.PartitionKeyType
        :keyword str continuation: A token saved after processing a page from this container. The token restores
            the original mode and partition key or feed range. Passing a different mode, partition key or feed
            range raises ``ValueError``.
        :keyword int max_fan_out: Maximum number of physical partitions a new feed can cover. ``None`` and ``0``
            use the default of 100. This does not limit concurrent requests. Resuming from a continuation
            token skips this check.
        :keyword int max_item_count: The largest number of items to return in one page. It does not limit the total.
        :keyword start_time: Where a new feed starts. "Now" (the default) reads only future changes,
            "Beginning" reads from the start, and a datetime starts at that time.
            Pass a datetime with a time zone, such as ``datetime.now(timezone.utc)``. Without one, the client uses
            the local time zone of the machine running your app. This can skip or repeat hours of changes. Don't
            use ``datetime.utcnow()``, because its result has no time zone.
        :paramtype start_time: Union[~datetime.datetime, Literal["Now", "Beginning"]]
        :keyword str read_consistency_strategy: Read strategy for this call. None uses the client default.
        :keyword bool session_capturing_disabled: If True, do not send saved session tokens or save the ones in the
            responses, for every page. A ``session_token`` you pass works the same either way.
            None inherits the client setting.
        :keyword Literal["High", "Low"] priority: Priority based execution allows users to set a priority for each
            request. Once the user has reached their provisioned throughput, low priority requests are throttled
            before high priority requests start getting throttled. Feature must first be enabled at the account level.
        :keyword mode: "LatestVersion" (the default) returns the latest version of each changed item.
            "AllVersionsAndDeletes" returns every change, including deletes, and a new feed in this mode must
            start at "Now".
        :paramtype mode: Literal["LatestVersion", "AllVersionsAndDeletes"]
        :keyword Sequence[str] excluded_locations: Regions to skip, such as 'West US' or 'East US'. They replace
            the client's excluded locations for this call. If every preferred region is excluded, the primary
            region is used.
        :keyword float timeout: Time limit in seconds for reading one page.
        :keyword Literal["Strict", "Lossy"] utf8_decoding_mode: What to do when text in the response isn't valid
            UTF-8. ``"Strict"`` (the default) fails the operation. ``"Lossy"`` replaces each invalid sequence with
            the Unicode replacement character (U+FFFD).
        :keyword int throughput_bucket: The throughput bucket to use for this request.
        :keyword dict[str, str] initial_headers: Initial headers to be sent as part of the request.
        :raises TypeError: max_integrated_cache_staleness_in_ms or availability_strategy is passed, even as None.
        :returns: An asynchronous iterator of change records. In ``LatestVersion`` mode, ``change["current"]``
            contains the item. Direct iteration skips empty pages. ``by_page()`` returns them and continues polling.
            If the same range returns three empty pages in a row without moving forward, direct iteration raises
            ``DecodeError``. To resume, pass ``error.continuation_token`` as ``continuation`` to a new
            ``query_items_change_feed`` call.
        :rtype: CosmosAsyncItemPaged
        """
        kwargs = call_options(
            session_capturing_disabled=session_capturing_disabled,
            read_consistency_strategy=read_consistency_strategy, max_item_count=max_item_count, max_fan_out=max_fan_out,
            start_time=start_time, priority=priority, mode=mode, feed_range=feed_range, continuation=continuation,
            partition_key_range_id=partition_key_range_id, is_start_from_beginning=is_start_from_beginning,
            session_token=session_token, utf8_decoding_mode=utf8_decoding_mode,
            throughput_bucket=throughput_bucket, initial_headers=initial_headers,
            excluded_locations=excluded_locations, timeout=timeout, tracing_options=tracing_options,
            tracing_attributes=tracing_attributes,
        )
        if partition_key is not UNSET:
            kwargs["partition_key"] = partition_key
        return change_feed_pager(self, kwargs)

    @validate_operation_keywords(RESULT_HEADERS)
    @distributed_trace_async
    async def upsert_item(  # pylint: disable=unused-argument
        self,
        body: Mapping[str, Any],
        *,
        session_token: Optional[str] = None,
        session_capturing_disabled: Optional[bool] = None,
        initial_headers: Optional[dict[str, str]] = None,
        etag: Optional[str] = None,
        match_condition: Optional[MatchConditions] = None,
        priority: Optional[Literal["High", "Low"]] = None,
        no_response: Optional[bool] = None,
        throughput_bucket: Optional[int] = None,
        partition_key: Union[PartitionKeyType, Unset] = UNSET,
        if_match: Optional[str] = None,
        access_condition: Optional[Mapping[str, str]] = None,
        content_type: Optional[str] = None,
        utf8_decoding_mode: Optional[Literal["Strict", "Lossy"]] = None,
        excluded_locations: Optional[Sequence[str]] = None,
        timeout: Optional[float] = None,
        tracing_options: Optional[Mapping[str, Any]] = None,
        tracing_attributes: Optional[Mapping[str, Any]] = None,
    ) -> CosmosDict:
        """Insert or update the specified item.

        If the item already exists in the container, it is replaced. If the item
        does not already exist, it is inserted.

        :param Mapping[str, Any] body: A dict-like object representing the item to update or insert.
        :keyword str session_token: Token for use with Session consistency.
        :keyword bool session_capturing_disabled: If True, do not send a saved session token or save the one in the
            response. A ``session_token`` you pass works the same either way. None inherits the client setting.
        :keyword dict[str, str] initial_headers: Initial headers to be sent as part of the request.
        :keyword str etag: An ETag value, or the wildcard character (*). Used to check if the resource
            has changed, and act according to the condition specified by the `match_condition` parameter.
        :keyword match_condition: The match condition to use upon the etag.
        :paramtype match_condition: ~azure.core.MatchConditions
        :keyword Literal["High", "Low"] priority: Priority based execution allows users to set a priority for each
            request. Once the user has reached their provisioned throughput, low priority requests are throttled
            before high priority requests start getting throttled. Feature must first be enabled at the account level.
        :keyword bool no_response: Set to ``False`` to return the saved item or ``True`` to skip it.
            If neither the call nor the client specifies a value, this operation omits the saved item.
            The environment variable ``AZURE_COSMOS_CONTENT_RESPONSE_ON_WRITE`` can change this default.
        :keyword int throughput_bucket: The throughput bucket to use for this request.
        :keyword float timeout: Operation deadline in seconds.
            Fractions of a second are allowed: 0.25 is 250 ms.
            Zero means no time is left, so the call raises ``CosmosClientTimeoutError`` without sending a request.
        :keyword Sequence[str] excluded_locations: Excluded locations to be skipped from preferred locations. The locations
            in this list are specified as the names of the azure Cosmos locations like, 'West US', 'East US' and so on.
            If all preferred locations were excluded, primary/hub location will be used.
            This excluded_location will override existing excluded_locations in client level.
        :keyword str content_type: Content-Type request header. ``None`` or an empty string leaves it unset.
        :keyword Literal["Strict", "Lossy"] utf8_decoding_mode: What to do when text in the response isn't valid
            UTF-8. ``"Strict"`` (the default) fails the operation. ``"Lossy"`` replaces each invalid sequence with
            the Unicode replacement character (U+FFFD).
        :raises ValueError: The item has no ``id`` or its ``id`` is an empty string.
        :raises ~azure.cosmos.exceptions.CosmosHttpResponseError: The given item could not be upserted.
        :raises TypeError: The body is not a mapping, or ``retry_write`` (even ``None``) or
            ``availability_strategy`` (even ``None`` or ``False``) was passed.
        :returns: A CosmosDict containing the returned item, or an empty CosmosDict
            when write-response content is suppressed.
        :rtype: ~azure.cosmos.CosmosDict[str, Any]
        """
        kwargs = call_options(
            session_capturing_disabled=session_capturing_disabled,
            if_match=if_match, access_condition=access_condition, content_type=content_type,
            utf8_decoding_mode=utf8_decoding_mode, excluded_locations=excluded_locations, timeout=timeout,
        )
        if partition_key is not UNSET:
            kwargs["partition_key"] = partition_key
        return await self.client_connection.item_client.write_async(
            self, "upsert_item",
            body=body, session_token=session_token, initial_headers=initial_headers, etag=etag,
            match_condition=match_condition, priority=priority, no_response=no_response,
            throughput_bucket=throughput_bucket, **kwargs,
        )

    @validate_operation_keywords(RESULT_HEADERS)
    @distributed_trace_async
    async def replace_item(  # pylint: disable=unused-argument
        self,
        item: Union[str, Mapping[str, Any]],
        body: Mapping[str, Any],
        *,
        session_token: Optional[str] = None,
        session_capturing_disabled: Optional[bool] = None,
        initial_headers: Optional[dict[str, str]] = None,
        etag: Optional[str] = None,
        match_condition: Optional[MatchConditions] = None,
        priority: Optional[Literal["High", "Low"]] = None,
        no_response: Optional[bool] = None,
        throughput_bucket: Optional[int] = None,
        partition_key: Union[PartitionKeyType, Unset] = UNSET,
        if_match: Optional[str] = None,
        access_condition: Optional[Mapping[str, str]] = None,
        content_type: Optional[str] = None,
        utf8_decoding_mode: Optional[Literal["Strict", "Lossy"]] = None,
        excluded_locations: Optional[Sequence[str]] = None,
        timeout: Optional[float] = None,
        tracing_options: Optional[Mapping[str, Any]] = None,
        tracing_attributes: Optional[Mapping[str, Any]] = None,
    ) -> CosmosDict:
        """Replaces the specified item if it exists in the container.

        If the item does not already exist in the container, an exception is raised.

        :param item: Pass the item ID or a dictionary. If the dictionary contains ``_self``, the client uses
            that link and ignores ``id``. Otherwise, ``id`` must be a nonempty string. If both fields are
            missing, the client raises ``KeyError``. If you omit ``partition_key``, the client takes it
            from the replacement body, not the target dictionary.
        :type item: Union[str, dict[str, Any]]
        :param body: A mapping representing the replacement item.
        :type body: Mapping[str, Any]
        :keyword str session_token: Token for use with Session consistency.
        :keyword bool session_capturing_disabled: If True, do not send a saved session token or save the one in the
            response. A ``session_token`` you pass works the same either way. None inherits the client setting.
        :keyword dict[str, str] initial_headers: Initial headers to be sent as part of the request.
        :keyword str etag: An ETag value, or the wildcard character (*). Used to check if the resource
            has changed, and act according to the condition specified by the `match_condition` parameter.
        :keyword match_condition: The match condition to use upon the etag.
        :paramtype match_condition: ~azure.core.MatchConditions
        :keyword Literal["High", "Low"] priority: Priority based execution allows users to set a priority for each
            request. Once the user has reached their provisioned throughput, low priority requests are throttled
            before high priority requests start getting throttled. Feature must first be enabled at the account level.
        :keyword bool no_response: Set to ``False`` to return the saved item or ``True`` to skip it.
            If neither the call nor the client specifies a value, this operation omits the saved item.
            The environment variable ``AZURE_COSMOS_CONTENT_RESPONSE_ON_WRITE`` can change this default.
        :keyword int throughput_bucket: The throughput bucket to use for this request.
        :keyword float timeout: Operation deadline in seconds.
            Fractions of a second are allowed: 0.25 is 250 ms.
            Zero means no time is left, so the call raises ``CosmosClientTimeoutError`` without sending a request.
        :keyword Sequence[str] excluded_locations: Excluded locations to be skipped from preferred locations. The locations
            in this list are specified as the names of the azure Cosmos locations like, 'West US', 'East US' and so on.
            If all preferred locations were excluded, primary/hub location will be used.
            This excluded_location will override existing excluded_locations in client level.
        :keyword str content_type: Content-Type request header. ``None`` or an empty string leaves it unset.
        :keyword Literal["Strict", "Lossy"] utf8_decoding_mode: What to do when text in the response isn't valid
            UTF-8. ``"Strict"`` (the default) fails the operation. ``"Lossy"`` replaces each invalid sequence with
            the Unicode replacement character (U+FFFD).
        :raises ~azure.cosmos.exceptions.CosmosHttpResponseError: The replace operation failed or the item with
            given id does not exist.
        :raises TypeError: The body is not a mapping, or ``retry_write`` (even ``None``) or
            ``availability_strategy`` (even ``None`` or ``False``) was passed.
        :returns: A CosmosDict containing the returned item, or an empty CosmosDict
            when write-response content is suppressed.
        :rtype: ~azure.cosmos.CosmosDict[str, Any]
        """
        kwargs = call_options(
            session_capturing_disabled=session_capturing_disabled,
            if_match=if_match, access_condition=access_condition, content_type=content_type,
            utf8_decoding_mode=utf8_decoding_mode, excluded_locations=excluded_locations, timeout=timeout,
        )
        if partition_key is not UNSET:
            kwargs["partition_key"] = partition_key
        return await self.client_connection.item_client.write_async(
            self, "replace_item",
            item=item, body=body, session_token=session_token, initial_headers=initial_headers, etag=etag,
            match_condition=match_condition, priority=priority, no_response=no_response,
            throughput_bucket=throughput_bucket, **kwargs,
        )

    @validate_operation_keywords(RESULT_HEADERS)
    @distributed_trace_async
    async def patch_item(  # pylint: disable=unused-argument
        self,
        item: Union[str, dict[str, Any]],
        partition_key: PartitionKeyType,
        patch_operations: list[dict[str, Any]],
        *,
        filter_predicate: Optional[str] = None,
        patch_strategy: Optional[Literal["Auto", "ServerSide", "ClientSide"]] = None,
        patch_tracking_id: Optional[Union[str, UUID]] = None,
        session_token: Optional[str] = None,
        session_capturing_disabled: Optional[bool] = None,
        etag: Optional[str] = None,
        match_condition: Optional[MatchConditions] = None,
        priority: Optional[Literal["High", "Low"]] = None,
        no_response: Optional[bool] = None,
        throughput_bucket: Optional[int] = None,
        if_match: Optional[str] = None,
        access_condition: Optional[Mapping[str, str]] = None,
        utf8_decoding_mode: Optional[Literal["Strict", "Lossy"]] = None,
        initial_headers: Optional[dict[str, str]] = None,
        excluded_locations: Optional[Sequence[str]] = None,
        timeout: Optional[float] = None,
        tracing_options: Optional[Mapping[str, Any]] = None,
        tracing_attributes: Optional[Mapping[str, Any]] = None,
    ) -> CosmosDict:
        """ Patches the specified item with the provided operations if it
         exists in the container.

        ``etag`` with ``match_condition`` checks (If-Match) and ``filter_predicate``
        are supported. An If-None-Match condition raises ``TypeError``.
        One ``timeout`` covers the whole operation.

        If the item does not already exist in the container, an exception is raised.

        :param item: Pass the item ID or a dictionary. If the dictionary contains ``_self``, the client uses
            that link and ignores ``id``. Otherwise, ``id`` must be a nonempty string. If both fields are
            missing, the client raises ``KeyError``. Pass the partition key separately.
        :type item: Union[str, dict[str, Any]]
        :param partition_key: Partition key of the item to patch. Pass ``None`` for a JSON null key.
        :type partition_key: ~azure.cosmos.partition_key.PartitionKeyType
        :param patch_operations: The list of patch operations to apply to the item.
        :type patch_operations: list[dict[str, Any]]
        :keyword str filter_predicate: A SQL condition, for example ``"FROM c WHERE c.status = 'active'"``.
            If the item doesn’t match, the service rejects the patch with HTTP 412.
            Pass ``None`` or ``""`` to apply the patch without a SQL condition.
        :keyword str patch_strategy: Where the operations are applied: ``"Auto"``, ``"ServerSide"``, or
            ``"ClientSide"``.
            ``"ServerSide"`` sends all operations to the service in one request. The service accepts at most
            10 operations. If the service may have applied the change but the reply was lost, the SDK resends
            the patch only if every operation is safe to repeat.
            ``"ClientSide"`` reads the item, applies the operations in the SDK, and saves the item only if it
            has not changed since it was read. If it has changed, the SDK reads it again and retries. This costs
            at least one read and one replace, and it cannot be combined with ``filter_predicate``.
            If other writes keep changing the item before the conditional replace succeeds, the SDK stops
            retrying and raises ``CosmosAccessConditionFailedError`` (HTTP 412).
            ``"Auto"`` uses ``"ServerSide"`` when every operation is safe to repeat and there are at most 10 of
            them, and ``"ClientSide"`` otherwise. ``set`` (except appending to an array with ``/-``) and
            ``replace`` are safe to repeat. ``add``, ``remove``, ``incr``, and ``move`` are not, because applying
            them twice gives a different result. Even if every operation is ``set`` or ``replace``, the SDK
            does not consider the patch safe to repeat if one operation targets a parent path such as ``/a``
            and another targets a child such as ``/a/b``. With ``filter_predicate``, ``"Auto"`` fails if it would need
            ``"ClientSide"``.
            If omitted, ``"ServerSide"`` is used when ``filter_predicate`` is set, and ``"Auto"`` otherwise.
        :keyword patch_tracking_id: An ID that stops the same change from being applied twice. It is used
            only when the patch runs client-side, and has no effect when the patch is sent to the service.
            The SDK stores the ID in the item's ``_azsdkPatchTracking`` field and skips the change if the ID
            is already there. The field stays in the item and is returned when you read it. When a client-side
            patch contains operations that are not safe to repeat, the SDK creates an ID if you do not pass one.
            If the call fails, ``getattr(error, "patch_tracking_id", None)`` can return ``None``, for example
            if the call times out before the client returns the ID it generated. If you may need to retry,
            create and save a UUID before the first call and pass it as ``patch_tracking_id``.
            If you exclude the write region, even the first attempt with your own ID can raise
            ``ServiceResponseError`` because the client can't confirm from another region whether an earlier
            attempt was already saved.
            Reuse the ID only for the same change and only while the item retains the tracking entry.
            Without an ID, don't repeat an increment unless you know it wasn't applied.
            Use a new ID for each new change. Reusing an ID can silently skip a different change.
            The item keeps an ID for at least 5 minutes, unless more than 1,024 tracked changes are saved to it
            in that time.
            If you cancel the call, ``asyncio.CancelledError`` does not include ``patch_tracking_id``,
            even if you supplied one. The change may already have been saved. For a client-side retry,
            use the ID you saved before the call.
        :paramtype patch_tracking_id: str or ~uuid.UUID
        :keyword str session_token: Token for use with Session consistency.
        :keyword bool session_capturing_disabled: If True, do not send a saved session token or save the one in the
            response. A ``session_token`` you pass works the same either way. None inherits the client setting.
        :keyword str etag: An ETag value, or the wildcard character (*). Used to check if the resource
            has changed, and act according to the condition specified by the `match_condition` parameter.
        :keyword ~azure.core.MatchConditions match_condition: The match condition to use upon the etag.
        :keyword Literal["High", "Low"] priority: Priority based execution allows users to set a priority for each
            request. Once the user has reached their provisioned throughput, low priority requests are throttled
            before high priority requests start getting throttled. Feature must first be enabled at the account level.
        :keyword bool no_response: Set to ``False`` to return the saved item or ``True`` to skip it.
            If neither the call nor the client specifies a value, this operation returns the updated item.
            The environment variable ``AZURE_COSMOS_CONTENT_RESPONSE_ON_WRITE`` can change this default.
        :keyword int throughput_bucket: The throughput bucket to use for this request.
        :keyword float timeout: Operation deadline in seconds.
            Fractions of a second are allowed: 0.25 is 250 ms.
            Zero means no time is left, so the call raises ``CosmosClientTimeoutError`` without sending a request.
        :keyword Sequence[str] excluded_locations: Excluded locations to be skipped from preferred locations. The locations
            in this list are specified as the names of the azure Cosmos locations like, 'West US', 'East US' and so on.
            If all preferred locations were excluded, primary/hub location will be used.
            This excluded_location will override existing excluded_locations in client level.
        :keyword Literal["Strict", "Lossy"] utf8_decoding_mode: What to do when text in the response isn't valid
            UTF-8. ``"Strict"`` (the default) fails the operation. ``"Lossy"`` replaces each invalid sequence with
            the Unicode replacement character (U+FFFD).
        :keyword dict[str, str] initial_headers: Initial headers to be sent as part of the request.
        :raises ~azure.cosmos.exceptions.CosmosHttpResponseError: The patch operations failed or the item with
            given id does not exist.
        :raises TypeError: ``retry_write`` or ``content_type`` (even ``None``), or ``availability_strategy``
            (even ``None`` or ``False``) was passed, or ``initial_headers`` contains ``Content-Type``, or
            ``patch_tracking_id`` is not a string or UUID.
        :raises ValueError: ``patch_strategy`` or ``patch_tracking_id`` has an invalid value, or
            ``"ClientSide"`` is combined with ``filter_predicate``.
        :returns: A CosmosDict containing the returned item, or an empty CosmosDict when write-response
            content is suppressed. Its ``patch_tracking_id`` property holds the ID used for the change, or
            ``None`` if the patch was sent to the service.
        :rtype: ~azure.cosmos.CosmosDict[str, Any]
        """
        kwargs = call_options(
            session_capturing_disabled=session_capturing_disabled,
            if_match=if_match, access_condition=access_condition,
            utf8_decoding_mode=utf8_decoding_mode, initial_headers=initial_headers,
            excluded_locations=excluded_locations, timeout=timeout,
        )
        return await self.client_connection.item_client.write_async(
            self, "patch_item",
            item=item, partition_key=partition_key, patch_operations=patch_operations,
            patch_strategy=patch_strategy, patch_tracking_id=patch_tracking_id,
            filter_predicate=filter_predicate, session_token=session_token, etag=etag,
            match_condition=match_condition, priority=priority, no_response=no_response,
            throughput_bucket=throughput_bucket, **kwargs,
        )

    @validate_operation_keywords(DELETE_HEADERS)
    @distributed_trace_async
    async def delete_item(  # pylint: disable=unused-argument
        self,
        item: Union[str, Mapping[str, Any]],
        partition_key: PartitionKeyType,
        *,
        session_token: Optional[str] = None,
        session_capturing_disabled: Optional[bool] = None,
        initial_headers: Optional[dict[str, str]] = None,
        etag: Optional[str] = None,
        match_condition: Optional[MatchConditions] = None,
        priority: Optional[Literal["High", "Low"]] = None,
        throughput_bucket: Optional[int] = None,
        if_match: Optional[str] = None,
        access_condition: Optional[Mapping[str, str]] = None,
        content_type: Optional[str] = None,
        utf8_decoding_mode: Optional[Literal["Strict", "Lossy"]] = None,
        excluded_locations: Optional[Sequence[str]] = None,
        timeout: Optional[float] = None,
        tracing_options: Optional[Mapping[str, Any]] = None,
        tracing_attributes: Optional[Mapping[str, Any]] = None,
    ) -> CosmosDict:
        """Delete the specified item from the container.

        If the item does not already exist in the container, an exception is raised.

        :param item: Pass the item ID or a dictionary. If the dictionary contains ``_self``, the client uses
            that link and ignores ``id``. Otherwise, ``id`` must be a nonempty string. If both fields are
            missing, the client raises ``KeyError``. Pass the partition key separately.
        :type item: Union[str, dict[str, Any]]
        :param partition_key: Partition key of the item to delete. Pass ``None`` for a JSON null key.
        :type partition_key: ~azure.cosmos.partition_key.PartitionKeyType
        :keyword str session_token: Token for use with Session consistency.
        :keyword bool session_capturing_disabled: If True, do not send a saved session token or save the one in the
            response. A ``session_token`` you pass works the same either way. None inherits the client setting.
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
        :keyword int throughput_bucket: The throughput bucket to use for this request.
        :keyword float timeout: Operation deadline in seconds.
            Fractions of a second are allowed: 0.25 is 250 ms.
            Zero means no time is left, so the call raises ``CosmosClientTimeoutError`` without sending a request.
        :keyword str content_type: Content-Type request header. ``None`` or an empty string leaves it unset.
        :keyword Literal["Strict", "Lossy"] utf8_decoding_mode: What to do when text in the response isn't valid
            UTF-8. ``"Strict"`` (the default) fails the operation. ``"Lossy"`` replaces each invalid sequence with
            the Unicode replacement character (U+FFFD).
        :raises TypeError: An option is not supported for delete, such as ``retry_write`` (even ``None``)
            or ``availability_strategy`` (even ``None`` or ``False``).
        :raises ~azure.cosmos.exceptions.CosmosHttpResponseError: The item wasn't deleted successfully.
        :raises ~azure.cosmos.exceptions.CosmosResourceNotFoundError: The item does not exist in the container.
        :return: An empty CosmosDict after the item is deleted.
            Call ``get_response_headers()`` on it to read the response headers, such as the request charge.
        :rtype: ~azure.cosmos.CosmosDict[str, Any]
        """
        kwargs = call_options(
            session_capturing_disabled=session_capturing_disabled,
            if_match=if_match, access_condition=access_condition, content_type=content_type,
            utf8_decoding_mode=utf8_decoding_mode, excluded_locations=excluded_locations, timeout=timeout,
        )
        return await self.client_connection.item_client.write_async(
            self, "delete_item",
            item=item, partition_key=partition_key, session_token=session_token,
            initial_headers=initial_headers, etag=etag, match_condition=match_condition, priority=priority,
            throughput_bucket=throughput_bucket, **kwargs,
        )

    @validate_operation_keywords(THROUGHPUT_HEADERS)
    @distributed_trace_async
    async def get_throughput(  # pylint: disable=unused-argument
            self,
            *,
            initial_headers: Optional[dict[str, str]] = None,
            excluded_locations: Optional[Sequence[str]] = None,
            content_type: Optional[str] = None,
            timeout: Optional[float] = None,
            tracing_options: Optional[Mapping[str, Any]] = None,
            tracing_attributes: Optional[Mapping[str, Any]] = None,
    ) -> Optional[ThroughputProperties]:
        """Read the throughput dedicated to this container.

        This method does not return shared database throughput. To read shared
        throughput, call ``database.get_throughput()``. If the container was deleted
        and recreated under the same name, the client can refresh its identity once
        and repeat the lookup.

        If ``get_throughput()`` returns settings, check ``is_replace_pending`` to see
        whether the service is still applying a throughput change.

        :keyword float timeout: Time limit in seconds for the entire lookup, including the
            container read if needed. ``None`` uses the client default. The value must be
            non-negative and less than 2**64. Fractions of a second are allowed: 0.25 is 250 ms.
            Zero means no time is left, so the call raises ``CosmosClientTimeoutError`` without sending a request.
        :keyword dict[str, str] initial_headers: Initial headers to be sent as part of the request.
        :keyword Sequence[str] excluded_locations: Excluded locations to be skipped from preferred locations. The
            locations in this list are specified as the names of the azure Cosmos locations like, 'West US', 'East
            US' and so on. If all preferred locations were excluded, primary/hub location will be used. This
            excluded_location will override existing excluded_locations in client level.
        :keyword str content_type: Content-Type request header. ``None`` leaves it unset.
        :returns: The configured manual or autoscale throughput, or ``None`` if the
            container exists but has no dedicated container throughput.
        :rtype: Optional[~azure.cosmos.ThroughputProperties]
        :raises ~azure.cosmos.exceptions.CosmosResourceNotFoundError: The container does not exist.
        :raises ~azure.cosmos.exceptions.CosmosHttpResponseError: The throughput could not be retrieved.
        :raises TypeError: An unsupported option was supplied or an options dictionary is invalid.
        :raises ValueError: The timeout is invalid.
        """
        kwargs = resource_arguments("get_throughput",
            content_type=content_type,
            initial_headers=initial_headers, excluded_locations=excluded_locations, timeout=timeout,
        )
        return await throughput_operation(self, None, kwargs)

    @validate_operation_keywords(RESULT_HEADERS)
    @distributed_trace_async
    async def begin_replace_throughput(  # pylint: disable=unused-argument
        self,
        throughput: Optional[Union[int, ThroughputProperties]] = None,
        *,
        continuation_token: Optional[str] = None,
        initial_headers: Optional[dict[str, str]] = None,
        excluded_locations: Optional[Sequence[str]] = None,
        content_type: Optional[str] = None,
        timeout: Optional[float] = None,
        tracing_options: Optional[Mapping[str, Any]] = None,
        tracing_attributes: Optional[Mapping[str, Any]] = None,
    ) -> AsyncThroughputPoller:
        """Start a change to dedicated container throughput or resume tracking an earlier change.

        Keep the client open while the poller checks progress every five seconds.
        Use ``await poller.result()`` to get the confirmed throughput. Each call to
        ``wait(timeout=...)`` or ``result(timeout=...)`` has its own time limit.

        :param throughput: An integer for manual RU/s or throughput settings for the current mode.
            Omit this argument when resuming a change.
        :type throughput: Optional[Union[int, ~azure.cosmos.ThroughputProperties]]
        :keyword str continuation_token: The value returned by ``poller.continuation_token()``.
            Use it instead of ``throughput`` to resume polling without submitting another change.
        :keyword float timeout: Time limit in seconds for submission. Each later status read
            gets a fresh time limit. ``None`` uses the client default.
        :keyword dict[str, str] initial_headers: Initial headers to be sent as part of the request.
        :keyword Sequence[str] excluded_locations: Excluded locations to be skipped from preferred locations. The
            locations in this list are specified as the names of the azure Cosmos locations like, 'West US', 'East
            US' and so on. If all preferred locations were excluded, primary/hub location will be used. This
            excluded_location will override existing excluded_locations in client level.
        :keyword str content_type: Content-Type request header. ``None`` leaves it unset.
        :returns: A poller that tracks the change without resubmitting it.
        :rtype: ~azure.cosmos.aio.AsyncThroughputPoller
        :raises ~azure.cosmos.exceptions.CosmosResourceNotFoundError: The container does not exist
            or has no dedicated container throughput to replace.
        :raises ValueError: The token or throughput settings are invalid, or both were supplied.
        :raises TypeError: The throughput type or a request option is unsupported.
        """
        kwargs = resource_arguments("begin_replace_throughput", content_type=content_type,
                                    initial_headers=initial_headers, excluded_locations=excluded_locations, timeout=timeout)
        return await throughput_operation(
            self, throughput, kwargs, replace=True, continuation_token=continuation_token,
        )

    @validate_operation_keywords(DELETE_HEADERS)
    @distributed_trace_async
    @reject_item_conditions()
    async def delete_all_items_by_partition_key(  # pylint: disable=unused-argument
        self,
        partition_key: PartitionKeyType,
        *,
        session_token: Optional[str] = None,
        session_capturing_disabled: Optional[bool] = None,
        throughput_bucket: Optional[int] = None,
        priority: Optional[Literal["High", "Low"]] = None,
        initial_headers: Optional[dict[str, str]] = None,
        excluded_locations: Optional[Sequence[str]] = None,
        timeout: Optional[float] = None,
        tracing_options: Optional[Mapping[str, Any]] = None,
        tracing_attributes: Optional[Mapping[str, Any]] = None,
    ) -> CosmosDict:
        """Start deleting all items that have the given partition key.

        Once deletion starts, the affected items normally stop appearing in reads and queries right away.
        The service removes them in the background. Until removal finishes, some aggregate queries that use the
        index, such as COUNT, can still include them. The original request doesn't delete items created
        afterward. Items with other partition keys are not affected. The account must have the
        delete-by-partition-key feature turned on.

        :param partition_key: The full partition key of the items to delete, with every level of a hierarchical
            key. Pass ``None`` for a JSON null key.
        :type partition_key: ~azure.cosmos.partition_key.PartitionKeyType
        :keyword str session_token: Token for use with Session consistency.
        :keyword bool session_capturing_disabled: If True, do not send a saved session token or save the one in the
            response. A ``session_token`` you pass works the same either way. None inherits the client setting.
        :keyword int throughput_bucket: The throughput bucket to use for this request.
        :keyword Sequence[str] excluded_locations: Regions to skip for this request, such as 'West US'. This list
            replaces the client's excluded regions for this request.
        :keyword Literal["High", "Low"] priority: Priority based execution allows users to set a priority for each
            request. Once the user has reached their provisioned throughput, low priority requests are throttled
            before high priority requests start getting throttled. Feature must first be enabled at the account
            level.
        :keyword dict[str, str] initial_headers: Initial headers to be sent as part of the request.
        :raises TypeError: An option is not supported for this method, such as ``etag``, ``match_condition``,
            ``pre_trigger_include`` or ``no_response``, or a header sets the partition key or partition key
            range, or belongs to an option this method does not accept.
        :raises ValueError: ``partition_key`` is ``NonePartitionKeyValue`` and the container was created without
            a partition key. This SDK does not support such containers.
        :raises ~azure.cosmos.exceptions.CosmosHttpResponseError: The service did not accept the request.
        :return: An empty CosmosDict after the service accepts the request.
            Call ``get_response_headers()`` on it to read the response headers, such as the request charge.
        :rtype: ~azure.cosmos.CosmosDict[str, Any]
        """
        kwargs = call_options(
            session_capturing_disabled=session_capturing_disabled,
            priority=priority, initial_headers=initial_headers, excluded_locations=excluded_locations,
            timeout=timeout,
        )
        return await self.client_connection.item_client.write_async(
            self, "delete_all_items_by_partition_key", partition_key=partition_key,
            session_token=session_token, throughput_bucket=throughput_bucket, **kwargs,
        )

    @validate_operation_keywords(RESULT_HEADERS)
    @distributed_trace_async
    async def execute_item_batch(  # pylint: disable=unused-argument
        self,
        batch_operations: Sequence[Union[Tuple[str, Tuple[Any, ...]], Tuple[str, Tuple[Any, ...], dict[str, Any]]]],
        partition_key: PartitionKeyType,
        *,
        no_response: Optional[bool] = None,
        session_token: Optional[str] = None,
        session_capturing_disabled: Optional[bool] = None,
        priority: Optional[Literal["High", "Low"]] = None,
        throughput_bucket: Optional[int] = None,
        content_type: Optional[str] = None,
        utf8_decoding_mode: Optional[Literal["Strict", "Lossy"]] = None,
        initial_headers: Optional[dict[str, str]] = None,
        excluded_locations: Optional[Sequence[str]] = None,
        timeout: Optional[float] = None,
        tracing_options: Optional[Mapping[str, Any]] = None,
        tracing_attributes: Optional[Mapping[str, Any]] = None,
    ) -> CosmosList:
        """ Executes the transactional batch for the specified partition key.

        :param batch_operations: The batch of operations to be executed.
            Only ``upsert``, ``replace`` and ``delete`` accept ``if_match_etag``. No entry accepts
            ``if_none_match_etag``. Use ``create`` to write an item only if it doesn't already exist.
        :type batch_operations: list[Tuple[Any]]
        :param partition_key: Partition key shared by all operations in the batch. Pass ``None`` for a JSON null key.
        :type partition_key: ~azure.cosmos.partition_key.PartitionKeyType
        :keyword bool no_response: Set to ``True`` to skip write bodies or ``False`` to return them.
            If neither the call nor the client specifies a value, write bodies are skipped.
            The environment variable ``AZURE_COSMOS_CONTENT_RESPONSE_ON_WRITE`` can change this default.
            Each operation's status is always returned. The setting covers the whole batch, including reads: unless
            ``no_response=False`` is set, a successful read may return no item. Pass ``no_response=False``
            when you need the item from a read; this also returns write bodies.
        :keyword str session_token: Token for use with Session consistency.
        :keyword bool session_capturing_disabled: If True, do not send a saved session token or save the one in the
            response. A ``session_token`` you pass works the same either way. None inherits the client setting.
        :keyword Literal["High", "Low"] priority: Priority based execution allows users to set a priority for each
            request. Once the user has reached their provisioned throughput, low priority requests are throttled
            before high priority requests start getting throttled. Feature must first be enabled at the account level.
        :keyword Sequence[str] excluded_locations: Excluded locations to be skipped from preferred locations. The locations
            in this list are specified as the names of the azure Cosmos locations like, 'West US', 'East US' and so on.
            If all preferred locations were excluded, primary/hub location will be used.
            This excluded_location will override existing excluded_locations in client level.
        :keyword int throughput_bucket: The throughput bucket to use for this request.
        :keyword str content_type: Content-Type request header. ``None`` or an empty string leaves it unset.
        :keyword Literal["Strict", "Lossy"] utf8_decoding_mode: What to do when text in the response isn't valid
            UTF-8. ``"Strict"`` (the default) fails the operation. ``"Lossy"`` replaces each invalid sequence with
            the Unicode replacement character (U+FFFD).
        :keyword dict[str, str] initial_headers: Initial headers to be sent as part of the request.
        :raises TypeError: A create, upsert or replace body is not a mapping, or ``retry_write``
            (even ``None``) or ``availability_strategy`` (even ``None`` or ``False``) was passed.
        :raises ValueError: An entry has an unknown operation name or the wrong number of arguments, or it is a
            patch, which batches do not support in this preview.
        :returns: A CosmosList representing the items after the batch operations went through.
        :raises ~azure.cosmos.exceptions.CosmosHttpResponseError: The batch failed to execute.
        :raises ~azure.cosmos.exceptions.CosmosBatchOperationError: A transactional batch operation failed in the batch.
        :raises ~azure.core.exceptions.DecodeError: The service returned a different number of results than
            the number of operations submitted.
        :rtype: ~azure.cosmos.CosmosList[dict[str, Any]]
        """
        kwargs = call_options(
            session_capturing_disabled=session_capturing_disabled,
            content_type=content_type, utf8_decoding_mode=utf8_decoding_mode, initial_headers=initial_headers,
            excluded_locations=excluded_locations, timeout=timeout,
        )
        if session_token is not None:
            kwargs['session_token'] = session_token
        if priority is not None:
            kwargs['priority'] = priority
        if throughput_bucket is not None:
            kwargs["throughput_bucket"] = throughput_bucket
        return await self.client_connection.item_client.write_async(
            self, "execute_item_batch", batch_operations=batch_operations,
            partition_key=partition_key, no_response=no_response, **kwargs,
        )

    @validate_operation_keywords(PAGER_HEADERS)
    @distributed_trace
    def read_feed_ranges(  # pylint: disable=unused-argument
            self,
            *,
            force_refresh: bool = False,
            timeout: Optional[float] = None,
            tracing_options: Optional[Mapping[str, Any]] = None,
            tracing_attributes: Optional[Mapping[str, Any]] = None,
    ) -> CosmosAsyncItemPaged:
        """List the feed ranges of this container, to split query or change-feed work into parts.

        Use ``async for`` on the result; do not await this method. Nothing is read until you start iterating.
        Pass each feed range unchanged as the ``feed_range`` argument of a query or change-feed call.
        Calling ``by_page()`` again on the same result returns the same ranges without another request;
        call this method again to read them again.

        :keyword bool force_refresh: If True, ask the service for an updated partition map. If the refresh
            fails, the client can still return previously saved ranges. The default is False.
        :keyword float timeout: Time limit in seconds, counted from the start of iteration. The default is the
            client's time limit. Must not be negative.
            Fractions of a second are allowed: 0.25 is 250 ms.
            Zero means no time is left, so reading a page raises ``CosmosClientTimeoutError`` without sending a request.
        :returns: An iterable of feed-range dictionaries.
        :rtype: CosmosAsyncItemPaged
        :raises TypeError: ``force_refresh`` is not True or False, or an option is not supported.
        :raises ValueError: ``timeout`` is not valid, or a continuation token is passed to ``by_page``.
        :raises ~azure.cosmos.exceptions.CosmosClientTimeoutError: The time limit ran out.

        .. warning::
          The structure of the dict representation of a feed range may vary, including which keys
          are present. It therefore should only be treated as an opaque value.

        """
        kwargs = call_options(timeout=timeout)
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
        partition, a vector token takes precedence over a simple token. When combining vector tokens, the
        result can include global progress from one token and regional progress from another.

        If you pass a token for a whole range and newer tokens that cover only part of it, the result keeps the
        whole-range token too. A malformed token is ignored if its feed range doesn't overlap the target.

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

    @validate_operation_keywords(RESULT_HEADERS)
    @distributed_trace_async
    async def feed_range_from_partition_key(
        self, partition_key: PartitionKeyType
    ) -> CosmosDict:
        """Get the feed range that holds the given partition key.

        :param partition_key: The partition key. Pass ``None`` for a JSON null key. For a hierarchical key, pass
            only the first levels to get the range that holds all keys starting with those levels.
        :type partition_key: PartitionKeyType
        :returns: The feed range for the partition key.
        :rtype: ~azure.cosmos.CosmosDict

        .. warning::
          The structure of the dict representation of a feed range may vary, including which keys
          are present. It therefore should only be treated as an opaque value.

        """
        _, deadline = budget(self.client_connection, {})
        partition_key_value = await self._set_partition_key(partition_key, deadline=deadline)
        return await feed_ranges.feed_range_from_partition_key(self, partition_key_value, deadline)

    @validate_operation_keywords(RESULT_HEADERS)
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
