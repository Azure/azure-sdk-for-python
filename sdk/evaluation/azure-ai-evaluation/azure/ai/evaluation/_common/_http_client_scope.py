# ---------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# ---------------------------------------------------------
"""Applies the caller's ``http_client_factory`` and ``transport_factory`` to HTTP clients the SDK creates.

``evaluate()`` and ``RedTeam.scan()`` enter :func:`_http_client_scope` for the duration of the call. Call sites that
send requests to caller-configured endpoints (model endpoints, red team targets, the decision model and the App
Insights exporter) then ask :func:`_create_http_client` or :func:`_create_transport` for a client, falling back to
the SDK default when no factory is active. The scope is stored in context variables, so it follows the call into
evaluator threads and asyncio tasks and never leaks across concurrent calls.
"""

from contextlib import contextmanager
from contextvars import ContextVar
from typing import Any, Callable, Iterator, List, Optional, Tuple

_HTTP_CLIENT_FACTORY: ContextVar[Optional[Callable[..., Any]]] = ContextVar(
    "azure_ai_evaluation_http_client_factory", default=None
)
_TRANSPORT_FACTORY: ContextVar[Optional[Callable[..., Any]]] = ContextVar(
    "azure_ai_evaluation_transport_factory", default=None
)


@contextmanager
def _http_client_scope(
    *,
    http_client_factory: Optional[Callable[..., Any]] = None,
    transport_factory: Optional[Callable[..., Any]] = None,
) -> Iterator[None]:
    """Use the given factories for HTTP clients the SDK creates within the current context.

    A factory left as None keeps the one from any enclosing scope.

    :keyword http_client_factory: Creates the httpx clients used by OpenAI clients the SDK builds.
    :paramtype http_client_factory: Optional[~azure.ai.evaluation.HttpClientFactory]
    :keyword transport_factory: Creates the azure-core transports used by the SDK's azure-core pipelines.
    :paramtype transport_factory: Optional[~azure.ai.evaluation.TransportFactory]
    """
    tokens: List[Tuple[ContextVar, Any]] = []
    for name, variable, factory in (
        ("http_client_factory", _HTTP_CLIENT_FACTORY, http_client_factory),
        ("transport_factory", _TRANSPORT_FACTORY, transport_factory),
    ):
        if factory is None:
            continue
        if not callable(factory):
            raise TypeError(f"'{name}' must be callable.")
        tokens.append((variable, variable.set(factory)))
    try:
        yield
    finally:
        for variable, token in reversed(tokens):
            variable.reset(token)


def _has_http_client_overrides() -> bool:
    """Return whether a factory is active in the current context.

    :return: True when either factory is active.
    :rtype: bool
    """
    return _HTTP_CLIENT_FACTORY.get() is not None or _TRANSPORT_FACTORY.get() is not None


def _create_http_client(*, is_async: bool) -> Any:
    """Create an httpx client from the active ``http_client_factory``.

    :keyword is_async: Whether an ``httpx.AsyncClient`` is required instead of an ``httpx.Client``.
    :paramtype is_async: bool
    :return: The new client, or None when no factory is active or the factory returns None.
    :rtype: Optional[Union[httpx.Client, httpx.AsyncClient]]
    """
    factory = _HTTP_CLIENT_FACTORY.get()
    if factory is None:
        return None
    client = factory(is_async=is_async)
    if client is None:
        return None

    import httpx

    expected_type = httpx.AsyncClient if is_async else httpx.Client
    if not isinstance(client, expected_type):
        raise TypeError(
            f"The HTTP client factory must return 'httpx.{expected_type.__name__}' for is_async={is_async}."
        )
    return client


def _create_transport(*, is_async: bool) -> Any:
    """Create an azure-core transport from the active ``transport_factory``.

    :keyword is_async: Whether an ``AsyncHttpTransport`` is required instead of an ``HttpTransport``.
    :paramtype is_async: bool
    :return: The new transport, or None when no factory is active or the factory returns None.
    :rtype: Optional[Union[~azure.core.pipeline.transport.HttpTransport,
        ~azure.core.pipeline.transport.AsyncHttpTransport]]
    """
    factory = _TRANSPORT_FACTORY.get()
    if factory is None:
        return None
    transport = factory(is_async=is_async)
    if transport is None:
        return None

    from azure.core.pipeline.transport import AsyncHttpTransport, HttpTransport

    expected_type = AsyncHttpTransport if is_async else HttpTransport
    if not isinstance(transport, expected_type):
        raise TypeError(f"The transport factory must return '{expected_type.__name__}' for is_async={is_async}.")
    return transport
