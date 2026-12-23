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

"""Interact with databases in the Azure Cosmos DB SQL API service.
"""

from typing import Any, Sequence, Mapping, Optional, Union, overload, Literal, TYPE_CHECKING

import warnings
from azure.core import MatchConditions
from azure.core.tracing.decorator_async import distributed_trace_async
from azure.core.tracing.decorator import distributed_trace

from .._utils import id_from_properties
from .._helpers._resource_conditions import resource_arguments, IF_MATCH, IF_NONE_MATCH
from .._backend._resource_request import resource_options, request_async as resource_request, nested_options, prepare
from .._helpers._resource_paging import resource_pager
from .._helpers._resource_create import create_if_absent_async as create_if_absent, partition_key_paths
from .._helpers._resource_throughput import AsyncThroughputPoller, throughput_operation_async as throughput_operation
from ._cosmos_client_connection_async import CosmosClientConnection
from .._base import _set_throughput_options
from ._container import ContainerProxy
from ..offer import ThroughputProperties
from ..documents import IndexingMode
from ..partition_key import PartitionKey
from .._cosmos_responses import CosmosDict, CosmosAsyncItemPaged
from .._global_secondary_index import GlobalSecondaryIndexDefinition, _normalize_gsi_container_properties
from .._helpers._removed_attributes import (
    REMOVED_DATABASE_ATTRIBUTES,
    DELETE_HEADERS,
    PAGER_HEADERS,
    PROPERTIES_HEADERS,
    RESULT_HEADERS,
    THROUGHPUT_HEADERS,
    missing_attribute,
    validate_operation_keywords,
)


__all__ = ("DatabaseProxy",)


# pylint: disable=protected-access
# pylint: disable=missing-client-constructor-parameter-credential,missing-client-constructor-parameter-kwargs
# pylint: disable=docstring-keyword-should-match-keyword-only

def _get_database_link(database_or_id: Union[str, 'DatabaseProxy', Mapping[str, Any]]) -> str:
    if isinstance(database_or_id, str):
        return "dbs/{}".format(database_or_id)
    if isinstance(database_or_id, DatabaseProxy):
        return database_or_id.database_link
    database_id = id_from_properties(database_or_id, "database")
    return "dbs/{}".format(database_id)


