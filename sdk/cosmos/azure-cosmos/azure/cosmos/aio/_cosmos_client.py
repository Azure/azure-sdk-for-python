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

"""Create, read, and delete databases in the Azure Cosmos DB SQL API service.
"""

import logging
from typing import Any, Callable, Sequence, Optional, Union, Mapping, overload, Literal, TYPE_CHECKING, cast

from azure.core import MatchConditions
from azure.core.credentials_async import AsyncTokenCredential
from azure.core.tracing.decorator import distributed_trace
from azure.core.tracing.decorator_async import distributed_trace_async

from azure.cosmos.offer import ThroughputProperties
from .._utils import id_from_properties
from .._helpers._arguments import call_options, UNSET, Unset
from .._helpers._resource_conditions import resource_arguments, IF_MATCH
from .._backend._resource_request import resource_options, request_async as resource_request
from .._helpers._resource_paging import resource_pager
from .._helpers._resource_create import create_if_absent_async as create_if_absent
from .._backend.credentials import resolve_credential
from ._cosmos_client_connection_async import CosmosClientConnection, CredentialDict
from ._database import DatabaseProxy, _get_database_link
from .._base import _set_throughput_options
from .._backend.item_client import ItemOperationClient
from .._backend.runtime_settings import validate_client_runtime_settings
from .._cosmos_responses import CosmosDict, CosmosAsyncItemPaged
from .._connection_policy import (
    build_connection_policy,
    reject_removed_options,
    validate_client_keywords,
    reject_unsupported_client_arguments,
    reject_unsupported_connection_options,
    resolve_connection_policy_kwargs,
)
from .._connection_string import parse_connection_string
from ..cosmos_client import _CONNECTION_STRING_CREDENTIAL_ERROR
from ..diagnostics import CosmosDiagnostics
from ..documents import ConnectionPolicy
from ..runtime import CosmosRuntime
from .._helpers._removed_attributes import (
    REMOVED_CLIENT_ATTRIBUTES,
    DELETE_HEADERS,
    PAGER_HEADERS,
    PROPERTIES_HEADERS,
    missing_attribute,
    validate_operation_keywords,
)

# pylint: disable=docstring-keyword-should-match-keyword-only

__all__ = ("CosmosClient",)

def _build_auth(credential: Any) -> CredentialDict:
    """Check the credential and return it in the form the async client connection expects.

    :param credential: An account key, a dictionary with "masterKey", or a sync or async token credential.
    :type credential: typing.Any
    :return: The account key under "masterKey", or the token credential under "clientSecretCredential".
    :rtype: dict
    """
    master_key, token_credential = resolve_credential(credential, allow_async=True)
    if master_key is not None:
        return {"masterKey": master_key}
    return {"clientSecretCredential": cast(AsyncTokenCredential, token_credential)}


