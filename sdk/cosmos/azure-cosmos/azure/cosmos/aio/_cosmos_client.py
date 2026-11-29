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

"""Provide the asynchronous CosmosClient used by the customer app.

The customer app supplies an account address, credential, and optional
settings. The client checks these inputs and saves them for later operations.

Create one CosmosClient for each account and reuse it for all operations.
For example, client = CosmosClient(url, credential=key) creates a client
for one account.
"""

import logging
from copy import copy, deepcopy
from typing import Any, Optional, Union, Mapping, Callable, overload, Literal

from azure.core.async_paging import AsyncItemPaged
from azure.core.credentials import TokenCredential
from azure.core.credentials_async import AsyncTokenCredential
from azure.core.pipeline.policies import RetryMode
from azure.core.tracing.decorator import distributed_trace
from azure.cosmos.offer import ThroughputProperties

from .._backend.capabilities import reject_removed_options, reject_rust_arguments, prepare_operation_kwargs
from .._backend.credentials import validate_credential
from .._backend.constants import is_rust_backend
from ._backend.binding_adapter import AsyncBindingAdapter
from .._backend.transport_settings import validate_client_runtime_settings
from ..runtime import CosmosRuntime
from .._base import build_options as _build_options
from .._helpers._request_database import prepare_create_database_options, validate_database_delete_kwargs
from .._constants import _Constants as Constants
from .._client_lifecycle import unwind_client_construction
from .._connection_policy import (
    copy_connection_policy,
    reject_rust_connection_policy_options,
    resolve_connection_policy_kwargs,
    resolve_retry_option,
)
from .._connection_string import parse_connection_string
from .._cosmos_responses import CosmosDict
from .._telemetry import log_exception_diagnostics, trace_operation_async
from .._diagnostic_logging import DiagnosticLogging
from ..documents import ConnectionPolicy
from ._backend.cosmos_backend import AsyncCosmosBackend
from .._helpers._client_context import CosmosClientContext, ClientOperationDefaults
from .._utils import _validate_enable_compact_utf8_item_writes, get_user_agent_async
from .._inference_client import InferenceClient, InferenceClientSettings
from ._inference_service_async import _InferenceService
from ._backend.factory import make_async_backend
from .._backend.factory import resolve_backend_name
from ._cosmos_client_connection_async import CosmosClientConnection, CredentialDict
from ._database import DatabaseProxy, _get_database_link
from ._helpers._database_operations import AsyncDatabaseHelper
from ._helpers._list_databases import list_databases as _list_databases
from ._helpers._list_databases import query_databases as _query_databases
from ._retry_utility_async import _ConnectionRetryPolicy

# pylint: disable=docstring-keyword-should-match-keyword-only

__all__ = ("CosmosClient",)

CredentialType = Union[
    AsyncTokenCredential, CredentialDict, str, Mapping[str, Any]
]

def _build_auth(credential: CredentialType) -> CredentialDict:
    auth: CredentialDict = {}
    if isinstance(credential, str):
        auth['masterKey'] = credential
    elif isinstance(credential, Mapping):
        auth['masterKey'] = credential['masterKey']
    elif isinstance(credential, (TokenCredential, AsyncTokenCredential)):
        auth['clientSecretCredential'] = credential
    else:
        raise TypeError(
            "Unrecognized credential type. Please supply the master key as a string "
            "or a dictionary containing 'masterKey', or any instance of a class implementing"
            " AsyncTokenCredential (see azure.identity module for specific implementations "
            "such as ClientSecretCredential).")
    return auth


def _build_connection_policy(kwargs: dict[str, Any]) -> ConnectionPolicy:
    # pylint: disable=protected-access
    policy = copy_connection_policy(kwargs.pop('connection_policy', None))

    # Connection config
    # `request_timeout` is supported as a legacy parameter later replaced by `connection_timeout`
    if 'request_timeout' in kwargs:
        policy.RequestTimeout = kwargs.pop('request_timeout') / 1000.0
    else:
        policy.RequestTimeout = kwargs.pop('connection_timeout', policy.RequestTimeout)

    policy.ConnectionMode = kwargs.pop('connection_mode', policy.ConnectionMode)
    if 'enable_endpoint_discovery' in kwargs:
        policy.EnableEndpointDiscovery = kwargs.pop('enable_endpoint_discovery')
    policy.PreferredLocations = copy(kwargs.pop('preferred_locations', policy.PreferredLocations))
    policy.ExcludedLocations = copy(kwargs.pop('excluded_locations', policy.ExcludedLocations))
    if 'multiple_write_locations' in kwargs:
        policy.UseMultipleWriteLocations = kwargs.pop('multiple_write_locations')

    # Retry config
    retry_options = policy.RetryOptions
    throttle_count = resolve_retry_option(
        kwargs, 'retry_throttle_total', 'retry_total', retry_options.MaxRetryAttemptCount
    )
    throttle_wait = resolve_retry_option(
        kwargs, 'throttle_retry_wait_threshold_seconds', 'retry_backoff_max', retry_options.MaxWaitTimeInSeconds
    )
    total_retries = kwargs.pop('retry_total', None)
    kwargs.pop('retry_throttle_total', None)
    retry_options._max_retry_attempt_count = throttle_count
    retry_options._fixed_retry_interval_in_milliseconds = \
        kwargs.pop('retry_fixed_interval', retry_options._fixed_retry_interval_in_milliseconds)
    max_backoff = kwargs.pop('retry_backoff_max', None)
    kwargs.pop('throttle_retry_wait_threshold_seconds', None)
    retry_options._max_wait_time_in_seconds = throttle_wait
    policy.RetryOptions = retry_options
    connection_retry = policy.ConnectionRetryConfiguration
    if not connection_retry:
        connection_retry = _ConnectionRetryPolicy(
            retry_total=total_retries,
            retry_connect=kwargs.pop('retry_connect', None),
            retry_read=kwargs.pop('retry_read', None),
            retry_status=kwargs.pop('retry_status', None),
            retry_backoff_max=max_backoff or retry_options._max_wait_time_in_seconds,
            retry_mode=kwargs.pop('retry_mode', RetryMode.Fixed),
            retry_on_status_codes=kwargs.pop('retry_on_status_codes', []),
            retry_backoff_factor=kwargs.pop('retry_backoff_factor', 1),
        )
    policy.ConnectionRetryConfiguration = connection_retry
    policy.ResponsePayloadOnWriteDisabled = kwargs.pop('no_response_on_write', False)
    policy.RetryNonIdempotentWrites = kwargs.pop(Constants.Kwargs.RETRY_WRITE, False)
    return policy


