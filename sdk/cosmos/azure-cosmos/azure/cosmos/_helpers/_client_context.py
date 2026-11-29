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

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, Generic, Mapping, Optional, TypeVar

from azure.core.utils import CaseInsensitiveDict

from .._availability_strategy_config import CrossRegionHedgingStrategy
from .._diagnostic_logging import DiagnosticLogging

if TYPE_CHECKING:
    from .._backend.cosmos_backend import CosmosBackend
    from ..aio._backend.cosmos_backend import AsyncCosmosBackend
    from .._telemetry import CompletionHandler

_BackendT = TypeVar("_BackendT", "CosmosBackend", "AsyncCosmosBackend")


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


@dataclass(frozen=True)
class CosmosClientContext(Generic[_BackendT]):
    """One client's shared state, passed to its database and container objects.

    CosmosClient creates one context. Its database and container objects keep
    that same context, instead of copying settings or creating another adapter.
    The adapter connects to the service and sends the calls. This context only
    keeps a reference to it. Sync and async clients work the same way.

    defaults fills in settings a call didn't set. response_state holds the
    latest response headers.
    """

    adapter: _BackendT
    defaults: ClientOperationDefaults = field(default_factory=ClientOperationDefaults)
    response_state: ClientLastResponseHeaders = field(default_factory=ClientLastResponseHeaders)
    # Test hook: no SDK code sets this. Tests add handlers here to receive each
    # call's completion, including the attempt payload, outcome and reasons.
    telemetry_handlers: tuple[CompletionHandler, ...] = ()
    diagnostic_logging: DiagnosticLogging = field(default_factory=DiagnosticLogging)
    tracing_attributes: Mapping[str, Any] = field(default_factory=dict)
