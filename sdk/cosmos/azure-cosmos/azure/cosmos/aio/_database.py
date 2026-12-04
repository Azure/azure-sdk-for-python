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

"""Work with a database and its containers without opening a separate async client.

Getting a database or container client does not require ``await`` or check whether the resource exists::

    database = client.get_database_client("sales")
    orders = database.get_container_client("orders")

Use ``await database.read()`` to request the database properties.
"""

from typing import TYPE_CHECKING, Any, Mapping, Optional, Union, Callable, overload, Literal

import asyncio  # pylint: disable=do-not-import-asyncio
import time
import warnings
from azure.core.async_paging import AsyncItemPaged
from azure.core.tracing.decorator import distributed_trace

from .._backend.capabilities import prepare_operation_kwargs
from .._telemetry import BindingAlternatives, delegate_operation, trace_operation_async
from .._base import build_options as _build_options, _set_throughput_options, _build_properties_cache
from .._utils import id_from_properties
from ._container import ContainerProxy
from ..offer import ThroughputProperties
from ..exceptions import CosmosResourceExistsError, CosmosResourceNotFoundError
from ..documents import IndexingMode
from ..partition_key import PartitionKey
from .._cosmos_responses import CosmosDict
from .._operation_deadline import remaining_timeout
from .._helpers._removed_attributes import REMOVED_DATABASE_ATTRIBUTES, missing_attribute
from .._helpers._conditions import IF_MATCH, IF_NONE_MATCH, check_conditions
from .._helpers._container_operations import container_creation_retry_delay
from ._helpers._list_containers import list_containers as _list_containers, query_containers as _query_containers
from ._helpers._container_operations import AsyncContainerHelper
from .._helpers._response_parse import (
    call_response_hook,
    validate_response_hook_is_synchronous,
    with_response_header_snapshot,
)
from .._helpers._request_container import (
    container_creation_read_options,
    container_write_deadline,
    parse_container_create_args,
    preflight_create_container,
    prepare_container_get_or_create_read,
    reject_container_max_item_count,
    reject_container_no_response,
)
from ._helpers._database_operations import AsyncDatabaseHelper
from .._helpers._request_database import reject_single_read_options, validate_obsolete_resource_options
from .._helpers._database_throughput import (
    get_database_throughput_async,
    replace_database_throughput_async,
)
from .._global_secondary_index import GlobalSecondaryIndexDefinition, _normalize_gsi_container_properties

from .._helpers._client_context import _HasLastResponseHeaders, ClientLastResponseHeaders, require_client_context

if TYPE_CHECKING:
    from azure.core.credentials_async import AsyncTokenCredential
    from .._helpers._client_context import CosmosClientContext
    from .._inference_client import InferenceClient
    from ._inference_service_async import _InferenceService
    from ._backend.cosmos_adapter import AsyncCosmosAdapter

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