class CosmosClient:  # pylint: disable=client-accepts-api-version-keyword
    """A client-side logical representation of an Azure Cosmos DB account.

    Use this client to configure and execute requests to the Azure Cosmos DB service.

    It's recommended to maintain a single instance of CosmosClient per lifetime of the application which enables
        efficient connection management and performance.

    Creating a client checks the credential's form but sends no request to the service.
        A wrong key or an unreachable account is reported by the first operation.

    :param str url: The URL of the Cosmos DB account.
    :param credential: An account key, a dictionary containing ``masterKey``, or a Microsoft Entra
        token credential. Resource-token dictionaries and permission lists are not supported.
    :type credential: Union[str, dict[str, str], ~azure.core.credentials_async.AsyncTokenCredential]
    :keyword str read_consistency_strategy: Default strategy for point reads: Default, Eventual, Session,
        LatestCommitted, or GlobalStrong. Use ``None`` to keep the default strategy.
    :keyword float timeout: Default time limit for each operation, in seconds, including retries.
        Use a finite, non-negative number below ``2**64`` when converted to ``float``.
        Values below one second round up to one second. Individual calls can override the default.
    :keyword runtime: A CosmosRuntime with the network connection settings, such as timeouts and
        proxy use. Several clients can share one. If omitted, the client uses a shared default
        runtime with default settings.
    :paramtype runtime: ~azure.cosmos.CosmosRuntime
    :keyword float connection_timeout: Not supported here. Passing it raises TypeError.
        To set how long to wait when opening a connection, use
        ConnectionPoolOptions(connection_timeout=...) with CosmosRuntime.create(),
        then pass that runtime with runtime=.
    :keyword str connection_mode: The connection mode for the client - currently only supports 'Gateway'.
    :keyword int retry_total: Not supported. Passing it raises ``TypeError``, even with ``None``.
        Use ``retry_throttle_total``.
    :keyword retry_options: Not supported. Passing it raises ``TypeError``, even with ``None``.
        Use ``retry_throttle_total`` and ``throttle_retry_wait_threshold_seconds``.
    :keyword response_hook: Not supported. Passing it raises ``TypeError``, even with ``None``.
        Read response headers with ``get_response_headers()`` on each operation's result or pager.
    :keyword int retry_throttle_total: Maximum number of retries for a request throttled by the service
        (HTTP 429). Defaults to 9 retries. Use an integer from 0 to 2**32 - 1; 0 turns these retries off.
    :keyword object connection_retry_policy: Not supported. Passing it raises ``TypeError``, even with
        ``None``. The SDK retries failed connections itself.
    :keyword int retry_backoff_max: Not supported. Passing it raises ``TypeError``, even with ``None``.
        Use ``throttle_retry_wait_threshold_seconds``.
    :keyword float throttle_retry_wait_threshold_seconds: Threshold for the total time spent waiting
        between retries after HTTP 429 responses. Defaults to 30 seconds. This isn't a deadline:
        the client can use remaining operation time for a final retry. The old name
        ``retry_throttle_backoff_max`` raises ``TypeError``.
    :keyword int retry_fixed_interval: Not supported. Passing it raises ``TypeError``, even with
        ``None`` or zero. Fixed throttle retry intervals are not supported.
    :keyword int retry_read: Not supported. Passing it raises ``TypeError``, even with ``None``.
        The SDK has no read retry count setting.
    :keyword int retry_connect: Not supported. Passing it raises ``TypeError``, even with ``None``.
        The SDK has no connection retry count setting.
    :keyword int retry_status: Not supported. Passing it raises ``TypeError``, even with ``None``.
        The SDK chooses which status codes to retry.
    :keyword list[int] retry_on_status_codes: Not supported. Passing it raises ``TypeError``, even
        with ``None``. The SDK chooses which status codes to retry.
    :keyword str retry_mode: Not supported. Passing it raises ``TypeError``, even with ``None``.
        The SDK has no connection-retry delay setting.
    :keyword float retry_backoff_factor: Not supported. Passing it raises ``TypeError``, even with
        ``None``. The SDK has no connection-retry delay setting.
    :keyword int retry_write: Not supported. Passing it raises ``TypeError``, even with
        ``None``. The SDK chooses which write failures to retry.
    :keyword bool enable_endpoint_discovery: Not supported. Passing it raises ``TypeError``, even with
        the default value. The SDK chooses regions from the account settings.
    :keyword bool multiple_write_locations: Not supported. Passing it raises ``TypeError``, even with
        the default value. The SDK chooses regions from the account settings.
    :keyword ~azure.cosmos.documents.ConnectionPolicy connection_policy:
        Grouped client settings. The preferred and excluded regions and the HTTP 429 retry
        limits are used; a keyword setting wins over the same policy field, and zero retry
        limits are kept. Setting removed fields such as ``RequestTimeout``,
        ``ReadTimeout`` or the proxy and TLS fields, raises ``TypeError``; set connection
        timeouts with ConnectionPoolOptions on a CosmosRuntime. The policy object is not changed.
    :keyword list[str] preferred_locations: The preferred locations for geo-replicated database accounts.
    :keyword list[str] excluded_locations: The excluded locations to be skipped from preferred locations. The locations
        in this list are specified as the names of the azure Cosmos locations like, 'West US', 'East US' and so on.
        If all preferred locations were excluded, primary/hub location will be used.
    :keyword logging.Logger logger: Logger for operation and page summaries. Defaults to
        ``azure.cosmos.diagnostics``. Failures log at ``WARNING``. Cancellations and successes
        after a retry, throttling, or a region switch log at ``INFO``. Ordinary successes
        produce no summary.
    :keyword diagnostics_handler: Synchronous function that receives diagnostics for each
        completed operation or page fetch, independently of logging. It runs before the
        operation returns or raises. Its execution time is excluded from ``duration_ms``.
        The function runs on the event loop. Slow work blocks other tasks. Don't pass an async function.
    :kwtype diagnostics_handler: Callable[[~azure.cosmos.diagnostics.CosmosDiagnostics], None]
    :keyword bool no_response_on_write: Set to ``True`` to skip item bodies on writes or ``False`` to return them.
        By default, create, upsert, and replace omit the body; patch returns the updated item.
        This also controls transactional batch write bodies. A per-call ``no_response`` overrides this option.
    :keyword int throughput_bucket: The throughput bucket for every request from this client.
        A value set on an individual call overrides it.
    :keyword Literal["High", "Low"] priority: Default priority for every request from this client.
        Once the provisioned throughput is reached, low priority requests are throttled before high
        priority requests. Feature must first be enabled at the account level. A value set on an
        individual call overrides it.
    :keyword Literal["Strict", "Lossy"] utf8_decoding_mode: What to do when text in a response isn't
        valid UTF-8. ``"Strict"`` (the default) fails the operation. ``"Lossy"`` replaces each invalid
        sequence with the Unicode replacement character (U+FFFD). A value set on an individual call
        overrides it.
    :keyword str user_agent_suffix: Application label added to the end of the SDK's User-Agent.
        Use up to 25 characters: ASCII letters, digits, ``-``, ``_``, ``.`` or ``~``.
        An empty string or ``None`` adds no label. Any other type raises ``TypeError``, and a
        string that is too long or has another character raises ``ValueError``, when you
        create the client.
    :keyword str user_agent: Not supported. Passing it raises ``TypeError``, even with an empty
        string or ``None``. The SDK sets the user agent itself; use ``user_agent_suffix`` to add
        an application label.
    :keyword bool user_agent_overwrite: Not supported. Passing it raises ``TypeError``, even with
        ``False`` or ``None``. The SDK sets the user agent itself.
    :keyword bool user_agent_use_env: Not supported. Passing it raises ``TypeError``, even with
        ``False`` or ``None``. The SDK does not add ``AZURE_HTTP_USER_AGENT`` to the user agent.
    :keyword callable network_span_namer: Not supported. Passing it raises ``TypeError``, even with
        ``None``. The SDK cannot pass the HTTP request to this callback.
    :keyword Union[bool, dict[str, Any]] availability_strategy:
        By default, eligible reads can go to a second region if the first hasn't responded.
        With ``None`` or no setting, the client waits one second or half the operation timeout,
        whichever is shorter. Without a timeout, it waits one second. Pass ``True`` or ``{}``
        for a 500 ms delay, a dict with ``threshold_ms`` for a custom delay, or ``False`` to
        disable hedging. ``AZURE_COSMOS_HEDGING_ENABLED`` overrides the on/off setting.
    :paramtype availability_strategy: Union[bool, dict[str, Any]]
    :keyword int availability_strategy_max_concurrency: Not supported. Passing it raises ``TypeError``,
        even with ``None``. The SDK manages requests to other regions itself.
    :keyword bool enable_compact_utf8_item_writes:
        Use compact UTF-8 when serializing item bodies for create, upsert, replace, patch, and transactional batch
        operations. The default is False.

    .. admonition:: Example:

        .. literalinclude:: ../samples/examples_async.py
            :start-after: [START create_client]
            :end-before: [END create_client]
            :language: python
            :dedent: 0
            :caption: Create a new instance of the Cosmos DB client:
            :name: create_client
    """

    @validate_client_keywords(is_async=True, credential_error=_CONNECTION_STRING_CREDENTIAL_ERROR)
    def __init__(  # pylint: disable=missing-client-constructor-parameter-kwargs
        self,
        url: str,
        credential: Union[str, dict[str, str], AsyncTokenCredential],
        *,
        read_consistency_strategy: Optional[str] = None,
        availability_strategy: Optional[Union[bool, dict[str, Any]]] = None,
        runtime: Optional[CosmosRuntime] = None,
        connection_policy: Optional[ConnectionPolicy] = None,
        connection_mode: Optional[Literal["Gateway", 0]] = None,
        preferred_locations: Union[Sequence[str], None, Unset] = UNSET,
        excluded_locations: Union[Sequence[str], None, Unset] = UNSET,
        headers: Optional[Mapping[str, str]] = None,
        priority: Optional[Literal["High", "Low"]] = None,
        throughput_bucket: Optional[int] = None,
        timeout: Optional[float] = None,
        retry_throttle_total: Optional[int] = None,
        throttle_retry_wait_threshold_seconds: Optional[float] = None,
        no_response_on_write: Optional[bool] = None,
        enable_compact_utf8_item_writes: bool = False,
        logger: Optional[logging.Logger] = None,
        diagnostics_handler: Optional[Callable[[CosmosDiagnostics], None]] = None,
        user_agent_suffix: Optional[str] = None,
        utf8_decoding_mode: Optional[Literal["Strict", "Lossy"]] = None,
    ) -> None:
        """Instantiate a new CosmosClient."""
        kwargs = call_options(
            connection_policy=connection_policy, connection_mode=connection_mode, headers=headers,
            priority=priority, throughput_bucket=throughput_bucket, timeout=timeout,
            retry_throttle_total=retry_throttle_total,
            throttle_retry_wait_threshold_seconds=throttle_retry_wait_threshold_seconds,
            no_response_on_write=no_response_on_write,
            user_agent_suffix=user_agent_suffix, utf8_decoding_mode=utf8_decoding_mode,
        )
        if preferred_locations is not UNSET:
            kwargs["preferred_locations"] = preferred_locations
        if excluded_locations is not UNSET:
            kwargs["excluded_locations"] = excluded_locations
        auth = _build_auth(credential)
        reject_removed_options(kwargs)
        kwargs = resolve_connection_policy_kwargs(kwargs)
        reject_unsupported_connection_options(kwargs, is_async=True)
        validate_client_runtime_settings(dict(kwargs, runtime=runtime))
        reject_unsupported_client_arguments(kwargs, strategy=availability_strategy)
        item_client = ItemOperationClient(kwargs, read_consistency_strategy, availability_strategy, runtime)
        connection_policy = build_connection_policy(kwargs)
        self.client_connection = CosmosClientConnection(
            url_connection=url,
            auth=auth,
            item_client=item_client,
            logger=logger,
            diagnostics_handler=diagnostics_handler,
            connection_policy=connection_policy,
            availability_strategy=False if availability_strategy is None else availability_strategy,
            enable_compact_utf8_item_writes=enable_compact_utf8_item_writes,
            **kwargs
        )

    def __repr__(self) -> str:
        return "<CosmosClient [{}]>".format(self.client_connection.url_connection)[:1024]

    if not TYPE_CHECKING:
        # Hidden from type checkers so they still report misspelled attribute names.
        def __getattr__(self, name):
            raise missing_attribute(self, name, REMOVED_CLIENT_ATTRIBUTES)

    async def __aenter__(self) -> "CosmosClient":
        return self

    async def __aexit__(self, *args) -> None:
        await self.client_connection.close()

    async def close(self) -> None:
        """Close this instance of CosmosClient."""
        await self.__aexit__()

    @classmethod
    @validate_client_keywords(is_async=True, credential_error=_CONNECTION_STRING_CREDENTIAL_ERROR)
    def from_connection_string(
        cls,
        conn_str: str,
        *,
        read_consistency_strategy: Optional[str] = None,
        runtime: Optional[CosmosRuntime] = None,
        availability_strategy: Optional[Union[bool, dict[str, Any]]] = None,
        connection_policy: Optional[ConnectionPolicy] = None,
        connection_mode: Optional[Literal["Gateway", 0]] = None,
        preferred_locations: Union[Sequence[str], None, Unset] = UNSET,
        excluded_locations: Union[Sequence[str], None, Unset] = UNSET,
        headers: Optional[Mapping[str, str]] = None,
        priority: Optional[Literal["High", "Low"]] = None,
        throughput_bucket: Optional[int] = None,
        timeout: Optional[float] = None,
        retry_throttle_total: Optional[int] = None,
        throttle_retry_wait_threshold_seconds: Optional[float] = None,
        no_response_on_write: Optional[bool] = None,
        enable_compact_utf8_item_writes: bool = False,
        logger: Optional[logging.Logger] = None,
        diagnostics_handler: Optional[Callable[[CosmosDiagnostics], None]] = None,
        user_agent_suffix: Optional[str] = None,
        utf8_decoding_mode: Optional[Literal["Strict", "Lossy"]] = None,
    ) -> 'CosmosClient':
        """Create a CosmosClient instance from a connection string.

        The connection string can be copied from the Azure portal. It must contain both
        AccountEndpoint and AccountKey. A separate credential is not accepted; for a separate key
        or a Microsoft Entra credential, use CosmosClient(url, credential=...). Other keyword
        arguments are passed to the CosmosClient constructor.

        :param str conn_str: The connection string containing the account endpoint and key.
        :keyword str read_consistency_strategy: Default strategy for point reads.
        :keyword logging.Logger logger: Logger for operation and page summaries. Defaults to
            ``azure.cosmos.diagnostics``.
        :keyword diagnostics_handler: Synchronous function that receives diagnostics for each
            completed operation or page fetch, independently of logging.
        :kwtype diagnostics_handler: Callable[[~azure.cosmos.diagnostics.CosmosDiagnostics], None]
        :returns: a CosmosClient instance
        :rtype: ~azure.cosmos.aio.CosmosClient
        :raises ValueError: The connection string is malformed, or a required setting is missing or blank.
        :raises TypeError: The connection string is not a string, or a separate credential is given.
        """
        settings = parse_connection_string(conn_str)
        return cls(
            url=settings['AccountEndpoint'],
            credential=settings['AccountKey'],
            read_consistency_strategy=read_consistency_strategy,
            runtime=runtime,
            availability_strategy=availability_strategy,
            connection_policy=connection_policy,
            connection_mode=connection_mode,
            preferred_locations=preferred_locations,
            excluded_locations=excluded_locations,
            headers=headers,
            priority=priority,
            throughput_bucket=throughput_bucket,
            timeout=timeout,
            retry_throttle_total=retry_throttle_total,
            throttle_retry_wait_threshold_seconds=throttle_retry_wait_threshold_seconds,
            no_response_on_write=no_response_on_write,
            enable_compact_utf8_item_writes=enable_compact_utf8_item_writes,
            logger=logger, diagnostics_handler=diagnostics_handler,
            user_agent_suffix=user_agent_suffix,
            utf8_decoding_mode=utf8_decoding_mode,
        )

    @overload
    async def create_database(
        self,
        id: str,
        *,
        offer_throughput: Optional[Union[int, ThroughputProperties]] = None,
        initial_headers: Optional[dict[str, str]] = None,
        throughput_bucket: Optional[int] = None,
        return_properties: Literal[False] = False,
        content_type: Optional[str] = None,
        priority: Optional[Literal["High", "Low"]] = None,
        excluded_locations: Optional[Sequence[str]] = None,
        offer_enable_ru_per_minute_throughput: Optional[bool] = None,
        disable_ru_per_minute_usage: Optional[bool] = None,
        timeout: Optional[float] = None,
        tracing_options: Optional[Mapping[str, Any]] = None,
        tracing_attributes: Optional[Mapping[str, Any]] = None,
    ) -> DatabaseProxy:
        """
        Create a new database with the given ID (name).

        :param str id: ID (name) of the database to create.
        :keyword Union[int, ~azure.cosmos.ThroughputProperties] offer_throughput: The provisioned throughput
            for this database.
        :keyword dict[str, str] initial_headers: Initial headers to be sent as part of the request.
        :keyword int throughput_bucket: The throughput bucket to use for this request.
        :keyword bool return_properties: Specifies whether to return either a DatabaseProxy
            or a Tuple containing a DatabaseProxy and the associated database properties.
        :raises ~azure.cosmos.exceptions.CosmosResourceExistsError: Database with the given ID already exists.
        :returns: A `DatabaseProxy` instance representing the database.
        :rtype: ~azure.cosmos.aio.DatabaseProxy

        .. admonition:: Example:

            .. literalinclude:: ../samples/examples_async.py
                :start-after: [START create_database]
                :end-before: [END create_database]
                :language: python
                :dedent: 0
                :caption: Create a database in the Cosmos DB account:
                :name: create_database
        """
        ...

    @overload
    async def create_database(
        self,
        id: str,
        *,
        offer_throughput: Optional[Union[int, ThroughputProperties]] = None,
        initial_headers: Optional[dict[str, str]] = None,
        throughput_bucket: Optional[int] = None,
        return_properties: Literal[True],
        content_type: Optional[str] = None,
        priority: Optional[Literal["High", "Low"]] = None,
        excluded_locations: Optional[Sequence[str]] = None,
        offer_enable_ru_per_minute_throughput: Optional[bool] = None,
        disable_ru_per_minute_usage: Optional[bool] = None,
        timeout: Optional[float] = None,
        tracing_options: Optional[Mapping[str, Any]] = None,
        tracing_attributes: Optional[Mapping[str, Any]] = None,
    ) -> tuple[DatabaseProxy, CosmosDict]:
        """
        Create a new database with the given ID (name).

        :param str id: ID (name) of the database to create.
        :keyword Union[int, ~azure.cosmos.ThroughputProperties] offer_throughput: The provisioned throughput
            for this database.
        :keyword dict[str, str] initial_headers: Initial headers to be sent as part of the request.
        :keyword int throughput_bucket: The throughput bucket to use for this request.
        :keyword bool return_properties: Specifies whether to return either a DatabaseProxy
            or a Tuple containing a DatabaseProxy and the associated database properties.
        :raises ~azure.cosmos.exceptions.CosmosResourceExistsError: Database with the given ID already exists.
        :returns: A tuple of `DatabaseProxy` and CosmosDict with the database properties.
        :rtype: tuple [~azure.cosmos.aio.DatabaseProxy, ~azure.cosmos.CosmosDict]

        .. admonition:: Example:

            .. literalinclude:: ../samples/examples_async.py
                :start-after: [START create_database]
                :end-before: [END create_database]
                :language: python
                :dedent: 0
                :caption: Create a database in the Cosmos DB account:
                :name: create_database
        """
        ...

    @overload
    async def create_database(
        self,
        id: str,
        *,
        offer_throughput: Optional[Union[int, "ThroughputProperties"]] = None,
        initial_headers: Optional[dict[str, str]] = None,
        throughput_bucket: Optional[int] = None,
        return_properties: bool,
        content_type: Optional[str] = None,
        priority: Optional[Literal["High", "Low"]] = None,
        excluded_locations: Optional[Sequence[str]] = None,
        offer_enable_ru_per_minute_throughput: Optional[bool] = None,
        disable_ru_per_minute_usage: Optional[bool] = None,
        timeout: Optional[float] = None,
        tracing_options: Optional[Mapping[str, Any]] = None,
        tracing_attributes: Optional[Mapping[str, Any]] = None,
    ) -> Union[DatabaseProxy, tuple[DatabaseProxy, CosmosDict]]: ...

    @validate_operation_keywords(PROPERTIES_HEADERS)
    @distributed_trace_async
    async def create_database( # pylint: disable=docstring-should-be-keyword, unused-argument, client-method-missing-kwargs
        self,
        id: str,
        *,
        offer_throughput: Optional[Union[int, 'ThroughputProperties']] = None,
        initial_headers: Optional[dict[str, str]] = None,
        throughput_bucket: Optional[int] = None,
        return_properties: bool = False,
        content_type: Optional[str] = None,
        priority: Optional[Literal["High", "Low"]] = None,
        excluded_locations: Optional[Sequence[str]] = None,
        offer_enable_ru_per_minute_throughput: Optional[bool] = None,
        disable_ru_per_minute_usage: Optional[bool] = None,
        timeout: Optional[float] = None,
        tracing_options: Optional[Mapping[str, Any]] = None,
        tracing_attributes: Optional[Mapping[str, Any]] = None,
    ) -> Union[DatabaseProxy, tuple[DatabaseProxy, CosmosDict]]:
        """
        Create a new database with the given ID (name).

        :param str id: ID (name) of the database to create.
        :keyword Union[int, ~azure.cosmos.ThroughputProperties] offer_throughput: The provisioned throughput
            for this database.
        :keyword dict[str, str] initial_headers: Initial headers to be sent as part of the request.
        :keyword int throughput_bucket: The throughput bucket to use for this request.
        :keyword bool return_properties: Specifies whether to return either a DatabaseProxy
            or a Tuple containing a DatabaseProxy and the associated database properties.
        :keyword str content_type: Content-Type request header. ``None`` leaves it unset.
        :keyword Literal["High", "Low"] priority: Priority based execution allows users to set a priority for each
            request. Once the user has reached their provisioned throughput, low priority requests are throttled
            before high priority requests start getting throttled. Feature must first be enabled at the account
            level.
        :keyword Sequence[str] excluded_locations: Excluded locations to be skipped from preferred locations. The
            locations in this list are specified as the names of the azure Cosmos locations like, 'West US', 'East
            US' and so on. If all preferred locations were excluded, primary/hub location will be used. This
            excluded_location will override existing excluded_locations in client level.
        :raises ~azure.cosmos.exceptions.CosmosResourceExistsError: Database with the given ID already exists.
        :returns: A DatabaseProxy instance representing the database or a tuple of DatabaseProxy
            and CosmosDict with the database properties.
        :rtype: ~azure.cosmos.aio.DatabaseProxy or tuple [~azure.cosmos.aio.DatabaseProxy, ~azure.cosmos.CosmosDict]
        :raises TypeError: An extra positional argument or an unsupported option is supplied.

        ``timeout`` is a finite, non-boolean number of seconds >= 0 and < 2**64. A value below
        one second, including zero, is raised to one second.
        One time limit covers input checks, the client's one-time preparation, and the
        request. Cancellation waits for in-flight work to stop. Request-option dictionaries
        are not modified. Manual throughput and autoscale are mutually exclusive;
        an empty ThroughputProperties is invalid. Unsupported options raise ``TypeError``.

        Client priority and throughput-bucket defaults apply unless a per-call
        value or matching initial header overrides them. Nonempty typed options
        take precedence over matching initial headers, regardless of dictionary
        order. These request settings do not provision database capacity.
        Without a throughput input, no shared database throughput is requested.

        Only ``id`` may be positional. ``populate_query_metrics`` and ``session_token``
        do not apply to database creation and raise ``TypeError``, including when set
        to ``None``. ``etag`` and ``match_condition`` also raise ``TypeError``; setting
        them to ``None`` counts as not setting them.

        .. admonition:: Example:

            .. literalinclude:: ../samples/examples_async.py
                :start-after: [START create_database]
                :end-before: [END create_database]
                :language: python
                :dedent: 0
                :caption: Create a database in the Cosmos DB account:
                :name: create_database
        """
        kwargs = resource_arguments("create_database",
            offer_enable_ru_per_minute_throughput=offer_enable_ru_per_minute_throughput,
            disable_ru_per_minute_usage=disable_ru_per_minute_usage,
            initial_headers=initial_headers, throughput_bucket=throughput_bucket, content_type=content_type,
            priority=priority, excluded_locations=excluded_locations, timeout=timeout,
        )
        return await self._create_database(id, offer_throughput, return_properties, **kwargs)

    async def _create_database(self, id, offer_throughput, return_properties, **kwargs):
        request_options = resource_options(kwargs)
        _set_throughput_options(offer=offer_throughput, request_options=request_options)
        result = await resource_request(self.client_connection, "create_database", "",
                                  {"id": id}, request_options, kwargs)
        if not return_properties:
            return DatabaseProxy(self.client_connection, id=result["id"], properties=result)
        return  DatabaseProxy(self.client_connection, id=result["id"], properties=result), result

    @overload
    async def create_database_if_not_exists(  # pylint: disable=redefined-builtin
        self,
        id: str,
        *,
        offer_throughput: Optional[Union[int, ThroughputProperties]] = None,
        initial_headers: Optional[dict[str, str]] = None,
        throughput_bucket: Optional[int] = None,
        return_properties: Literal[False] = False,
        content_type: Optional[str] = None,
        priority: Optional[Literal["High", "Low"]] = None,
        excluded_locations: Optional[Sequence[str]] = None,
        offer_enable_ru_per_minute_throughput: Optional[bool] = None,
        disable_ru_per_minute_usage: Optional[bool] = None,
        timeout: Optional[float] = None,
        tracing_options: Optional[Mapping[str, Any]] = None,
        tracing_attributes: Optional[Mapping[str, Any]] = None,
    ) -> DatabaseProxy:
        """
        Create the database if it does not exist already.

        If the database already exists, the existing settings are returned.

        ..note::
            This function does not check or update existing database settings or
            offer throughput if they differ from what is passed in.

        :param str id: ID (name) of the database to read or create.
        :keyword Union[int, ~azure.cosmos.ThroughputProperties] offer_throughput: The provisioned throughput
            for this database.
        :keyword dict[str, str] initial_headers: Initial headers to be sent as part of the request.
        :keyword int throughput_bucket: The throughput bucket to use for this request.
        :keyword bool return_properties: Specifies whether to return either a DatabaseProxy
            or a Tuple containing a DatabaseProxy and the associated database properties.
        :raises ~azure.cosmos.exceptions.CosmosHttpResponseError: The database read or creation failed.
        :returns: A DatabaseProxy instance representing the database.
        :rtype: ~azure.cosmos.aio.DatabaseProxy
        """
        ...

    @overload
    async def create_database_if_not_exists(  # pylint: disable=redefined-builtin
        self,
        id: str,
        *,
        offer_throughput: Optional[Union[int, ThroughputProperties]] = None,
        initial_headers: Optional[dict[str, str]] = None,
        throughput_bucket: Optional[int] = None,
        return_properties: Literal[True],
        content_type: Optional[str] = None,
        priority: Optional[Literal["High", "Low"]] = None,
        excluded_locations: Optional[Sequence[str]] = None,
        offer_enable_ru_per_minute_throughput: Optional[bool] = None,
        disable_ru_per_minute_usage: Optional[bool] = None,
        timeout: Optional[float] = None,
        tracing_options: Optional[Mapping[str, Any]] = None,
        tracing_attributes: Optional[Mapping[str, Any]] = None,
    ) -> tuple[DatabaseProxy, CosmosDict]:
        """
        Create the database if it does not exist already.

        If the database already exists, the existing settings are returned.

        ..note::
            This function does not check or update existing database settings or
            offer throughput if they differ from what is passed in.

        :param str id: ID (name) of the database to read or create.
        :keyword Union[int, ~azure.cosmos.ThroughputProperties] offer_throughput: The provisioned throughput
            for this database.
        :keyword dict[str, str] initial_headers: Initial headers to be sent as part of the request.
        :keyword int throughput_bucket: The throughput bucket to use for this request.
        :keyword bool return_properties: Specifies whether to return either a DatabaseProxy
            or a Tuple containing a DatabaseProxy and the associated database properties.
        :raises ~azure.cosmos.exceptions.CosmosHttpResponseError: The database read or creation failed.
        :returns: A tuple of DatabaseProxy and CosmosDict with the database properties.
        :rtype: tuple [~azure.cosmos.aio.DatabaseProxy, ~azure.cosmos.CosmosDict]
        """
        ...

    @overload
    async def create_database_if_not_exists(
        self,
        id: str,
        *,
        offer_throughput: Optional[Union[int, "ThroughputProperties"]] = None,
        initial_headers: Optional[dict[str, str]] = None,
        throughput_bucket: Optional[int] = None,
        return_properties: bool,
        content_type: Optional[str] = None,
        priority: Optional[Literal["High", "Low"]] = None,
        excluded_locations: Optional[Sequence[str]] = None,
        offer_enable_ru_per_minute_throughput: Optional[bool] = None,
        disable_ru_per_minute_usage: Optional[bool] = None,
        timeout: Optional[float] = None,
        tracing_options: Optional[Mapping[str, Any]] = None,
        tracing_attributes: Optional[Mapping[str, Any]] = None,
    ) -> Union[DatabaseProxy, tuple[DatabaseProxy, CosmosDict]]: ...

    @validate_operation_keywords(PROPERTIES_HEADERS)
    @distributed_trace_async
    async def create_database_if_not_exists( # pylint: disable=docstring-should-be-keyword, unused-argument, client-method-missing-kwargs
        self,
        id: str,
        *,
        offer_throughput: Optional[Union[int, 'ThroughputProperties']] = None,
        initial_headers: Optional[dict[str, str]] = None,
        throughput_bucket: Optional[int] = None,
        return_properties: bool = False,
        content_type: Optional[str] = None,
        priority: Optional[Literal["High", "Low"]] = None,
        excluded_locations: Optional[Sequence[str]] = None,
        offer_enable_ru_per_minute_throughput: Optional[bool] = None,
        disable_ru_per_minute_usage: Optional[bool] = None,
        timeout: Optional[float] = None,
        tracing_options: Optional[Mapping[str, Any]] = None,
        tracing_attributes: Optional[Mapping[str, Any]] = None,
    ) -> Union[DatabaseProxy, tuple[DatabaseProxy, CosmosDict]]:
        """
        Create the database if it does not exist already.

        If the database already exists, the existing settings are returned.

        ..note::
            This function does not check or update existing database settings or
            offer throughput if they differ from what is passed in.

        :param str id: ID (name) of the database to read or create.
        :keyword Union[int, ~azure.cosmos.ThroughputProperties] offer_throughput: The provisioned throughput
            for this database.
        :keyword dict[str, str] initial_headers: Initial headers to be sent as part of the request.
        :keyword int throughput_bucket: The throughput bucket to use for this request.
        :keyword bool return_properties: Specifies whether to return either a DatabaseProxy
            or a Tuple containing a DatabaseProxy and the associated database properties.
        :keyword str content_type: Content-Type request header. ``None`` leaves it unset.
        :keyword Literal["High", "Low"] priority: Priority based execution allows users to set a priority for each
            request. Once the user has reached their provisioned throughput, low priority requests are throttled
            before high priority requests start getting throttled. Feature must first be enabled at the account
            level.
        :keyword Sequence[str] excluded_locations: Excluded locations to be skipped from preferred locations. The
            locations in this list are specified as the names of the azure Cosmos locations like, 'West US', 'East
            US' and so on. If all preferred locations were excluded, primary/hub location will be used. This
            excluded_location will override existing excluded_locations in client level.
        :raises ~azure.cosmos.exceptions.CosmosHttpResponseError: The database read or creation failed.
        :returns: A DatabaseProxy instance representing the database or a tuple of DatabaseProxy
            and CosmosDict with the database properties.
        :rtype: ~azure.cosmos.aio.DatabaseProxy or tuple [~azure.cosmos.aio.DatabaseProxy, ~azure.cosmos.CosmosDict]

        Only ``id`` may be positional. ``populate_query_metrics`` and ``session_token``
        do not apply to this operation and raise ``TypeError``, including when set
        to ``None``. ``etag`` and ``match_condition`` also raise ``TypeError``; setting
        them to ``None`` counts as not setting them.

        Database IDs use the same format validation as ``create_database``
        before the existence read. For example, ``"sales/"`` raises
        ``ValueError`` even when ``"sales"`` exists.

        If another caller creates the database between the read and creation
        attempt, read it once more and return it without changing its settings.
        Any error from that follow-up read is propagated.

        An explicit ``timeout`` is one time limit across input checks, the client's one-time preparation,
        read, creation, and conflict recovery. Timed-out request work is cancelled
        and awaited before returning; an already-started setup worker can finish
        separately. Throughput types, manual integer representation, and
        conflicting modes are checked before the existence read, even when the
        database exists. For example, nested ``offerThroughput="4000"`` raises
        ``TypeError``; use integer ``4000`` instead. The SDK does not check service
        capacity limits or the full contents of autoscale settings and headers;
        the service checks those.
        Conditional headers are not supported.

        Client priority and throughput-bucket defaults apply to each step.
        Nonempty per-call typed options override matching initial headers;
        those headers override client defaults. ``None``/empty priority and
        ``None``/zero bucket do not disable an inherited client default.
        These settings do not allocate capacity. Without any throughput input,
        creation requests no shared database throughput; an existing database's
        allocation is never changed.
        """
        kwargs = resource_arguments("create_database_if_not_exists",
            offer_enable_ru_per_minute_throughput=offer_enable_ru_per_minute_throughput,
            disable_ru_per_minute_usage=disable_ru_per_minute_usage,
            initial_headers=initial_headers, throughput_bucket=throughput_bucket, content_type=content_type,
            priority=priority, excluded_locations=excluded_locations, timeout=timeout,
        )
        proxy = self.get_database_client(id)

        def create():
            return self._create_database(
                id,
                offer_throughput=offer_throughput,
                return_properties=return_properties,
                **kwargs
            )

        return await create_if_absent(proxy, create, kwargs, return_properties, offer_throughput)

    def get_database_client(self, database: Union[str, DatabaseProxy, Mapping[str, Any]]) -> DatabaseProxy:
        """Return a local proxy for a database without checking its existence.

        This method makes no service request. It always creates a new proxy attached
        to this client. An existing proxy supplies only its ID, not its connection
        or cached properties. Properties mappings supply only ``id``, which is
        converted to a string; other properties are not cached.
        Call this method without ``await``; await the returned proxy's service operations.

        :param database: The ID (name), a mapping of properties containing ``id``,
            or a :class:`~azure.cosmos.aio.DatabaseProxy` instance.
        :type database: Union[str, ~azure.cosmos.aio.DatabaseProxy, Mapping[str, Any]]
        :returns: A new async `DatabaseProxy` instance attached to this client.
        :rtype: ~azure.cosmos.aio.DatabaseProxy
        :raises TypeError: If ``database`` is not a string, DatabaseProxy, or mapping.
        :raises KeyError: If the properties mapping does not contain ``id``.
        :raises ValueError: If the ID is empty, or is ``None`` in a properties mapping.
        """
        if isinstance(database, str):
            id_value = database
        elif isinstance(database, DatabaseProxy):
            id_value = database.id
        else:
            id_value = str(id_from_properties(database, "database", "get_database_client"))
        if id_value == "":
            raise ValueError("get_database_client() needs a database ID; got an empty string.")
        return DatabaseProxy(self.client_connection, id_value)

    @validate_operation_keywords(PAGER_HEADERS)
    @distributed_trace
    def list_databases(  # pylint: disable=unused-argument, client-method-missing-kwargs
        self,
        *,
        max_item_count: Optional[int] = None,
        initial_headers: Optional[dict[str, str]] = None,
        throughput_bucket: Optional[int] = None,
        read_consistency_strategy: Optional[str] = None,
        utf8_decoding_mode: Optional[Literal["Strict", "Lossy"]] = None,
        continuation: Optional[str] = None,
        timeout_scope: Literal["page", "operation"] = "page",
        priority: Optional[Literal["High", "Low"]] = None,
        excluded_locations: Optional[Sequence[str]] = None,
        timeout: Optional[float] = None,
        tracing_options: Optional[Mapping[str, Any]] = None,
        tracing_attributes: Optional[Mapping[str, Any]] = None,
    ) -> CosmosAsyncItemPaged:
        """List the databases in a Cosmos DB SQL database account.

        :keyword str read_consistency_strategy: Read strategy override. None inherits the client default.
        :keyword Literal["Strict", "Lossy"] utf8_decoding_mode: Reject invalid UTF-8 (Strict) or replace invalid
            bytes (Lossy). None inherits the client setting.
        :keyword int max_item_count: Maximum number of databases requested per page, not a total result limit.
            Use a positive integer up to ``2147483647``, ``-1`` to let the service choose, or ``None`` to leave unset.
        :keyword float timeout: Time limit in seconds for each page fetch by default. With an
            operation-wide timeout, all pages share one deadline. Use a finite number of at least
            0 that stays below ``2**64`` when converted to ``float``.
            A value below one second, including zero, is raised to one second.
            ``None`` leaves the override unset.
        :keyword dict[str, str] initial_headers: Initial headers to be sent as part of the request.
        :keyword int throughput_bucket: The throughput bucket to use for this request.
        :keyword str continuation: A continuation token saved from an earlier page of the same listing or query.
            Results resume after that page.
        :keyword Literal["page", "operation"] timeout_scope: ``"page"`` (the default) applies ``timeout`` to each
            page fetch. ``"operation"`` applies it to the whole listing.
        :keyword Literal["High", "Low"] priority: Priority based execution allows users to set a priority for each
            request. Once the user has reached their provisioned throughput, low priority requests are throttled
            before high priority requests start getting throttled. Feature must first be enabled at the account
            level.
        :keyword Sequence[str] excluded_locations: Excluded locations to be skipped from preferred locations. The
            locations in this list are specified as the names of the azure Cosmos locations like, 'West US', 'East
            US' and so on. If all preferred locations were excluded, primary/hub location will be used. This
            excluded_location will override existing excluded_locations in client level.
        :returns: An AsyncItemPaged of database properties (dicts).
        :rtype: CosmosAsyncItemPaged

        All settings are keyword-only. Passing ``session_token``, ``populate_query_metrics``,
        ``no_response``, ``content_type`` or ``availability_strategy`` raises ``TypeError``
        when this method is called, even if the value is ``None`` or ``False``.
        Removed options such as ``read_timeout`` also
        raise ``TypeError`` at call time. Unrecognized keywords raise ``TypeError`` when this method is called.
        Settings are copied when this method is called. Each pager keeps its own continuation token.
        Each page fetch includes any client setup and empty service pages it needs.
        Cancellation waits for the page request to stop, but shared client setup may
        finish later. After a failed or cancelled fetch, use a new pager from the last
        successfully processed page's continuation token.
        Invalid timeouts/page sizes raise ``ValueError`` at listing construction.
        Page-size headers follow the same range checks; a non-``None``
        ``max_item_count`` takes precedence over the header.
        """
        kwargs = resource_arguments("list_databases",
            utf8_decoding_mode=utf8_decoding_mode,
            initial_headers=initial_headers, continuation=continuation,
            timeout_scope=timeout_scope, priority=priority, excluded_locations=excluded_locations, timeout=timeout,
            tracing_options=tracing_options, tracing_attributes=tracing_attributes,
        )
        if throughput_bucket is not None:
            kwargs["throughput_bucket"] = throughput_bucket
        if read_consistency_strategy is not None:
            kwargs['read_consistency_strategy'] = read_consistency_strategy
        if max_item_count is not None:
            kwargs["max_item_count"] = max_item_count
        return resource_pager(self.client_connection, "list_databases", "",
                              None, kwargs, asynchronous=True)

    @validate_operation_keywords(PAGER_HEADERS)
    @distributed_trace
    def query_databases(  # pylint: disable=unused-argument, client-method-missing-kwargs
        self,
        query: Optional[Union[str, dict[str, Any]]],
        *,
        parameters: Optional[Union[list[dict[str, Any]], tuple[dict[str, Any], ...]]] = None,
        max_item_count: Optional[int] = None,
        initial_headers: Optional[dict[str, str]] = None,
        throughput_bucket: Optional[int] = None,
        read_consistency_strategy: Optional[str] = None,
        continuation: Optional[str] = None,
        timeout_scope: Literal["page", "operation"] = "page",
        priority: Optional[Literal["High", "Low"]] = None,
        excluded_locations: Optional[Sequence[str]] = None,
        timeout: Optional[float] = None,
        tracing_options: Optional[Mapping[str, Any]] = None,
        tracing_attributes: Optional[Mapping[str, Any]] = None,
    ) -> CosmosAsyncItemPaged:
        """Query the databases in a Cosmos DB SQL database account.

        Find databases by their metadata, not orders stored inside their containers.
        Constructing the iterator sends no request. Use ``async for`` to fetch results;
        do not await ``query_databases()`` itself.

        :keyword str read_consistency_strategy: Read strategy override. None inherits the client default.
        :param query: A nonempty SQL string or a dictionary with ``query`` and optional
            ``parameters``. This argument is required. Explicit ``None`` enumerates all
            databases for compatibility; prefer ``list_databases()`` for that purpose.
        :type query: Union[str, dict[str, Any], None]
        :keyword parameters: Query parameters with ``name`` and ``value`` keys.
            Names start with ``@``. Supply parameters here or in the query dictionary, not both.
            Passing parameters (even ``[]``) with ``query=None`` raises ``ValueError``, so a
            lost query never returns every database.
        :paramtype parameters: Union[list[dict[str, Any]], tuple[dict[str, Any], ...]]
        :keyword int max_item_count: Requested maximum results per page, not a total limit.
            Use a positive integer up to ``2147483647``, ``-1`` for a service-selected size,
            or ``None`` to leave this argument unset.
        :keyword float timeout: Time limit in seconds for each page fetch by default, including
            setup, retries, and empty service pages. An operation-wide timeout also counts
            time spent processing results between pages.
            Use ``None`` or a finite number of at least 0 that stays below ``2**64`` when
            converted to ``float``. Booleans are not accepted.
            A value below one second, including zero, is raised to one second.
        :keyword dict[str, str] initial_headers: Initial headers to be sent as part of the request.
        :keyword int throughput_bucket: The throughput bucket to use for this request.
        :keyword str continuation: A continuation token saved from an earlier page of the same listing or query.
            Results resume after that page.
        :keyword Literal["page", "operation"] timeout_scope: ``"page"`` (the default) applies ``timeout`` to each
            page fetch. ``"operation"`` applies it to the whole listing.
        :keyword Literal["High", "Low"] priority: Priority based execution allows users to set a priority for each
            request. Once the user has reached their provisioned throughput, low priority requests are throttled
            before high priority requests start getting throttled. Feature must first be enabled at the account
            level.
        :keyword Sequence[str] excluded_locations: Excluded locations to be skipped from preferred locations. The
            locations in this list are specified as the names of the azure Cosmos locations like, 'West US', 'East
            US' and so on. If all preferred locations were excluded, primary/hub location will be used. This
            excluded_location will override existing excluded_locations in client level.
        :returns: An iterator of query results. ``SELECT *`` returns database-property dictionaries;
            projections determine the returned row shape.
        :rtype: CosmosAsyncItemPaged

        Only ``query`` may be positional; all optional settings are keyword-only.
        Query inputs and settings are copied at construction. Invalid query specifications,
        timeouts, and page sizes raise ``ValueError`` before iteration. Page-size headers
        use the same range checks; a non-``None`` named count takes precedence.

        ``session_token``, ``populate_query_metrics``, ``no_response``, and ``content_type`` are rejected with
        ``TypeError`` when this method is called, including explicit ``None`` or ``False``. Passing
        ``availability_strategy``, even as ``None`` or ``False``, raises ``TypeError``. Removed options such as
        ``read_timeout`` also raise ``TypeError`` at call time. Unrecognized keywords raise ``TypeError`` when
        this method is called.

        Each pager owns its continuation. After a failed or cancelled fetch, start a
        new pager from the last fully processed page's continuation token.
        Synchronous setup cannot be forcibly interrupted; cancellation
        cleanup can delay return beyond the timeout.
        """
        kwargs = resource_arguments("query_databases",
            initial_headers=initial_headers, continuation=continuation, timeout_scope=timeout_scope,
            priority=priority, excluded_locations=excluded_locations, timeout=timeout,
            tracing_options=tracing_options, tracing_attributes=tracing_attributes,
        )
        if throughput_bucket is not None:
            kwargs['throughput_bucket'] = throughput_bucket
        if read_consistency_strategy is not None:
            kwargs['read_consistency_strategy'] = read_consistency_strategy
        if max_item_count is not None:
            kwargs["max_item_count"] = max_item_count
        return resource_pager(
            self.client_connection, "query_databases", "", query, kwargs,
            asynchronous=True, parameters=parameters,
        )

    @validate_operation_keywords(DELETE_HEADERS)
    @distributed_trace_async
    async def delete_database(  # pylint: disable=unused-argument, client-method-missing-kwargs
        self,
        database: Union[str, DatabaseProxy, Mapping[str, Any]],
        *,
        initial_headers: Optional[dict[str, str]] = None,
        throughput_bucket: Optional[int] = None,
        etag: Optional[str] = None,
        match_condition: Optional[MatchConditions] = None,
        if_match: Optional[str] = None,
        access_condition: Optional[Mapping[str, str]] = None,
        content_type: Optional[str] = None,
        priority: Optional[Literal["High", "Low"]] = None,
        excluded_locations: Optional[Sequence[str]] = None,
        timeout: Optional[float] = None,
        tracing_options: Optional[Mapping[str, Any]] = None,
        tracing_attributes: Optional[Mapping[str, Any]] = None,
    ) -> CosmosDict:
        """Delete the database with the given ID (name).

        :param database: The ID (name), mapping of database properties, or :class:`DatabaseProxy`
            instance of the database to delete.
        :type database: Union[str, ~azure.cosmos.aio.DatabaseProxy, Mapping[str, Any]]
        :keyword dict[str, str] initial_headers: Initial headers to be sent as part of the request.
        :keyword int throughput_bucket: The throughput bucket to use for this request.
        :keyword str etag: ETag to use with a matching condition.
        :keyword match_condition: Conditional request behavior. Use ``IfNotModified`` with
            ``etag`` to delete only if the database still has that ETag.
        :paramtype match_condition: ~azure.core.MatchConditions
        :keyword float timeout: Operation timeout in seconds. The time limit also covers the
            client's one-time preparation. A timeout does not undo a deletion already accepted
            by the service.
        :keyword str content_type: Content-Type request header. ``None`` leaves it unset.
        :keyword Literal["High", "Low"] priority: Priority based execution allows users to set a priority for each
            request. Once the user has reached their provisioned throughput, low priority requests are throttled
            before high priority requests start getting throttled. Feature must first be enabled at the account
            level.
        :keyword Sequence[str] excluded_locations: Excluded locations to be skipped from preferred locations. The
            locations in this list are specified as the names of the azure Cosmos locations like, 'West US', 'East
            US' and so on. If all preferred locations were excluded, primary/hub location will be used. This
            excluded_location will override existing excluded_locations in client level.
        :raises ~azure.cosmos.exceptions.CosmosHttpResponseError: If the database couldn't be deleted.
        :returns: An empty CosmosDict.
            Call ``get_response_headers()`` on it to read the response headers, such as the request charge.
        :rtype: ~azure.cosmos.CosmosDict[str, Any]

        Only ``database`` may be positional. ``session_token`` and ``populate_query_metrics`` are rejected,
        including explicit ``None`` or ``False``. Conditional request arguments are checked before the request
        is sent. Unsupported options raise ``TypeError``.
        """
        kwargs = resource_arguments("delete_database", IF_MATCH,
            initial_headers=initial_headers, etag=etag, match_condition=match_condition, if_match=if_match,
            access_condition=access_condition, content_type=content_type, priority=priority,
            excluded_locations=excluded_locations, timeout=timeout,
        )
        if throughput_bucket is not None:
            kwargs['throughput_bucket'] = throughput_bucket
        request_options = resource_options(kwargs)
        database_link = _get_database_link(database)
        return await resource_request(self.client_connection, "delete_database", database_link,
                                  None, request_options, kwargs)