class CosmosClient:  # pylint: disable=client-accepts-api-version-keyword
    """The asynchronous Python client for one Azure Cosmos DB account.

    Use this client to obtain database objects and perform account-level
    database operations.

    It's recommended to maintain a single instance of CosmosClient per lifetime of the application which enables
        efficient connection management and performance.

    Clients in the same process share internal state, such as account details
    and the cached access token, only when they use the same account URL, the
    same credential, the same settings and the same runtime. For a token
    credential, "the same credential" means the same object: create the
    credential once and pass it to each client.

    Rust-backed construction records configuration without acquiring a driver or
    fetching account information. Entering ``async with`` awaits driver acquisition,
    including account setup when a new driver is needed. Without ``async with``,
    the first operation needing the driver performs that work. Construction alone
    does not validate credentials or network connectivity.

    :param str url: The URL of the Cosmos DB account.
    :param credential: An account key, a dictionary containing ``masterKey``,
        or a Microsoft Entra token credential. Resource-token dictionaries and
        permission lists are not supported by either backend.
    :type credential: Union[str, dict[str, str], ~azure.core.credentials_async.AsyncTokenCredential]
    :keyword str consistency_level: Consistency level to use for the session. Default value is None (account-level).
        More on consistency levels and possible values: https://aka.ms/cosmos-consistency-levels
    :keyword float timeout: Default overall operation budget in seconds, including retries.
        Rust requires a finite value >= 1 and < 2**64; individual calls may override it.
    :keyword runtime: A CosmosRuntime with the network connection settings, such as timeouts and
        proxy use. Several clients can share one. In async code, create it with
        ``await CosmosRuntime.create_async(...)`` so the event loop is not blocked. If omitted,
        the client uses a shared default runtime with default settings.
    :paramtype runtime: ~azure.cosmos.CosmosRuntime
    :keyword float connection_timeout: Not supported here. Passing it raises TypeError.
        To set how long to wait when opening a connection, use
        ConnectionPoolOptions(connection_timeout=...) with
        ``await CosmosRuntime.create_async(...)``, then pass that runtime with runtime=.
    :keyword str connection_mode: The connection mode for the client - currently only supports 'Gateway'.
    :keyword int retry_total: Maximum retry attempts for throttle (429) and connection retries on the legacy
        Python backend. Rust-backed clients reject this keyword with ``TypeError``; use ``retry_throttle_total``.
    :keyword object connection_retry_policy: Not an async custom-policy configuration route.
        Rust-backed clients reject this keyword with ``TypeError``, including ``None``.
    :keyword int retry_backoff_max: Maximum wait in seconds for throttle (429) and connection retries on the legacy
        Python backend. Rust-backed clients reject this keyword with ``TypeError``;
        use ``throttle_retry_wait_threshold_seconds``.
    :keyword float throttle_retry_wait_threshold_seconds: Threshold for ordinary throttle retry waiting,
        in seconds. This is not a fixed delay before each retry or an overall operation timeout.
        Rust can use remaining operation time for a final retry. Replaces ``retry_throttle_backoff_max``;
        the old name raises ``TypeError``. A non-None value takes precedence over ``retry_backoff_max``.
    :keyword int retry_fixed_interval: Fixed retry interval in milliseconds on the legacy Python backend.
        Rust-backed clients reject this keyword with ``TypeError``, including ``None`` and zero; omit it.
    :keyword int retry_read: Maximum number of socket read retry attempts on the legacy Python backend.
        Rust-backed clients currently reject this keyword with ``TypeError``, including ``None`` and zero.
    :keyword int retry_connect: Maximum number of connection error retry attempts on the legacy Python backend.
        Rust-backed clients currently reject this keyword with ``TypeError``, including ``None`` and zero.
    :keyword int retry_status: Accepted for compatibility on the legacy Python backend; does not configure Cosmos
        HTTP-status retries. Rust-backed clients reject this keyword with ``TypeError``.
    :keyword list[int] retry_on_status_codes: Accepted for compatibility on the legacy Python backend; does not
        select Cosmos retryable status codes. Rust-backed clients reject this keyword with ``TypeError``.
    :keyword str retry_mode: Legacy connection retry delay mode, fixed or exponential.
        Rust-backed clients reject this keyword with ``TypeError``, including ``None``; omit it.
    :keyword float retry_backoff_factor: Legacy connection retry delay factor.
        Rust-backed clients reject this keyword with ``TypeError``, including ``None`` and zero; omit it.
    :keyword bool retry_write: Indicates whether the SDK should automatically retry write operations for items, even if
        the operation is not guaranteed to be idempotent. This should only be enabled if the application can
        tolerate such risks or has logic to safely detect and handle duplicate operations. Rust-backed clients
        reject this keyword with ``TypeError``; the Rust driver chooses which write failures to retry.
    :keyword bool enable_endpoint_discovery: Enable endpoint discovery for
        geo-replicated database accounts on the legacy comparison backend (default: True).
        Explicit use is rejected on Rust-backed clients; Rust manages discovery.
    :keyword bool multiple_write_locations: Allow eligible multi-region writes on the
        legacy comparison backend (default: False). Explicit use is rejected on
        Rust-backed clients; Rust uses the account's multi-write capability.
    :keyword ~azure.cosmos.documents.ConnectionPolicy connection_policy:
        Grouped client connection settings. Supported preferred/excluded regions,
        and throttle retry limits also apply to the Rust backend. Explicit
        connection/read timeout overrides require migration to the runtime API.
        Individual keyword settings override grouped values; zero retry limits
        are honored. The supplied policy is not modified. Removed proxy/TLS
        settings are rejected even when supplied inside this object.
        Rust-backed async clients also reject any non-``None``
        ``ConnectionRetryConfiguration``; leave it at ``None`` for driver-managed retries.
    :keyword list[str] preferred_locations: The preferred locations for geo-replicated database accounts.
    :keyword list[str] excluded_locations: The excluded locations to be skipped from preferred locations. The locations
        in this list are specified as the names of the azure Cosmos locations like, 'West US', 'East US' and so on.
        If all preferred locations were excluded, primary/hub location will be used.
    :keyword bool enable_diagnostics_logging: Log available Rust response diagnostic
        summaries at INFO. This does not log every HTTP exchange. On the legacy
        comparison backend, enables the CosmosHttpLogging policy.
    :keyword ~logging.Logger logger: Python logger for diagnostics, overridable per
        operation. Rust defaults to ``azure.cosmos.diagnostics``; the customer app
        configures handlers and levels. Supplying a logger alone does not enable
        Rust summary logging.
    :keyword bool logging_enable: Log available Rust response diagnostic summaries
        at DEBUG, overridable per operation. If diagnostics logging is also enabled,
        emit one INFO record instead. Legacy retains detailed HTTP logging;
        Rust does not reconstruct original HTTP headers or bodies.
    :keyword dict[str, Any] tracing_attributes: Default attributes for Rust
        request-attempt spans, like legacy request-policy defaults. Per-operation
        ``tracing_attributes`` replaces these defaults and also labels the operation
        span; ``tracing_options["attributes"]`` takes precedence on matching keys.
        This does not enable tracing.
    :keyword callable network_span_namer: Legacy request-span naming callback.
        Rust-backed APIs reject this keyword, including ``None``, because they
        cannot supply the actual HTTP request to the callback. Omit it to use
        the existing ``cosmosdb.request`` attempt-span name.
    :keyword bool no_response_on_write: Indicates whether service should be instructed to skip sending
        response payloads for write operations on items by default unless specified differently per operation.
    :keyword int throughput_bucket: The desired throughput bucket for the client.
    :keyword str user_agent_suffix: Application label appended to the SDK's User-Agent.
        Rust supports up to 25 ASCII letters, digits, or ``-``, ``_``, ``.``, ``~``.
        Empty or ``None`` adds no label; invalid Rust suffixes raise ``ValueError``
        when the driver is prepared for use.
    :keyword str user_agent: Legacy User-Agent prefix; retains the SDK identification.
        The Rust driver does not support this setting. Explicit use, including
        empty strings and ``None``, raises ``TypeError`` on Rust-backed clients.
    :keyword bool user_agent_overwrite: Legacy control for replacing an existing
        User-Agent header with the configured header, not for removing SDK identification.
        The Rust driver does not support this setting. Explicit use, including
        ``False`` and ``None``, raises ``TypeError`` on Rust-backed clients.
    :keyword bool user_agent_use_env: Legacy control for appending ``AZURE_HTTP_USER_AGENT``.
        The Rust driver does not support this setting or append that environment label.
        Explicit use, including ``False`` and ``None``, raises ``TypeError`` on Rust-backed clients.
    :keyword Union[bool, dict[str, Any]] availability_strategy:
        Enables an availability strategy by using cross-region request hedging.
        Can be True (use default values: threshold_ms=500),
        False (disable hedging), or a dict with key ``threshold_ms``.
        Default value is False (hedging disabled).
    :paramtype availability_strategy: Union[bool, dict[str, Any]]
    :keyword int availability_strategy_max_concurrency: Legacy regional hedging task limit per customer call.
        Rust-backed clients reject this keyword with ``TypeError``, including ``None`` and zero;
        omit it to use driver-managed hedging without this Python concurrency limit.
    :keyword bool enable_compact_utf8_item_writes:
        Use compact UTF-8 when serializing item bodies for create, upsert, replace, patch, and transactional batch
        operations. The default is False.
    :keyword str utf8_decoding_mode:
        How Rust-backed operations handle invalid UTF-8 in response bodies.
        ``"Strict"`` rejects invalid bytes (the default); ``"Lossy"`` replaces them with U+FFFD.
        An operation's ``utf8_decoding_mode`` overrides this default. Lossy decoding does not repair malformed JSON.

    .. admonition:: Example:

        .. literalinclude:: ../samples/examples_async.py
            :start-after: [START create_client]
            :end-before: [END create_client]
            :language: python
            :dedent: 0
            :caption: Create a new instance of the Cosmos DB client:
            :name: create_client
    """

    @unwind_client_construction
    def __init__(
            self,
            url: str,
            credential: Union[str, dict[str, str], AsyncTokenCredential],
            *,
            consistency_level: Optional[str] = None,
            availability_strategy: Union[bool, dict[str, Any]] = False,
            runtime: Optional[CosmosRuntime] = None,
            **kwargs: Any
    ) -> None:
        """Prepare this client from the supplied account address and credential.

        Check the inputs and save them for later operations. No request is sent
        to the service here. A wrong key or address is reported by
        ``async with client:``, or by the first operation if ``async with`` is
        not used.

        If construction fails, the customer app does not receive a usable client.
        """
        validate_credential(credential)
        reject_removed_options(kwargs)
        self._url = url
        kwargs = resolve_connection_policy_kwargs(kwargs)
        # Choose which backend this client will use. A ``_backend=`` argument
        # wins; otherwise the COSMOS_BACKEND environment variable decides;
        # otherwise Rust is the default.
        backend_choice = resolve_backend_name(kwargs.pop("_backend", None))
        if backend_choice != "core-python":
            reject_rust_connection_policy_options(kwargs, is_async=True)
            validate_client_runtime_settings(dict(kwargs, runtime=runtime))
            reject_rust_arguments(kwargs, strategy=availability_strategy)
        fault_injection_rules = kwargs.pop("_fault_injection_rules", None)
        availability_strategy_max_concurrency: Optional[int] = kwargs.pop("availability_strategy_max_concurrency", None)
        kwargs.pop("proxy_allowed", None)
        # These startup settings are read, not removed, so that they are still
        # in kwargs when the legacy connection is built further down. Both need
        # them. See azure/cosmos/cosmos_client.py for the same handling.
        #
        # One difference from the sync client: here availability_strategy is a
        # real parameter with a default of False, so it is passed straight
        # through instead of being read out of kwargs. False or None means the
        # feature stays off; True or a dict carries the threshold that turns it
        # on. consistency_level comes from the named argument above, so that the
        # level the caller asked for actually reaches the driver rather than
        # every read quietly using whatever the account defaults to.
        chosen = make_async_backend(
            backend_choice,
            url=url,
            credential=credential,
            runtime=runtime,
            operation_timeout=kwargs.get("timeout"),
            preferred_locations=kwargs.get("preferred_locations"),
            excluded_locations=kwargs.get("excluded_locations"),
            throttling_max_retry_count=kwargs.get("retry_throttle_total"),
            throttling_max_retry_wait_time_seconds=kwargs.get("throttle_retry_wait_threshold_seconds"),
            availability_strategy=availability_strategy,
            user_agent_suffix=kwargs.get("user_agent_suffix"),
            consistency_level=consistency_level,
            utf8_decoding_mode=kwargs.pop("utf8_decoding_mode", None),
            fault_injection_rules=fault_injection_rules,
            headers=kwargs.get("headers"),
        )
        client_config = chosen._client_config if isinstance(chosen, AsyncBindingAdapter) else None
        self._adapter: AsyncCosmosBackend = chosen
        self._client_context: CosmosClientContext[AsyncCosmosBackend] = CosmosClientContext(
            chosen,
            ClientOperationDefaults(
                operation_timeout_seconds=kwargs.get("timeout") if chosen.name != "core-python" else None,
                priority=kwargs.get("priority"),
                throughput_bucket=kwargs.get("throughput_bucket"),
                hedging_threshold_ms=(
                    client_config.hedging_threshold_ms if client_config is not None else None
                ),
                no_response_on_write=bool(kwargs.get("no_response_on_write", False)),
                enable_compact_utf8_item_writes=_validate_enable_compact_utf8_item_writes(
                    kwargs.get("enable_compact_utf8_item_writes", False)
                ),
            ),
            diagnostic_logging=DiagnosticLogging(
                logger=kwargs.get("logger"),
                enable_diagnostics_logging=kwargs.get("enable_diagnostics_logging", False),
                logging_enable=kwargs.get("logging_enable", False),
            ),
            tracing_attributes=(
                deepcopy(dict(kwargs.get("tracing_attributes", {}))) if chosen.name != "core-python" else {}
            ),
        )
        logging.getLogger(__name__).debug(
            "Cosmos client constructed with default backend=%s",
            chosen.name,
        )

        auth = _build_auth(credential)
        enable_compact_utf8_item_writes = kwargs.pop("enable_compact_utf8_item_writes", False)
        connection_policy = _build_connection_policy(kwargs)
        self._inference_client = InferenceClient(
            InferenceClientSettings(
                aad_credentials=auth.get("clientSecretCredential"),
                request_timeout=connection_policy.InferenceRequestTimeout,
                retry_configuration=connection_policy.ConnectionRetryConfiguration,
                user_agent=get_user_agent_async(kwargs.get("user_agent_suffix")),
                enable_diagnostics_logging=kwargs.get("enable_diagnostics_logging", False),
            ),
            _InferenceService,
        )
        self.client_connection = CosmosClientConnection(
            _backend=chosen,
            _response_state=self._client_context.response_state,
            url_connection=url,
            auth=auth,
            consistency_level=consistency_level,
            connection_policy=connection_policy,
            availability_strategy=availability_strategy,
            availability_strategy_max_concurrency=availability_strategy_max_concurrency,
            enable_compact_utf8_item_writes=enable_compact_utf8_item_writes,
            **kwargs
        )
        # Retained item/feed paths use _client_context directly. Attach the adapter
        # under the legacy connection's _backend field for remaining coordinators.
        self.client_connection._backend = self._adapter  # pylint: disable=protected-access

    def __repr__(self) -> str:
        return "<CosmosClient [{}]>".format(self._url)[:1024]

    @trace_operation_async(
        binding_operation="initialize", operation_name="initialize", name_of_span="CosmosClient.__aenter__"
    )
    async def _initialize_rust(self) -> None:
        """Scope Rust driver acquisition separately from legacy entry and cleanup."""
        await self._adapter.initialize()

    async def __aenter__(self) -> "CosmosClient":
        """Prepare account-level state before running statements inside ``async with``.

        This does not load a selected container's metadata or partition map.

        :return: This initialized client.
        :rtype: ~azure.cosmos.aio.CosmosClient
        """
        try:
            if is_rust_backend(self._adapter):
                await self._initialize_rust()
            else:
                await self.client_connection.pipeline_client.__aenter__()
                await self.client_connection._setup()
        except BaseException as exc:
            if is_rust_backend(self._adapter):
                log_exception_diagnostics(self._client_context.diagnostic_logging, exc, "initialize")
            try:
                await self.close()
            except Exception:  # pylint: disable=broad-exception-caught
                # Cleanup must not replace the original context-entry failure.
                logging.getLogger(__name__).warning("Failed cleanup after async client entry", exc_info=True)
            raise
        return self

    async def __aexit__(self, *args) -> None:
        try:
            try:
                await self.client_connection._global_endpoint_manager.close() # pylint: disable=protected-access
            finally:
                await self.client_connection._close_pipeline(*args) # pylint: disable=protected-access
        finally:
            try:
                try:
                    await self._adapter.close()
                except Exception:  # pylint: disable=broad-except
                    logging.getLogger(__name__).warning("Failed closing async client backend", exc_info=True)
            finally:
                try:
                    self.client_connection._routing_map_provider.release()  # pylint: disable=protected-access
                except Exception:  # pylint: disable=broad-except
                    logging.getLogger(__name__).warning("Failed releasing async client routing state", exc_info=True)

    async def close(self) -> None:
        """Release local resources owned by this client, as on leaving an ``async with`` block.

        Finish outstanding operations before closing. This does not delete data
        or close the customer's credential. Other clients can continue using
        shared Rust resources. Safe to call multiple times; repeated calls wait
        for Rust cleanup already in progress.

        Backend cleanup failures are logged rather than raised. Errors closing
        the Python HTTP resources or account-refresh task can still raise.
        """
        await self.__aexit__()

    @classmethod
    def from_connection_string(
        cls,
        conn_str: str,
        *,
        consistency_level: Optional[str] = None,
        **kwargs: Any
    ) -> "CosmosClient":
        """Create a CosmosClient instance using key-based authentication.

        The connection string must contain both AccountEndpoint and AccountKey.
        A separate credential is not accepted, so there is only one source for the key.
        For a separate key or Microsoft Entra credential, use CosmosClient(url, credential=...).
        Other client settings are forwarded to the CosmosClient constructor.

        :param str conn_str: The connection string containing the account endpoint and key.
        :keyword str consistency_level:
            Default consistency level for requests made by this client. None uses the account default.
            More on consistency levels and possible values: https://aka.ms/cosmos-consistency-levels
        :returns: a CosmosClient instance
        :rtype: ~azure.cosmos.aio.CosmosClient
        :raises ValueError: The connection string is malformed or a required setting is missing or empty.
        :raises TypeError: The connection string is not a string, or a separate credential is supplied.
        """
        if "credential" in kwargs:
            raise TypeError(
                "from_connection_string() does not accept 'credential'; "
                "use CosmosClient(url, credential=...) for a separate credential."
            )
        settings = parse_connection_string(conn_str)
        return cls(
            url=settings['AccountEndpoint'],
            credential=settings['AccountKey'],
            consistency_level=consistency_level,
            **kwargs
        )

    @overload
    async def create_database(
        self,
        id: str,
        *,
        offer_throughput: Optional[Union[int, ThroughputProperties]] = None,
        initial_headers: Optional[dict[str, str]] = None,
        response_hook: Optional[Callable[[Mapping[str, Any], Mapping[str, Any]], None]] = None,
        throughput_bucket: Optional[int] = None,
        return_properties: Literal[False] = False,
        **kwargs: Any
    ) -> DatabaseProxy:
        """
        Create a new database with the given ID (name).

        :param str id: ID (name) of the database to create.
        :keyword Union[int, ~azure.cosmos.ThroughputProperties] offer_throughput: The provisioned throughput
            for this database.
        :keyword dict[str, str] initial_headers: Initial headers to be sent as part of the request.
        :keyword Callable[[Mapping[str, Any], Mapping[str, Any]], None] response_hook:
            A callable invoked with the response metadata and database properties.
        :keyword int throughput_bucket: The desired throughput bucket for the client.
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
        response_hook: Optional[Callable[[Mapping[str, Any], Mapping[str, Any]], None]] = None,
        throughput_bucket: Optional[int] = None,
        return_properties: Literal[True],
        **kwargs: Any
    ) -> tuple[DatabaseProxy, CosmosDict]:
        """
        Create a new database with the given ID (name).

        :param str id: ID (name) of the database to create.
        :keyword Union[int, ~azure.cosmos.ThroughputProperties] offer_throughput: The provisioned throughput
            for this database.
        :keyword dict[str, str] initial_headers: Initial headers to be sent as part of the request.
        :keyword Callable[[Mapping[str, Any], Mapping[str, Any]], None] response_hook:
            A callable invoked with the response metadata and database properties.
        :keyword int throughput_bucket: The desired throughput bucket for the client.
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
        response_hook: Optional[Callable[[Mapping[str, Any], Mapping[str, Any]], None]] = None,
        throughput_bucket: Optional[int] = None,
        return_properties: bool,
        **kwargs: Any,
    ) -> Union[DatabaseProxy, tuple[DatabaseProxy, CosmosDict]]: ...

    @trace_operation_async(binding_operation="create_database")
    # trace_operation_async already wraps Azure Core's distributed_trace_async.
    # pylint: disable-next=client-method-missing-tracing-decorator-async
    async def create_database( # pylint:disable=docstring-should-be-keyword
        self,
        id: str,
        *,
        offer_throughput: Optional[Union[int, 'ThroughputProperties']] = None,
        **kwargs: Any
    ) -> Union[DatabaseProxy, tuple[DatabaseProxy, CosmosDict]]:
        """
        Create a new database with the given ID (name).

        :param str id: ID (name) of the database to create.
        :keyword Union[int, ~azure.cosmos.ThroughputProperties] offer_throughput: The provisioned throughput
            for this database.
        :keyword dict[str, str] initial_headers: Initial headers to be sent as part of the request.
        :keyword Callable[[Mapping[str, Any], Mapping[str, Any]], None] response_hook:
            A callable invoked with the response metadata and database properties.
        :keyword int throughput_bucket: The desired throughput bucket for the client.
        :keyword bool return_properties: Specifies whether to return either a DatabaseProxy
            or a Tuple containing a DatabaseProxy and the associated database properties.
        :raises ~azure.cosmos.exceptions.CosmosResourceExistsError: Database with the given ID already exists.
        :returns: A DatabaseProxy instance representing the database or a tuple of DatabaseProxy
            and CosmosDict with the database properties.
        :rtype: ~azure.cosmos.aio.DatabaseProxy or tuple [~azure.cosmos.aio.DatabaseProxy, ~azure.cosmos.CosmosDict]
        :raises TypeError: An extra positional argument or an unsupported option is supplied.

        ``timeout`` is a finite, non-boolean number of seconds >= 1 and < 2**64.
        One budget covers preparation, driver setup, and execution. Cancellation
        waits for in-flight work to stop. Hook headers and properties are
        independent copies; the ordinary synchronous hook is not awaited.
        Hook failures do not retry or undo creation. Request-option dictionaries
        are not modified. Manual throughput and autoscale are mutually exclusive;
        an empty ThroughputProperties is invalid. Rust rejects unsupported options.

        Client priority and throughput-bucket defaults apply unless a per-call
        value or matching initial header overrides them. Nonempty typed options
        take precedence over matching initial headers, regardless of dictionary
        order. These request settings do not provision database capacity.
        Without a throughput input, no shared database throughput is requested.

        Only ``id`` may be positional. ``populate_query_metrics``, ``session_token``,
        ``etag``, and ``match_condition`` do not apply to database creation and are
        rejected, including when set to ``None``.

        .. admonition:: Example:

            .. literalinclude:: ../samples/examples_async.py
                :start-after: [START create_database]
                :end-before: [END create_database]
                :language: python
                :dedent: 0
                :caption: Create a database in the Cosmos DB account:
                :name: create_database
        """
        prepare_operation_kwargs(self, kwargs)
        return_properties = kwargs.pop("return_properties", False)
        response_hook = kwargs.pop("response_hook", None)

        request_options, deadline = prepare_create_database_options(
            kwargs, offer_throughput, defaults=self._client_context.defaults,
        )

        database = {"id": id}
        result = await AsyncDatabaseHelper(
            self.client_connection, self._adapter,
            response_state=self._client_context.response_state,
        ).create_database(
            database,
            request_options,
            response_hook=response_hook,
            kwargs=kwargs,
            deadline=deadline,
        )
        if not return_properties:
            return DatabaseProxy(self.client_connection, id=result["id"], properties=result,
                                 _client_context=self._client_context, _inference_client=self._inference_client)
        return DatabaseProxy(self.client_connection, id=result["id"], properties=result,
                             _client_context=self._client_context, _inference_client=self._inference_client), result

    @overload
    async def create_database_if_not_exists(  # pylint: disable=redefined-builtin
        self,
        id: str,
        *,
        offer_throughput: Optional[Union[int, ThroughputProperties]] = None,
        initial_headers: Optional[dict[str, str]] = None,
        response_hook: Optional[Callable[[Mapping[str, Any], Mapping[str, Any]], None]] = None,
        throughput_bucket: Optional[int] = None,
        return_properties: Literal[False] = False,
        **kwargs: Any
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
        :keyword Callable[[Mapping[str, Any], Mapping[str, Any]], None] response_hook:
            A callable invoked with the response metadata and database properties.
        :keyword int throughput_bucket: The desired throughput bucket for the client.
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
        response_hook: Optional[Callable[[Mapping[str, Any], Mapping[str, Any]], None]] = None,
        throughput_bucket: Optional[int] = None,
        return_properties: Literal[True],
        **kwargs: Any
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
        :keyword Callable[[Mapping[str, Any], Mapping[str, Any]], None] response_hook:
            A callable invoked with the response metadata and database properties.
        :keyword int throughput_bucket: The desired throughput bucket for the client.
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
        response_hook: Optional[Callable[[Mapping[str, Any], Mapping[str, Any]], None]] = None,
        throughput_bucket: Optional[int] = None,
        return_properties: bool,
        **kwargs: Any,
    ) -> Union[DatabaseProxy, tuple[DatabaseProxy, CosmosDict]]: ...

    @trace_operation_async(binding_operation=("read_database", "create_database", "read_database"))
    # trace_operation_async already wraps Azure Core's distributed_trace_async.
    # pylint: disable-next=client-method-missing-tracing-decorator-async
    async def create_database_if_not_exists( # pylint:disable=docstring-should-be-keyword
        self,
        id: str,
        *,
        offer_throughput: Optional[Union[int, 'ThroughputProperties']] = None,
        **kwargs: Any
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
        :keyword Callable[[Mapping[str, Any], Mapping[str, Any]], None] response_hook:
            A callable invoked with the response metadata and database properties.
        :keyword int throughput_bucket: The desired throughput bucket for the client.
        :keyword bool return_properties: Specifies whether to return either a DatabaseProxy
            or a Tuple containing a DatabaseProxy and the associated database properties.
        :raises ~azure.cosmos.exceptions.CosmosHttpResponseError: The database read or creation failed.
        :returns: A DatabaseProxy instance representing the database or a tuple of DatabaseProxy
            and CosmosDict with the database properties.
        :rtype: ~azure.cosmos.aio.DatabaseProxy or tuple [~azure.cosmos.aio.DatabaseProxy, ~azure.cosmos.CosmosDict]

        Only ``id`` may be positional. ``populate_query_metrics``, ``session_token``,
        ``etag``, and ``match_condition`` do not apply to this operation and raise
        ``TypeError``, including when set to ``None``.

        Database IDs use the same format validation as ``create_database``
        before the existence read. For example, ``"sales/"`` raises
        ``ValueError`` even when ``"sales"`` exists.

        If another caller creates the database between the read and creation
        attempt, read it once more and return it without changing its settings.
        Any error from that follow-up read is propagated.

        An explicit ``timeout`` is one budget across preparation, driver setup,
        read, creation, and conflict recovery. Timed-out request work is cancelled
        and awaited before returning; an already-started setup worker can finish
        separately. Throughput types, manual integer representation, and
        conflicting modes are checked before the existence read, even when the
        database exists. For example, nested ``offerThroughput="4000"`` raises
        ``TypeError``; use integer ``4000`` instead. Service capacity rules and
        serialized autoscale/header contents are not exhaustively checked locally.
        Conditional headers are not supported.
        The success hook is an ordinary synchronous callable, given independent
        copies of the final response's headers and properties outside the request
        timeout and retry handling.
        Async functions, async callable objects and their partials raise
        ``TypeError`` before the existence read.

        Client priority and throughput-bucket defaults apply to each step.
        Nonempty per-call typed options override matching initial headers;
        those headers override client defaults. ``None``/empty priority and
        ``None``/zero bucket do not disable an inherited client default.
        These settings do not allocate capacity. Without any throughput input,
        creation requests no shared database throughput; an existing database's
        allocation is never changed.
        """
        prepare_operation_kwargs(self, kwargs)
        return_properties = kwargs.pop("return_properties", False)
        response_hook = kwargs.pop("response_hook", None)
        request_options, deadline = prepare_create_database_options(
            kwargs, offer_throughput,
            operation_name="create_database_if_not_exists",
            defaults=self._client_context.defaults,
        )
        database = {"id": id}
        result = await AsyncDatabaseHelper(
            self.client_connection,
            self._adapter,
            response_state=self._client_context.response_state,
        ).create_database_if_not_exists(
            database,
            request_options,
            response_hook=response_hook,
            kwargs=kwargs,
            deadline=deadline,
        )
        database_proxy = DatabaseProxy(self.client_connection, id=result["id"], properties=result,
                                       _client_context=self._client_context, _inference_client=self._inference_client)
        if return_properties:
            return database_proxy, result
        return database_proxy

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
        :raises KeyError: If the properties mapping does not contain ``id``.
        """
        if isinstance(database, str):
            id_value = database
        elif isinstance(database, DatabaseProxy):
            id_value = database.id
        else:
            id_value = str(database['id'])
        return DatabaseProxy(self.client_connection, id_value, _client_context=self._client_context,
                             _inference_client=self._inference_client)

    @distributed_trace
    def list_databases(
        self,
        *,
        max_item_count: Optional[int] = None,
        initial_headers: Optional[dict[str, str]] = None,
        response_hook: Optional[Callable[[Mapping[str, Any]], None]] = None,
        throughput_bucket: Optional[int] = None,
        **kwargs: Any
    ) -> AsyncItemPaged[dict[str, Any]]:
        """List the databases in a Cosmos DB SQL database account.

        :keyword int max_item_count: Maximum number of databases requested per page, not a total result limit.
            Use a positive integer below ``2**63``, ``-1`` to let the service choose, or ``None`` to leave unset.
        :keyword str content_type: Content-Type request header. ``None`` or an empty string leaves it unset.
        :keyword float timeout: Timeout in seconds per public page fetch by default, not for
            draining the whole iterator. Rust supports finite numeric durations of at least
            one second within its duration range; ``None`` leaves the override unset.
        :keyword dict[str, str] initial_headers: Initial headers to be sent as part of the request.
        :keyword response_hook: A synchronous callable invoked once after each successfully fetched page,
            with a snapshot of that page's response headers. It is not called until iteration fetches a page.
        :keyword int throughput_bucket: The desired throughput bucket for the client.
        :paramtype response_hook: Callable[[Mapping[str, Any]], None]
        :returns: An AsyncItemPaged of database properties (dicts).
        :rtype: AsyncItemPaged[dict[str, Any]]

        Unsupported Rust page options raise during iteration instead of using
        the legacy transport. All settings are keyword-only. ``session_token``,
        ``populate_query_metrics``, ``availability_strategy`` and ``no_response``
        do not apply to database listing and are rejected,
        including explicit ``None`` or ``False`` and equivalent nested options.
        Settings are copied when this method is called. Each pager owns its bookmark.
        A page-fetch timeout includes driver setup and any empty service pages, but
        not application processing between delivered pages. Cancellation waits for
        the request task to stop; a started initialization worker can finish separately.
        Synchronous callbacks cannot be forcibly interrupted. Hook failures never retry
        a page. After a failed or cancelled fetch, use a new pager from the last
        successfully processed page's bookmark.
        Invalid timeouts/page sizes raise ``ValueError`` at listing construction.
        Page-size headers follow the same range checks; a non-``None``
        ``max_item_count`` takes precedence over the header.
        A non-callable hook raises ``TypeError``. Hook iteration-stop exceptions
        become ``RuntimeError`` rather than ending the listing silently.
        """
        prepare_operation_kwargs(self, kwargs, headers=initial_headers)
        if initial_headers is not None:
            kwargs["initial_headers"] = initial_headers
        if throughput_bucket is not None:
            kwargs["throughput_bucket"] = throughput_bucket
        if max_item_count is not None:
            kwargs["max_item_count"] = max_item_count
        kwargs["response_hook"] = response_hook
        return _list_databases(self, kwargs)

    @distributed_trace
    def query_databases(
        self,
        query: Optional[Union[str, dict[str, Any]]],
        *,
        parameters: Optional[list[dict[str, Any]]] = None,
        max_item_count: Optional[int] = None,
        initial_headers: Optional[dict[str, str]] = None,
        response_hook: Optional[Callable[[Mapping[str, Any]], None]] = None,
        throughput_bucket: Optional[int] = None,
        **kwargs: Any
    ) -> AsyncItemPaged[Any]:
        """Query the databases in a Cosmos DB SQL database account.

        Find databases by their metadata, not orders stored inside their containers.
        Constructing the iterator sends no request. Use ``async for`` to fetch results;
        do not await ``query_databases()`` itself.

        :param query: A nonempty SQL string or a dictionary with ``query`` and optional
            ``parameters``. This argument is required. Explicit ``None`` enumerates all
            databases for compatibility; prefer ``list_databases()`` for that purpose.
        :type query: Union[str, dict[str, Any], None]
        :keyword list[dict[str, Any]] parameters: Query parameters with ``name`` and ``value`` keys.
            Names start with ``@``. Supply parameters here or in the query dictionary, not both.
            Ignored when ``query`` is ``None``.
        :keyword int max_item_count: Requested maximum results per page, not a total limit.
            Use a positive integer below ``2**63``, ``-1`` for a service-selected size,
            or ``None`` to leave this argument unset.
        :keyword float timeout: Timeout in seconds per public page fetch, including setup,
            retries, and empty service pages. Time processing delivered results is excluded.
            Supply finite non-boolean seconds with ``1 <= timeout < 2**64``, or ``None``.
        :keyword dict[str, str] initial_headers: Initial headers to be sent as part of the request.
        :keyword response_hook: A synchronous callable invoked once per successfully fetched page
            with a separate snapshot of that page's response headers.
        :keyword int throughput_bucket: The desired throughput bucket for the client.
        :paramtype response_hook: Callable[[Mapping[str, Any]], None]
        :returns: An iterator of query results. ``SELECT *`` returns database-property dictionaries;
            projections determine the returned row shape.
        :rtype: AsyncItemPaged[Any]

        Only ``query`` may be positional; all optional settings are keyword-only.
        Query inputs and settings are copied at construction. Invalid query specifications,
        timeouts, and page sizes raise ``ValueError`` before iteration. Page-size headers
        use the same range checks; a non-``None`` named count takes precedence.
        A non-callable hook raises ``TypeError`` before any request.

        ``enable_cross_partition_query`` has been removed for database queries.
        Omit it rather than passing ``True``, ``False``, or ``None``; these raise
        ``TypeError``, as does its ``enableCrossPartitionQuery`` settings entry.
        This does not change the cross-partition option on ``ContainerProxy.query_items``.

        ``session_token``, ``populate_query_metrics``, ``availability_strategy``,
        ``no_response``, and ``content_type`` are
        rejected with ``TypeError``, including explicit ``None``/``False`` and nested equivalents.
        Unsupported Rust page options fail without switching to the legacy transport.

        Each pager owns its continuation. Hook failures do not replay pages; hook
        iteration-stop exceptions become ``RuntimeError``. After a failed or cancelled
        fetch, start a new pager from the last fully processed page's bookmark.
        Synchronous setup and callbacks cannot be forcibly interrupted; cancellation
        cleanup can delay return beyond the timeout.
        """
        prepare_operation_kwargs(self, kwargs, headers=initial_headers)
        if initial_headers is not None:
            kwargs["initial_headers"] = initial_headers
        if throughput_bucket is not None:
            kwargs['throughput_bucket'] = throughput_bucket
        if max_item_count is not None:
            kwargs["max_item_count"] = max_item_count
        kwargs["response_hook"] = response_hook
        return _query_databases(self, query, parameters, kwargs)

    @trace_operation_async(binding_operation="delete_database")
    # trace_operation_async already wraps Azure Core's distributed_trace_async.
    # pylint: disable-next=client-method-missing-tracing-decorator-async
    async def delete_database(
        self,
        database: Union[str, DatabaseProxy, dict[str, Any]],
        *,
        initial_headers: Optional[dict[str, str]] = None,
        response_hook: Optional[Callable[[Mapping[str, Any]], None]] = None,
        throughput_bucket: Optional[int] = None,
        **kwargs: Any
    ) -> None:
        """Delete the database with the given ID (name).

        :param database: The ID (name), dict representing the properties, or :class:`DatabaseProxy`
            instance of the database to delete.
        :type database: Union[str, ~azure.cosmos.DatabaseProxy, dict[str, Any]]
        :keyword dict[str, str] initial_headers: Initial headers to be sent as part of the request.
        :keyword response_hook: A synchronous callable invoked once after a successful delete
            with a separate snapshot of the response headers. Non-callable values other than
            ``None`` and asynchronous hooks raise ``TypeError`` before deletion.
        :keyword int throughput_bucket: The desired throughput bucket for the client.
        :paramtype response_hook: Callable[[Mapping[str, Any]], None]
        :keyword str etag: ETag to use with a matching condition.
        :keyword match_condition: Conditional request behavior. Use ``IfNotModified`` with
            ``etag`` to delete only if the database still has that ETag.
        :paramtype match_condition: ~azure.core.MatchConditions
        :keyword float timeout: Operation timeout in seconds. On Rust, driver setup
            and native execution share the remaining budget. A timeout does not undo
            a deletion already accepted by the service.
        :raises ~azure.cosmos.exceptions.CosmosHttpResponseError: If the database couldn't be deleted.
        :rtype: None

        Only ``database`` may be positional. ``session_token`` and
        ``populate_query_metrics`` are rejected, including explicit ``None`` or
        ``False``. Their ``sessionToken`` and ``populateQueryMetrics`` entries in
        ``request_options`` or ``feed_options`` are also rejected, even when both
        dictionaries are supplied. Conditional request arguments remain supported
        and are validated before dispatch. Unsupported Rust requests raise without
        using legacy transport.
        """
        prepare_operation_kwargs(self, kwargs, headers=initial_headers)
        validate_database_delete_kwargs(kwargs)
        if throughput_bucket is not None:
            kwargs['throughput_bucket'] = throughput_bucket
        if initial_headers is not None:
            kwargs["initial_headers"] = initial_headers
        request_options = _build_options(kwargs)
        # A wildcard match condition does not need an etag, so one may be left
        # over in kwargs after the options are built. Drop it.
        kwargs.pop("etag", None)
        if self._client_context.adapter.name != "core-python":
            self._client_context.defaults.apply_to_options(request_options)
        database_link = _get_database_link(database)
        await AsyncDatabaseHelper(self.client_connection, self._adapter).delete_database(
            database_link,
            request_options,
            response_hook=response_hook,
            kwargs=kwargs,
        )
