# ---------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# ---------------------------------------------------------
"""Private, unsupported seam that lets a first-party host supply the HTTP clients the SDK uses for model egress.

Nothing here is part of the public API. It may change or be removed in any release.
"""

from contextlib import contextmanager
from contextvars import ContextVar
from typing import Any, Callable, Iterator, Optional

_HTTP_CLIENT_FACTORY: ContextVar[Optional[Callable[..., Any]]] = ContextVar(
    "azure_ai_evaluation_http_client_factory", default=None
)
_APP_INSIGHTS_TRANSPORT: ContextVar[Optional[Any]] = ContextVar(
    "azure_ai_evaluation_app_insights_transport", default=None
)


@contextmanager
def _http_client_scope(
    *,
    http_client_factory: Optional[Callable[..., Any]] = None,
    app_insights_transport: Optional[Any] = None,
) -> Iterator[None]:
    """Use the given factory and transport for SDK model and App Insights egress within the current context.

    ``http_client_factory(is_async=...)`` must return a new ``httpx.AsyncClient`` or ``httpx.Client``, which the
    SDK then owns for the lifetime of the OpenAI client that uses it. ``app_insights_transport`` is an azure-core
    ``HttpTransport`` passed to the Azure Monitor exporter.

    :keyword http_client_factory: Creates the httpx clients used by OpenAI clients the SDK builds.
    :paramtype http_client_factory: Optional[Callable[..., Union[httpx.Client, httpx.AsyncClient]]]
    :keyword app_insights_transport: Transport for the Azure Monitor log exporter.
    :paramtype app_insights_transport: Optional[~azure.core.pipeline.transport.HttpTransport]
    """
    factory_token = _HTTP_CLIENT_FACTORY.set(http_client_factory)
    transport_token = _APP_INSIGHTS_TRANSPORT.set(app_insights_transport)
    try:
        yield
    finally:
        _APP_INSIGHTS_TRANSPORT.reset(transport_token)
        _HTTP_CLIENT_FACTORY.reset(factory_token)


def _create_http_client(*, is_async: bool) -> Any:
    """Create an httpx client from the active scope's factory.

    :keyword is_async: Whether an ``httpx.AsyncClient`` is required instead of an ``httpx.Client``.
    :paramtype is_async: bool
    :return: The new client, or None when no factory is active.
    :rtype: Optional[Union[httpx.Client, httpx.AsyncClient]]
    """
    factory = _HTTP_CLIENT_FACTORY.get()
    if factory is None:
        return None

    import httpx

    expected_type = httpx.AsyncClient if is_async else httpx.Client
    client = factory(is_async=is_async)
    if not isinstance(client, expected_type):
        raise TypeError(
            f"The HTTP client factory must return 'httpx.{expected_type.__name__}' for is_async={is_async}."
        )
    return client


def _get_app_insights_transport() -> Optional[Any]:
    """Return the active scope's App Insights exporter transport.

    :return: The transport, or None when none is active.
    :rtype: Optional[~azure.core.pipeline.transport.HttpTransport]
    """
    return _APP_INSIGHTS_TRANSPORT.get()
