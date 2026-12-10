# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for
# license information.
# -------------------------------------------------------------------------
"""Objects that carry one client's shared state to its database and container objects.

CosmosClient creates one CosmosClientContext. The client's database and
container objects keep that same context and use it on every call. It holds
the client's adapter, per-call defaults (ClientOperationDefaults), the latest
response headers (ClientLastResponseHeaders), and logging and tracing settings.

Creating these objects does not send any request. Sync and async clients use
the same classes.
"""
from __future__ import annotations

import asyncio  # pylint: disable=do-not-import-asyncio
from _thread import LockType
from dataclasses import dataclass, field
from threading import Lock
from typing import TYPE_CHECKING, Any, Generic, Mapping, Optional, TypeVar
from weakref import WeakValueDictionary

from azure.core.utils import CaseInsensitiveDict

from .._availability_strategy_config import CrossRegionHedgingStrategy
from .._diagnostic_logging import DiagnosticLogging
from ..http_constants import HttpHeaders

if TYPE_CHECKING:
    from .._backend.cosmos_adapter import CosmosAdapter
    from ..aio._backend.cosmos_adapter import AsyncCosmosAdapter
    from .._telemetry import CompletionHandler

_AdapterT = TypeVar("_AdapterT", "CosmosAdapter", "AsyncCosmosAdapter")


@dataclass(frozen=True)
class ClientOperationDefaults:
    """Client-wide settings used when preparing each call.

    Most are defaults that a call can override. For example, a client created
    with priority="Low" sends priority Low on every call that doesn't pass
    priority. enable_compact_utf8_item_writes is different: it applies to every
    item body the client sends (create, upsert, replace, patch, and batch), and
    a call can't change it.
    """

    no_response_on_write: bool = False
    enable_compact_utf8_item_writes: bool = False
    priority: Optional[str] = None
    throughput_bucket: Optional[int] = None
    hedging_threshold_ms: Optional[int] = None
    operation_timeout_seconds: Optional[float] = None

    def apply_timeout(self, kwargs: dict[str, Any]) -> None:
        """Set kwargs["timeout"] to the client's default timeout if the call didn't set one.

        A call can set its timeout as a keyword or inside request_options or
        feed_options. Run this before the call's deadline is calculated.

        :param dict[str, Any] kwargs: The call's keywords. Changed in place.
        :return: None.
        :rtype: None
        """
        if self.operation_timeout_seconds is None:
            return
        options = kwargs.get("request_options", kwargs.get("feed_options")) or {}
        if not isinstance(options, Mapping):
            return  # Argument preparation reports malformed option containers.
        timeout = kwargs.get("timeout", options.get("timeout"))
        if timeout is None:
            kwargs["timeout"] = self.operation_timeout_seconds

    def apply_to_options(self, options: dict[str, Any]) -> None:
        """Fill in the client's priority, throughput bucket, and hedging delay.

        Priority and throughput bucket: the client's value is added only when the
        call didn't set one, either as an option or as a header in initialHeaders.
        A value of 0 or an empty value counts as not set.

        Hedging: if the call passed availability_strategy=True and the client has a
        hedging delay, True is replaced with a strategy that uses that delay.

        :param dict[str, Any] options: The call's request options. Changed in place.
        :return: None.
        :rtype: None
        """
        if options.get("availabilityStrategy") is True and self.hedging_threshold_ms is not None:
            options["availabilityStrategy"] = CrossRegionHedgingStrategy(
                {"threshold_ms": self.hedging_threshold_ms}
            )
        initial = options.get("initialHeaders") or {}
        headers = {name.lower() for name in initial}
        # A raw header given as an options key also counts as set by the call.
        headers.update(key.lower() for key in options if isinstance(key, str))
        for key, header, value in (
            ("priorityLevel", "x-ms-cosmos-priority-level", self.priority),
            ("throughputBucket", "x-ms-cosmos-throughput-bucket", self.throughput_bucket),
        ):
            if value and not options.get(key) and header not in headers:
                options[key] = value


@dataclass
class ClientLastResponseHeaders:
    """The headers of the most recent response this client received.

    Each new response replaces them. Calls that run at the same time share this
    one value, so it may belong to a different call. To get the headers of one
    specific call, use that call's result headers or its response_hook.

    A copy of the headers is saved here, so changing this value does not change
    any call's result.
    """

    last_response_headers: CaseInsensitiveDict = field(default_factory=CaseInsensitiveDict)