class DatabaseProxy(object):
    """An interface to interact with a specific database.

    This class should not be instantiated directly. Instead use the
    :func:`~azure.cosmos.aio.CosmosClient.get_database_client` method to get an existing
    database, or the :func:`~azure.cosmos.aio.CosmosClient.create_database` method to create
    a new database.

    A database contains one or more containers, each of which can contain items,
    stored procedures, triggers, and user-defined functions.

    :ivar id: The ID (name) of the database.

    An Azure Cosmos DB SQL API database has the following system-generated
    properties. These properties are read-only:

    * `_rid`:   The resource ID.
    * `_ts`:    When the resource was last updated. The value is a timestamp.
    * `_self`:	The unique addressable URI for the resource.
    * `_etag`:	The resource etag required for optimistic concurrency control.
    * `_colls`:	The addressable path of the collections resource.
    * `_users`:	The addressable path of the users resource.
    """

    def __init__(
        self,
        client_connection: CosmosClientConnection,
        id: str,
        properties: Optional[dict[str, Any]] = None
    ) -> None:
        """
        :param client_connection: Client from which this database was retrieved.
        :type client_connection: ~azure.cosmos.aio.CosmosClientConnection
        :param str id: ID (name) of the database.
        """
        self.client_connection = client_connection
        self.id = id
        self.database_link = "dbs/{}".format(self.id)
        self._properties = properties

    def __repr__(self) -> str:
        return "<DatabaseProxy [{}]>".format(self.database_link)[:1024]

    if not TYPE_CHECKING:
        # Hidden from type checkers so they still report misspelled attribute names.
        def __getattr__(self, name):
            raise missing_attribute(self, name, REMOVED_DATABASE_ATTRIBUTES)

    def _get_container_id(self, container_or_id: Union[str, ContainerProxy, Mapping[str, Any]]) -> str:
        if isinstance(container_or_id, str):
            return container_or_id
        if isinstance(container_or_id, ContainerProxy):
            return container_or_id.id
        return str(id_from_properties(container_or_id, "container"))

    def _get_container_link(self, container_or_id: Union[str, ContainerProxy, Mapping[str, Any]]) -> str:
        return "{}/colls/{}".format(self.database_link, self._get_container_id(container_or_id))

    async def _get_properties(self) -> dict[str, Any]:
        if self._properties is None:
            self._properties = await self.read()
        return self._properties

    @validate_operation_keywords(RESULT_HEADERS)
    @distributed_trace_async
    async def read(  # pylint: disable=unused-argument
        self,
        *,
        initial_headers: Optional[dict[str, str]] = None,
        read_consistency_strategy: Optional[str] = None,
        etag: Optional[str] = None,
        match_condition: Optional[MatchConditions] = None,
        if_none_match: Optional[str] = None,
        access_condition: Optional[Mapping[str, str]] = None,
        availability_strategy: Optional[Union[bool, dict[str, Any]]] = None,
        content_type: Optional[str] = None,
        priority: Optional[Literal["High", "Low"]] = None,
        throughput_bucket: Optional[int] = None,
        excluded_locations: Optional[Sequence[str]] = None,
        timeout: Optional[float] = None,
        tracing_options: Optional[Mapping[str, Any]] = None,
        tracing_attributes: Optional[Mapping[str, Any]] = None,
    ) -> CosmosDict:
        """Fetch the database properties and refresh this proxy's stored properties.

        :keyword str read_consistency_strategy: Read strategy override. None inherits the client default.
        :keyword dict[str, str] initial_headers: Initial headers to be sent as part of the request.
        :keyword str etag: Database ETag used with ``match_condition`` for a conditional read.
        :keyword match_condition: Use ``MatchConditions.IfModified`` with ``etag`` to read the
            database properties only if they have changed. If the ETag still matches, the
            result is an empty dict (304 Not Modified).
        :paramtype match_condition: ~azure.core.MatchConditions
        :keyword float timeout: Operation timeout in seconds. Must be a finite number of seconds
            from 0 up to, but not including, 2**64; booleans are not accepted.
            A value below one second, including zero, is raised to one second. ``None`` uses
            the client's default timeout, if one is set.
        :keyword str content_type: Content-Type request header. ``None`` leaves it unset.
        :keyword Literal["High", "Low"] priority: Priority based execution allows users to set a priority for each
            request. Once the user has reached their provisioned throughput, low priority requests are throttled
            before high priority requests start getting throttled. Feature must first be enabled at the account
            level.
        :keyword int throughput_bucket: The throughput bucket to use for this request.
        :keyword Sequence[str] excluded_locations: Excluded locations to be skipped from preferred locations. The
            locations in this list are specified as the names of the azure Cosmos locations like, 'West US', 'East
            US' and so on. If all preferred locations were excluded, primary/hub location will be used. This
            excluded_location will override existing excluded_locations in client level.
        :raises TypeError: An ``If-Match`` condition or an unsupported argument was supplied.
            The client rejects ``If-Match`` before sending the request.
            ``no_response`` and ``max_item_count`` are rejected for any value, because this call reads the
            properties of a single resource.
        :raises ValueError: The operation timeout is not a supported numeric duration.
        :raises ~azure.cosmos.exceptions.CosmosHttpResponseError: If the given database couldn't be retrieved.
        :returns: A dict representing the database properties
        :rtype: ~azure.cosmos.CosmosDict
        """
        kwargs = resource_arguments("read", IF_NONE_MATCH,
            initial_headers=initial_headers, etag=etag, match_condition=match_condition,
            if_none_match=if_none_match, access_condition=access_condition,
            availability_strategy=availability_strategy, content_type=content_type, priority=priority,
            throughput_bucket=throughput_bucket, excluded_locations=excluded_locations, timeout=timeout,
        )
        if read_consistency_strategy is not None:
            kwargs["read_consistency_strategy"] = read_consistency_strategy
        return await self._read(**kwargs)

    async def _read(self, **kwargs):
        database_link = _get_database_link(self)
        request_options = resource_options(kwargs)
        properties = await resource_request(self.client_connection, "read_database", database_link,
                                  None, request_options, kwargs)
        if properties:
            self._properties = properties
        return properties

    @overload
    async def create_container(  # pylint: disable=too-many-locals
        self,
        id: str,
        partition_key: PartitionKey,
        *,
        indexing_policy: Optional[dict[str, Any]] = None,
        default_ttl: Optional[int] = None,
        offer_throughput: Optional[Union[int, ThroughputProperties]] = None,
        unique_key_policy: Optional[dict[str, Any]] = None,
        conflict_resolution_policy: Optional[dict[str, Any]] = None,
        initial_headers: Optional[dict[str, str]] = None,
        computed_properties: Optional[list[dict[str, str]]] = None,
        analytical_storage_ttl: Optional[int] = None,
        vector_embedding_policy: Optional[dict[str, Any]] = None,
        change_feed_policy: Optional[dict[str, Any]] = None,
        full_text_policy: Optional[dict[str, Any]] = None,
        global_secondary_index: Optional[Union[GlobalSecondaryIndexDefinition, dict[str, Any]]] = None,
        return_properties: Literal[False] = False,
        content_type: Optional[str] = None,
        priority: Optional[Literal["High", "Low"]] = None,
        throughput_bucket: Optional[int] = None,
        excluded_locations: Optional[Sequence[str]] = None,
        offer_enable_ru_per_minute_throughput: Optional[bool] = None,
        disable_ru_per_minute_usage: Optional[bool] = None,
        timeout: Optional[float] = None,
        tracing_options: Optional[Mapping[str, Any]] = None,
        tracing_attributes: Optional[Mapping[str, Any]] = None,
    ) -> ContainerProxy:
        """Create a new container with the given ID (name).

        If a container with the given ID already exists, a CosmosResourceExistsError is raised.

        :param str id: ID (name) of container to create.
        :param partition_key: The partition key to use for the container.
        :type partition_key: ~azure.cosmos.PartitionKey
        :keyword dict[str, Any] indexing_policy: The indexing policy to apply to the container.
        :keyword int default_ttl: Default time to live (TTL) for items in the container.
            If unspecified, items do not expire.
        :keyword offer_throughput: The provisioned throughput for this offer.
        :paramtype offer_throughput: Union[int, ~azure.cosmos.ThroughputProperties]
        :keyword dict[str, Any] unique_key_policy: The unique key policy to apply to the container.
        :keyword dict[str, Any] conflict_resolution_policy: The conflict resolution policy to apply to the container.
        :keyword dict[str, str] initial_headers: Initial headers to be sent as part of the request.
        :keyword list[dict[str, str]] computed_properties: Sets The computed properties for this
            container in the Azure Cosmos DB Service. For more Information on how to use computed properties visit
            `here: https://learn.microsoft.com/azure/cosmos-db/nosql/query/computed-properties?tabs=dotnet`
        :keyword int analytical_storage_ttl: Analytical store time to live (TTL) for items in the container.  A value of
            None leaves analytical storage off and a value of -1 turns analytical storage on with no TTL. Please
            note that analytical storage can only be enabled on Synapse Link enabled accounts.
        :keyword dict[str, Any] vector_embedding_policy: The vector embedding policy for the container. Each vector
            embedding possesses a predetermined number of dimensions, is associated with an underlying data type, and
            is generated for a particular distance function. Each vector embedding may also include an optional
            **provisional** ``embeddingSource`` describing how the embedding is generated by the service.
            The source object supports
            ``sourcePaths`` (list of item paths whose values are embedded), ``deploymentName``, ``modelName``,
            ``endpoint`` (embedding service endpoint), and ``authType`` (one of ``ApiKey`` or ``Entra``).
        :keyword dict[str, Any] change_feed_policy: The change feed policy to apply 'retentionDuration' to
            the container.
        :keyword dict[str, Any] full_text_policy: **provisional** The full text policy for the container.
            Used to denote the default language to be used for all full text indexes, or to individually
            assign a language to each full text index path.
        :keyword global_secondary_index: **provisional** The global secondary index
            definition for the container.
            Used to create a global secondary index container derived from a source container
            via a SQL projection query.
        :paramtype global_secondary_index: ~azure.cosmos.GlobalSecondaryIndexDefinition or dict[str, Any]
        :keyword bool return_properties: Specifies whether to return either a ContainerProxy
            or a Tuple of a ContainerProxy and the container properties.
        :raises ~azure.cosmos.exceptions.CosmosHttpResponseError: The container creation failed.
        :returns: A `ContainerProxy` instance representing the new container
        :rtype: ~azure.cosmos.aio.ContainerProxy

        .. admonition:: Example:

            .. literalinclude:: ../samples/examples_async.py
                :start-after: [START create_container]
                :end-before: [END create_container]
                :language: python
                :dedent: 0
                :caption: Create a container with default settings:
                :name: create_container

            .. literalinclude:: ../samples/examples_async.py
                :start-after: [START create_container_with_settings]
                :end-before: [END create_container_with_settings]
                :language: python
                :dedent: 0
                :caption: Create a container with specific settings; in this case, a custom partition key:
                :name: create_container_with_settings
        """
        ...

    @overload
    async def create_container( # pylint: disable=too-many-statements, too-many-locals
        self,
        id: str,
        partition_key: PartitionKey,
        *,
        indexing_policy: Optional[dict[str, Any]] = None,
        default_ttl: Optional[int] = None,
        offer_throughput: Optional[Union[int, ThroughputProperties]] = None,
        unique_key_policy: Optional[dict[str, Any]] = None,
        conflict_resolution_policy: Optional[dict[str, Any]] = None,
        initial_headers: Optional[dict[str, str]] = None,
        computed_properties: Optional[list[dict[str, str]]] = None,
        analytical_storage_ttl: Optional[int] = None,
        vector_embedding_policy: Optional[dict[str, Any]] = None,
        change_feed_policy: Optional[dict[str, Any]] = None,
        full_text_policy: Optional[dict[str, Any]] = None,
        global_secondary_index: Optional[Union[GlobalSecondaryIndexDefinition, dict[str, Any]]] = None,
        return_properties: Literal[True],
        content_type: Optional[str] = None,
        priority: Optional[Literal["High", "Low"]] = None,
        throughput_bucket: Optional[int] = None,
        excluded_locations: Optional[Sequence[str]] = None,
        offer_enable_ru_per_minute_throughput: Optional[bool] = None,
        disable_ru_per_minute_usage: Optional[bool] = None,
        timeout: Optional[float] = None,
        tracing_options: Optional[Mapping[str, Any]] = None,
        tracing_attributes: Optional[Mapping[str, Any]] = None,
    ) -> tuple[ContainerProxy, CosmosDict]:
        """Create a new container with the given ID (name).

        If a container with the given ID already exists, a CosmosResourceExistsError is raised.

        :param str id: ID (name) of container to create.
        :param partition_key: The partition key to use for the container.
        :type partition_key: ~azure.cosmos.PartitionKey
        :keyword dict[str, Any] indexing_policy: The indexing policy to apply to the container.
        :keyword int default_ttl: Default time to live (TTL) for items in the container.
            If unspecified, items do not expire.
        :keyword offer_throughput: The provisioned throughput for this offer.
        :paramtype offer_throughput: Union[int, ~azure.cosmos.ThroughputProperties]
        :keyword dict[str, Any] unique_key_policy: The unique key policy to apply to the container.
        :keyword dict[str, Any] conflict_resolution_policy: The conflict resolution policy to apply to the container.
        :keyword dict[str, str] initial_headers: Initial headers to be sent as part of the request.
        :keyword list[dict[str, str]] computed_properties: Sets The computed properties for this
            container in the Azure Cosmos DB Service. For more Information on how to use computed properties visit
            `here: https://learn.microsoft.com/azure/cosmos-db/nosql/query/computed-properties?tabs=dotnet`
        :keyword int analytical_storage_ttl: Analytical store time to live (TTL) for items in the container.  A value of
            None leaves analytical storage off and a value of -1 turns analytical storage on with no TTL. Please
            note that analytical storage can only be enabled on Synapse Link enabled accounts.
        :keyword dict[str, Any] vector_embedding_policy: The vector embedding policy for the container. Each vector
            embedding possesses a predetermined number of dimensions, is associated with an underlying data type, and
            is generated for a particular distance function. Each vector embedding may also include an optional
            **provisional** ``embeddingSource`` describing how the embedding is generated by the service.
            The source object supports ``sourcePaths``
            (list of item paths whose values are embedded), ``deploymentName``, ``modelName``, ``endpoint``
            (embedding service endpoint), and ``authType`` (one of ``ApiKey`` or ``Entra``).
        :keyword dict[str, Any] change_feed_policy: The change feed policy to apply 'retentionDuration' to
            the container.
        :keyword dict[str, Any] full_text_policy: **provisional** The full text policy for the container.
            Used to denote the default language to be used for all full text indexes, or to individually
            assign a language to each full text index path.
        :keyword global_secondary_index: **provisional** The global secondary index
            definition for the container.
            Used to create a global secondary index container derived from a source container
            via a SQL projection query.
        :paramtype global_secondary_index: ~azure.cosmos.GlobalSecondaryIndexDefinition or dict[str, Any]
        :keyword bool return_properties: Specifies whether to return either a ContainerProxy
            or a Tuple of a ContainerProxy and the container properties.
        :raises ~azure.cosmos.exceptions.CosmosHttpResponseError: The container creation failed.
        :returns: A tuple of the `ContainerProxy` and CosmosDict with the container properties.
        :rtype: tuple[~azure.cosmos.aio.ContainerProxy, ~azure.cosmos.CosmosDict]

        .. admonition:: Example:

            .. literalinclude:: ../samples/examples_async.py
                :start-after: [START create_container]
                :end-before: [END create_container]
                :language: python
                :dedent: 0
                :caption: Create a container with default settings:
                :name: create_container

            .. literalinclude:: ../samples/examples_async.py
                :start-after: [START create_container_with_settings]
                :end-before: [END create_container_with_settings]
                :language: python
                :dedent: 0
                :caption: Create a container with specific settings; in this case, a custom partition key:
                :name: create_container_with_settings
        """
        ...

    @validate_operation_keywords(PROPERTIES_HEADERS)
    @distributed_trace_async
    async def create_container( # pylint: disable=docstring-should-be-keyword, too-many-statements, unused-argument, too-many-locals
        self,
        id: str,
        partition_key: PartitionKey,
        *,
        indexing_policy: Optional[dict[str, Any]] = None,
        default_ttl: Optional[int] = None,
        offer_throughput: Optional[Union[int, ThroughputProperties]] = None,
        unique_key_policy: Optional[dict[str, Any]] = None,
        conflict_resolution_policy: Optional[dict[str, Any]] = None,
        initial_headers: Optional[dict[str, str]] = None,
        computed_properties: Optional[list[dict[str, str]]] = None,
        analytical_storage_ttl: Optional[int] = None,
        vector_embedding_policy: Optional[dict[str, Any]] = None,
        change_feed_policy: Optional[dict[str, Any]] = None,
        full_text_policy: Optional[dict[str, Any]] = None,
        global_secondary_index: Optional[Union[GlobalSecondaryIndexDefinition, dict[str, Any]]] = None,
        return_properties: bool = False,
        content_type: Optional[str] = None,
        priority: Optional[Literal["High", "Low"]] = None,
        throughput_bucket: Optional[int] = None,
        excluded_locations: Optional[Sequence[str]] = None,
        offer_enable_ru_per_minute_throughput: Optional[bool] = None,
        disable_ru_per_minute_usage: Optional[bool] = None,
        timeout: Optional[float] = None,
        tracing_options: Optional[Mapping[str, Any]] = None,
        tracing_attributes: Optional[Mapping[str, Any]] = None,
    ) -> Union[ContainerProxy, tuple[ContainerProxy, CosmosDict]]:
        """Create a new container with the given ID (name).

        If a container with the given ID already exists, a CosmosResourceExistsError is raised.

        :param str id: ID (name) of container to create.
        :param partition_key: The partition key to use for the container.
        :type partition_key: ~azure.cosmos.PartitionKey
        :keyword dict[str, Any] indexing_policy: The indexing policy to apply to the container.
        :keyword int default_ttl: Default time to live (TTL) for items in the container.
            If unspecified, items do not expire.
        :keyword offer_throughput: The provisioned throughput for this offer.
        :paramtype offer_throughput: Union[int, ~azure.cosmos.ThroughputProperties]
        :keyword dict[str, Any] unique_key_policy: The unique key policy to apply to the container.
        :keyword dict[str, Any] conflict_resolution_policy: The conflict resolution policy to apply to the container.
        :keyword dict[str, str] initial_headers: Initial headers to be sent as part of the request.
        :keyword list[dict[str, str]] computed_properties: Sets The computed properties for this
            container in the Azure Cosmos DB Service. For more Information on how to use computed properties visit
            `here: https://learn.microsoft.com/azure/cosmos-db/nosql/query/computed-properties?tabs=dotnet`
        :keyword float timeout: Operation timeout in seconds. Must be a finite number of seconds from 0 up to,
            but not including, 2**64; booleans are not accepted.
            A value below one second, including zero, is raised to one second. ``None`` uses the client's
            default timeout, if one is set. Creation, any read of the global secondary
            index's source container, and any required properties read share the same timeout.
        :keyword str content_type: Content-Type request header. ``None`` leaves it unset.
        :keyword Literal["High", "Low"] priority: Priority based execution allows users to set a priority for each
            request. Once the user has reached their provisioned throughput, low priority requests are throttled
            before high priority requests start getting throttled. Feature must first be enabled at the account
            level.
        :keyword int throughput_bucket: The throughput bucket to use for this request.
        :keyword Sequence[str] excluded_locations: Excluded locations to be skipped from preferred locations. The
            locations in this list are specified as the names of the azure Cosmos locations like, 'West US', 'East
            US' and so on. If all preferred locations were excluded, primary/hub location will be used. This
            excluded_location will override existing excluded_locations in client level.
        :raises TypeError: An obsolete or unsupported setting or an extra positional
            setting was supplied. ``etag``, ``match_condition`` and
            access conditions are not supported, because the service ignores them when it
            creates a container. ``None`` counts as not set. ``no_response``
            is not supported, because container writes always return the container's properties.
            ``max_item_count`` is not supported, because this call returns no pages.
            ``partition_key`` must be a ``PartitionKey`` object, not a string.
        :raises ValueError: The operation timeout is invalid, or ``partition_key`` lists no paths.
        :keyword int analytical_storage_ttl: Analytical store time to live (TTL) for items in the container.  A value of
            None leaves analytical storage off and a value of -1 turns analytical storage on with no TTL. Please
            note that analytical storage can only be enabled on Synapse Link enabled accounts.
        :keyword dict[str, Any] vector_embedding_policy: The vector embedding policy for the container. Each vector
            embedding possesses a predetermined number of dimensions, is associated with an underlying data type, and
            is generated for a particular distance function. Each vector embedding may also include an optional
            **provisional** ``embeddingSource`` describing how the embedding is generated by the service.
            The source object supports ``sourcePaths``
            (list of item paths whose values are embedded), ``deploymentName``, ``modelName``, ``endpoint``
            (embedding service endpoint), and ``authType`` (one of ``ApiKey`` or ``Entra``).
        :keyword dict[str, Any] change_feed_policy: The change feed policy to apply 'retentionDuration' to
            the container.
        :keyword dict[str, Any] full_text_policy: **provisional** The full text policy for the container.
            Used to denote the default language to be used for all full text indexes, or to individually
            assign a language to each full text index path.
        :keyword global_secondary_index: **provisional** The global secondary index
            definition for the container.
            Used to create a global secondary index container derived from a source container
            via a SQL projection query.
        :paramtype global_secondary_index: ~azure.cosmos.GlobalSecondaryIndexDefinition or dict[str, Any]
        :keyword bool return_properties: Specifies whether to return either a ContainerProxy
            or a Tuple of a ContainerProxy and the container properties.
        :raises ~azure.cosmos.exceptions.CosmosHttpResponseError: The container creation failed.
        :returns: A `ContainerProxy` instance representing the new container or a tuple of the ContainerProxy
            and CosmosDict with the container properties.
            A successful empty creation response returns a proxy using the requested ID.
            If properties were requested, an additional read retrieves current properties
            within the remaining timeout. Its failure propagates without repeating creation.
        :rtype: ~azure.cosmos.aio.ContainerProxy or tuple[~azure.cosmos.aio.ContainerProxy, ~azure.cosmos.CosmosDict]

        .. admonition:: Example:

            .. literalinclude:: ../samples/examples_async.py
                :start-after: [START create_container]
                :end-before: [END create_container]
                :language: python
                :dedent: 0
                :caption: Create a container with default settings:
                :name: create_container

            .. literalinclude:: ../samples/examples_async.py
                :start-after: [START create_container_with_settings]
                :end-before: [END create_container_with_settings]
                :language: python
                :dedent: 0
                :caption: Create a container with specific settings; in this case, a custom partition key:
                :name: create_container_with_settings
        """
        kwargs = resource_arguments("create_container",
            offer_enable_ru_per_minute_throughput=offer_enable_ru_per_minute_throughput,
            disable_ru_per_minute_usage=disable_ru_per_minute_usage,
            indexing_policy=indexing_policy, default_ttl=default_ttl, offer_throughput=offer_throughput,
            unique_key_policy=unique_key_policy, conflict_resolution_policy=conflict_resolution_policy,
            initial_headers=initial_headers, computed_properties=computed_properties,
            analytical_storage_ttl=analytical_storage_ttl, vector_embedding_policy=vector_embedding_policy,
            change_feed_policy=change_feed_policy, full_text_policy=full_text_policy,
            global_secondary_index=global_secondary_index, content_type=content_type, priority=priority,
            throughput_bucket=throughput_bucket, excluded_locations=excluded_locations, timeout=timeout,
        )
        return await self._create_container(id, partition_key, return_properties, **kwargs)

    async def _create_container(self, id, partition_key, return_properties, **kwargs):
        partition_key_paths(partition_key)
        indexing_policy = kwargs.pop('indexing_policy', None)
        default_ttl = kwargs.pop('default_ttl', None)
        offer_throughput = kwargs.pop('offer_throughput', None)
        unique_key_policy = kwargs.pop('unique_key_policy', None)
        conflict_resolution_policy = kwargs.pop('conflict_resolution_policy', None)
        analytical_storage_ttl = kwargs.pop('analytical_storage_ttl', None)
        vector_embedding_policy = kwargs.pop('vector_embedding_policy', None)
        computed_properties = kwargs.pop('computed_properties', None)
        change_feed_policy = kwargs.pop('change_feed_policy', None)
        full_text_policy = kwargs.pop('full_text_policy', None)
        global_secondary_index = kwargs.pop('global_secondary_index', None)
        nested = nested_options(self.client_connection, kwargs)
        kwargs["_resource_deadline"] = nested["_resource_deadline"]
        definition: dict[str, Any] = {"id": id, "partitionKey": partition_key}
        if indexing_policy is not None:
            if indexing_policy.get("indexingMode") is IndexingMode.Lazy:
                warnings.warn(
                    "Lazy indexing mode has been deprecated. Mode will be set to consistent indexing by the backend.",
                    DeprecationWarning
                )
            definition["indexingPolicy"] = indexing_policy
        if default_ttl is not None:
            definition["defaultTtl"] = default_ttl
        if unique_key_policy is not None:
            definition["uniqueKeyPolicy"] = unique_key_policy
        if conflict_resolution_policy is not None:
            definition["conflictResolutionPolicy"] = conflict_resolution_policy
        if analytical_storage_ttl is not None:
            definition["analyticalStorageTtl"] = analytical_storage_ttl
        if computed_properties is not None:
            definition["computedProperties"] = computed_properties
        if vector_embedding_policy is not None:
            definition["vectorEmbeddingPolicy"] = vector_embedding_policy
        if change_feed_policy is not None:
            definition["changeFeedPolicy"] = change_feed_policy
        if full_text_policy is not None:
            definition["fullTextPolicy"] = full_text_policy
        request_options = resource_options(kwargs)
        _set_throughput_options(offer=offer_throughput, request_options=request_options)
        if global_secondary_index is not None:
            prepare(self.client_connection, "create_container", self.database_link, definition, request_options, kwargs)
            gsi_dict = await self._resolve_gsi_definition(global_secondary_index, nested)
            definition["globalSecondaryIndexDefinition"] = gsi_dict
            definition["materializedViewDefinition"] = gsi_dict
        data = await resource_request(self.client_connection, "create_container", self.database_link,
                                  definition, request_options, kwargs)
        _normalize_gsi_container_properties(data)
        proxy = ContainerProxy(self.client_connection, self.database_link, data["id"] if data else id,
                               properties=data or None)
        if not return_properties:
            return proxy
        return proxy, data or await proxy._read(**nested)

    @overload
    async def create_container_if_not_exists(  # pylint: disable=too-many-locals
        self,
        id: str,
        partition_key: PartitionKey,
        *,
        indexing_policy: Optional[dict[str, Any]] = None,
        default_ttl: Optional[int] = None,
        offer_throughput: Optional[Union[int, ThroughputProperties]] = None,
        unique_key_policy: Optional[dict[str, Any]] = None,
        conflict_resolution_policy: Optional[dict[str, Any]] = None,
        initial_headers: Optional[dict[str, str]] = None,
        computed_properties: Optional[list[dict[str, str]]] = None,
        analytical_storage_ttl: Optional[int] = None,
        vector_embedding_policy: Optional[dict[str, Any]] = None,
        change_feed_policy: Optional[dict[str, Any]] = None,
        full_text_policy: Optional[dict[str, Any]] = None,
        global_secondary_index: Optional[Union[GlobalSecondaryIndexDefinition, dict[str, Any]]] = None,
        return_properties: Literal[False] = False,
        content_type: Optional[str] = None,
        priority: Optional[Literal["High", "Low"]] = None,
        throughput_bucket: Optional[int] = None,
        excluded_locations: Optional[Sequence[str]] = None,
        offer_enable_ru_per_minute_throughput: Optional[bool] = None,
        disable_ru_per_minute_usage: Optional[bool] = None,
        timeout: Optional[float] = None,
        tracing_options: Optional[Mapping[str, Any]] = None,
        tracing_attributes: Optional[Mapping[str, Any]] = None,
    ) -> ContainerProxy:
        """Create a container if it does not exist already.

        Existing partition key paths must match in order. Other settings and throughput are neither checked nor updated.
        For example, requesting ``orders`` with ``default_ttl=86400`` leaves an
        existing default item lifetime of 3600 seconds unchanged.
        Only ``id`` and ``partition_key`` may be positional. Missing or duplicate
        required arguments raise ``TypeError`` before sending a request.
        ``session_token`` and ``populate_query_metrics`` are rejected, even when ``None``. Passing
        ``retry_write``, even as ``None``, raises ``TypeError`` before the first read. ``no_response`` raises
        ``TypeError`` for any value, because container writes always return the container's properties.
        ``max_item_count`` also raises ``TypeError`` for any value, because this call returns no pages.
        Unsupported options raise ``TypeError`` before the first request.
        A supported ``timeout`` is shared across reads, creation, and any read of the
        global secondary index's source container. For example, a three-second read with ``timeout=10``
        leaves at most seven seconds. A timeout does not undo a creation
        the service has already done.
        If creation conflicts with another caller, read the container using the
        remaining timeout. If that read reports that the container is still
        being created, the SDK reads again; only that response permits up to nine additional reads, with waits of
        100 ms growing to one second within the same timeout. Other read failures
        propagate without another create. Conditions (``etag``, ``match_condition``, or ``If-Match``/``If-None-Match``
        in ``initial_headers``) raise ``TypeError``. The workflow is not atomic.
        A 304 existence read returns empty properties without fetching them again.

        :param str id: ID (name) of container to create.
        :param partition_key: The partition key to use for the container.
        :type partition_key: ~azure.cosmos.PartitionKey
        :keyword dict[str, Any] indexing_policy: The indexing policy to apply to the container.
        :keyword int default_ttl: Default time to live (TTL) for items in the container.
            If unspecified, items do not expire.
        :keyword offer_throughput: The provisioned throughput for this offer.
        :paramtype offer_throughput: Union[int, ~azure.cosmos.ThroughputProperties]
        :keyword dict[str, Any] unique_key_policy: The unique key policy to apply to the container.
        :keyword dict[str, Any] conflict_resolution_policy: The conflict resolution policy to apply to the container.
        :keyword dict[str, str] initial_headers: Initial headers to be sent as part of the request.
        :keyword list[dict[str, str]] computed_properties: Sets The computed properties for this
            container in the Azure Cosmos DB Service. For more Information on how to use computed properties visit
            `here: https://learn.microsoft.com/azure/cosmos-db/nosql/query/computed-properties?tabs=dotnet`
        :keyword float timeout: Time limit in seconds for the whole operation, or None to use the client default.
            Must be finite, non-boolean, not negative, and less than 2**64.
            A value below one second, including zero, is raised to one second.
        :keyword int analytical_storage_ttl: Analytical store time to live (TTL) for items in the container.  A value of
            None leaves analytical storage off and a value of -1 turns analytical storage on with no TTL. Please
            note that analytical storage can only be enabled on Synapse Link enabled accounts.
        :keyword dict[str, Any] vector_embedding_policy: The vector embedding policy for the container.
            Each vector embedding possesses a predetermined number of dimensions, is associated with an underlying
            data type, and is generated for a particular distance function. Each vector embedding may also include an
            optional **provisional** ``embeddingSource`` describing how the embedding is generated by the service.
            The source object supports
            ``sourcePaths`` (list of item paths whose values are embedded), ``deploymentName``, ``modelName``,
            ``endpoint`` (embedding service endpoint), and ``authType`` (one of ``ApiKey`` or ``Entra``).
        :keyword dict[str, Any] change_feed_policy: The change feed policy to apply 'retentionDuration' to
            the container.
        :keyword dict[str, Any] full_text_policy: **provisional** The full text policy for the container.
            Used to denote the default language to be used for all full text indexes, or to individually
            assign a language to each full text index path.
        :keyword global_secondary_index: **provisional** The global secondary index
            definition for the container.
            Used to create a global secondary index container derived from a source container
            via a SQL projection query.
        :paramtype global_secondary_index: ~azure.cosmos.GlobalSecondaryIndexDefinition or dict[str, Any]
        :keyword bool return_properties: Specifies whether to return either a ContainerProxy
            or a tuple of a ContainerProxy and the container properties. If creation returns no properties,
            False needs no extra read; True reads properties with the remaining timeout, without the create condition.
            Those properties describe the later read, not a guaranteed creation-time snapshot.
            A failed properties read propagates without another create attempt.
        :raises TypeError: Required arguments or options are unsupported, or ``partition_key`` isn't a
            ``PartitionKey`` object.
        :raises ValueError: The timeout is invalid, ``partition_key`` lists no paths, or the existing
            container's partition key paths differ.
        :raises ~azure.cosmos.exceptions.CosmosClientTimeoutError: The shared operation timeout expired.
        :raises ~azure.cosmos.exceptions.CosmosHttpResponseError: The container read or creation failed.
        :returns: A `ContainerProxy` instance representing the existing or newly created container.
        :rtype: ~azure.cosmos.aio.ContainerProxy
        """
        ...

    @overload
    async def create_container_if_not_exists(  # pylint: disable=too-many-locals
        self,
        id: str,
        partition_key: PartitionKey,
        *,
        indexing_policy: Optional[dict[str, Any]] = None,
        default_ttl: Optional[int] = None,
        offer_throughput: Optional[Union[int, ThroughputProperties]] = None,
        unique_key_policy: Optional[dict[str, Any]] = None,
        conflict_resolution_policy: Optional[dict[str, Any]] = None,
        initial_headers: Optional[dict[str, str]] = None,
        computed_properties: Optional[list[dict[str, str]]] = None,
        analytical_storage_ttl: Optional[int] = None,
        vector_embedding_policy: Optional[dict[str, Any]] = None,
        change_feed_policy: Optional[dict[str, Any]] = None,
        full_text_policy: Optional[dict[str, Any]] = None,
        global_secondary_index: Optional[Union[GlobalSecondaryIndexDefinition, dict[str, Any]]] = None,
        return_properties: Literal[True],
        content_type: Optional[str] = None,
        priority: Optional[Literal["High", "Low"]] = None,
        throughput_bucket: Optional[int] = None,
        excluded_locations: Optional[Sequence[str]] = None,
        offer_enable_ru_per_minute_throughput: Optional[bool] = None,
        disable_ru_per_minute_usage: Optional[bool] = None,
        timeout: Optional[float] = None,
        tracing_options: Optional[Mapping[str, Any]] = None,
        tracing_attributes: Optional[Mapping[str, Any]] = None,
    ) -> tuple[ContainerProxy, CosmosDict]:
        """Create a container if it does not exist already.

        Existing partition key paths must match in order. Other settings and throughput are neither checked nor updated.
        For example, requesting ``orders`` with ``default_ttl=86400`` leaves an
        existing default item lifetime of 3600 seconds unchanged.
        Only ``id`` and ``partition_key`` may be positional. Missing or duplicate
        required arguments raise ``TypeError`` before sending a request.
        ``session_token`` and ``populate_query_metrics`` are rejected, even when ``None``. Passing
        ``retry_write``, even as ``None``, raises ``TypeError`` before the first read. ``no_response`` raises
        ``TypeError`` for any value, because container writes always return the container's properties.
        ``max_item_count`` also raises ``TypeError`` for any value, because this call returns no pages.
        Unsupported options raise ``TypeError`` before the first request.
        A supported ``timeout`` is shared across reads, creation, and any read of the
        global secondary index's source container. For example, a three-second read with ``timeout=10``
        leaves at most seven seconds. A timeout does not undo a creation
        the service has already done.
        If creation conflicts with another caller, read the container using the
        remaining timeout. If that read reports that the container is still
        being created, the SDK reads again; only that response permits up to nine additional reads, with waits of
        100 ms growing to one second within the same timeout. Other read failures
        propagate without another create. Conditions (``etag``, ``match_condition``, or ``If-Match``/``If-None-Match``
        in ``initial_headers``) raise ``TypeError``. The workflow is not atomic.
        A 304 existence read returns empty properties without fetching them again.

        :param str id: ID (name) of container to create.
        :param partition_key: The partition key to use for the container.
        :type partition_key: ~azure.cosmos.PartitionKey
        :keyword dict[str, Any] indexing_policy: The indexing policy to apply to the container.
        :keyword int default_ttl: Default time to live (TTL) for items in the container.
            If unspecified, items do not expire.
        :keyword offer_throughput: The provisioned throughput for this offer.
        :paramtype offer_throughput: Union[int, ~azure.cosmos.ThroughputProperties]
        :keyword dict[str, Any] unique_key_policy: The unique key policy to apply to the container.
        :keyword dict[str, Any] conflict_resolution_policy: The conflict resolution policy to apply to the container.
        :keyword dict[str, str] initial_headers: Initial headers to be sent as part of the request.
        :keyword list[dict[str, str]] computed_properties: Sets The computed properties for this
            container in the Azure Cosmos DB Service. For more Information on how to use computed properties visit
            `here: https://learn.microsoft.com/azure/cosmos-db/nosql/query/computed-properties?tabs=dotnet`
        :keyword float timeout: Time limit in seconds for the whole operation, or None to use the client default.
            Must be finite, non-boolean, not negative, and less than 2**64.
            A value below one second, including zero, is raised to one second.
        :keyword int analytical_storage_ttl: Analytical store time to live (TTL) for items in the container.  A value of
            None leaves analytical storage off and a value of -1 turns analytical storage on with no TTL. Please
            note that analytical storage can only be enabled on Synapse Link enabled accounts.
        :keyword dict[str, Any] vector_embedding_policy: The vector embedding policy for the container.
            Each vector embedding possesses a predetermined number of dimensions, is associated with an underlying
            data type, and is generated for a particular distance function. Each vector embedding may also include an
            optional **provisional** ``embeddingSource`` describing how the embedding is generated by the service.
            The source object supports
            ``sourcePaths`` (list of item paths whose values are embedded), ``deploymentName``, ``modelName``,
            ``endpoint`` (embedding service endpoint), and ``authType`` (one of ``ApiKey`` or ``Entra``).
        :keyword dict[str, Any] change_feed_policy: The change feed policy to apply 'retentionDuration' to
            the container.
        :keyword dict[str, Any] full_text_policy: **provisional** The full text policy for the container.
            Used to denote the default language to be used for all full text indexes, or to individually
            assign a language to each full text index path.
        :keyword global_secondary_index: **provisional** The global secondary index
            definition for the container.
            Used to create a global secondary index container derived from a source container
            via a SQL projection query.
        :paramtype global_secondary_index: ~azure.cosmos.GlobalSecondaryIndexDefinition or dict[str, Any]
        :keyword bool return_properties: Specifies whether to return either a ContainerProxy
            or a tuple of a ContainerProxy and the container properties. If creation returns no properties,
            False needs no extra read; True reads properties with the remaining timeout, without the create condition.
            Those properties describe the later read, not a guaranteed creation-time snapshot.
            A failed properties read propagates without another create attempt.
        :raises TypeError: Required arguments or options are unsupported, or ``partition_key`` isn't a
            ``PartitionKey`` object.
        :raises ValueError: The timeout is invalid, ``partition_key`` lists no paths, or the existing
            container's partition key paths differ.
        :raises ~azure.cosmos.exceptions.CosmosClientTimeoutError: The shared operation timeout expired.
        :raises ~azure.cosmos.exceptions.CosmosHttpResponseError: The container read or creation failed.
        :returns: A tuple of the `ContainerProxy` and CosmosDict with properties of the existing
            or newly created container.
        :rtype: tuple[~azure.cosmos.aio.ContainerProxy, ~azure.cosmos.CosmosDict]
        """
        ...

    @validate_operation_keywords(PROPERTIES_HEADERS)
    @distributed_trace_async
    async def create_container_if_not_exists( # pylint: disable=docstring-should-be-keyword, unused-argument, too-many-locals
        self,
        id: str,
        partition_key: PartitionKey,
        *,
        indexing_policy: Optional[dict[str, Any]] = None,
        default_ttl: Optional[int] = None,
        offer_throughput: Optional[Union[int, ThroughputProperties]] = None,
        unique_key_policy: Optional[dict[str, Any]] = None,
        conflict_resolution_policy: Optional[dict[str, Any]] = None,
        initial_headers: Optional[dict[str, str]] = None,
        computed_properties: Optional[list[dict[str, str]]] = None,
        analytical_storage_ttl: Optional[int] = None,
        vector_embedding_policy: Optional[dict[str, Any]] = None,
        change_feed_policy: Optional[dict[str, Any]] = None,
        full_text_policy: Optional[dict[str, Any]] = None,
        global_secondary_index: Optional[Union[GlobalSecondaryIndexDefinition, dict[str, Any]]] = None,
        return_properties: bool = False,
        content_type: Optional[str] = None,
        priority: Optional[Literal["High", "Low"]] = None,
        throughput_bucket: Optional[int] = None,
        excluded_locations: Optional[Sequence[str]] = None,
        offer_enable_ru_per_minute_throughput: Optional[bool] = None,
        disable_ru_per_minute_usage: Optional[bool] = None,
        timeout: Optional[float] = None,
        tracing_options: Optional[Mapping[str, Any]] = None,
        tracing_attributes: Optional[Mapping[str, Any]] = None,
    ) -> Union[ContainerProxy, tuple[ContainerProxy, CosmosDict]]:
        """Create a container if it does not exist already.

        Existing partition key paths must match in order. Other settings and throughput are neither checked nor updated.
        For example, requesting ``orders`` with ``default_ttl=86400`` leaves an
        existing default item lifetime of 3600 seconds unchanged.
        Only ``id`` and ``partition_key`` may be positional. Missing or duplicate
        required arguments raise ``TypeError`` before sending a request.
        ``session_token`` and ``populate_query_metrics`` are rejected, even when ``None``. Passing
        ``retry_write``, even as ``None``, raises ``TypeError`` before the first read. ``no_response`` raises
        ``TypeError`` for any value, because container writes always return the container's properties.
        ``max_item_count`` also raises ``TypeError`` for any value, because this call returns no pages.
        Unsupported options raise ``TypeError`` before the first request.
        A supported ``timeout`` is shared across reads, creation, and any read of the
        global secondary index's source container. For example, a three-second read with ``timeout=10``
        leaves at most seven seconds. A timeout does not undo a creation
        the service has already done.
        If creation conflicts with another caller, read the container using the
        remaining timeout. If that read reports that the container is still
        being created, the SDK reads again; only that response permits up to nine additional reads, with waits of
        100 ms growing to one second within the same timeout. Other read failures
        propagate without another create. Conditions (``etag``, ``match_condition``, or ``If-Match``/``If-None-Match``
        in ``initial_headers``) raise ``TypeError``. The workflow is not atomic.
        A 304 existence read returns empty properties without fetching them again.

        :param str id: ID (name) of container to create.
        :param partition_key: The partition key to use for the container.
        :type partition_key: ~azure.cosmos.PartitionKey
        :keyword dict[str, Any] indexing_policy: The indexing policy to apply to the container.
        :keyword int default_ttl: Default time to live (TTL) for items in the container.
            If unspecified, items do not expire.
        :keyword offer_throughput: The provisioned throughput for this offer.
        :paramtype offer_throughput: Union[int, ~azure.cosmos.ThroughputProperties]
        :keyword dict[str, Any] unique_key_policy: The unique key policy to apply to the container.
        :keyword dict[str, Any] conflict_resolution_policy: The conflict resolution policy to apply to the container.
        :keyword dict[str, str] initial_headers: Initial headers to be sent as part of the request.
        :keyword list[dict[str, str]] computed_properties: Sets The computed properties for this
            container in the Azure Cosmos DB Service. For more Information on how to use computed properties visit
            `here: https://learn.microsoft.com/azure/cosmos-db/nosql/query/computed-properties?tabs=dotnet`
        :keyword float timeout: Time limit in seconds for the whole operation, or None to use the client default.
            Must be finite, non-boolean, not negative, and less than 2**64.
            A value below one second, including zero, is raised to one second.
        :keyword int analytical_storage_ttl: Analytical store time to live (TTL) for items in the container.  A value of
            None leaves analytical storage off and a value of -1 turns analytical storage on with no TTL. Please
            note that analytical storage can only be enabled on Synapse Link enabled accounts.
        :keyword dict[str, Any] vector_embedding_policy: The vector embedding policy for the container.
            Each vector embedding possesses a predetermined number of dimensions, is associated with an underlying
            data type, and is generated for a particular distance function. Each vector embedding may also include an
            optional **provisional** ``embeddingSource`` describing how the embedding is generated by the service.
            The source object supports
            ``sourcePaths`` (list of item paths whose values are embedded), ``deploymentName``, ``modelName``,
            ``endpoint`` (embedding service endpoint), and ``authType`` (one of ``ApiKey`` or ``Entra``).
        :keyword dict[str, Any] change_feed_policy: The change feed policy to apply 'retentionDuration' to
            the container.
        :keyword dict[str, Any] full_text_policy: **provisional** The full text policy for the container.
            Used to denote the default language to be used for all full text indexes, or to individually
            assign a language to each full text index path.
        :keyword global_secondary_index: **provisional** The global secondary index
            definition for the container.
            Used to create a global secondary index container derived from a source container
            via a SQL projection query.
        :paramtype global_secondary_index: ~azure.cosmos.GlobalSecondaryIndexDefinition or dict[str, Any]
        :keyword bool return_properties: Specifies whether to return either a ContainerProxy
            or a tuple of a ContainerProxy and the container properties. If creation returns no properties,
            False needs no extra read; True reads properties with the remaining timeout, without the create condition.
            Those properties describe the later read, not a guaranteed creation-time snapshot.
            A failed properties read propagates without another create attempt.
        :keyword str content_type: Content-Type request header. ``None`` leaves it unset.
        :keyword Literal["High", "Low"] priority: Priority based execution allows users to set a priority for each
            request. Once the user has reached their provisioned throughput, low priority requests are throttled
            before high priority requests start getting throttled. Feature must first be enabled at the account
            level.
        :keyword int throughput_bucket: The throughput bucket to use for this request.
        :keyword Sequence[str] excluded_locations: Excluded locations to be skipped from preferred locations. The
            locations in this list are specified as the names of the azure Cosmos locations like, 'West US', 'East
            US' and so on. If all preferred locations were excluded, primary/hub location will be used. This
            excluded_location will override existing excluded_locations in client level.
        :raises TypeError: Required arguments or options are unsupported, or ``partition_key`` isn't a
            ``PartitionKey`` object.
        :raises ValueError: The timeout is invalid, ``partition_key`` lists no paths, or the existing
            container's partition key paths differ.
        :raises ~azure.cosmos.exceptions.CosmosClientTimeoutError: The shared operation timeout expired.
        :raises ~azure.cosmos.exceptions.CosmosHttpResponseError: The container read or creation failed.
        :returns: A `ContainerProxy` for the existing or newly created container, or a tuple of that client
            and a CosmosDict with the container properties.
        :rtype: ~azure.cosmos.aio.ContainerProxy or tuple[~azure.cosmos.aio.ContainerProxy, ~azure.cosmos.CosmosDict]
        """
        kwargs = resource_arguments("create_container_if_not_exists",
            offer_enable_ru_per_minute_throughput=offer_enable_ru_per_minute_throughput,
            disable_ru_per_minute_usage=disable_ru_per_minute_usage,
            initial_headers=initial_headers, content_type=content_type, priority=priority,
            throughput_bucket=throughput_bucket, excluded_locations=excluded_locations, timeout=timeout,
        )
        proxy = self.get_container_client(id)

        def create():
            return self._create_container(
                id=id,
                partition_key=partition_key,
                indexing_policy=indexing_policy,
                default_ttl=default_ttl,
                offer_throughput=offer_throughput,
                unique_key_policy=unique_key_policy,
                conflict_resolution_policy=conflict_resolution_policy,
                analytical_storage_ttl=analytical_storage_ttl,
                computed_properties=computed_properties,
                vector_embedding_policy=vector_embedding_policy,
                change_feed_policy=change_feed_policy,
                full_text_policy=full_text_policy,
                global_secondary_index=global_secondary_index,
                return_properties=return_properties,
                **kwargs
            )

        return await create_if_absent(
            proxy, create, kwargs, return_properties, offer_throughput, partition_key=partition_key
        )

    def get_container_client(self, container: Union[str, ContainerProxy, Mapping[str, Any]]) -> ContainerProxy:
        """Create a local `ContainerProxy` without reading or creating a container.

        This method does not check whether the container exists. The target is
        always in this database. Properties mappings supply only ``id``, which
        is converted to a string; other properties are not cached.
        Call this method without ``await``. To read the container's properties later,
        use ``await container.read()`` on the returned client.

        :param container: The ID (name), properties mapping containing ``id``, or :class:`ContainerProxy`
            instance of the container to get.
        :type container: Union[str, Mapping[str, Any], ~azure.cosmos.aio.ContainerProxy]
        :returns: A new `ContainerProxy` instance representing the container.
        :rtype: ~azure.cosmos.aio.ContainerProxy
        :raises TypeError: If ``container`` is not a string, ContainerProxy, or mapping.
        :raises KeyError: If the properties mapping does not contain ``id``.
        :raises ValueError: If the ID is empty, or is ``None`` in a properties mapping.

        .. admonition:: Example:

            .. literalinclude:: ../samples/examples_async.py
                :start-after: [START get_container]
                :end-before: [END get_container]
                :language: python
                :dedent: 0
                :caption: Get a container client for subsequent operations:
                :name: get_container
        """
        if isinstance(container, str):
            id_value = container
        elif isinstance(container, ContainerProxy):
            id_value = container.id
        else:
            id_value = str(id_from_properties(container, "container", "get_container_client"))
        if id_value == "":
            raise ValueError("get_container_client() needs a container ID; got an empty string.")
        return ContainerProxy(self.client_connection, self.database_link, id_value)

    async def _resolve_gsi_definition(
        self,
        global_secondary_index: Union["GlobalSecondaryIndexDefinition", dict[str, Any]],
        read_options: dict[str, Any],
    ) -> dict[str, Any]:
        """Serialize a GSI definition and populate the source container's resource id (_rid).

        The service resolves the source container by its resource id (``sourceCollectionRid``).
        When the caller only provides the source container id, read the source container to
        obtain its ``_rid`` and populate ``sourceCollectionRid`` on the wire payload.

        :param global_secondary_index: The GSI definition object or raw dict.
        :type global_secondary_index:
            ~azure.cosmos.GlobalSecondaryIndexDefinition or dict[str, Any]
        :param dict read_options: Options for reading the source container.
        :returns: The serialized GSI definition including ``sourceCollectionRid``.
        :rtype: dict[str, Any]
        """
        gsi_dict = (global_secondary_index._to_dict()  # pylint: disable=protected-access
                    if hasattr(global_secondary_index, '_to_dict')
                    else dict(global_secondary_index))
        if not gsi_dict.get("sourceCollectionRid"):
            source_container_id = gsi_dict.get("sourceCollectionId")
            if source_container_id:
                source_properties = await self.get_container_client(source_container_id)._read(**read_options)
                gsi_dict["sourceCollectionRid"] = source_properties["_rid"]
        return gsi_dict

    @validate_operation_keywords(PAGER_HEADERS)
    @distributed_trace
    def list_containers(  # pylint: disable=unused-argument
        self,
        *,
        max_item_count: Optional[int] = None,
        initial_headers: Optional[dict[str, str]] = None,
        read_consistency_strategy: Optional[str] = None,
        utf8_decoding_mode: Optional[Literal["Strict", "Lossy"]] = None,
        continuation: Optional[str] = None,
        timeout_scope: Literal["page", "operation"] = "page",
        priority: Optional[Literal["High", "Low"]] = None,
        throughput_bucket: Optional[int] = None,
        excluded_locations: Optional[Sequence[str]] = None,
        timeout: Optional[float] = None,
        tracing_options: Optional[Mapping[str, Any]] = None,
        tracing_attributes: Optional[Mapping[str, Any]] = None,
    ) -> CosmosAsyncItemPaged:
        """List the containers in the database.

        :keyword str read_consistency_strategy: Read strategy override. None inherits the client default.
        :keyword Literal["Strict", "Lossy"] utf8_decoding_mode: Reject invalid UTF-8 (Strict) or replace invalid
            bytes (Lossy). None inherits the client setting.
        :keyword int max_item_count: Maximum number of containers requested per page, not a total result limit.
        :keyword float timeout: Time limit in seconds for each page fetch by default, not for reading
            the whole iterator. Must be a finite number of seconds from 0 up to, but not including, 2**64;
            booleans are not accepted. A value below one second, including zero, is raised to one second.
            ``None`` uses the client's default timeout, if one is set.
        :keyword dict[str, str] initial_headers: Initial headers to be sent as part of the request.
        :keyword str continuation: A continuation token saved from an earlier page of the same listing or query.
            Results resume after that page.
        :keyword Literal["page", "operation"] timeout_scope: ``"page"`` (the default) applies ``timeout`` to each
            page fetch. ``"operation"`` applies it to the whole listing.
        :keyword Literal["High", "Low"] priority: Priority based execution allows users to set a priority for each
            request. Once the user has reached their provisioned throughput, low priority requests are throttled
            before high priority requests start getting throttled. Feature must first be enabled at the account
            level.
        :keyword int throughput_bucket: The throughput bucket to use for this request.
        :keyword Sequence[str] excluded_locations: Excluded locations to be skipped from preferred locations. The
            locations in this list are specified as the names of the azure Cosmos locations like, 'West US', 'East
            US' and so on. If all preferred locations were excluded, primary/hub location will be used. This
            excluded_location will override existing excluded_locations in client level.
        :returns: An AsyncItemPaged of container properties (dicts).
        :rtype: CosmosAsyncItemPaged

        Use ``async for`` to consume this iterator; do not await this method.
        All settings are keyword-only. Passing ``session_token``, ``populate_query_metrics``,
        ``no_response``, ``content_type`` or ``availability_strategy`` raises ``TypeError``
        when this method is called, even if the value is ``None`` or ``False``.
        When constructing the pager, a page size or timeout of the wrong type raises
        ``TypeError`` and one out of range raises ``ValueError``. Page size must be
        ``None``, ``-1``, or a positive integer up to ``2147483647``; booleans are not accepted.
        Unknown and other unsupported options also raise ``TypeError`` when constructing
        the pager, before any request is sent.

        Each page iterator owns its continuation token; other operations cannot
        overwrite it. A final empty page clears it. Empty service pages share the
        current page-fetch deadline. Cancellation waits for page work to stop.
        After a failed or cancelled fetch, resume a new pager from the last fully
        processed page's continuation token.

        .. admonition:: Example:

            .. literalinclude:: ../samples/examples_async.py
                :start-after: [START list_containers]
                :end-before: [END list_containers]
                :language: python
                :dedent: 0
                :caption: List all containers in the database:
                :name: list_containers
        """
        kwargs = resource_arguments("list_containers",
            utf8_decoding_mode=utf8_decoding_mode,
            initial_headers=initial_headers, continuation=continuation,
            timeout_scope=timeout_scope, priority=priority, throughput_bucket=throughput_bucket,
            excluded_locations=excluded_locations, timeout=timeout, tracing_options=tracing_options,
            tracing_attributes=tracing_attributes,
        )
        if read_consistency_strategy is not None:
            kwargs['read_consistency_strategy'] = read_consistency_strategy
        if max_item_count is not None:
            kwargs["max_item_count"] = max_item_count
        return resource_pager(self.client_connection, "list_containers", self.database_link,
                              None, kwargs, asynchronous=True)

    @validate_operation_keywords(PAGER_HEADERS)
    @distributed_trace
    def query_containers(  # pylint: disable=unused-argument
        self,
        query: Optional[Union[str, dict[str, Any]]],
        *,
        parameters: Optional[Union[list[dict[str, Any]], tuple[dict[str, Any], ...]]] = None,
        max_item_count: Optional[int] = None,
        initial_headers: Optional[dict[str, str]] = None,
        read_consistency_strategy: Optional[str] = None,
        continuation: Optional[str] = None,
        timeout_scope: Literal["page", "operation"] = "page",
        priority: Optional[Literal["High", "Low"]] = None,
        throughput_bucket: Optional[int] = None,
        excluded_locations: Optional[Sequence[str]] = None,
        timeout: Optional[float] = None,
        tracing_options: Optional[Mapping[str, Any]] = None,
        tracing_attributes: Optional[Mapping[str, Any]] = None,
    ) -> CosmosAsyncItemPaged:
        """Query container properties in the current database, not the items inside them.

        ``SELECT * FROM c`` returns container property dictionaries.
        ``SELECT VALUE c.id FROM c`` returns ID strings such as ``"orders"``.

        :keyword str read_consistency_strategy: Read strategy override. None inherits the client default.
        :param query: SQL text or a dictionary containing query text and optional parameters.
            Explicit ``None`` without parameters lists every container. ``None`` with
            parameters (even ``[]``) raises ``ValueError``.
        :type query: Union[str, dict[str, Any], None]
        :keyword parameters: Optional query parameters, each with ``name`` and ``value`` keys.
        :paramtype parameters: Union[list[dict[str, Any]], tuple[dict[str, Any], ...]]
        :keyword int max_item_count: Maximum number of containers requested per page, not a total result limit.
        :keyword float timeout: Time limit in seconds for each page fetch by default. Must be a
            finite number of seconds from 0 up to, but not including, 2**64; booleans are not
            accepted. A value below one second, including zero, is raised to one second.
            ``None`` uses the client's default timeout, if one is set.
        :keyword dict[str, str] initial_headers: Initial headers to be sent as part of the request.
        :keyword str continuation: A continuation token saved from an earlier page of the same listing or query.
            Results resume after that page.
        :keyword Literal["page", "operation"] timeout_scope: ``"page"`` (the default) applies ``timeout`` to each
            page fetch. ``"operation"`` applies it to the whole listing.
        :keyword Literal["High", "Low"] priority: Priority based execution allows users to set a priority for each
            request. Once the user has reached their provisioned throughput, low priority requests are throttled
            before high priority requests start getting throttled. Feature must first be enabled at the account
            level.
        :keyword int throughput_bucket: The throughput bucket to use for this request.
        :keyword Sequence[str] excluded_locations: Excluded locations to be skipped from preferred locations. The
            locations in this list are specified as the names of the azure Cosmos locations like, 'West US', 'East
            US' and so on. If all preferred locations were excluded, primary/hub location will be used. This
            excluded_location will override existing excluded_locations in client level.
        :returns: An asynchronous paged iterable of values selected by the query, including dictionaries or scalars.
        :rtype: CosmosAsyncItemPaged

        ``query`` is required; all other settings are keyword-only. Use ``list_containers()`` for an unfiltered
        list. ``session_token``, ``populate_query_metrics``, ``no_response``, and ``content_type`` raise
        ``TypeError`` when this method is called, including explicit ``None`` or ``False``. Passing
        ``availability_strategy`` or ``connection_timeout``, even as ``None`` or ``False``, raises
        ``TypeError``.

        The query, parameters, and settings are copied when the method is called, as for
        ``query_databases``. For example, changing a parameter from ``"orders"`` to
        ``"receipts"`` after the call still queries ``"orders"``. At construction, empty query text, malformed
        parameters, invalid page sizes, and invalid timeouts raise ``ValueError``;
        Page size must be ``None``,
        ``-1``, or a positive integer up to ``2147483647``; booleans are not accepted.
        Requests still begin only when the results are consumed. Each page iterator owns
        its continuation token; other operations cannot overwrite it. A final empty page
        clears the token. Cancellation waits for page work to stop. After a failed or
        cancelled fetch, resume a new pager from the last fully processed page's
        continuation token.
        """
        kwargs = resource_arguments("query_containers",
            initial_headers=initial_headers, continuation=continuation, timeout_scope=timeout_scope,
            priority=priority, throughput_bucket=throughput_bucket, excluded_locations=excluded_locations,
            timeout=timeout, tracing_options=tracing_options, tracing_attributes=tracing_attributes,
        )
        if read_consistency_strategy is not None:
            kwargs['read_consistency_strategy'] = read_consistency_strategy
        if max_item_count is not None:
            kwargs["max_item_count"] = max_item_count
        return resource_pager(self.client_connection, "query_containers", self.database_link,
                              query, kwargs, asynchronous=True, parameters=parameters)

    @overload
    async def replace_container(
        self,
        container: Union[str, ContainerProxy, Mapping[str, Any]],
        partition_key: Union[PartitionKey, dict[str, Any]],
        *,
        indexing_policy: Optional[dict[str, Any]] = None,
        default_ttl: Optional[int] = None,
        conflict_resolution_policy: Optional[dict[str, Any]] = None,
        initial_headers: Optional[dict[str, str]] = None,
        analytical_storage_ttl: Optional[int] = None,
        computed_properties: Optional[list[dict[str, str]]] = None,
        full_text_policy: Optional[dict[str, Any]] = None,
        global_secondary_index: Optional[Union[GlobalSecondaryIndexDefinition, dict[str, Any]]] = None,
        return_properties: Literal[False] = False,
        vector_embedding_policy: Optional[dict[str, Any]] = None,
        etag: Optional[str] = None,
        match_condition: Optional[MatchConditions] = None,
        if_match: Optional[str] = None,
        access_condition: Optional[Mapping[str, str]] = None,
        content_type: Optional[str] = None,
        priority: Optional[Literal["High", "Low"]] = None,
        throughput_bucket: Optional[int] = None,
        excluded_locations: Optional[Sequence[str]] = None,
        timeout: Optional[float] = None,
        tracing_options: Optional[Mapping[str, Any]] = None,
        tracing_attributes: Optional[Mapping[str, Any]] = None,
    ) -> ContainerProxy:
        """Reset the properties of the container.

        Property changes are persisted immediately. Any properties not specified
        will be reset to their default values.

        :param container: The ID (name), dict representing the properties or
            :class:`ContainerProxy` instance of the container to be replaced.
        :type container: Union[str, dict[str, Any], ~azure.cosmos.aio.ContainerProxy]
        :param partition_key: The container's existing partition key. Pass a ``PartitionKey`` object, or the
            ``partitionKey`` dictionary from the container's properties.
        :type partition_key: ~azure.cosmos.PartitionKey or dict[str, Any]
        :keyword dict[str, Any] indexing_policy: The indexing policy to apply to the container.
        :keyword int default_ttl: Default time to live (TTL) for items in the container.
            If unspecified, items do not expire.
        :keyword dict[str, Any] conflict_resolution_policy: The conflict resolution policy to apply to the container.
        :keyword dict[str, str] initial_headers: Initial headers to be sent as part of the request.
        :keyword int analytical_storage_ttl: Analytical store time to live (TTL) for items in the container.  A value of
            None leaves analytical storage off and a value of -1 turns analytical storage on with no TTL.  Please
            note that analytical storage can only be enabled on Synapse Link enabled accounts.
        :keyword list[dict[str, str]] computed_properties: Sets The computed properties for this
            container in the Azure Cosmos DB Service. For more Information on how to use computed properties visit
            `here: https://learn.microsoft.com/azure/cosmos-db/nosql/query/computed-properties?tabs=dotnet`
        :keyword dict[str, Any] full_text_policy: **provisional** The full text policy for the container.
            Used to denote the default language to be used for all full text indexes, or to individually
            assign a language to each full text index path.
        :keyword global_secondary_index: **provisional** The global secondary index
            definition for the container.
            Used to create a global secondary index container derived from a source container
            via a SQL projection query.
        :paramtype global_secondary_index: ~azure.cosmos.GlobalSecondaryIndexDefinition or dict[str, Any]
        :keyword bool return_properties: Specifies whether to return either a ContainerProxy
            or a Tuple of a ContainerProxy and the container properties.
        :returns: A `ContainerProxy` instance representing the new container.
        :raises ~azure.cosmos.exceptions.CosmosHttpResponseError: Raised if the container couldn't be replaced.
            This includes if the container with given id does not exist.
        :raises TypeError: An argument is unsupported or has the wrong type. For example, ``partition_key``
            isn't a ``PartitionKey`` object or a dictionary.
        :raises ValueError: The timeout or ETag condition is invalid, or ``partition_key`` lists no paths.
        :rtype: ~azure.cosmos.aio.ContainerProxy
        .. admonition:: Example:

            .. literalinclude:: ../samples/examples_async.py
                :start-after: [START reset_container_properties]
                :end-before: [END reset_container_properties]
                :language: python
                :dedent: 0
                :caption: Reset the TTL property on a container, and display the updated properties:
                :name: reset_container_properties
        """
        ...

    @overload
    async def replace_container( # pylint:disable=docstring-missing-param
        self,
        container: Union[str, ContainerProxy, Mapping[str, Any]],
        partition_key: Union[PartitionKey, dict[str, Any]],
        *,
        indexing_policy: Optional[dict[str, Any]] = None,
        default_ttl: Optional[int] = None,
        conflict_resolution_policy: Optional[dict[str, Any]] = None,
        initial_headers: Optional[dict[str, str]] = None,
        analytical_storage_ttl: Optional[int] = None,
        computed_properties: Optional[list[dict[str, str]]] = None,
        full_text_policy: Optional[dict[str, Any]] = None,
        global_secondary_index: Optional[Union[GlobalSecondaryIndexDefinition, dict[str, Any]]] = None,
        return_properties: Literal[True],
        vector_embedding_policy: Optional[dict[str, Any]] = None,
        etag: Optional[str] = None,
        match_condition: Optional[MatchConditions] = None,
        if_match: Optional[str] = None,
        access_condition: Optional[Mapping[str, str]] = None,
        content_type: Optional[str] = None,
        priority: Optional[Literal["High", "Low"]] = None,
        throughput_bucket: Optional[int] = None,
        excluded_locations: Optional[Sequence[str]] = None,
        timeout: Optional[float] = None,
        tracing_options: Optional[Mapping[str, Any]] = None,
        tracing_attributes: Optional[Mapping[str, Any]] = None,
    ) -> tuple[ContainerProxy, CosmosDict]:
        """Reset the properties of the container.

        Property changes are persisted immediately. Any properties not specified
        will be reset to their default values.

        :param container: The ID (name), dict representing the properties or
            :class:`ContainerProxy` instance of the container to be replaced.
        :type container: Union[str, dict[str, Any], ~azure.cosmos.aio.ContainerProxy]
        :param partition_key: The container's existing partition key. Pass a ``PartitionKey`` object, or the
            ``partitionKey`` dictionary from the container's properties.
        :type partition_key: ~azure.cosmos.PartitionKey or dict[str, Any]
        :keyword dict[str, Any] indexing_policy: The indexing policy to apply to the container.
        :keyword int default_ttl: Default time to live (TTL) for items in the container.
            If unspecified, items do not expire.
        :keyword dict[str, Any] conflict_resolution_policy: The conflict resolution policy to apply to the container.
        :keyword dict[str, str] initial_headers: Initial headers to be sent as part of the request.
        :keyword int analytical_storage_ttl: Analytical store time to live (TTL) for items in the container.  A value of
            None leaves analytical storage off and a value of -1 turns analytical storage on with no TTL.  Please
            note that analytical storage can only be enabled on Synapse Link enabled accounts.
        :keyword list[dict[str, str]] computed_properties: Sets The computed properties for this
            container in the Azure Cosmos DB Service. For more Information on how to use computed properties visit
            `here: https://learn.microsoft.com/azure/cosmos-db/nosql/query/computed-properties?tabs=dotnet`
        :keyword dict[str, Any] full_text_policy: **provisional** The full text policy for the container.
            Used to denote the default language to be used for all full text indexes, or to individually
            assign a language to each full text index path.
        :keyword global_secondary_index: **provisional** The global secondary index
            definition for the container.
            Used to create a global secondary index container derived from a source container
            via a SQL projection query.
        :paramtype global_secondary_index: ~azure.cosmos.GlobalSecondaryIndexDefinition or dict[str, Any]
        :keyword bool return_properties: Specifies whether to return either a ContainerProxy
            or a Tuple of a ContainerProxy and the container properties.
        :returns: A tuple of the `ContainerProxy` and CosmosDict with the container properties.
        :raises ~azure.cosmos.exceptions.CosmosHttpResponseError: Raised if the container couldn't be replaced.
            This includes if the container with given id does not exist.
        :raises TypeError: An argument is unsupported or has the wrong type. For example, ``partition_key``
            isn't a ``PartitionKey`` object or a dictionary.
        :raises ValueError: The timeout or ETag condition is invalid, or ``partition_key`` lists no paths.
        :rtype: tuple[~azure.cosmos.aio.ContainerProxy, ~azure.cosmos.CosmosDict]

        .. admonition:: Example:

            .. literalinclude:: ../samples/examples_async.py
                :start-after: [START reset_container_properties]
                :end-before: [END reset_container_properties]
                :language: python
                :dedent: 0
                :caption: Reset the TTL property on a container, and display the updated properties:
                :name: reset_container_properties
        """
        ...

    @validate_operation_keywords(PROPERTIES_HEADERS)
    @distributed_trace_async
    async def replace_container( # pylint: disable=docstring-should-be-keyword, unused-argument, too-many-locals
        self,
        container: Union[str, ContainerProxy, Mapping[str, Any]],
        partition_key: Union[PartitionKey, dict[str, Any]],
        *,
        indexing_policy: Optional[dict[str, Any]] = None,
        default_ttl: Optional[int] = None,
        conflict_resolution_policy: Optional[dict[str, Any]] = None,
        initial_headers: Optional[dict[str, str]] = None,
        analytical_storage_ttl: Optional[int] = None,
        computed_properties: Optional[list[dict[str, str]]] = None,
        full_text_policy: Optional[dict[str, Any]] = None,
        global_secondary_index: Optional[Union[GlobalSecondaryIndexDefinition, dict[str, Any]]] = None,
        return_properties: bool = False,
        vector_embedding_policy: Optional[dict[str, Any]] = None,
        etag: Optional[str] = None,
        match_condition: Optional[MatchConditions] = None,
        if_match: Optional[str] = None,
        access_condition: Optional[Mapping[str, str]] = None,
        content_type: Optional[str] = None,
        priority: Optional[Literal["High", "Low"]] = None,
        throughput_bucket: Optional[int] = None,
        excluded_locations: Optional[Sequence[str]] = None,
        timeout: Optional[float] = None,
        tracing_options: Optional[Mapping[str, Any]] = None,
        tracing_attributes: Optional[Mapping[str, Any]] = None,
    ) -> Union[ContainerProxy, tuple[ContainerProxy, CosmosDict]]:
        """Reset the properties of the container.

        Property changes are persisted immediately. Any properties not specified
        will be reset to their default values.

        Only ``container`` and ``partition_key`` may be positional. Missing or duplicate
        required arguments raise ``TypeError``. ``session_token`` and ``populate_query_metrics``
        are rejected even when set to ``None`` or ``False``.
        Conditional ``etag`` and ``match_condition`` settings remain supported.
        ``no_response`` raises ``TypeError``, because container writes always return
        the container's properties. ``max_item_count`` raises ``TypeError``, because this
        call returns no pages. Other unsupported options raise ``TypeError``.

        :param container: The ID (name), dict representing the properties or
            :class:`ContainerProxy` instance of the container to be replaced.
        :type container: Union[str, dict[str, Any], ~azure.cosmos.aio.ContainerProxy]
        :param partition_key: The container's existing partition key. Pass a ``PartitionKey`` object, or the
            ``partitionKey`` dictionary from the container's properties.
        :type partition_key: ~azure.cosmos.PartitionKey or dict[str, Any]
        :keyword dict[str, Any] indexing_policy: The indexing policy to apply to the container.
        :keyword int default_ttl: Default time to live (TTL) for items in the container.
            If unspecified, items do not expire.
        :keyword dict[str, Any] conflict_resolution_policy: The conflict resolution policy to apply to the container.
        :keyword dict[str, str] initial_headers: Initial headers to be sent as part of the request.
        :keyword int analytical_storage_ttl: Analytical store time to live (TTL) for items in the container.  A value of
            None leaves analytical storage off and a value of -1 turns analytical storage on with no TTL.  Please
            note that analytical storage can only be enabled on Synapse Link enabled accounts.
        :keyword list[dict[str, str]] computed_properties: Sets The computed properties for this
            container in the Azure Cosmos DB Service. For more Information on how to use computed properties visit
            `here: https://learn.microsoft.com/azure/cosmos-db/nosql/query/computed-properties?tabs=dotnet`
        :keyword float timeout: Time limit for the replacement, including a source container lookup
            if ``global_secondary_index`` needs one. Must be a finite number of seconds from 0 up to, but not
            including, 2**64; booleans are not accepted.
            A value below one second, including zero, is raised to one second.
            ``None`` uses the client's default timeout, if one is set.
        :keyword dict[str, Any] full_text_policy: **provisional** The full text policy for the container.
            Used to denote the default language to be used for all full text indexes, or to individually
            assign a language to each full text index path.
        :keyword global_secondary_index: **provisional** The global secondary index
            definition for the container.
            Used to create a global secondary index container derived from a source container
            via a SQL projection query.
        :paramtype global_secondary_index: ~azure.cosmos.GlobalSecondaryIndexDefinition or dict[str, Any]
        :keyword bool return_properties: Specifies whether to return either a ContainerProxy
            or a Tuple of a ContainerProxy and the container properties.
        :keyword dict[str, Any] vector_embedding_policy: The vector embedding policy for the container. Each vector
            embedding possesses a predetermined number of dimensions, is associated with an underlying data type, and
            is generated for a particular distance function. Each vector embedding may also include an optional
            **provisional** ``embeddingSource`` describing how the embedding is generated by the service.
            The source object supports ``sourcePaths``
            (list of item paths whose values are embedded), ``deploymentName``, ``modelName``, ``endpoint``
            (embedding service endpoint), and ``authType`` (one of ``ApiKey`` or ``Entra``).
        :keyword str etag: The container's ETag, used with ``match_condition``.
        :keyword ~azure.core.MatchConditions match_condition: Use ``IfNotModified`` with ``etag`` to replace the
            container only if it still has that ETag. Otherwise the service returns HTTP 412.
        :keyword str content_type: Content-Type request header. ``None`` leaves it unset.
        :keyword Literal["High", "Low"] priority: Priority based execution allows users to set a priority for each
            request. Once the user has reached their provisioned throughput, low priority requests are throttled
            before high priority requests start getting throttled. Feature must first be enabled at the account
            level.
        :keyword int throughput_bucket: The throughput bucket to use for this request.
        :keyword Sequence[str] excluded_locations: Excluded locations to be skipped from preferred locations. The
            locations in this list are specified as the names of the azure Cosmos locations like, 'West US', 'East
            US' and so on. If all preferred locations were excluded, primary/hub location will be used. This
            excluded_location will override existing excluded_locations in client level.
        :returns: A `ContainerProxy` instance representing the new container or a tuple of the ContainerProxy
            and CosmosDict with the container properties.
        :raises ~azure.cosmos.exceptions.CosmosHttpResponseError: Raised if the container couldn't be replaced.
            This includes if the container with given id does not exist.
        :raises TypeError: An argument is unsupported or has the wrong type. For example, ``partition_key``
            isn't a ``PartitionKey`` object or a dictionary.
        :raises ValueError: The timeout or ETag condition is invalid, or ``partition_key`` lists no paths.
        :rtype: ~azure.cosmos.aio.ContainerProxy or tuple[~azure.cosmos.aio.ContainerProxy, ~azure.cosmos.CosmosDict]

        .. admonition:: Example:

            .. literalinclude:: ../samples/examples_async.py
                :start-after: [START reset_container_properties]
                :end-before: [END reset_container_properties]
                :language: python
                :dedent: 0
                :caption: Reset the TTL property on a container, and display the updated properties:
                :name: reset_container_properties
        """
        kwargs = resource_arguments("replace_container", IF_MATCH,
            indexing_policy=indexing_policy, default_ttl=default_ttl,
            conflict_resolution_policy=conflict_resolution_policy, initial_headers=initial_headers,
            analytical_storage_ttl=analytical_storage_ttl, computed_properties=computed_properties,
            full_text_policy=full_text_policy, global_secondary_index=global_secondary_index,
            vector_embedding_policy=vector_embedding_policy, etag=etag, match_condition=match_condition,
            if_match=if_match, access_condition=access_condition, content_type=content_type, priority=priority,
            throughput_bucket=throughput_bucket, excluded_locations=excluded_locations, timeout=timeout,
        )
        partition_key_paths(partition_key)
        indexing_policy = kwargs.pop('indexing_policy', None)
        default_ttl = kwargs.pop('default_ttl', None)
        conflict_resolution_policy = kwargs.pop('conflict_resolution_policy', None)
        initial_headers = kwargs.pop('initial_headers', None)
        analytical_storage_ttl = kwargs.pop('analytical_storage_ttl', None)
        computed_properties = kwargs.pop('computed_properties', None)
        full_text_policy = kwargs.pop('full_text_policy', None)
        global_secondary_index = kwargs.pop('global_secondary_index', None)
        vector_embedding_policy = kwargs.pop('vector_embedding_policy', None)
        if initial_headers is not None:
            kwargs['initial_headers'] = initial_headers
        nested = nested_options(self.client_connection, kwargs)
        kwargs["_resource_deadline"] = nested["_resource_deadline"]
        request_options = resource_options(kwargs)
        container_id = self._get_container_id(container)
        container_link = self._get_container_link(container_id)
        parameters = {
            key: value
            for key, value in {
                "id": container_id,
                "partitionKey": partition_key,
                "indexingPolicy": indexing_policy,
                "defaultTtl": default_ttl,
                "conflictResolutionPolicy": conflict_resolution_policy,
                "analyticalStorageTtl": analytical_storage_ttl,
                "computedProperties": computed_properties,
                "fullTextPolicy": full_text_policy,
                "vectorEmbeddingPolicy": vector_embedding_policy
            }.items()
            if value is not None
        }
        if global_secondary_index is not None:
            prepare(self.client_connection, "replace_container", container_link, parameters, request_options, kwargs)
            gsi_dict = await self._resolve_gsi_definition(global_secondary_index, nested)
            parameters["globalSecondaryIndexDefinition"] = gsi_dict
            parameters["materializedViewDefinition"] = gsi_dict
        container_properties = await resource_request(self.client_connection, "replace_container", container_link,
                                  parameters, request_options, kwargs)
        _normalize_gsi_container_properties(container_properties)
        if not return_properties:
            return ContainerProxy(
                self.client_connection, self.database_link, container_properties["id"], properties=container_properties)
        return ContainerProxy(
            self.client_connection,
            self.database_link,
            container_properties["id"],
            properties=container_properties), container_properties

    @validate_operation_keywords(DELETE_HEADERS)
    @distributed_trace_async
    async def delete_container(  # pylint: disable=unused-argument
        self,
        container: Union[str, ContainerProxy, Mapping[str, Any]],
        *,
        initial_headers: Optional[dict[str, str]] = None,
        etag: Optional[str] = None,
        match_condition: Optional[MatchConditions] = None,
        if_match: Optional[str] = None,
        access_condition: Optional[Mapping[str, str]] = None,
        content_type: Optional[str] = None,
        priority: Optional[Literal["High", "Low"]] = None,
        throughput_bucket: Optional[int] = None,
        excluded_locations: Optional[Sequence[str]] = None,
        timeout: Optional[float] = None,
        tracing_options: Optional[Mapping[str, Any]] = None,
        tracing_attributes: Optional[Mapping[str, Any]] = None,
    ) -> CosmosDict:
        """Delete a container and its contents.

        A missing container raises ``CosmosResourceNotFoundError``. Only the container may be positional.
        ``session_token`` and ``populate_query_metrics`` are rejected. Unsupported settings raise ``TypeError``.
        Omit ``retry_write``, because the client decides when to retry a write. ``max_item_count`` raises
        ``TypeError`` for any value, because this call returns no pages. ``no_response`` raises ``TypeError``
        for any value, because a delete returns no body to skip.

        :param container: The ID (name) of the container to delete. You can either
            pass in the ID of the container to delete, a :class:`ContainerProxy` instance or
            a mapping of container properties containing ``id``.
        :type container: Union[str, ~azure.cosmos.aio.ContainerProxy, Mapping[str, Any]]
        :keyword dict[str, str] initial_headers: Initial headers to be sent as part of the request.
        :keyword str etag: The container version used with ``match_condition``.
        :keyword ~azure.core.MatchConditions match_condition: The condition applied to the ETag.
        :keyword float timeout: Time limit for the delete request. Accepts None or finite, non-boolean numeric
            seconds from 0 up to, but not including, 2**64.
            A value below one second, including zero, is raised to one second.
            Expiry does not undo deletion.
        :keyword str content_type: Content-Type request header. ``None`` leaves it unset.
        :keyword Literal["High", "Low"] priority: Priority based execution allows users to set a priority for each
            request. Once the user has reached their provisioned throughput, low priority requests are throttled
            before high priority requests start getting throttled. Feature must first be enabled at the account
            level.
        :keyword int throughput_bucket: The throughput bucket to use for this request.
        :keyword Sequence[str] excluded_locations: Excluded locations to be skipped from preferred locations. The
            locations in this list are specified as the names of the azure Cosmos locations like, 'West US', 'East
            US' and so on. If all preferred locations were excluded, primary/hub location will be used. This
            excluded_location will override existing excluded_locations in client level.
        :raises TypeError: An argument is unsupported.
        :raises ValueError: The timeout or ETag condition is invalid.
        :raises ~azure.cosmos.exceptions.CosmosClientTimeoutError: The operation's timeout expires.
        :raises ~azure.cosmos.exceptions.CosmosHttpResponseError: If the container couldn't be deleted.
        :returns: An empty CosmosDict.
            Call ``get_response_headers()`` on it to read the response headers, such as the request charge.
        :rtype: ~azure.cosmos.CosmosDict[str, Any]
        """
        kwargs = resource_arguments("delete_container", IF_MATCH,
            initial_headers=initial_headers, etag=etag, match_condition=match_condition, if_match=if_match,
            access_condition=access_condition, content_type=content_type, priority=priority,
            throughput_bucket=throughput_bucket, excluded_locations=excluded_locations, timeout=timeout,
        )
        request_options = resource_options(kwargs)
        collection_link = self._get_container_link(container)
        return await resource_request(self.client_connection, "delete_container", collection_link,
                                  None, request_options, kwargs)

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
        """Read the throughput shared by the containers in this database.

        A database without shared throughput can still have containers with their
        own throughput. ``None`` does not mean zero capacity.

        :keyword float timeout: Time limit in seconds for the entire lookup, including the
            database read if needed. ``None`` uses the client default. The value must be
            non-negative and less than 2**64. Values below one second round up to one second.
        :keyword dict[str, str] initial_headers: Initial headers to be sent as part of the request.
        :keyword Sequence[str] excluded_locations: Excluded locations to be skipped from preferred locations. The
            locations in this list are specified as the names of the azure Cosmos locations like, 'West US', 'East
            US' and so on. If all preferred locations were excluded, primary/hub location will be used. This
            excluded_location will override existing excluded_locations in client level.
        :keyword str content_type: Content-Type request header. ``None`` leaves it unset.
        :returns: The configured manual or autoscale throughput, or ``None`` if the
            database exists but has no shared database throughput.
        :rtype: Optional[~azure.cosmos.ThroughputProperties]
        :raises ~azure.cosmos.exceptions.CosmosResourceNotFoundError: The database does not exist.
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
        """Start a change to shared database throughput or resume tracking an earlier change.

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
        :raises ~azure.cosmos.exceptions.CosmosResourceNotFoundError: The database does not exist
            or has no shared database throughput to replace.
        :raises ValueError: The token or throughput settings are invalid, or both were supplied.
        :raises TypeError: The throughput type or a request option is unsupported.
        """
        kwargs = resource_arguments(
            "begin_replace_throughput", content_type=content_type, initial_headers=initial_headers,
            excluded_locations=excluded_locations, timeout=timeout,
        )
        return await throughput_operation(
            self, throughput, kwargs, replace=True, continuation_token=continuation_token,
        )