class DatabaseProxy(_HasLastResponseHeaders):
    """An interface to interact with a specific database.

    This class should not be instantiated directly. Instead use the
    :func:`~azure.cosmos.aio.CosmosClient.get_database_client` method to obtain a local
    database proxy, or :func:`~azure.cosmos.aio.CosmosClient.create_database` to create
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
    """

    def __init__(
        self,
        response_state: ClientLastResponseHeaders,
        id: str,
        properties: Optional[dict[str, Any]] = None,
        *,
        _client_context: "Optional[CosmosClientContext[AsyncCosmosAdapter]]" = None,
        _inference_client: "Optional[InferenceClient[AsyncTokenCredential, _InferenceService]]" = None,
    ) -> None:
        """
        :param response_state: Response headers shared with the client that created this proxy.
        :param str id: ID (name) of the database.
        """
        self._response_state = response_state
        self._client_context = _client_context
        self._inference_client = _inference_client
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

    async def _get_properties(self, *, deadline: Optional[float] = None) -> dict[str, Any]:
        if self._properties is None:
            if deadline is None:
                self._properties = await self.read()
            else:
                self._properties = await AsyncDatabaseHelper(require_client_context(self._client_context)).read_database(self.id, {}, deadline=deadline)
        return self._properties

    @trace_operation_async(binding_operation="read_database")
    @check_conditions(IF_NONE_MATCH)
    async def read(
        self,
        *,
        initial_headers: Optional[dict[str, str]] = None,
        read_consistency_strategy: Optional[str] = None,
        **kwargs: Any
    ) -> CosmosDict:
        """Fetch the database properties and refresh this proxy's stored properties.

        :keyword str read_consistency_strategy: Read strategy override. None inherits the client default.
        :keyword dict[str, str] initial_headers: Initial headers to be sent as part of the request.
        :keyword response_hook: Called after success with a separate response-header
            snapshot and the database properties (``None`` for a 304 response).
            The callback is synchronous.
        :paramtype response_hook: Callable[[Mapping[str, Any], Optional[dict[str, Any]]], None]
        :keyword str etag: Database ETag used with ``match_condition`` for a conditional read.
        :keyword match_condition: Condition translated to a request header. Use
            ``IfModified`` with an ETag for cache validation; a 304 returns an empty
            dict. ``If-Match`` is forwarded but is not an enforced guard on this GET.
        :paramtype match_condition: ~azure.core.MatchConditions
        :keyword float timeout: Operation timeout in seconds. Must be a finite number of seconds
            from 1 up to, but not including, 2**64; booleans are not accepted. ``None`` uses
            the client's default timeout, if one is set.
        :raises TypeError: An obsolete or unsupported argument was supplied.
            ``no_response`` and ``max_item_count`` are rejected for any value, including inside
            ``request_options`` or ``feed_options``: this reads one resource's properties.
        :raises ValueError: The operation timeout is not a supported numeric duration.
        :raises ~azure.cosmos.exceptions.CosmosHttpResponseError: If the given database couldn't be retrieved.
        :returns: A dict representing the database properties
        :rtype: ~azure.cosmos.CosmosDict
        """
        prepare_operation_kwargs(
            self, kwargs, headers=initial_headers,
            read_consistency_strategy=read_consistency_strategy,
            item_options_supported=False,
        )
        validate_obsolete_resource_options(kwargs, "DatabaseProxy.read")
        reject_single_read_options(kwargs, "DatabaseProxy.read")

        # build_options mutates its options dictionary; keep caller inputs reusable.
        for name in ("request_options", "feed_options"):
            if isinstance(kwargs.get(name), Mapping):
                kwargs[name] = dict(kwargs[name])
        if initial_headers is not None:
            kwargs['initial_headers'] = initial_headers
        response_hook = kwargs.pop("response_hook", None)
        request_options = _build_options(kwargs)
        # A wildcard match condition does not need an etag, so one may be left
        # over in kwargs after the options are built. Drop it.
        kwargs.pop("etag", None)

        self._properties = await AsyncDatabaseHelper(require_client_context(self._client_context)).read_database(
            self.id,
            request_options,
            response_hook=response_hook,
            kwargs=kwargs,
        )

        return self._properties

    @overload
    async def create_container(
        self,
        id: str,
        partition_key: PartitionKey,
        *,
        indexing_policy: Optional[dict[str, str]] = None,
        default_ttl: Optional[int] = None,
        offer_throughput: Optional[Union[int, ThroughputProperties]] = None,
        unique_key_policy: Optional[dict[str, str]] = None,
        conflict_resolution_policy: Optional[dict[str, str]] = None,
        initial_headers: Optional[dict[str, str]] = None,
        computed_properties: Optional[list[dict[str, str]]] = None,
        analytical_storage_ttl: Optional[int] = None,
        vector_embedding_policy: Optional[dict[str, Any]] = None,
        change_feed_policy: Optional[dict[str, Any]] = None,
        full_text_policy: Optional[dict[str, Any]] = None,
        global_secondary_index: Optional[Union[GlobalSecondaryIndexDefinition, dict[str, Any]]] = None,
        return_properties: Literal[False] = False,
        **kwargs: Any
    ) -> ContainerProxy:
        """Create a new container with the given ID (name).

        If a container with the given ID already exists, a CosmosResourceExistsError is raised.

        :param str id: ID (name) of container to create.
        :param partition_key: The partition key to use for the container.
        :type partition_key: ~azure.cosmos.PartitionKey
        :keyword dict[str, str] indexing_policy: The indexing policy to apply to the container.
        :keyword int default_ttl: Default time to live (TTL) for items in the container.
            If unspecified, items do not expire.
        :keyword offer_throughput: The provisioned throughput for this offer.
        :paramtype offer_throughput: Union[int, ~azure.cosmos.ThroughputProperties]
        :keyword dict[str, str] unique_key_policy: The unique key policy to apply to the container.
        :keyword dict[str, str] conflict_resolution_policy: The conflict resolution policy to apply to the container.
        :keyword dict[str, str] initial_headers: Initial headers to be sent as part of the request.
        :keyword list[dict[str, str]] computed_properties: Sets The computed properties for this
            container in the Azure Cosmos DB Service. For more Information on how to use computed properties visit
            `here: https://learn.microsoft.com/azure/cosmos-db/nosql/query/computed-properties?tabs=dotnet`
        :keyword response_hook: A callable invoked with the response metadata.
        :paramtype response_hook: Callable[[Mapping[str, str], dict[str, Any]], None]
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
            Used to create a GSI container derived from a source container via a SQL projection query.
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
    async def create_container( # pylint: disable=too-many-statements
        self,
        id: str,
        partition_key: PartitionKey,
        *,
        indexing_policy: Optional[dict[str, str]] = None,
        default_ttl: Optional[int] = None,
        offer_throughput: Optional[Union[int, ThroughputProperties]] = None,
        unique_key_policy: Optional[dict[str, str]] = None,
        conflict_resolution_policy: Optional[dict[str, str]] = None,
        initial_headers: Optional[dict[str, str]] = None,
        computed_properties: Optional[list[dict[str, str]]] = None,
        analytical_storage_ttl: Optional[int] = None,
        vector_embedding_policy: Optional[dict[str, Any]] = None,
        change_feed_policy: Optional[dict[str, Any]] = None,
        full_text_policy: Optional[dict[str, Any]] = None,
        global_secondary_index: Optional[Union[GlobalSecondaryIndexDefinition, dict[str, Any]]] = None,
        return_properties: Literal[True],
        **kwargs: Any
    ) -> tuple[ContainerProxy, CosmosDict]:
        """Create a new container with the given ID (name).

        If a container with the given ID already exists, a CosmosResourceExistsError is raised.

        :param str id: ID (name) of container to create.
        :param partition_key: The partition key to use for the container.
        :type partition_key: ~azure.cosmos.PartitionKey
        :keyword dict[str, str] indexing_policy: The indexing policy to apply to the container.
        :keyword int default_ttl: Default time to live (TTL) for items in the container.
            If unspecified, items do not expire.
        :keyword offer_throughput: The provisioned throughput for this offer.
        :paramtype offer_throughput: Union[int, ~azure.cosmos.ThroughputProperties]
        :keyword dict[str, str] unique_key_policy: The unique key policy to apply to the container.
        :keyword dict[str, str] conflict_resolution_policy: The conflict resolution policy to apply to the container.
        :keyword dict[str, str] initial_headers: Initial headers to be sent as part of the request.
        :keyword list[dict[str, str]] computed_properties: Sets The computed properties for this
            container in the Azure Cosmos DB Service. For more Information on how to use computed properties visit
            `here: https://learn.microsoft.com/azure/cosmos-db/nosql/query/computed-properties?tabs=dotnet`
        :keyword response_hook: A callable invoked with the response metadata.
        :paramtype response_hook: Callable[[Mapping[str, str], dict[str, Any]], None]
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
            Used to create a GSI container derived from a source container via a SQL projection query.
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

    @trace_operation_async(binding_operation="create_container")
    @check_conditions()
    async def create_container( # pylint:disable=docstring-should-be-keyword, too-many-statements
        self,
        *args: Any,
        **kwargs: Any
    ) -> Union[ContainerProxy, tuple[ContainerProxy, CosmosDict]]:
        """Create a new container with the given ID (name).

        If a container with the given ID already exists, a CosmosResourceExistsError is raised.

        :param Any args: Optional positional values for ``id`` and ``partition_key`` only.
        :param str id: ID (name) of container to create.
        :param partition_key: The partition key to use for the container.
        :type partition_key: ~azure.cosmos.PartitionKey
        :keyword dict[str, str] indexing_policy: The indexing policy to apply to the container.
        :keyword int default_ttl: Default time to live (TTL) for items in the container.
            If unspecified, items do not expire.
        :keyword offer_throughput: The provisioned throughput for this offer.
        :paramtype offer_throughput: Union[int, ~azure.cosmos.ThroughputProperties]
        :keyword dict[str, str] unique_key_policy: The unique key policy to apply to the container.
        :keyword dict[str, str] conflict_resolution_policy: The conflict resolution policy to apply to the container.
        :keyword dict[str, str] initial_headers: Initial headers to be sent as part of the request.
        :keyword list[dict[str, str]] computed_properties: Sets The computed properties for this
            container in the Azure Cosmos DB Service. For more Information on how to use computed properties visit
            `here: https://learn.microsoft.com/azure/cosmos-db/nosql/query/computed-properties?tabs=dotnet`
        :keyword response_hook: Called after success with a response-header copy and
            a deep copy of the created container properties. Hook edits do not change
            the returned properties or cached partition key. The callback must be
            synchronous; invalid callbacks are rejected before creation or a GSI source lookup.
        :paramtype response_hook: Callable[[Mapping[str, Any], CosmosDict], None]
        :keyword float timeout: Operation timeout in seconds. Must be a finite number of seconds from 1 up to,
            but not including, 2**64; booleans are not accepted. ``None`` uses the client's
            default timeout, if one is set. GSI source lookup, creation, and any required
            properties read share the same timeout.
        :raises TypeError: An obsolete or unsupported setting, invalid response hook,
            or extra positional setting was supplied. ``etag``, ``match_condition`` and
            access conditions are not supported, because the service ignores them when it
            creates a container. ``None`` counts as not set. ``no_response``
            is not supported, because container writes always return the container's properties.
            ``max_item_count`` is not supported, because this call returns no pages.
        :raises ValueError: The operation timeout is invalid.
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
            Used to create a GSI container derived from a source container via a SQL projection query.
        :paramtype global_secondary_index: ~azure.cosmos.GlobalSecondaryIndexDefinition or dict[str, Any]
        :keyword bool return_properties: Specifies whether to return either a ContainerProxy
            or a Tuple of a ContainerProxy and the container properties.
        :raises ~azure.cosmos.exceptions.CosmosHttpResponseError: The container creation failed.
        :returns: A `ContainerProxy` instance representing the new container or a tuple of the ContainerProxy
            and CosmosDict with the container properties.
            A successful empty creation response returns a proxy using the requested ID.
            If properties were requested, an additional read retrieves current properties
            within the remaining timeout. Its failure propagates without repeating creation.
            The response hook observes only the original creation response.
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
        started = time.monotonic()
        deadline = kwargs.pop("_item_operation_deadline", None)
        prepare_operation_kwargs(self, kwargs, item_options_supported=False)

        id, partition_key = parse_container_create_args(args, kwargs)
        validate_obsolete_resource_options(kwargs, "create_container")
        reject_container_no_response(kwargs, "create_container")
        reject_container_max_item_count(kwargs, "create_container")
        response_hook = kwargs.pop("response_hook", None)
        if response_hook is not None and not callable(response_hook):
            raise TypeError("create_container response_hook must be callable or None.")
        validate_response_hook_is_synchronous(response_hook, "create_container")
        context = require_client_context(self._client_context)
        deadline = container_write_deadline(started, kwargs.get("timeout"), deadline)
        remaining_timeout(deadline)
        indexing_policy = kwargs.pop('indexing_policy', None)
        offer_throughput = kwargs.pop('offer_throughput', None)
        properties = {
            wire_name: kwargs.pop(option, None)
            for option, wire_name in (
                ("default_ttl", "defaultTtl"),
                ("unique_key_policy", "uniqueKeyPolicy"),
                ("conflict_resolution_policy", "conflictResolutionPolicy"),
                ("analytical_storage_ttl", "analyticalStorageTtl"),
                ("computed_properties", "computedProperties"),
                ("vector_embedding_policy", "vectorEmbeddingPolicy"),
                ("change_feed_policy", "changeFeedPolicy"),
                ("full_text_policy", "fullTextPolicy"),
            )
        }
        global_secondary_index = kwargs.pop('global_secondary_index', None)
        return_properties = kwargs.pop('return_properties', False)

        definition: dict[str, Any] = {"id": id}
        if partition_key is not None:
            definition["partitionKey"] = partition_key
        if indexing_policy is not None:
            if indexing_policy.get("indexingMode") is IndexingMode.Lazy:
                warnings.warn(
                    "Lazy indexing mode has been deprecated. Mode will be set to consistent indexing by the backend.",
                    DeprecationWarning
                )
            definition["indexingPolicy"] = indexing_policy
        definition.update({name: value for name, value in properties.items() if value is not None})
        for name in ("request_options", "feed_options"):
            if name in kwargs:
                kwargs[name] = dict(kwargs[name])
        request_options = _build_options(kwargs)
        _set_throughput_options(offer=offer_throughput, request_options=request_options)
        prepared = None
        if global_secondary_index is not None:
            prepared = preflight_create_container(self.database_link, definition, request_options, kwargs)
            gsi_dict = await self._resolve_gsi_definition(global_secondary_index, deadline=deadline)
            definition["globalSecondaryIndexDefinition"] = gsi_dict
            definition["materializedViewDefinition"] = gsi_dict

        data = await AsyncContainerHelper(context).create_container(
            self.database_link,
            definition,
            request_options,
            response_hook=response_hook,
            kwargs=kwargs,
            deadline=deadline,
            prepared=prepared,
        )
        _normalize_gsi_container_properties(data)
        container = ContainerProxy(
            self._response_state,
            self.database_link,
            data["id"] if data else id,
            properties=data,
            _client_context=self._client_context,
            _inference_client=self._inference_client,
        )
        if not return_properties:
            return container
        if not data:
            remaining_timeout(deadline)
            data = await container.read(
                request_options=container_creation_read_options(request_options),
                _item_operation_deadline=deadline,
                **kwargs,
            )
        return container, data

    @overload
    async def create_container_if_not_exists(
        self,
        id: str,
        partition_key: PartitionKey,
        *,
        indexing_policy: Optional[dict[str, str]] = None,
        default_ttl: Optional[int] = None,
        offer_throughput: Optional[Union[int, ThroughputProperties]] = None,
        unique_key_policy: Optional[dict[str, str]] = None,
        conflict_resolution_policy: Optional[dict[str, str]] = None,
        initial_headers: Optional[dict[str, str]] = None,
        computed_properties: Optional[list[dict[str, str]]] = None,
        analytical_storage_ttl: Optional[int] = None,
        vector_embedding_policy: Optional[dict[str, Any]] = None,
        change_feed_policy: Optional[dict[str, Any]] = None,
        full_text_policy: Optional[dict[str, Any]] = None,
        global_secondary_index: Optional[Union[GlobalSecondaryIndexDefinition, dict[str, Any]]] = None,
        return_properties: Literal[False] = False,
        **kwargs: Any,
    ) -> ContainerProxy:
        """Create a container if it does not exist already.

        Existing container settings and throughput are neither checked nor updated.
        For example, requesting ``orders`` with ``default_ttl=86400`` leaves an
        existing default item lifetime of 3600 seconds unchanged.
        Only ``id`` and ``partition_key`` may be positional. Missing or duplicate
        required arguments raise ``TypeError`` before sending a request.
        ``session_token`` and ``populate_query_metrics`` are rejected even when
        ``None``, including their ``sessionToken`` and ``populateQueryMetrics``
        entries in ``request_options`` or ``feed_options``.
        A ``retry_write`` value other than ``None``, including ``0`` and ``False``,
        raises ``TypeError`` before the first read, whether passed as a keyword or
        inside ``request_options`` or ``feed_options``. Omit it or use ``None``.
        ``no_response`` raises ``TypeError`` in any form, including
        ``responsePayloadOnWriteDisabled`` in ``request_options``; container
        writes always return the container's properties. ``max_item_count`` also
        raises ``TypeError`` in any form, including ``maxItemCount``; this call returns no pages.
        Unsupported options raise ``TypeError`` before the first request.
        A supported ``timeout`` is shared across reads, creation, and any GSI
        source-container read. For example, a three-second read with ``timeout=10``
        leaves at most seven seconds. A timeout does not undo creation already
        performed by the service backend.
        The response hook receives copied headers and a deep copy of properties
        from the successful step; its exceptions propagate without triggering
        creation or another create attempt.
        If creation conflicts with another caller, read the container using the
        remaining timeout. A 404/1013 response means creation is still in progress;
        only that response permits up to nine additional reads, with waits of
        100 ms growing to one second within the same timeout. Other read failures
        propagate without another create. Conditional headers are forwarded;
        the workflow is not atomic.
        A 304 existence read returns empty properties without fetching them again.
        For a successful creation response without properties, the hook receives
        empty properties and creation headers, not any later properties read.

        :param str id: ID (name) of container to create.
        :param partition_key: The partition key to use for the container.
        :type partition_key: ~azure.cosmos.PartitionKey
        :keyword dict[str, str] indexing_policy: The indexing policy to apply to the container.
        :keyword int default_ttl: Default time to live (TTL) for items in the container.
            If unspecified, items do not expire.
        :keyword offer_throughput: The provisioned throughput for this offer.
        :paramtype offer_throughput: Union[int, ~azure.cosmos.ThroughputProperties]
        :keyword dict[str, str] unique_key_policy: The unique key policy to apply to the container.
        :keyword dict[str, str] conflict_resolution_policy: The conflict resolution policy to apply to the container.
        :keyword dict[str, str] initial_headers: Initial headers to be sent as part of the request.
        :keyword list[dict[str, str]] computed_properties: Sets The computed properties for this
            container in the Azure Cosmos DB Service. For more Information on how to use computed properties visit
            `here: https://learn.microsoft.com/azure/cosmos-db/nosql/query/computed-properties?tabs=dotnet`
        :keyword response_hook: A synchronous callable invoked once with response headers and properties,
            or None, even on this async API. Non-callable values and declared async hooks raise TypeError
            before any request.
        :paramtype response_hook: Callable[[Mapping[str, str], dict[str, Any]], None]
        :keyword float timeout: Time limit in seconds for the whole operation, or None to use the client default.
            Must be finite, non-boolean, at least one, and less than 2**64.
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
            Used to create a GSI container derived from a source container via a SQL projection query.
        :paramtype global_secondary_index: ~azure.cosmos.GlobalSecondaryIndexDefinition or dict[str, Any]
        :keyword bool return_properties: Specifies whether to return either a ContainerProxy
            or a tuple of a ContainerProxy and the container properties. If creation returns no properties,
            False needs no extra read; True reads properties with the remaining timeout, without the create condition.
            Those properties describe the later read, not a guaranteed creation-time snapshot.
            A failed properties read propagates without another create attempt.
        :raises TypeError: Required arguments, options, or the response hook are unsupported.
        :raises ValueError: The timeout value is invalid.
        :raises ~azure.cosmos.exceptions.CosmosClientTimeoutError: The shared operation timeout expired.
        :raises ~azure.cosmos.exceptions.CosmosHttpResponseError: The container read or creation failed.
        :returns: A `ContainerProxy` instance representing the existing or newly created container.
        :rtype: ~azure.cosmos.aio.ContainerProxy
        """
        ...

    @overload
    async def create_container_if_not_exists(
        self,
        id: str,
        partition_key: PartitionKey,
        *,
        indexing_policy: Optional[dict[str, str]] = None,
        default_ttl: Optional[int] = None,
        offer_throughput: Optional[Union[int, ThroughputProperties]] = None,
        unique_key_policy: Optional[dict[str, str]] = None,
        conflict_resolution_policy: Optional[dict[str, str]] = None,
        initial_headers: Optional[dict[str, str]] = None,
        computed_properties: Optional[list[dict[str, str]]] = None,
        analytical_storage_ttl: Optional[int] = None,
        vector_embedding_policy: Optional[dict[str, Any]] = None,
        change_feed_policy: Optional[dict[str, Any]] = None,
        full_text_policy: Optional[dict[str, Any]] = None,
        global_secondary_index: Optional[Union[GlobalSecondaryIndexDefinition, dict[str, Any]]] = None,
        return_properties: Literal[True],
        **kwargs: Any
    ) -> tuple[ContainerProxy, CosmosDict]:
        """Create a container if it does not exist already.

        Existing container settings and throughput are neither checked nor updated.
        For example, requesting ``orders`` with ``default_ttl=86400`` leaves an
        existing default item lifetime of 3600 seconds unchanged.
        Only ``id`` and ``partition_key`` may be positional. Missing or duplicate
        required arguments raise ``TypeError`` before sending a request.
        ``session_token`` and ``populate_query_metrics`` are rejected even when
        ``None``, including their ``sessionToken`` and ``populateQueryMetrics``
        entries in ``request_options`` or ``feed_options``.
        A ``retry_write`` value other than ``None``, including ``0`` and ``False``,
        raises ``TypeError`` before the first read, whether passed as a keyword or
        inside ``request_options`` or ``feed_options``. Omit it or use ``None``.
        ``no_response`` raises ``TypeError`` in any form, including
        ``responsePayloadOnWriteDisabled`` in ``request_options``; container
        writes always return the container's properties. ``max_item_count`` also
        raises ``TypeError`` in any form, including ``maxItemCount``; this call returns no pages.
        Unsupported options raise ``TypeError`` before the first request.
        A supported ``timeout`` is shared across reads, creation, and any GSI
        source-container read. For example, a three-second read with ``timeout=10``
        leaves at most seven seconds. A timeout does not undo creation already
        performed by the service backend.
        The response hook receives copied headers and a deep copy of properties
        from the successful step; its exceptions propagate without triggering
        creation or another create attempt.
        If creation conflicts with another caller, read the container using the
        remaining timeout. A 404/1013 response means creation is still in progress;
        only that response permits up to nine additional reads, with waits of
        100 ms growing to one second within the same timeout. Other read failures
        propagate without another create. Conditional headers are forwarded;
        the workflow is not atomic.
        A 304 existence read returns empty properties without fetching them again.
        For a successful creation response without properties, the hook receives
        empty properties and creation headers, not any later properties read.

        :param str id: ID (name) of container to create.
        :param partition_key: The partition key to use for the container.
        :type partition_key: ~azure.cosmos.PartitionKey
        :keyword dict[str, str] indexing_policy: The indexing policy to apply to the container.
        :keyword int default_ttl: Default time to live (TTL) for items in the container.
            If unspecified, items do not expire.
        :keyword offer_throughput: The provisioned throughput for this offer.
        :paramtype offer_throughput: Union[int, ~azure.cosmos.ThroughputProperties]
        :keyword dict[str, str] unique_key_policy: The unique key policy to apply to the container.
        :keyword dict[str, str] conflict_resolution_policy: The conflict resolution policy to apply to the container.
        :keyword dict[str, str] initial_headers: Initial headers to be sent as part of the request.
        :keyword list[dict[str, str]] computed_properties: Sets The computed properties for this
            container in the Azure Cosmos DB Service. For more Information on how to use computed properties visit
            `here: https://learn.microsoft.com/azure/cosmos-db/nosql/query/computed-properties?tabs=dotnet`
        :keyword response_hook: A synchronous callable invoked once with response headers and properties,
            or None, even on this async API. Non-callable values and declared async hooks raise TypeError
            before any request.
        :paramtype response_hook: Callable[[Mapping[str, str], dict[str, Any]], None]
        :keyword float timeout: Time limit in seconds for the whole operation, or None to use the client default.
            Must be finite, non-boolean, at least one, and less than 2**64.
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
            Used to create a GSI container derived from a source container via a SQL projection query.
        :paramtype global_secondary_index: ~azure.cosmos.GlobalSecondaryIndexDefinition or dict[str, Any]
        :keyword bool return_properties: Specifies whether to return either a ContainerProxy
            or a tuple of a ContainerProxy and the container properties. If creation returns no properties,
            False needs no extra read; True reads properties with the remaining timeout, without the create condition.
            Those properties describe the later read, not a guaranteed creation-time snapshot.
            A failed properties read propagates without another create attempt.
        :raises TypeError: Required arguments, options, or the response hook are unsupported.
        :raises ValueError: The timeout value is invalid.
        :raises ~azure.cosmos.exceptions.CosmosClientTimeoutError: The shared operation timeout expired.
        :raises ~azure.cosmos.exceptions.CosmosHttpResponseError: The container read or creation failed.
        :returns: A tuple of the `ContainerProxy` and CosmosDict with properties of the existing
            or newly created container.
        :rtype: tuple[~azure.cosmos.aio.ContainerProxy, ~azure.cosmos.CosmosDict]
        """
        ...

    @trace_operation_async(binding_operation=("read_container", "create_container", "read_container"))
    @check_conditions()
    async def create_container_if_not_exists( # pylint:disable=docstring-should-be-keyword
        self,
        *args: Any,
        **kwargs: Any
    ) -> Union[ContainerProxy, tuple[ContainerProxy, CosmosDict]]:
        """Create a container if it does not exist already.

        Existing container settings and throughput are neither checked nor updated.
        For example, requesting ``orders`` with ``default_ttl=86400`` leaves an
        existing default item lifetime of 3600 seconds unchanged.
        Only ``id`` and ``partition_key`` may be positional. Missing or duplicate
        required arguments raise ``TypeError`` before sending a request.
        ``session_token`` and ``populate_query_metrics`` are rejected even when
        ``None``, including their ``sessionToken`` and ``populateQueryMetrics``
        entries in ``request_options`` or ``feed_options``.
        A ``retry_write`` value other than ``None``, including ``0`` and ``False``,
        raises ``TypeError`` before the first read, whether passed as a keyword or
        inside ``request_options`` or ``feed_options``. Omit it or use ``None``.
        ``no_response`` raises ``TypeError`` in any form, including
        ``responsePayloadOnWriteDisabled`` in ``request_options``; container
        writes always return the container's properties. ``max_item_count`` also
        raises ``TypeError`` in any form, including ``maxItemCount``; this call returns no pages.
        Unsupported options raise ``TypeError`` before the first request.
        A supported ``timeout`` is shared across reads, creation, and any GSI
        source-container read. For example, a three-second read with ``timeout=10``
        leaves at most seven seconds. A timeout does not undo creation already
        performed by the service backend.
        The response hook receives copied headers and a deep copy of properties
        from the successful step; its exceptions propagate without triggering
        creation or another create attempt.
        If creation conflicts with another caller, read the container using the
        remaining timeout. A 404/1013 response means creation is still in progress;
        only that response permits up to nine additional reads, with waits of
        100 ms growing to one second within the same timeout. Other read failures
        propagate without another create. Conditional headers are forwarded;
        the workflow is not atomic.
        A 304 existence read returns empty properties without fetching them again.
        For a successful creation response without properties, the hook receives
        empty properties and creation headers, not any later properties read.

        :param Any args: args
        :param str id: ID (name) of container to create.
        :param partition_key: The partition key to use for the container.
        :type partition_key: ~azure.cosmos.PartitionKey
        :keyword dict[str, str] indexing_policy: The indexing policy to apply to the container.
        :keyword int default_ttl: Default time to live (TTL) for items in the container.
            If unspecified, items do not expire.
        :keyword offer_throughput: The provisioned throughput for this offer.
        :paramtype offer_throughput: Union[int, ~azure.cosmos.ThroughputProperties]
        :keyword dict[str, str] unique_key_policy: The unique key policy to apply to the container.
        :keyword dict[str, str] conflict_resolution_policy: The conflict resolution policy to apply to the container.
        :keyword dict[str, str] initial_headers: Initial headers to be sent as part of the request.
        :keyword list[dict[str, str]] computed_properties: Sets The computed properties for this
            container in the Azure Cosmos DB Service. For more Information on how to use computed properties visit
            `here: https://learn.microsoft.com/azure/cosmos-db/nosql/query/computed-properties?tabs=dotnet`
        :keyword response_hook: A synchronous callable invoked once with response headers and properties,
            or None, even on this async API. Non-callable values and declared async hooks raise TypeError
            before any request.
        :paramtype response_hook: Callable[[Mapping[str, str], dict[str, Any]], None]
        :keyword float timeout: Time limit in seconds for the whole operation, or None to use the client default.
            Must be finite, non-boolean, at least one, and less than 2**64.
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
            Used to create a GSI container derived from a source container via a SQL projection query.
        :paramtype global_secondary_index: ~azure.cosmos.GlobalSecondaryIndexDefinition or dict[str, Any]
        :keyword bool return_properties: Specifies whether to return either a ContainerProxy
            or a tuple of a ContainerProxy and the container properties. If creation returns no properties,
            False needs no extra read; True reads properties with the remaining timeout, without the create condition.
            Those properties describe the later read, not a guaranteed creation-time snapshot.
            A failed properties read propagates without another create attempt.
        :raises TypeError: Required arguments, options, or the response hook are unsupported.
        :raises ValueError: The timeout value is invalid.
        :raises ~azure.cosmos.exceptions.CosmosClientTimeoutError: The shared operation timeout expired.
        :raises ~azure.cosmos.exceptions.CosmosHttpResponseError: The container read or creation failed.
        :returns: A `ContainerProxy` for the existing or newly created container, or a tuple of that client
            and a CosmosDict with the container properties.
        :rtype: ~azure.cosmos.aio.ContainerProxy or tuple[~azure.cosmos.aio.ContainerProxy, ~azure.cosmos.CosmosDict]
        """
        prepare_operation_kwargs(self, kwargs, item_options_supported=False)

        id, partition_key = parse_container_create_args(
            args, kwargs, method_name="create_container_if_not_exists"
        )
        validate_obsolete_resource_options(kwargs, "create_container_if_not_exists")
        context = require_client_context(self._client_context)
        reject_container_no_response(kwargs, "create_container_if_not_exists")
        reject_container_max_item_count(kwargs, "create_container_if_not_exists")
        create_options = {
            option: kwargs.pop(option, None)
            for option in (
                "indexing_policy", "default_ttl", "unique_key_policy", "conflict_resolution_policy",
                "analytical_storage_ttl", "computed_properties", "vector_embedding_policy",
                "change_feed_policy", "full_text_policy", "global_secondary_index",
            )
        }
        offer_throughput = kwargs.pop('offer_throughput', None)
        initial_headers = kwargs.pop('initial_headers', None)
        return_properties = kwargs.pop('return_properties', False)

        response_hook = kwargs.pop("response_hook", None)
        if response_hook is not None and not callable(response_hook):
            raise TypeError("create_container_if_not_exists response_hook must be callable or None.")
        validate_response_hook_is_synchronous(response_hook, "create_container_if_not_exists")
        if initial_headers is not None:
            kwargs["initial_headers"] = initial_headers
        read_options, read_kwargs, routing, deadline = prepare_container_get_or_create_read(
            kwargs, initial_headers=initial_headers, offer_throughput=offer_throughput
        )
        container_proxy = self.get_container_client(id)

        async def read_container() -> CosmosDict:
            return await AsyncContainerHelper(context).read_container(
                container_proxy.container_link,
                read_options,
                kwargs=read_kwargs,
                routing=routing,
                deadline=deadline,
            )

        try:
            properties = await read_container()
        except CosmosResourceNotFoundError:
            remaining_timeout(deadline)
            create_succeeded = False

            def on_created(headers: Mapping[str, Any], body: CosmosDict) -> None:
                nonlocal create_succeeded
                create_succeeded = True
                if response_hook is not None:
                    call_response_hook(response_hook, headers, body)

            try:
                with delegate_operation(self, "create_container"):
                    return await self.create_container(
                        id=id,
                        partition_key=partition_key,
                        offer_throughput=offer_throughput,
                        return_properties=return_properties,
                        response_hook=on_created,
                        _item_operation_deadline=deadline,
                        **create_options,
                        **kwargs
                    )
            except CosmosResourceExistsError:
                # A conflict raised by the customer's success hook is not a service race.
                if create_succeeded:
                    raise
                retry_count = 0
                while True:
                    try:
                        properties = await read_container()
                        break
                    except CosmosResourceNotFoundError as error:
                        delay = container_creation_retry_delay(error, retry_count, deadline)
                        if delay is None:
                            raise
                        await asyncio.sleep(delay)
                        retry_count += 1
        _normalize_gsi_container_properties(properties)
        on_response = with_response_header_snapshot(response_hook, copy_body=True)
        if on_response is not None:
            on_response(properties.get_response_headers(), properties)
        context.container_metadata.set_properties(
            container_proxy.container_link, _build_properties_cache(properties, container_proxy.container_link)
        )
        if not return_properties:
            return container_proxy
        return container_proxy, properties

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
        return ContainerProxy(
            self._response_state, self.database_link, id_value,
            _client_context=self._client_context, _inference_client=self._inference_client,
        )

    async def _resolve_gsi_definition(
        self,
        global_secondary_index: Union["GlobalSecondaryIndexDefinition", dict[str, Any]],
        *,
        deadline: Optional[float] = None,
    ) -> dict[str, Any]:
        """Serialize a GSI definition and populate the source container's resource id (_rid).

        The service resolves the source container by its resource id (``sourceCollectionRid``).
        When the caller only provides the source container id, read the source container to
        obtain its ``_rid`` and populate ``sourceCollectionRid`` on the wire payload.

        :param global_secondary_index: The GSI definition object or raw dict.
        :type global_secondary_index:
            ~azure.cosmos.GlobalSecondaryIndexDefinition or dict[str, Any]
        :keyword float deadline: Shared operation deadline, if any.
        :returns: The serialized GSI definition including ``sourceCollectionRid``.
        :rtype: dict[str, Any]
        """
        gsi_dict = (global_secondary_index._to_dict()  # pylint: disable=protected-access
                    if hasattr(global_secondary_index, '_to_dict')
                    else dict(global_secondary_index))
        if not gsi_dict.get("sourceCollectionRid"):
            source_container_id = gsi_dict.get("sourceCollectionId")
            if source_container_id:
                source = self.get_container_client(source_container_id)
                source_properties = (
                    await source.read() if deadline is None
                    else await source.read(_item_operation_deadline=deadline)
                )
                gsi_dict["sourceCollectionRid"] = source_properties["_rid"]
        return gsi_dict

    @distributed_trace
    @check_conditions()
    def list_containers(
        self,
        *,
        max_item_count: Optional[int] = None,
        initial_headers: Optional[dict[str, str]] = None,
        response_hook: Optional[Callable[[Mapping[str, Any], AsyncItemPaged[dict[str, Any]]], None]] = None,
        read_consistency_strategy: Optional[str] = None,
        **kwargs: Any
    ) -> AsyncItemPaged[dict[str, Any]]:
        """List the containers in the database.

        :keyword str read_consistency_strategy: Read strategy override. None inherits the client default.
        :keyword int max_item_count: Maximum number of containers requested per page, not a total result limit.
        :keyword float timeout: Time limit in seconds for each page fetch by default, not for reading
            the whole iterator. Must be a finite number of seconds from 1 up to, but not including, 2**64;
            booleans are not accepted. ``None`` uses the client's default timeout, if one is set.
        :keyword dict[str, str] initial_headers: Initial headers to be sent as part of the request.
        :keyword response_hook: A synchronous callable invoked after each successfully fetched page,
            with that page's response headers and the same results iterator returned by this method.
            It is not called before iteration. Consume results outside the hook; the iterator is
            already being advanced when the hook runs.
        :paramtype response_hook: Callable[[Mapping[str, Any], AsyncItemPaged[dict[str, Any]]], None]
        :returns: An AsyncItemPaged of container properties (dicts).
        :rtype: AsyncItemPaged[dict[str, Any]]

        Use ``async for`` to consume this iterator; do not await this method.
        All settings are keyword-only. ``session_token``, ``populate_query_metrics``,
        and ``no_response`` are rejected, including explicit ``None`` or ``False``.
        Supplying these options inside ``request_options`` or ``feed_options`` also
        raises ``TypeError`` when constructing the pager, whether using the names above
        or their aliases ``sessionToken``, ``populateQueryMetrics``, and
        ``responsePayloadOnWriteDisabled``. ``availability_strategy`` applies only to
        item reads and queries: ``None`` or ``False`` counts as not set, and any other
        value raises ``TypeError``.
        For example, remove ``request_options={"sessionToken": None}`` rather than
        passing an unset session token.
        When constructing the pager, a page size or timeout of the wrong type raises
        ``TypeError`` and one out of range raises ``ValueError``. Non-callable or
        asynchronous hooks raise ``TypeError``. Use a synchronous
        ``def`` function for the hook, even with this async client. Page size must be
        ``None``, ``-1``, or a positive integer up to ``2147483647``; booleans are not accepted.
        Unknown and other unsupported options also raise ``TypeError`` when constructing
        the pager, before any request is sent.

        Each page iterator owns its continuation token; other operations cannot
        overwrite it. A final empty page clears it. Empty service pages share the
        current page-fetch deadline. Cancellation waits for page work to stop.
        After a failed or cancelled fetch, or a failed hook, resume a new pager from
        the last fully processed page's continuation token. Hook iteration-stop exceptions
        become ``RuntimeError``; other hook failures propagate without replay.

        .. admonition:: Example:

            .. literalinclude:: ../samples/examples_async.py
                :start-after: [START list_containers]
                :end-before: [END list_containers]
                :language: python
                :dedent: 0
                :caption: List all containers in the database:
                :name: list_containers
        """
        prepare_operation_kwargs(
            self, kwargs, headers=initial_headers,
            read_consistency_strategy=read_consistency_strategy,
            item_options_supported=False,
        )
        for option in ("session_token", "populate_query_metrics"):
            if option in kwargs:
                raise TypeError(f"list_containers() does not support the '{option}' keyword argument")
        if initial_headers is not None:
            kwargs['initial_headers'] = initial_headers
        if max_item_count is not None:
            kwargs["max_item_count"] = max_item_count
        kwargs["response_hook"] = response_hook
        return _list_containers(self, kwargs)

    @distributed_trace
    @check_conditions()
    def query_containers(
        self,
        query: Optional[Union[str, dict[str, Any]]],
        *,
        parameters: Optional[list[dict[str, Any]]] = None,
        max_item_count: Optional[int] = None,
        initial_headers: Optional[dict[str, str]] = None,
        response_hook: Optional[Callable[[Mapping[str, Any], AsyncItemPaged[Any]], None]] = None,
        read_consistency_strategy: Optional[str] = None,
        **kwargs: Any
    ) -> AsyncItemPaged[Any]:
        """Query container properties in the current database, not the items inside them.

        ``SELECT * FROM c`` returns container property dictionaries.
        ``SELECT VALUE c.id FROM c`` returns ID strings such as ``"orders"``.

        :keyword str read_consistency_strategy: Read strategy override. None inherits the client default.
        :param query: SQL text or a dictionary containing query text and optional parameters.
            Explicit ``None`` without parameters lists every container. ``None`` with
            parameters (even ``[]``) raises ``ValueError``.
        :type query: Union[str, dict[str, Any], None]
        :keyword parameters: Optional query parameters, each with ``name`` and ``value`` keys.
        :paramtype parameters: list[dict[str, Any]]
        :keyword int max_item_count: Maximum number of containers requested per page, not a total result limit.
        :keyword float timeout: Time limit in seconds for each page fetch by default. Must be a
            finite number of seconds from 1 up to, but not including, 2**64; booleans are not
            accepted. ``None`` uses the client's default timeout, if one is set.
        :keyword dict[str, str] initial_headers: Initial headers to be sent as part of the request.
        :keyword response_hook: A synchronous callable invoked after each successfully fetched page,
            with that page's response headers and the same results iterator returned by this method.
            It is not called before iteration. Consume results outside the hook; the iterator is
            already being advanced when the hook runs.
        :paramtype response_hook: Callable[[Mapping[str, Any], AsyncItemPaged[Any]], None]
        :returns: An asynchronous paged iterable of values selected by the query, including dictionaries or scalars.
        :rtype: AsyncItemPaged[Any]

        ``query`` is required; all other settings are keyword-only. Use ``list_containers()``
        for an unfiltered inventory. ``session_token``, ``populate_query_metrics``,
        ``no_response``, ``enable_cross_partition_query``, and ``content_type`` raise
        ``TypeError`` when constructing the pager, including explicit ``None`` or ``False``.
        The same rejection applies inside ``request_options`` and ``feed_options``,
        including the aliases ``sessionToken``, ``populateQueryMetrics``,
        ``responsePayloadOnWriteDisabled``, ``enableCrossPartitionQuery``, and
        ``contentType``. Both dictionaries are checked even when one overrides the other.
        For example, ``request_options={"sessionToken": None}`` is rejected before any
        request. ``availability_strategy`` applies only to item reads and queries:
        ``None`` or ``False`` counts as not set, and any other value raises ``TypeError``.
        A ``connection_timeout`` raises ``TypeError`` when constructing the pager.

        The query, parameters, and settings are copied when the method is called, as for
        ``query_databases``. For example, changing a parameter from ``"orders"`` to
        ``"receipts"`` after the call still queries ``"orders"``. At construction, empty query text, malformed
        parameters, invalid page sizes, and invalid timeouts raise ``ValueError``;
        non-callable hooks, coroutine hooks, and async-generator hooks raise ``TypeError``.
        Page size must be ``None``,
        ``-1``, or a positive integer up to ``2147483647``; booleans are not accepted.
        Requests still begin only when the results are consumed. Each page iterator owns
        its continuation token; other operations cannot overwrite it. A final empty page
        clears the token. Cancellation waits for page work to stop. After a failed or
        cancelled fetch, or a failed hook, resume a new pager from the last fully
        processed page's continuation token. Hook iteration-stop exceptions become
        ``RuntimeError``; other hook failures propagate without replaying the request.
        """
        prepare_operation_kwargs(
            self, kwargs, headers=initial_headers,
            read_consistency_strategy=read_consistency_strategy,
            item_options_supported=False,
        )
        for option in ("session_token", "populate_query_metrics",
                       "enable_cross_partition_query"):
            if option in kwargs:
                raise TypeError(f"query_containers() does not support the '{option}' keyword argument")
        if initial_headers is not None:
            kwargs['initial_headers'] = initial_headers
        if max_item_count is not None:
            kwargs["max_item_count"] = max_item_count
        kwargs["response_hook"] = response_hook
        return _query_containers(self, query, parameters, kwargs)

    @overload
    async def replace_container(
        self,
        container: Union[str, ContainerProxy, Mapping[str, Any]],
        partition_key: PartitionKey,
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
        **kwargs: Any
    ) -> ContainerProxy:
        """Reset the properties of the container.

        Property changes are persisted immediately. Any properties not specified
        will be reset to their default values.

        :param container: The ID (name), dict representing the properties or
            :class:`ContainerProxy` instance of the container to be replaced.
        :type container: Union[str, dict[str, Any], ~azure.cosmos.aio.ContainerProxy]
        :param partition_key: The partition key to use for the container.
        :type partition_key: ~azure.cosmos.PartitionKey
        :keyword dict[str, str] indexing_policy: The indexing policy to apply to the container.
        :keyword int default_ttl: Default time to live (TTL) for items in the container.
            If unspecified, items do not expire.
        :keyword dict[str, str] conflict_resolution_policy: The conflict resolution policy to apply to the container.
        :keyword dict[str, str] initial_headers: Initial headers to be sent as part of the request.
        :keyword int analytical_storage_ttl: Analytical store time to live (TTL) for items in the container.  A value of
            None leaves analytical storage off and a value of -1 turns analytical storage on with no TTL.  Please
            note that analytical storage can only be enabled on Synapse Link enabled accounts.
        :keyword list[dict[str, str]] computed_properties: Sets The computed properties for this
            container in the Azure Cosmos DB Service. For more Information on how to use computed properties visit
            `here: https://learn.microsoft.com/azure/cosmos-db/nosql/query/computed-properties?tabs=dotnet`
        :keyword response_hook: A callable invoked with the response metadata.
        :paramtype response_hook: Callable[[Mapping[str, str], dict[str, Any]], None]
        :keyword dict[str, Any] full_text_policy: **provisional** The full text policy for the container.
            Used to denote the default language to be used for all full text indexes, or to individually
            assign a language to each full text index path.
        :keyword global_secondary_index: **provisional** The global secondary index
            definition for the container.
            Used to create a GSI container derived from a source container via a SQL projection query.
        :paramtype global_secondary_index: ~azure.cosmos.GlobalSecondaryIndexDefinition or dict[str, Any]
        :keyword bool return_properties: Specifies whether to return either a ContainerProxy
            or a Tuple of a ContainerProxy and the container properties.
        :returns: A `ContainerProxy` instance representing the new container.
        :raises ~azure.cosmos.exceptions.CosmosHttpResponseError: Raised if the container couldn't be replaced.
            This includes if the container with given id does not exist.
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
        partition_key: PartitionKey,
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
        **kwargs: Any
    ) -> tuple[ContainerProxy, CosmosDict]:
        """Reset the properties of the container.

        Property changes are persisted immediately. Any properties not specified
        will be reset to their default values.

        :param container: The ID (name), dict representing the properties or
            :class:`ContainerProxy` instance of the container to be replaced.
        :type container: Union[str, dict[str, Any], ~azure.cosmos.aio.ContainerProxy]
        :param partition_key: The partition key to use for the container.
        :type partition_key: ~azure.cosmos.PartitionKey
        :keyword dict[str, str] indexing_policy: The indexing policy to apply to the container.
        :keyword int default_ttl: Default time to live (TTL) for items in the container.
            If unspecified, items do not expire.
        :keyword dict[str, str] conflict_resolution_policy: The conflict resolution policy to apply to the container.
        :keyword dict[str, str] initial_headers: Initial headers to be sent as part of the request.
        :keyword int analytical_storage_ttl: Analytical store time to live (TTL) for items in the container.  A value of
            None leaves analytical storage off and a value of -1 turns analytical storage on with no TTL.  Please
            note that analytical storage can only be enabled on Synapse Link enabled accounts.
        :keyword list[dict[str, str]] computed_properties: Sets The computed properties for this
            container in the Azure Cosmos DB Service. For more Information on how to use computed properties visit
            `here: https://learn.microsoft.com/azure/cosmos-db/nosql/query/computed-properties?tabs=dotnet`
        :keyword response_hook: A callable invoked with the response metadata.
        :paramtype response_hook: Callable[[Mapping[str, str], dict[str, Any]], None]
        :keyword dict[str, Any] full_text_policy: **provisional** The full text policy for the container.
            Used to denote the default language to be used for all full text indexes, or to individually
            assign a language to each full text index path.
        :keyword global_secondary_index: **provisional** The global secondary index
            definition for the container.
            Used to create a GSI container derived from a source container via a SQL projection query.
        :paramtype global_secondary_index: ~azure.cosmos.GlobalSecondaryIndexDefinition or dict[str, Any]
        :keyword bool return_properties: Specifies whether to return either a ContainerProxy
            or a Tuple of a ContainerProxy and the container properties.
        :returns: A tuple of the `ContainerProxy` and CosmosDict with the container properties.
        :raises ~azure.cosmos.exceptions.CosmosHttpResponseError: Raised if the container couldn't be replaced.
            This includes if the container with given id does not exist.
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

    @trace_operation_async(binding_operation="replace_container")
    @check_conditions(IF_MATCH)
    async def replace_container( # pylint:disable=docstring-should-be-keyword
        self,
        *args: Any,
        **kwargs: Any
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

        :param Any args: args
        :param container: The ID (name), dict representing the properties or
            :class:`ContainerProxy` instance of the container to be replaced.
        :type container: Union[str, dict[str, Any], ~azure.cosmos.aio.ContainerProxy]
        :param partition_key: The partition key to use for the container.
        :type partition_key: ~azure.cosmos.PartitionKey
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
        :keyword response_hook: A synchronous callable receiving independent snapshots of
            ``(headers, properties)`` once after a successful replacement.
        :paramtype response_hook: Callable[[Mapping[str, Any], dict[str, Any]], None]
        :keyword float timeout: Operation timeout in seconds. One timeout covers the container
            lookup and the replacement. Must be a finite number of seconds from 1 up to, but not
            including, 2**64; booleans are not accepted. ``None`` uses the client's default
            timeout, if one is set.
        :keyword dict[str, Any] full_text_policy: **provisional** The full text policy for the container.
            Used to denote the default language to be used for all full text indexes, or to individually
            assign a language to each full text index path.
        :keyword global_secondary_index: **provisional** The global secondary index
            definition for the container.
            Used to create a GSI container derived from a source container via a SQL projection query.
        :paramtype global_secondary_index: ~azure.cosmos.GlobalSecondaryIndexDefinition or dict[str, Any]
        :keyword bool return_properties: Specifies whether to return either a ContainerProxy
            or a Tuple of a ContainerProxy and the container properties.
        :returns: A `ContainerProxy` instance representing the new container or a tuple of the ContainerProxy
            and CosmosDict with the container properties.
        :raises ~azure.cosmos.exceptions.CosmosHttpResponseError: Raised if the container couldn't be replaced.
            This includes if the container with given id does not exist.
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
        started = time.monotonic()
        deadline = kwargs.pop("_item_operation_deadline", None)
        prepare_operation_kwargs(self, kwargs, item_options_supported=False)

        container, partition_key = parse_container_create_args(
            args, kwargs, method_name="replace_container", target_parameter="container",
        )
        validate_obsolete_resource_options(kwargs, "replace_container")
        reject_container_no_response(kwargs, "replace_container")
        reject_container_max_item_count(kwargs, "replace_container")
        response_hook = kwargs.pop("response_hook", None)
        if response_hook is not None and not callable(response_hook):
            raise TypeError("replace_container response_hook must be callable or None.")
        validate_response_hook_is_synchronous(response_hook, "replace_container")
        context = require_client_context(self._client_context)
        deadline = container_write_deadline(started, kwargs.get("timeout"), deadline)
        indexing_policy = kwargs.pop('indexing_policy', None)
        default_ttl = kwargs.pop('default_ttl', None)
        conflict_resolution_policy = kwargs.pop('conflict_resolution_policy', None)
        initial_headers = kwargs.pop('initial_headers', None)
        analytical_storage_ttl = kwargs.pop('analytical_storage_ttl', None)
        computed_properties = kwargs.pop('computed_properties', None)
        full_text_policy = kwargs.pop('full_text_policy', None)
        global_secondary_index = kwargs.pop('global_secondary_index', None)
        return_properties = kwargs.pop('return_properties', False)
        vector_embedding_policy = kwargs.pop('vector_embedding_policy', None)

        if initial_headers is not None:
            kwargs['initial_headers'] = initial_headers
        request_options = _build_options(kwargs, copy_options=True)
        kwargs.pop("etag", None)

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
            remaining_timeout(deadline)
            gsi_dict = await self._resolve_gsi_definition(global_secondary_index, deadline=deadline)
            parameters["globalSecondaryIndexDefinition"] = gsi_dict
            parameters["materializedViewDefinition"] = gsi_dict

        container_properties = await AsyncContainerHelper(context).replace_container(
            container_link, parameters, request_options, response_hook=response_hook, kwargs=kwargs, deadline=deadline,
        )
        _normalize_gsi_container_properties(container_properties)

        if not return_properties:
            return ContainerProxy(
                self._response_state, self.database_link, container_properties["id"],
                properties=container_properties, _client_context=self._client_context,
                _inference_client=self._inference_client)
        return ContainerProxy(
            self._response_state,
            self.database_link,
            container_properties["id"],
            properties=container_properties, _client_context=self._client_context,
            _inference_client=self._inference_client), container_properties

    @trace_operation_async(binding_operation="delete_container")
    @check_conditions(IF_MATCH)
    async def delete_container(
        self,
        container: Union[str, ContainerProxy, Mapping[str, Any]],
        *,
        initial_headers: Optional[dict[str, str]] = None,
        **kwargs: Any
    ) -> None:
        """Delete a container and its contents, returning ``None`` on success.

        A missing container raises ``CosmosResourceNotFoundError``. Only the
        container may be positional. ``session_token`` and ``populate_query_metrics``
        are rejected, including their ``sessionToken`` and ``populateQueryMetrics``
        entries in ``request_options`` or ``feed_options``.
        Unsupported settings raise ``TypeError``. ``retry_write`` must be omitted or
        ``None``, both as a keyword and inside ``request_options`` or ``feed_options``,
        because the SDK decides itself when to retry a write. ``max_item_count`` raises
        ``TypeError`` in any form, including ``maxItemCount``; this call returns no pages.
        ``no_response`` raises ``TypeError`` in any form, including
        ``responsePayloadOnWriteDisabled``; a delete returns no body to skip.

        Non-callable and declared async response hooks are rejected before a
        request, even though deletion is awaited. A valid hook runs once after
        success with copied headers and ``None`` as the body. Its exceptions
        propagate without repeating deletion.

        :param container: The ID (name) of the container to delete. You can either
            pass in the ID of the container to delete, a :class:`ContainerProxy` instance or
            a mapping of container properties containing ``id``.
        :type container: Union[str, ~azure.cosmos.aio.ContainerProxy, Mapping[str, Any]]
        :keyword dict[str, str] initial_headers: Initial headers to be sent as part of the request.
        :keyword str etag: The container version used with ``match_condition``.
        :keyword ~azure.core.MatchConditions match_condition: The condition applied to the ETag.
        :keyword float timeout: Operation timeout in seconds. One timeout covers any container
            lookup the SDK needs and the deletion. Accepts None or finite, non-boolean numeric
            seconds greater than or equal to one and less than 2**64. Expiry does not undo deletion.
        :keyword response_hook: A synchronous callable invoked with copied response headers and None.
        :paramtype response_hook: Callable[[Mapping[str, str], None], None]
        :raises TypeError: An argument or response hook is unsupported.
        :raises ValueError: The timeout or ETag condition is invalid.
        :raises ~azure.cosmos.exceptions.CosmosClientTimeoutError: The operation's timeout expires.
        :raises ~azure.cosmos.exceptions.CosmosHttpResponseError: If the container couldn't be deleted.
        :rtype: None
        """
        prepare_operation_kwargs(self, kwargs, headers=initial_headers, item_options_supported=False)
        validate_obsolete_resource_options(kwargs, "delete_container")
        context = require_client_context(self._client_context)
        reject_container_max_item_count(kwargs, "delete_container")
        reject_container_no_response(kwargs, "delete_container")
        if initial_headers is not None:
            kwargs['initial_headers'] = initial_headers
        response_hook = kwargs.pop("response_hook", None)
        if response_hook is not None and not callable(response_hook):
            raise TypeError("delete_container response_hook must be callable or None.")
        validate_response_hook_is_synchronous(response_hook, "delete_container")
        request_options = _build_options(kwargs, copy_options=True)
        kwargs.pop("etag", None)
        collection_link = self._get_container_link(container)
        await AsyncContainerHelper(context).delete_container(
            collection_link, request_options, response_hook=response_hook, kwargs=kwargs,
        )

    @trace_operation_async(
        binding_operation=BindingAlternatives((("read_database", "get_throughput"), ("get_throughput",)))
    )
    @check_conditions()
    async def get_throughput(
            self,
            *,
            response_hook: Optional[Callable[[Mapping[str, Any], list[dict[str, Any]]], None]] = None,
            read_consistency_strategy: Optional[str] = None,
            **kwargs: Any) -> ThroughputProperties:
        """Read the manual or autoscale throughput shared by this database.

        One timeout covers reading the database properties, if they are not already
        cached, and reading all of the database's throughput records (offers).

        :keyword str read_consistency_strategy: Read strategy override. None inherits the client default.
        :keyword response_hook: Called once after success with copied response
            headers and a list of offer dictionaries. Mutations do not change the result.
        :paramtype response_hook: Callable[[Mapping[str, Any], list[dict[str, Any]]], None]
        :keyword float timeout: Time limit in seconds for the whole operation, including
            metadata and all offer pages. None inherits the client default.
            Must be a finite number of seconds from 1 up to, but not including, 2**64.
        :returns: The database's configured manual or autoscale throughput.
        :raises ~azure.cosmos.exceptions.CosmosResourceNotFoundError:
            The database does not exist or has no shared throughput.
        :raises ~azure.cosmos.exceptions.CosmosHttpResponseError: The throughput could not be retrieved.
        :raises ValueError: The timeout is not valid.
        :raises TypeError: An availability strategy is set, or an unsupported keyword
            is passed.
        :rtype: ~azure.cosmos.ThroughputProperties
        """
        prepare_operation_kwargs(
            self, kwargs,
            read_consistency_strategy=read_consistency_strategy,
            item_options_supported=False,
        )

        async def get_properties(*, deadline: Optional[float] = None) -> dict[str, Any]:
            with delegate_operation(self, "read"):
                if deadline is None:
                    return await self._get_properties()
                return await self._get_properties(deadline=deadline)

        return await get_database_throughput_async(
            client_context=require_client_context(self._client_context),
            database_link=self.database_link,
            get_properties=get_properties,
            not_found_message="Could not find ThroughputProperties for database " + self.database_link,
            response_hook=response_hook,
            kwargs=kwargs,
        )

    @trace_operation_async(
        binding_operation=BindingAlternatives(
            (
                ("read_database", "get_throughput", "replace_throughput"),
                ("get_throughput", "replace_throughput"),
            )
        )
    )
    @check_conditions()
    async def replace_throughput(
        self,
        throughput: Union[int, ThroughputProperties],
        **kwargs: Any
    ) -> ThroughputProperties:
        """Replace the manual or autoscale throughput shared by this database.

        One time limit covers the lookups and the replacement.
        If no ThroughputProperties already exist for the database, an exception is raised.

        :param throughput: Manual RU/s as an integer, or manual/autoscale settings.
        :type throughput: Union[int, ~azure.cosmos.ThroughputProperties]
        :keyword response_hook: A callable invoked with the response metadata.
        :paramtype response_hook: Callable[[dict[str, str], dict[str, Any]], None]
        :raises ~azure.cosmos.exceptions.CosmosHttpResponseError: No throughput properties exist for the database
            or the throughput properties could not be updated.
        :returns: ThroughputProperties for the database, updated with new throughput.
        :rtype: ~azure.cosmos.offer.ThroughputProperties
        """
        prepare_operation_kwargs(self, kwargs, item_options_supported=False)

        async def get_properties(*, deadline: Optional[float] = None) -> dict[str, Any]:
            with delegate_operation(self, "read"):
                if deadline is None:
                    return await self._get_properties()
                return await self._get_properties(deadline=deadline)

        return await replace_database_throughput_async(
            client_context=require_client_context(self._client_context),
            database_link=self.database_link,
            get_properties=get_properties,
            throughput=throughput,
            not_found_message="Could not find ThroughputProperties for database " + self.database_link,
            response_hook=kwargs.pop("response_hook", None),
            kwargs=kwargs,
        )