class _HasLastResponseHeaders:
    _response_state: ClientLastResponseHeaders

    @property
    def last_response_headers(self) -> CaseInsensitiveDict:
        """Headers from the latest response, shared by the client and its proxies.

        Another call can replace these headers. For headers from a specific
        operation, use its result or its response hook when supported.

        :rtype: ~azure.core.utils.CaseInsensitiveDict
        """
        return self._response_state.last_response_headers


def service_default_headers(
    priority: Optional[str], throughput_bucket: Optional[int],
) -> dict[str, Any]:
    """Build the client defaults used by offer and feed request builders.

    :param priority: Client priority level, or None.
    :type priority: str or None
    :param throughput_bucket: Client throughput bucket, or None.
    :type throughput_bucket: int or None
    :return: Default request headers.
    :rtype: dict[str, Any]
    """
    headers: dict[str, Any] = {HttpHeaders.IsContinuationExpected: False}
    if priority:
        headers[HttpHeaders.PriorityLevel] = priority
    if throughput_bucket:
        headers[HttpHeaders.ThroughputBucket] = throughput_bucket
    return headers


class ClientContainerMetadata:
    """Container properties indexed by name and RID, shared only within one client."""

    def __init__(self) -> None:
        self.properties: dict[str, dict[str, Any]] = {}
        # A failed lookup must not permanently retain a lock for a missing container.
        self._locks: WeakValueDictionary[str, LockType] = WeakValueDictionary()
        self._async_locks: WeakValueDictionary[str, asyncio.Lock] = WeakValueDictionary()
        self._guard = Lock()

    def lock_for(self, link: str) -> LockType:
        with self._guard:
            lock = self._locks.get(link)
            if lock is None:
                lock = self._locks[link] = Lock()
            return lock

    def async_lock_for(self, link: str) -> asyncio.Lock:
        lock = self._async_locks.get(link)
        if lock is None:
            lock = self._async_locks[link] = asyncio.Lock()
        return lock

    def set_properties(self, link: str, properties: dict[str, Any]) -> None:
        # Keep older RID entries: an in-flight request may still refer to the
        # previous incarnation while the name points at the recreated container.
        if properties:
            self.properties.update({link: properties, properties["_rid"]: properties})
        else:
            self.properties[link] = {}


@dataclass(frozen=True)
class CosmosClientContext(Generic[_AdapterT]):
    """One client's shared state, passed to its database and container objects.

    CosmosClient creates one context. Its database and container objects keep
    that same context, instead of copying settings or creating another adapter.
    The adapter connects to the service and sends the calls. This context only
    keeps a reference to it. Sync and async clients work the same way.

    defaults fills in settings a call didn't set. response_state holds the
    latest response headers. container_metadata shares properties and coordinates
    cold reads across proxies that address the same container.
    """

    adapter: _AdapterT
    defaults: ClientOperationDefaults = field(default_factory=ClientOperationDefaults)
    response_state: ClientLastResponseHeaders = field(default_factory=ClientLastResponseHeaders)
    # Test hook: no SDK code sets this. Tests add handlers here to receive each
    # call's completion, including the attempt payload, outcome and reasons.
    telemetry_handlers: tuple[CompletionHandler, ...] = ()
    diagnostic_logging: DiagnosticLogging = field(default_factory=DiagnosticLogging)
    tracing_attributes: Mapping[str, Any] = field(default_factory=dict)
    container_metadata: ClientContainerMetadata = field(default_factory=ClientContainerMetadata)
    default_headers: Mapping[str, Any] = field(default_factory=dict)


def require_client_context(context: Optional[CosmosClientContext[_AdapterT]]) -> CosmosClientContext[_AdapterT]:
    """Require a proxy created by a CosmosClient.

    :param context: The proxy's client context, or None.
    :type context: CosmosClientContext or None
    :return: The client context.
    :rtype: CosmosClientContext
    :raises RuntimeError: The context is None.
    """
    if context is None:
        raise RuntimeError("This operation needs a client obtained from a CosmosClient.")
    return context
