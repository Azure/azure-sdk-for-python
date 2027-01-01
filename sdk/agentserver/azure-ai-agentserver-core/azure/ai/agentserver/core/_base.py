# ---------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# ---------------------------------------------------------
import asyncio  # pylint: disable=do-not-import-asyncio
import contextlib
import hmac
import json
import logging
import os
import re
import signal
import urllib.parse
from collections.abc import (  # pylint: disable=import-error
    AsyncGenerator,
    Awaitable,
    Callable,
)
from typing import TYPE_CHECKING, Any, MutableMapping, Optional

from starlette.applications import Starlette
from starlette.middleware import Middleware
from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.routing import Route
from starlette.types import ASGIApp, Receive, Scope, Send

from . import _config, _tracing
from ._errors import create_error_response
from ._lifecycle import AgentSessionContext, _LifecycleRollback, _LifecycleState
from ._middleware import InboundRequestLoggingMiddleware, _TaskManagerMiddleware
from ._request_context import (
    FoundryAgentRequestContext,
    get_request_context,
    reset_request_context,
    set_request_context,
)
from ._request_id import RequestIdMiddleware as _RequestIdMiddleware
from ._server_version import build_server_version
from ._types import MiddlewareFactory, P
from ._version import VERSION as _CORE_VERSION

if TYPE_CHECKING:
    from .tasks._manager import TaskManager

logger = logging.getLogger("azure.ai.agentserver")

# Pre-built health-check response to avoid per-request allocation.
_HEALTHY_BODY = b'{"status":"healthy"}'

_NOT_SET = "(not set)"
_BEFORE_SNAPSHOT_PATH = "/_agent/before-snapshot"
_AFTER_RESTORE_PATH = "/_agent/after-restore"
_BEFORE_SNAPSHOT_ALIAS_PATH = "/_before_snapshot"
_AFTER_RESTORE_ALIAS_PATH = "/_after_restore"
_SESSION_ID_ENV = "FOUNDRY_AGENT_SESSION_ID"
_AGENT_NAME_ENV = "FOUNDRY_AGENT_NAME"
_SESSION_GUID_ENV = "FOUNDRY_AGENT_SESSION_GUID"
_MEMORY_SNAPSHOT_ENV = "FOUNDRY_MEMORY_SNAPSHOT_ENABLED"
_MISSING_ENV = object()

# Lifecycle endpoint authentication. The platform provisions the shared token
# through ``FOUNDRY_LIFECYCLE_TOKEN`` and presents it on every lifecycle call.
_LIFECYCLE_TOKEN_ENV = "FOUNDRY_LIFECYCLE_TOKEN"
_LIFECYCLE_TOKEN_HEADER = "x-foundry-lifecycle-token"
_LIFECYCLE_ALLOW_UNAUTHENTICATED_ENV = "FOUNDRY_LIFECYCLE_ALLOW_UNAUTHENTICATED"
_SESSION_ENV_ALLOWED_KEYS_ENV = "FOUNDRY_SESSION_ENV_ALLOWED_KEYS"

# Lifecycle request body and environment override limits.
_MAX_LIFECYCLE_BODY_BYTES = 1024 * 1024
_MAX_ENV_OVERRIDE_COUNT = 256
_MAX_ENV_KEY_LENGTH = 256
_MAX_ENV_VALUE_LENGTH = 32 * 1024
# Hard per-entry ceiling for ``KEY=VALUE\0`` enforced by the Windows process environment block.
_MAX_ENV_ENTRY_BYTES = 32767
_MAX_ENV_OVERRIDES_TOTAL_BYTES = 256 * 1024
_ENV_KEY_PATTERN = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")

# Environment variables that influence the process loader, interpreter,
# network egress, TLS trust, telemetry, platform identity, or credentials.
# They are never accepted as session overrides. Matching is case-insensitive.
_DENIED_ENV_KEYS = frozenset(
    {
        "PATH",
        "BASH_ENV",
        "ENV",
        "PROMPT_COMMAND",
        "NODE_OPTIONS",
        "NODE_EXTRA_CA_CERTS",
        "PERL5OPT",
        "RUBYOPT",
        "JAVA_TOOL_OPTIONS",
        "_JAVA_OPTIONS",
        "JDK_JAVA_OPTIONS",
        "DOTNET_STARTUP_HOOKS",
        "GIT_SSH_COMMAND",
        "GIT_EXEC_PATH",
        "AWS_SHARED_CREDENTIALS_FILE",
        "AWS_CONFIG_FILE",
        "GOOGLE_APPLICATION_CREDENTIALS",
        "SSL_CERT_FILE",
        "SSL_CERT_DIR",
        "HTTP_PROXY",
        "HTTPS_PROXY",
        "ALL_PROXY",
        "NO_PROXY",
        "REQUESTS_CA_BUNDLE",
        "CURL_CA_BUNDLE",
        "AZURE_TENANT_ID",
        "AZURE_FEDERATED_TOKEN_FILE",
        "AZURE_AUTHORITY_HOST",
        "AZURE_USERNAME",
        "AZURE_PASSWORD",
        "AZURE_TOKEN_CREDENTIALS",
        "AZURE_AI_PROJECT_ENDPOINT",
        # FOUNDRY_AGENT_NAME is intentionally not reserved: a host-driven agent
        # identity change on restore is modelled explicitly below and rejected
        # with 409 while task workers are live.
        "FOUNDRY_AGENT_ID",
        "FOUNDRY_AGENT_INSTANCE_CLIENT_ID",
        "FOUNDRY_AGENT_BLUEPRINT_CLIENT_ID",
        "FOUNDRY_AGENT_TENANT_ID",
        "FOUNDRY_HOSTING_ENVIRONMENT",
        _LIFECYCLE_TOKEN_ENV,
        _LIFECYCLE_ALLOW_UNAUTHENTICATED_ENV,
        _SESSION_ENV_ALLOWED_KEYS_ENV,
        "COPILOT_CLI_PATH",
        "TOOL_ACL_PATH",
    }
)
_DENIED_ENV_KEY_PREFIXES = (
    "LD_",
    "DYLD_",
    "PYTHON",
    "DOTNET_",
    "GIT_CONFIG",
    "AGENTSERVER_",
    "OTEL_EXPORTER_",
    "APPLICATIONINSIGHTS_",
    "FOUNDRY_PROJECT_",
    "AZURE_CLIENT_",
    "MSI_",
    "IDENTITY_",
    "IMDS_",
    "CONNECTIONS__SERVICE_CONNECTION__SETTINGS__",
)
_DENIED_CONNECTION_IDENTITY_SUFFIXES = (
    "__AUTHORITY",
    "__AUTHORITY_HOST",
    "__AUTHORITYHOST",
    "__CLIENT_ID",
    "__CLIENTID",
    "__CLIENT_SECRET",
    "__CLIENTSECRET",
    "__FEDERATED_TOKEN_FILE",
    "__FEDERATEDTOKENFILE",
    "__TENANT_ID",
    "__TENANTID",
    "__TOKEN_CREDENTIALS",
    "__TOKENCREDENTIALS",
    "__USERNAME",
    "__PASSWORD",
)
_DENIED_CREDENTIAL_KEY_FRAGMENTS = (
    "KEY",
    "SECRET",
    "TOKEN",
    "PASSWORD",
    "CREDENTIAL",
    "CONNECTION_STRING",
)
# Task-provider configuration the host may legitimately change on restore. A
# change is modelled explicitly by the after-restore flow (provider rebuild,
# rollback, and 409 while task workers are live), so these names bypass the
# reserved-name rules above but still have to pass the allowed-key check.
_RESTORE_MUTABLE_ENV_KEYS = frozenset(
    {
        "AGENTSERVER_TASKS_BACKEND",
        "AGENTSERVER_STATE_ROOT",
        "FOUNDRY_PROJECT_ENDPOINT",
    }
)


def _is_denied_env_key(key: str) -> bool:
    """Return True when ``key`` must never be applied as a session override.

    :param key: Environment variable name.
    :type key: str
    :return: Whether the key is denied.
    :rtype: bool
    """
    upper = key.upper()
    if upper in _RESTORE_MUTABLE_ENV_KEYS:
        return False
    return (
        upper in _DENIED_ENV_KEYS
        or upper.startswith(_DENIED_ENV_KEY_PREFIXES)
        or upper.endswith("_PROXY")
        or any(fragment in upper for fragment in _DENIED_CREDENTIAL_KEY_FRAGMENTS)
        or (
            upper.startswith("CONNECTIONS__")
            and upper.endswith(_DENIED_CONNECTION_IDENTITY_SUFFIXES)
        )
    )


def _encoded_env_entry_size(key: str, value: str) -> int:
    """Return the encoded environment entry size, including separator and terminator.

    :param key: Environment variable name.
    :type key: str
    :param value: Environment variable value.
    :type value: str
    :return: Encoded size of ``KEY=VALUE\\0`` in bytes.
    :rtype: int
    :raises ValueError: When the key or value is malformed or oversized.
    """
    try:
        encoded_key = key.encode("utf-8", "strict")
        encoded_value = value.encode("utf-8", "strict")
    except UnicodeEncodeError as exc:
        raise ValueError(f"environment override {key!r} is not valid UTF-8") from exc
    if len(encoded_key) > _MAX_ENV_KEY_LENGTH or _ENV_KEY_PATTERN.fullmatch(key) is None:
        raise ValueError(f"environment override {key!r} has an invalid key")
    if len(encoded_value) > _MAX_ENV_VALUE_LENGTH or "\0" in value:
        raise ValueError(f"environment override {key!r} has an invalid value")
    entry_size = len(encoded_key) + len(encoded_value) + 2
    if entry_size > _MAX_ENV_ENTRY_BYTES:
        raise ValueError(f"environment override {key!r} is too large")
    return entry_size


def _validate_env_overrides(
    overrides: Any,
    allowed_keys: frozenset[str],
    session_id: str,
) -> dict[str, str]:
    """Validate session environment overrides, rejecting the whole mapping on any violation.

    :param overrides: Raw ``session_env_overrides`` value from the request body.
    :type overrides: Any
    :param allowed_keys: Environment variable names the operator has allowed to be overridden.
    :type allowed_keys: frozenset[str]
    :param session_id: Session identifier used for diagnostics.
    :type session_id: str
    :return: The validated overrides.
    :rtype: dict[str, str]
    :raises ValueError: When any entry is malformed, oversized, or denied.
    """
    if not isinstance(overrides, dict):
        raise ValueError("session_env_overrides must map strings to strings")
    if len(overrides) > _MAX_ENV_OVERRIDE_COUNT:
        raise ValueError("session_env_overrides contains too many entries")
    validated: dict[str, str] = {}
    total_size = 0
    for key, value in overrides.items():
        if not isinstance(key, str) or not isinstance(value, str):
            raise ValueError("session_env_overrides must map strings to strings")
        entry_size = _encoded_env_entry_size(key, value)
        if _is_denied_env_key(key):
            raise ValueError(f"environment override {key!r} is reserved")
        if key not in allowed_keys:
            raise ValueError(f"environment override {key!r} is not allowed")
        validated[key] = value
        total_size += entry_size

    override_session_id = validated.get(_SESSION_ID_ENV)
    if override_session_id is not None and override_session_id != session_id:
        raise ValueError("FOUNDRY_AGENT_SESSION_ID must match session_id")
    if override_session_id is None:
        total_size += _encoded_env_entry_size(_SESSION_ID_ENV, session_id)
    if total_size > _MAX_ENV_OVERRIDES_TOTAL_BYTES:
        raise ValueError("session environment overrides are too large")
    return validated


class _LifecycleBodyTooLarge(ValueError):
    """Raised when a lifecycle request body exceeds its byte limit."""


def _read_memory_snapshot_enabled() -> bool:
    raw = os.environ.get(_MEMORY_SNAPSHOT_ENV)
    if raw is None:
        return False
    value = raw.strip().lower()
    if value not in ("true", "false"):
        raise ValueError(f"{_MEMORY_SNAPSHOT_ENV} must be 'true' or 'false' when set")
    return value == "true"


def _read_task_manager_shutdown_grace() -> float:
    """Return TaskManager shutdown grace in seconds (env-driven, default 25.0).

    Reads ``AGENTSERVER_SHUTDOWN_GRACE_SECONDS``. Defaults to 25.0 when
    unset. Allows tests (and operators) to keep shutdown fast when no
    long-running resilient handlers need to checkpoint — for example the
    conformance suite runs with a 1s grace so the in-process shutdown
    marker fires before the handler completes naturally.

    :return: Grace period in seconds (non-negative).
    :rtype: float
    """
    raw = os.environ.get("AGENTSERVER_SHUTDOWN_GRACE_SECONDS")
    if raw is None:
        return 25.0
    try:
        return max(0.0, float(raw))
    except ValueError:
        return 25.0


def _has_registered_tasks() -> bool:
    """Return True iff the ``_REGISTERED_DESCRIPTORS`` list is non-empty.

    That list is populated at import time by the durable-task decorators:
    ``@task`` and ``@multi_turn_task`` both construct a
    :class:`~azure.ai.agentserver.core.tasks.Task` whose ``__init__`` appends
    to it (``MultiTurnTask`` wraps an inner ``Task``, so it registers too). It
    is the SAME list ``TaskManager.startup()`` already reads to bind recovery
    callbacks, so checking it here introduces no new timing assumption.

    Returns False when the resilient tasks module is unavailable or no durable
    task has been declared.

    :return: Whether at least one durable task is registered.
    :rtype: bool
    """
    try:
        from .tasks._decorator import (  # pylint: disable=import-outside-toplevel
            _REGISTERED_DESCRIPTORS,
        )
    except ImportError:
        return False
    return bool(_REGISTERED_DESCRIPTORS)


def _resilient_tasks_enabled() -> bool:
    """Return True iff the resilient task subsystem was explicitly enabled.

    Reads the process-global switch toggled by
    :func:`~azure.ai.agentserver.core.tasks.set_resilient_tasks_enabled`
    (defaults to ``False``). Returns False when the resilient tasks module is
    unavailable.

    :return: Whether resilient tasks were explicitly enabled.
    :rtype: bool
    """
    try:
        from .tasks._enablement import (  # pylint: disable=import-outside-toplevel
            resilient_tasks_enabled,
        )
    except ImportError:
        return False
    return resilient_tasks_enabled()


def _get_active_task_manager() -> Any:
    try:
        from .tasks._exceptions import (  # pylint: disable=import-outside-toplevel
            TaskManagerNotInitialized,
        )
        from .tasks._manager import (  # pylint: disable=import-outside-toplevel
            get_task_manager,
        )
    except ImportError:
        return None

    try:
        return get_task_manager()
    except TaskManagerNotInitialized:
        return None


def _mask_uri(uri: str) -> str:
    """Return only the scheme and host of a URI, hiding path/query/credentials.

    Returns ``"(not set)"`` for empty or whitespace-only values, or
    ``"(redacted)"`` when the URI cannot be parsed into scheme + host.

    :param uri: The URI to mask.
    :type uri: str
    :return: ``"scheme://host[:port]"``, ``"(not set)"``, or ``"(redacted)"``.
    :rtype: str
    """
    stripped = uri.strip() if uri else ""
    if not stripped:
        return _NOT_SET
    try:
        parsed = urllib.parse.urlparse(stripped)
        scheme = parsed.scheme or ""
        host = parsed.hostname or ""
        if scheme and host:
            port_suffix = f":{parsed.port}" if parsed.port else ""
            return f"{scheme}://{host}{port_suffix}"
        # Best-effort: if parsing fails to extract components, redact entirely
        return "(redacted)"
    except Exception:  # pylint: disable=broad-exception-caught
        return "(redacted)"


class _PlatformHeaderMiddleware:
    """Pure-ASGI middleware that adds ``x-platform-server`` header to responses.

    Unlike ``BaseHTTPMiddleware``, this passes the ``receive`` callable
    through to the inner application untouched, which preserves
    ``request.is_disconnected()`` behaviour required for client disconnect detection.
    """

    def __init__(self, app: ASGIApp, *, get_server_version: Callable[[], str]) -> None:
        self.app = app
        self._get_server_version = get_server_version

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        async def _send_with_header(message: MutableMapping[str, Any]) -> None:
            if message["type"] == "http.response.start":
                headers = list(message.get("headers", []))
                headers.append((b"x-platform-server", self._get_server_version().encode()))
                message = {**message, "headers": headers}
            await send(message)

        await self.app(scope, receive, _send_with_header)


# Sentinel for default access_log (use module logger)
_SENTINEL_ACCESS_LOG = object()


class AgentServerHost(Starlette):  # pylint: disable=too-many-instance-attributes
    """Agent server host framework for Azure AI Hosted Agent containers.

    A :class:`~starlette.applications.Starlette` subclass providing the
    protocol-agnostic infrastructure required by all hosted agent containers:

    - Health probe (``GET /readiness``)
    - Memory snapshot lifecycle hooks
    - Graceful shutdown handling (SIGTERM, configurable timeout)
    - OpenTelemetry tracing with Azure Monitor and OTLP exporters
    - Hypercorn-based ASGI server with HTTP/1.1

    Protocol packages subclass this host to add their own routes::

        from azure.ai.agentserver.invocations import InvocationAgentServerHost

        app = InvocationAgentServerHost()

        @app.invoke_handler
        async def handle(request):
            return JSONResponse({"ok": True})

        app.run()

    For multi-protocol agents, compose via cooperative inheritance::

        class MyHost(InvocationAgentServerHost, ResponsesAgentServerHost):
            pass

        app = MyHost()

    :param applicationinsights_connection_string: Application Insights
        connection string for exporting traces and logs to Azure Monitor.
        When *None* (default) the ``APPLICATIONINSIGHTS_CONNECTION_STRING``
        env var is consulted.  Tracing is automatically enabled when a
        connection string is available.
    :type applicationinsights_connection_string: Optional[str]
    :param graceful_shutdown_timeout: Seconds to wait for in-flight requests to
        complete after receiving SIGTERM / shutdown signal.  When *None* (default)
        the default is 30 seconds.  Set to ``0`` to disable the drain period.
    :type graceful_shutdown_timeout: Optional[int]
    :param log_level: Library log level (e.g. ``"DEBUG"``, ``"INFO"``).  When
        *None* (default) the default is ``"INFO"``.
    :type log_level: Optional[str]
    :param access_log: Logger for HTTP access logs, or *None* to disable.
        Defaults to the library logger (``azure.ai.agentserver``).
    :type access_log: Optional[logging.Logger]
    :param access_log_format: Hypercorn access-log format string.
        Supports ``%(h)s`` (remote addr), ``%(r)s`` (request line),
        ``%(s)s`` (status), ``%(b)s`` (body size), ``%(D)s`` (duration μs),
        ``%({header}i)s`` (request header), ``%({header}o)s`` (response header).
        Defaults to ``%(h)s "%(r)s" %(s)s %(b)s %(D)sμs``.
    :type access_log_format: Optional[str]
    :param configure_observability: Callable that sets up console logging,
        tracing, and OTel export.  Defaults to
        :func:`~._tracing.configure_observability` which attaches a console
        handler to the root logger and configures Azure Monitor / OTLP
        export.  Pass a custom callable to override the setup, or ``None``
        to skip all SDK-managed observability configuration.
    :type configure_observability: Optional[Callable[..., None]]
    """

    _DEFAULT_ACCESS_LOG_FORMAT = '%(h)s "%(r)s" %(s)s %(b)s %(D)sμs'

    def __init__(  # pylint: disable=too-many-statements
        self,
        *,
        applicationinsights_connection_string: Optional[str] = None,
        graceful_shutdown_timeout: Optional[int] = None,
        log_level: Optional[str] = None,
        access_log: Optional[logging.Logger] = _SENTINEL_ACCESS_LOG,  # type: ignore[assignment]
        access_log_format: Optional[str] = None,
        configure_observability: Optional[Callable[..., None]] = _tracing.configure_observability,
        routes: Optional[list[Route]] = None,
        **kwargs: Any,
    ) -> None:
        # Shutdown handler slot (server-level lifecycle) -------------------
        self._shutdown_fn: Optional[Callable[[], Awaitable[None]]] = None
        self._readiness_fn: Optional[Callable[[Request], Awaitable[Response]]] = None
        self._lifecycle = _LifecycleState()
        self._task_manager_requirements: list[Callable[[], bool]] = kwargs.pop(
            "_task_manager_requirements", [_resilient_tasks_enabled]
        )
        self._task_manager: Optional["TaskManager"] = None
        self._task_manager_binding: tuple[str, str, str] | None = None
        self._task_manager_lock = asyncio.Lock()
        self._task_manager_stopping = False
        #  Pre-shutdown callbacks invoked SYNCHRONOUSLY from the
        # SIGTERM signal handler — before Hypercorn's graceful drain
        # begins. Used by responses to set ``_shutdown_requested`` early so
        # foreground handlers' disconnect-poll loop sees the shutdown
        # signal BEFORE Hypercorn waits for in-flight requests to complete.
        # Callbacks must be non-blocking and thread-safe (they run in the
        # signal handler, not on the event loop).
        self._pre_shutdown_callbacks: list[Callable[[], None]] = []

        # Server version segments for the x-platform-server header.
        # Protocol packages call register_server_version() to add their
        # own portion; the middleware joins them at response time.
        self._server_version_segments: list[str] = []
        self.register_server_version(build_server_version("azure-ai-agentserver-core", _CORE_VERSION))

        # Resolved configuration (accessible as self.config)
        self.config: _config.AgentConfig = _config.AgentConfig.from_env()

        # Lifecycle endpoint posture is fixed at startup so later environment
        # or configuration updates cannot change it.
        self._lifecycle_is_hosted: bool = self.config.is_hosted
        self._lifecycle_token: Optional[str] = os.environ.get(_LIFECYCLE_TOKEN_ENV) or None
        self._lifecycle_allow_unauthenticated: bool = (
            os.environ.get(_LIFECYCLE_ALLOW_UNAUTHENTICATED_ENV, "").strip().lower() == "true"
        )
        platform_allowed_keys = {
            key.strip()
            for key in os.environ.get(_SESSION_ENV_ALLOWED_KEYS_ENV, "").split(",")
            if key.strip()
        }
        self._lifecycle_allowed_env_keys: frozenset[str] = (
            frozenset(os.environ)
            | frozenset(platform_allowed_keys)
            | frozenset({_SESSION_ID_ENV, _SESSION_GUID_ENV, "OTEL_RESOURCE_ATTRIBUTES"})
        )
        # Outside hosted mode the routes stay unregistered unless a token is
        # configured or unauthenticated access is explicitly opted into.
        self._lifecycle_routes_enabled: bool = (
            self._lifecycle_is_hosted
            or self._lifecycle_token is not None
            or self._lifecycle_allow_unauthenticated
        )

        # Observability (logging + tracing) --------------------------------
        _conn_str = applicationinsights_connection_string or self.config.appinsights_connection_string
        _env_val = os.environ.get("OTEL_INSTRUMENTATION_GENAI_CAPTURE_MESSAGE_CONTENT", "true")
        _sensitive_data = _env_val.lower() not in ("false", "0")
        if configure_observability is None:
            _sensitive_data = _tracing._is_sensitive_data_enabled()
        with _tracing._sensitive_data_capture_scope(_sensitive_data):
            if configure_observability is not None:
                try:
                    configure_observability(
                        connection_string=_conn_str,
                        log_level=log_level,
                        enable_sensitive_data=_sensitive_data,
                    )
                except ValueError:
                    raise  # invalid log_level etc. — user should fix their config
                except Exception:  # pylint: disable=broad-exception-caught
                    logger.warning(
                        "Failed to initialize observability; continuing without it.",
                        exc_info=_tracing._is_sensitive_data_enabled(),
                    )
            self._enable_sensitive_data = _tracing._is_sensitive_data_enabled()

        # Access logging ---------------------------------------------------
        self._access_log: Optional[logging.Logger] = logger if access_log is _SENTINEL_ACCESS_LOG else access_log
        self._access_log_format: str = access_log_format or self._DEFAULT_ACCESS_LOG_FORMAT

        # Timeouts ---------------------------------------------------------
        self._graceful_shutdown_timeout = _config.resolve_graceful_shutdown_timeout(graceful_shutdown_timeout)

        # Build lifespan context manager
        @contextlib.asynccontextmanager
        async def _run_lifespan(_app: Starlette) -> AsyncGenerator[None, None]:  # noqa: RUF029
            self._task_manager_stopping = False
            logger.info("AgentServerHost started")

            # --- Startup configuration logging ---
            cfg = self.config
            logger.info(
                "Platform environment: is_hosted=%s, agent_name=%s, agent_version=%s, "
                "port=%s, session_id=%s, sse_keepalive_interval=%s, ws_ping_interval=%s",
                cfg.is_hosted,
                cfg.agent_name or _NOT_SET,
                cfg.agent_version or _NOT_SET,
                cfg.port,
                cfg.session_id or _NOT_SET,
                cfg.sse_keepalive_interval if cfg.sse_keepalive_interval > 0 else "disabled",
                f"{cfg.ws_ping_interval}s" if cfg.ws_ping_interval > 0 else "disabled",
            )
            logger.info(
                "Connectivity: project_endpoint=%s, otlp_endpoint=%s, appinsights_configured=%s",
                _mask_uri(cfg.project_endpoint),
                _mask_uri(cfg.otlp_endpoint),
                bool(cfg.appinsights_connection_string),
            )
            protocols = ", ".join(self._server_version_segments) if self._server_version_segments else _NOT_SET
            logger.info(
                "Host options: shutdown_timeout=%ss, protocols=%s",
                self._graceful_shutdown_timeout,
                protocols,
            )

            snapshot_mode = _read_memory_snapshot_enabled()
            if self._task_manager_required() and not snapshot_mode:
                try:
                    await self._activate_task_manager()
                except BaseException:
                    try:
                        await self._shutdown_task_manager()
                    except Exception:  # pylint: disable=broad-exception-caught
                        logger.warning("Error shutting down TaskManager after startup failure", exc_info=True)
                    raise
            elif self._task_manager_required():
                logger.info(
                    "TaskManager deferred until after-restore (memory_snapshot_enabled=%s)",
                    snapshot_mode,
                )
            else:
                logger.info(
                    "TaskManager NOT initialized (no protocol requested task execution). "
                    "Durable tasks and crash recovery "
                    "are inactive; store=true work degrades to non-durable execution. "
                    "tasks_declared=%s",
                    _has_registered_tasks(),
                )

            try:
                yield
            finally:
                self._task_manager_stopping = True
                manager = self._task_manager
                if manager is not None and self._lifecycle.pending_rollback is not None:
                    # Protocol shutdown can wake workers before serialized manager cleanup.
                    manager._preserve_tasks_for_shutdown()  # pylint: disable=protected-access
                logger.info(
                    "AgentServerHost shutting down (graceful timeout=%ss)",
                    self._graceful_shutdown_timeout,
                )
                # Protocol shutdown must signal handlers before manager draining.
                if self._graceful_shutdown_timeout == 0:
                    logger.info("Graceful shutdown drain period disabled (timeout=0)")
                else:
                    try:
                        await asyncio.wait_for(
                            self._dispatch_shutdown(),
                            timeout=self._graceful_shutdown_timeout,
                        )
                    except asyncio.TimeoutError:
                        logger.warning(
                            "on_shutdown did not complete within %ss timeout",
                            self._graceful_shutdown_timeout,
                        )
                    except Exception:  # pylint: disable=broad-exception-caught
                        logger.warning("Error in on_shutdown", exc_info=True)
                # Activation holds the manager lock across its recovery read, so signal the
                # already-created manager before waiting for serialized cleanup.
                manager = self._task_manager
                if manager is not None:
                    manager._signal_shutdown()  # pylint: disable=protected-access
                try:
                    await self._shutdown_task_manager()
                except Exception:  # pylint: disable=broad-exception-caught
                    logger.warning("Error shutting down TaskManager", exc_info=True)

        @contextlib.asynccontextmanager
        async def _lifespan(app: Starlette) -> AsyncGenerator[None, None]:
            from .tasks._manager import _task_manager_scope  # pylint: disable=import-outside-toplevel

            with _task_manager_scope(lambda: self._task_manager):
                try:
                    async with _run_lifespan(app):
                        yield
                finally:
                    from .tasks._manager import _clear_task_manager  # pylint: disable=import-outside-toplevel

                    _clear_task_manager(self._task_manager)

        async def _before_snapshot_route(request: Request) -> Response:
            return await AgentServerHost._before_snapshot_endpoint(self, request)

        async def _after_restore_route(request: Request) -> Response:
            return await AgentServerHost._after_restore_endpoint(self, request)

        # Bind reserved routes to the framework implementation so subclasses
        # can extend only through the protected lifecycle hooks.
        all_routes: list[Any] = []
        if self._lifecycle_routes_enabled:
            all_routes.extend(
                [
                    Route(
                        _BEFORE_SNAPSHOT_PATH,
                        _before_snapshot_route,
                        methods=["POST"],
                        name="before_snapshot",
                    ),
                    Route(
                        _AFTER_RESTORE_PATH,
                        _after_restore_route,
                        methods=["POST"],
                        name="after_restore",
                    ),
                    Route(
                        _BEFORE_SNAPSHOT_ALIAS_PATH,
                        _before_snapshot_route,
                        methods=["POST"],
                        name="before_snapshot_alias",
                    ),
                    Route(
                        _AFTER_RESTORE_ALIAS_PATH,
                        _after_restore_route,
                        methods=["POST"],
                        name="after_restore_alias",
                    ),
                ]
            )
            if (
                self._lifecycle_is_hosted
                and self._lifecycle_token is None
                and not self._lifecycle_allow_unauthenticated
            ):
                logger.error(
                    "Snapshot lifecycle authentication is not configured: hosted lifecycle "
                    "requests will be rejected until %s is set. %s=true temporarily permits "
                    "unauthenticated requests.",
                    _LIFECYCLE_TOKEN_ENV,
                    _LIFECYCLE_ALLOW_UNAUTHENTICATED_ENV,
                )
            elif self._lifecycle_token is None:
                logger.warning(
                    "Snapshot lifecycle routes are registered without %s because %s=true; "
                    "this temporary compatibility mode permits unauthenticated lifecycle requests.",
                    _LIFECYCLE_TOKEN_ENV,
                    _LIFECYCLE_ALLOW_UNAUTHENTICATED_ENV,
                )
        else:
            logger.info(
                "Snapshot lifecycle routes are disabled: not running in a hosted environment and %s is not set.",
                _LIFECYCLE_TOKEN_ENV,
            )
        all_routes.extend(routes or [])
        all_routes.append(
            Route("/readiness", self._readiness_endpoint, methods=["GET"], name="readiness"),
        )

        # Initialize Starlette with combined routes, lifespan, and middleware
        super().__init__(
            routes=all_routes,
            lifespan=_lifespan,
            middleware=[
                Middleware(_TaskManagerMiddleware, get_manager=lambda: self._task_manager),
                Middleware(InboundRequestLoggingMiddleware),  # type: ignore[arg-type]
                Middleware(  # type: ignore[arg-type]
                    _PlatformHeaderMiddleware,
                    get_server_version=self._build_server_version,
                ),
                Middleware(_RequestIdMiddleware),  # type: ignore[arg-type]
            ],
            **kwargs,
        )

        # Extract W3C trace context (traceparent/tracestate) and baggage
        # from incoming HTTP requests so that any spans created downstream
        # (e.g. by MAF / agent-framework) are children of the caller's trace.
        # We do NOT create a SERVER span ourselves — we only propagate context.
        from azure.ai.agentserver.core._tracing import TraceContextMiddleware  # pylint: disable=import-outside-toplevel

        self.add_middleware(TraceContextMiddleware)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        """Run an ASGI connection under this host's sensitive-data policy.

        :param scope: ASGI connection scope.
        :type scope: Scope
        :param receive: ASGI receive callable.
        :type receive: Receive
        :param send: ASGI send callable.
        :type send: Send
        """
        with _tracing._sensitive_data_capture_scope(self._enable_sensitive_data):
            await super().__call__(scope, receive, send)

    def _register_task_callbacks(self, manager: "TaskManager") -> None:
        """Bind protocol recovery callbacks before the manager's startup scan.

        :param manager: This host's task manager.
        :type manager: ~azure.ai.agentserver.core.tasks._manager.TaskManager
        """

    def _task_manager_required(self) -> bool:
        return any(required() for required in self._task_manager_requirements)

    def add_middleware(
        self,
        middleware_class: MiddlewareFactory[P],
        *args: P.args,
        **kwargs: P.kwargs,
    ) -> None:
        """Add middleware to the host.

        This exposes Starlette's middleware extension point without leaking
        Starlette's private type aliases in this package's public API.

        :param middleware_class: Middleware class or factory to add.
        :type middleware_class: MiddlewareFactory
        :param args: Positional arguments forwarded to the middleware.
        :type args: Any
        """
        super().add_middleware(middleware_class, *args, **kwargs)

    async def _activate_task_manager(self, restore_id: str | None = None, *, prepare_only: bool = False) -> None:
        if not self._task_manager_required():
            return
        from .tasks._exceptions import (
            TaskManagerNotInitialized,
        )  # pylint: disable=import-outside-toplevel
        from .tasks._manager import (  # pylint: disable=import-outside-toplevel
            TaskManager,
            get_task_manager,
            set_task_manager,
        )

        async with self._task_manager_lock:
            if self._task_manager_stopping:
                raise RuntimeError("Cannot activate tasks while the host is shutting down")
            binding = (self.config.session_id, self.config.session_guid, self.config.agent_name)
            try:
                installed = get_task_manager()
            except TaskManagerNotInitialized:
                installed = None
            if installed is not None and installed is not self._task_manager:
                raise RuntimeError("TaskManager is already owned by another host")
            if self._task_manager is not None and (
                self._task_manager._shutdown_event.is_set()  # pylint: disable=protected-access
                or self._task_manager_binding != binding
                or not self._task_manager._provider_configuration_matches()  # pylint: disable=protected-access
            ):
                if self._task_manager._has_live_workers:  # pylint: disable=protected-access
                    raise RuntimeError("Cannot change task runtime binding while workers are running")
                await self._task_manager.shutdown(wait_for_workers=True)
                # Close before discarding; a failed close keeps the stopped manager for retry.
                await self._task_manager._close_owned_provider()  # pylint: disable=protected-access
                self._task_manager = None
                self._task_manager_binding = None
            if self._task_manager is None:
                self._task_manager = TaskManager(
                    config=self.config,
                    shutdown_event=asyncio.Event(),
                    shutdown_grace_seconds=_read_task_manager_shutdown_grace(),
                )
                if restore_id is not None:
                    self._task_manager._rehydrate_session_state(restore_id)  # pylint: disable=protected-access
                self._task_manager_binding = binding
                set_task_manager(self._task_manager)
            elif self._task_manager_binding != binding:
                raise RuntimeError("TaskManager is bound to a different session")
            self._register_task_callbacks(self._task_manager)
            if prepare_only:
                self._task_manager._prepare(restore_id)  # pylint: disable=protected-access
                return
            if restore_id is None:
                await self._task_manager.startup()
                logger.info("TaskManager initialized with startup recovery")
            else:
                await self._task_manager.startup(restore_id=restore_id)
                logger.info(
                    "TaskManager initialized for session activation (restore_id=%s)",
                    restore_id,
                )

    async def _shutdown_task_manager(self, *, preserve_recoverable_tasks: bool = False) -> None:
        async with self._task_manager_lock:
            if self._task_manager is not None:
                from .tasks._manager import (
                    _clear_task_manager,
                )  # pylint: disable=import-outside-toplevel

                manager = self._task_manager
                joined = preserve_recoverable_tasks or self._lifecycle.pending_rollback is not None
                if joined:
                    await manager.shutdown(wait_for_workers=True, preserve_recoverable_tasks=True)
                    # Workers are joined; a failed close keeps this manager for a cleanup retry.
                    await manager._close_owned_provider()  # pylint: disable=protected-access
                else:
                    await manager.shutdown()
                _clear_task_manager(manager)
                self._task_manager = None
                self._task_manager_binding = None
                if not joined:
                    await manager._close_owned_provider_after_shutdown()  # pylint: disable=protected-access
                logger.info("TaskManager shut down")

    async def _quiesce_tasks_before_rollback(self, previous_session_id: str, previous_session_guid: str) -> bool:
        async with self._task_manager_lock:
            if self._task_manager is None:
                return False
            manager = self._task_manager
            rollback = self._lifecycle.pending_rollback
            previous_agent_name = self.config.agent_name if rollback is None else rollback.config.get("agent_name")
            compatible_binding = self._task_manager_binding == (
                previous_session_id,
                previous_session_guid,
                previous_agent_name,
            )
            if rollback is not None:
                compatible_binding = (
                    compatible_binding
                    and manager._provider_configuration_matches(  # pylint: disable=protected-access
                        rollback.provider_configuration
                    )
                )
            if (
                not manager._preserve_recoverable_tasks_on_shutdown  # pylint: disable=protected-access
                and compatible_binding
            ):
                return False
        logger.warning("Stopping task runtime before restoring its previous session binding")
        cleanup = asyncio.create_task(self._shutdown_task_manager(preserve_recoverable_tasks=True))
        interrupted = False
        while True:
            try:
                await asyncio.shield(cleanup)
                return interrupted
            except asyncio.CancelledError:
                if cleanup.cancelled():
                    raise RuntimeError("Task runtime cleanup was cancelled before binding rollback") from None
                interrupted = True
            except Exception:
                logger.exception("Task runtime cleanup failed; retaining its restored session binding")
                raise

    # ------------------------------------------------------------------
    # Server version (x-platform-server header)
    # ------------------------------------------------------------------

    def register_server_version(self, version_segment: str) -> None:
        """Register a version segment for the ``x-platform-server`` header.

        Protocol packages (e.g. responses, invocations) call this in their
        ``__init__`` to add their own portion.  Handler developers can also
        call it to append a custom version string.  Duplicates are ignored.

        Use :func:`~azure.ai.agentserver.core.build_server_version` to
        build a standard segment::

            from azure.ai.agentserver.core import build_server_version

            app.register_server_version(
                build_server_version("my-library", "2.0.0")
            )

        :param version_segment: The version string to register.
        :type version_segment: str
        :raises ValueError: If *version_segment* is empty or whitespace-only.
        """
        if not version_segment or not version_segment.strip():
            raise ValueError("Version segment must not be empty.")
        normalized = version_segment.strip()
        if normalized not in self._server_version_segments:
            self._server_version_segments.append(normalized)

    def _build_server_version(self) -> str:
        """Join all registered segments into the header value.

        :return: The concatenated server version string.
        :rtype: str
        """
        return " ".join(self._server_version_segments)

    # ------------------------------------------------------------------
    # Tracing (for protocol subclasses)
    # ------------------------------------------------------------------

    # ------------------------------------------------------------------
    # Shutdown handler (server-level lifecycle)
    # ------------------------------------------------------------------

    async def _before_snapshot(self) -> None:
        """Extend snapshot preparation in protocol-specific subclasses.

        This hook runs before the application callback registered with
        :meth:`before_snapshot_handler`. The host retains responsibility for
        serialization, retry handling, and lifecycle state.

        Cooperative subclasses should call ``await super()._before_snapshot()``
        before performing their own work.
        """

    async def _after_restore(self, context: AgentSessionContext) -> None:
        """Extend restoration in protocol-specific subclasses.

        This hook runs after mandatory environment and configuration hydration
        and before the application callback registered with
        :meth:`after_restore_handler`. The host retains responsibility for
        validation, rollback, idempotency, and session affinity.

        :param context: Hydrated restored-session context.
        :type context: AgentSessionContext
        """
        del context

    def before_snapshot_handler(self, fn: Callable[[], Awaitable[None]]) -> Callable[[], Awaitable[None]]:
        """Register a function to release process state before a memory snapshot.

        The hook is serialized and runs at most once for each snapshot cycle.

        :param fn: Async function called before the platform captures the process.
        :type fn: Callable[[], Awaitable[None]]
        :return: The original function (unmodified).
        :rtype: Callable[[], Awaitable[None]]
        """
        self._lifecycle.before_snapshot_fn = fn
        return fn

    def after_restore_handler(
        self,
        fn: Callable[[AgentSessionContext], Awaitable[None]],
    ) -> Callable[[AgentSessionContext], Awaitable[None]]:
        """Register a function to rebuild process state after snapshot restore.

        Environment overrides are applied before the function is called.
        Enabled resilient tasks are prepared for submission inside the handler.
        Automatic initial recovery follows the handler so application dependencies
        can be rebuilt before recovered tasks execute.

        :param fn: Async function called with the restored session context.
        :type fn: Callable[[AgentSessionContext], Awaitable[None]]
        :return: The original function (unmodified).
        :rtype: Callable[[AgentSessionContext], Awaitable[None]]
        """
        self._lifecycle.after_restore_fn = fn
        return fn

    def shutdown_handler(self, fn: Callable[[], Awaitable[None]]) -> Callable[[], Awaitable[None]]:
        """Register a function as the shutdown handler.

        :param fn: Async function called during graceful shutdown.
        :type fn: Callable[[], Awaitable[None]]
        :return: The original function (unmodified).
        :rtype: Callable[[], Awaitable[None]]
        """
        self._shutdown_fn = fn
        return fn

    def readiness_handler(
        self,
        fn: Callable[[Request], Awaitable[Response]],
    ) -> Callable[[Request], Awaitable[Response]]:
        """Register a function to handle readiness probe requests.

        The registered function replaces the default healthy response for
        ``GET /readiness``.

        :param fn: Async function accepting the incoming request and returning
            the readiness response.
        :type fn: Callable[[Request], Awaitable[Response]]
        :return: The original function (unmodified).
        :rtype: Callable[[Request], Awaitable[Response]]
        """
        self._readiness_fn = fn
        return fn

    def register_pre_shutdown_callback(self, fn: Callable[[], None]) -> None:
        """Register a synchronous callback to run on SIGTERM signal receipt.

        Callbacks run from inside the SIGTERM signal handler,
        BEFORE Hypercorn begins its graceful drain. Use this to
        set asyncio events that long-running request handlers observe via
        their cancellation-polling loops, so they can return before
        Hypercorn waits the full ``graceful_shutdown_timeout`` for the
        request to complete.

        Callbacks MUST be non-blocking and signal-safe — they execute
        synchronously on the main thread inside the signal handler. The
        typical pattern is::

            shutdown_event = asyncio.Event()
            app.register_pre_shutdown_callback(shutdown_event.set)

        Note: ``asyncio.Event.set()`` is safe to call from a signal
        handler when the event loop is running on the same thread.

        :param fn: A synchronous, non-blocking callable.
        :type fn: Callable[[], None]
        """
        self._pre_shutdown_callbacks.append(fn)

    async def _dispatch_shutdown(self) -> None:
        """Dispatch to the registered shutdown handler, or no-op."""
        if self._shutdown_fn is not None:
            await self._shutdown_fn()

    # ------------------------------------------------------------------
    # Snapshot lifecycle endpoints
    # ------------------------------------------------------------------

    def _authorize_lifecycle_request(self, request: Request) -> Optional[Response]:
        """Validate the lifecycle token presented on a lifecycle request.

        :param request: Incoming lifecycle request.
        :type request: Request
        :return: An error response when the request is not authorized, else ``None``.
        :rtype: Optional[Response]
        """
        expected = self._lifecycle_token
        if expected is None:
            if self._lifecycle_is_hosted and not self._lifecycle_allow_unauthenticated:
                return create_error_response(
                    "lifecycle_authentication_not_configured",
                    "Lifecycle authentication is required but is not configured.",
                    status_code=403,
                )
            return None
        provided = request.headers.get(_LIFECYCLE_TOKEN_HEADER)
        if provided is None or not hmac.compare_digest(provided.encode("utf-8"), expected.encode("utf-8")):
            return create_error_response(
                "unauthorized_lifecycle_request",
                "The lifecycle request is not authorized.",
                status_code=401,
            )
        return None

    @staticmethod
    async def _read_json_object(request: Request) -> dict[str, Any]:
        """Read and validate a lifecycle request body.

        :param request: Incoming lifecycle request.
        :type request: Request
        :return: Parsed JSON object.
        :rtype: dict[str, Any]
        """
        content_type = request.headers.get("content-type", "").split(";", 1)[0].strip().lower()
        if content_type != "application/json":
            raise ValueError("content type must be application/json")
        declared_length = request.headers.get("content-length")
        if declared_length is not None:
            try:
                length = int(declared_length)
            except ValueError:
                raise ValueError("content length is invalid") from None
            if length > _MAX_LIFECYCLE_BODY_BYTES:
                raise _LifecycleBodyTooLarge("body is too large")
        chunks: list[bytes] = []
        received = 0
        async for chunk in request.stream():
            received += len(chunk)
            if received > _MAX_LIFECYCLE_BODY_BYTES:
                raise _LifecycleBodyTooLarge("body is too large")
            chunks.append(chunk)
        try:
            payload = json.loads(b"".join(chunks))
        except (json.JSONDecodeError, UnicodeDecodeError) as exc:
            raise ValueError("body must be valid JSON") from exc
        if not isinstance(payload, dict):
            raise ValueError("body must be a JSON object")
        return payload

    def _parse_session_context(self, payload: dict[str, Any]) -> AgentSessionContext:
        """Parse and validate the after-restore session context.

        :param payload: Parsed after-restore request body.
        :type payload: dict[str, Any]
        :return: Validated session context.
        :rtype: AgentSessionContext
        """
        raw_context = payload.get("session_context")
        if not isinstance(raw_context, dict):
            raise ValueError("session_context must be a JSON object")

        session_id = raw_context.get("session_id")
        restore_id = raw_context.get("restore_id")
        if not isinstance(session_id, str) or not session_id or "\0" in session_id:
            raise ValueError("session_id must be a non-empty string")
        if not isinstance(restore_id, str) or not restore_id:
            raise ValueError("restore_id must be a non-empty string")
        raw_overrides = _validate_env_overrides(
            raw_context.get("session_env_overrides", {}),
            self._lifecycle_allowed_env_keys,
            session_id,
        )
        return AgentSessionContext(
            session_id=session_id,
            restore_id=restore_id,
            session_env_overrides=raw_overrides,
        )

    async def _before_snapshot_endpoint(self, request: Request) -> Response:
        unauthorized = AgentServerHost._authorize_lifecycle_request(self, request)
        if unauthorized is not None:
            return unauthorized
        try:
            await AgentServerHost._read_json_object(request)
        except _LifecycleBodyTooLarge:
            return create_error_response(
                "lifecycle_request_too_large",
                "The lifecycle request body is too large.",
                status_code=413,
            )
        except ValueError:
            return create_error_response(
                "invalid_before_snapshot_request",
                "The before-snapshot request is invalid.",
                status_code=400,
            )

        async with self._lifecycle.lock:
            if self._lifecycle.before_snapshot_completed:
                return JSONResponse({"status": "ok"})
            try:
                await self._before_snapshot()
                if self._lifecycle.before_snapshot_fn is not None:
                    await self._lifecycle.before_snapshot_fn()
            except Exception:  # pylint: disable=broad-exception-caught
                logger.exception("The before-snapshot lifecycle hook failed")
                return create_error_response(
                    "before_snapshot_failed",
                    "The before-snapshot hook failed.",
                    status_code=500,
                )
            self._lifecycle.captured_environment_values = {
                key: os.environ.get(key) for key in self._lifecycle.applied_environment_variables
            }
            self._lifecycle.before_snapshot_completed = True
            return JSONResponse({"status": "ok"})

    async def _after_restore_endpoint(  # pylint: disable=too-many-return-statements,too-many-statements
        self, request: Request
    ) -> Response:
        unauthorized = AgentServerHost._authorize_lifecycle_request(self, request)
        if unauthorized is not None:
            return unauthorized
        try:
            return await AgentServerHost._run_after_restore(self, request)
        except Exception:  # pylint: disable=broad-exception-caught
            logger.error("The after-restore hook failed; unfinished rollback state is retained")
            logger.debug("After-restore failure details", exc_info=True)
            return create_error_response(
                "after_restore_failed",
                "The after-restore hook failed.",
                status_code=500,
            )

    # pylint: disable-next=too-many-statements,too-many-locals,too-many-branches,too-many-return-statements
    async def _run_after_restore(self, request: Request) -> Response:
        from .tasks._manager import TaskManager  # pylint: disable=import-outside-toplevel

        try:
            payload = await AgentServerHost._read_json_object(request)
            context = AgentServerHost._parse_session_context(self, payload)
            session_guid = context.session_env_overrides.get(_SESSION_GUID_ENV)
            if session_guid is not None:
                is_hosted = self._lifecycle_is_hosted
                _config._validate_session_guid(session_guid, is_hosted)  # pylint: disable=protected-access
        except _LifecycleBodyTooLarge:
            return create_error_response(
                "lifecycle_request_too_large",
                "The lifecycle request body is too large.",
                status_code=413,
            )
        except ValueError as exc:
            return create_error_response(
                "invalid_after_restore_request",
                f"The after-restore request is invalid: {exc}",
                status_code=400,
            )

        async with self._lifecycle.lock:
            assigned_session_id = self._lifecycle.assigned_session_id
            if (self._task_manager_binding is not None and self._task_manager_binding[0] != context.session_id) or (
                assigned_session_id is not None and assigned_session_id != context.session_id
            ):
                return create_error_response(
                    "session_mismatch",
                    "The restored process is already assigned to another session.",
                    status_code=409,
                )
            if assigned_session_id is None:
                self._lifecycle.assigned_session_id = context.session_id

            # Finish interrupted cleanup under its original binding before rehydration.
            interrupted = await self._quiesce_tasks_before_rollback(self.config.session_id, self.config.session_guid)
            AgentServerHost._restore_lifecycle_environment(self)
            if interrupted:
                raise asyncio.CancelledError

            if context.restore_id in self._lifecycle.completed_restore_ids:
                restored = self._lifecycle.restored_session_context
                if restored is None:
                    raise RuntimeError("Completed restore is missing its session context")
                await self._activate_task_manager(restored.restore_id)
                return JSONResponse({"status": "ok"})

            effective_environment = dict(context.session_env_overrides)
            effective_environment.setdefault(_SESSION_ID_ENV, context.session_id)
            environment_variables = self._lifecycle.applied_environment_variables | effective_environment.keys()
            previous_environment = {key: os.environ.get(key, _MISSING_ENV) for key in environment_variables}
            captured_environment = dict(self._lifecycle.captured_environment_values)
            for key, value in previous_environment.items():
                if key not in captured_environment:
                    captured_environment[key] = None if value is _MISSING_ENV else str(value)
            agent_name = (
                effective_environment.get(
                    _AGENT_NAME_ENV, captured_environment.get(_AGENT_NAME_ENV, os.environ.get(_AGENT_NAME_ENV))
                )
                or ""
            )
            session_guid = (
                effective_environment.get(
                    _SESSION_GUID_ENV, captured_environment.get(_SESSION_GUID_ENV, os.environ.get(_SESSION_GUID_ENV))
                )
                or ""
            )
            if (
                self._task_manager is not None
                and self._task_manager_binding is not None
                and (self._task_manager_binding[1] != session_guid or self._task_manager_binding[2] != agent_name)
                and self._task_manager._has_live_workers  # pylint: disable=protected-access
            ):
                guid_changed = self._task_manager_binding[1] != session_guid
                return create_error_response(
                    "session_guid_mismatch" if guid_changed else "agent_mismatch",
                    (
                        "Cannot change session incarnation while task workers are running."
                        if guid_changed
                        else "Cannot change agent identity while task workers are running."
                    ),
                    status_code=409,
                )
            previous_session_id, previous_session_guid = (
                self.config.session_id,
                self.config.session_guid,
            )
            previous_config = vars(self.config).copy()
            task_manager = _get_active_task_manager()
            self._lifecycle.pending_rollback = _LifecycleRollback(
                previous_environment,
                previous_config,
                task_manager,
                TaskManager._provider_configuration_for(self.config),  # pylint: disable=protected-access
            )

            try:
                for key in environment_variables:
                    value = effective_environment.get(key, captured_environment[key])
                    if value is None:
                        os.environ.pop(key, None)
                    else:
                        os.environ[key] = value
                restored_config = _config.AgentConfig.from_env(hosted=self._lifecycle_is_hosted)
                if (
                    task_manager is not None
                    and task_manager._has_live_workers  # pylint: disable=protected-access
                    and not task_manager._provider_configuration_matches(  # pylint: disable=protected-access
                        TaskManager._provider_configuration_for(restored_config)  # pylint: disable=protected-access
                    )
                ):
                    raise RuntimeError("Cannot change task provider while workers are running")
                vars(self.config).update(vars(restored_config))
                if task_manager is not None:
                    task_manager._rehydrate_session_state(context.restore_id)  # pylint: disable=protected-access

                current_request_context = get_request_context()
                request_context_token = set_request_context(
                    FoundryAgentRequestContext(
                        call_id=current_request_context.call_id,
                        user_id=current_request_context.user_id,
                        session_id=context.session_id,
                    )
                )
                try:
                    await self._after_restore(context)
                    await self._activate_task_manager(context.restore_id, prepare_only=True)
                    if self._lifecycle.after_restore_fn is not None:
                        await self._lifecycle.after_restore_fn(context)
                    await self._activate_task_manager(context.restore_id)
                finally:
                    reset_request_context(request_context_token)
            except asyncio.CancelledError:
                await self._quiesce_tasks_before_rollback(previous_session_id, previous_session_guid)
                AgentServerHost._restore_lifecycle_environment(self)
                raise
            except Exception as exc:  # pylint: disable=broad-exception-caught
                interrupted = await self._quiesce_tasks_before_rollback(previous_session_id, previous_session_guid)
                AgentServerHost._restore_lifecycle_environment(self)
                if interrupted:
                    raise asyncio.CancelledError from exc
                logger.exception("The after-restore lifecycle hook failed")
                return create_error_response(
                    "after_restore_failed",
                    "The after-restore hook failed.",
                    status_code=500,
                )

            AgentServerHost._complete_restore(
                self,
                context,
                captured_environment,
                effective_environment,
            )
            return JSONResponse({"status": "ok"})

    def _complete_restore(
        self,
        context: AgentSessionContext,
        captured_environment: dict[str, Optional[str]],
        effective_environment: dict[str, str],
    ) -> None:
        self._lifecycle.restored_session_context = context
        self._lifecycle.completed_restore_ids.add(context.restore_id)
        self._lifecycle.captured_environment_values = captured_environment
        self._lifecycle.applied_environment_variables.update(effective_environment)
        self._lifecycle.before_snapshot_completed = False
        self._lifecycle.pending_rollback = None

    def _restore_lifecycle_environment(self) -> None:
        rollback = self._lifecycle.pending_rollback
        if rollback is None:
            return
        for key, value in rollback.environment.items():
            if value is _MISSING_ENV:
                os.environ.pop(key, None)
            else:
                os.environ[key] = str(value)
        vars(self.config).update(rollback.config)
        if rollback.task_manager is not None:
            rollback.task_manager._rehydrate_session_state()  # pylint: disable=protected-access
        self._lifecycle.pending_rollback = None

    # ------------------------------------------------------------------
    # Run helpers
    # ------------------------------------------------------------------

    def _build_hypercorn_config(self, host: str, port: int) -> object:
        """Create a Hypercorn config with resolved host, port and timeouts.

        :param host: Network interface to bind.
        :type host: str
        :param port: Port to bind.
        :type port: int
        :return: Configured Hypercorn config.
        :rtype: hypercorn.config.Config
        """
        from hypercorn.config import Config as HypercornConfig

        config = HypercornConfig()
        config.bind = [f"{host}:{port}"]
        config.graceful_timeout = float(self._graceful_shutdown_timeout)
        # Spec requires HTTP/1.1 only — disable HTTP/2
        config.h2_max_concurrent_streams = 0
        # WebSocket Ping/Pong keep-alive (RFC 6455 opcodes 0x9/0xA).
        # ``0`` (disabled) maps to Hypercorn's ``None`` sentinel; any
        # positive value is sent verbatim to Hypercorn.
        ws_ping = self.config.ws_ping_interval
        config.websocket_ping_interval = ws_ping if ws_ping > 0 else None  # type: ignore[attr-defined]
        # Access logging
        if self._access_log is not None:
            config.accesslog = self._access_log  # type: ignore[assignment]
            config.access_log_format = self._access_log_format
        return config

    def run(self, host: str = "0.0.0.0", port: Optional[int] = None) -> None:
        """Start the server synchronously.

        :param host: Network interface to bind. Defaults to ``"0.0.0.0"``.
        :type host: str
        :param port: Port to bind. Defaults to ``PORT`` env var or 8088.
        :type port: Optional[int]
        """
        from hypercorn.asyncio import serve as _hypercorn_serve

        resolved_port = _config.resolve_port(port)
        logger.info("AgentServerHost starting on %s:%s", host, resolved_port)
        config = self._build_hypercorn_config(host, resolved_port)

        async def _serve_with_shutdown_trigger() -> None:
            """Wrap hypercorn.serve with a custom shutdown_trigger.

             When Hypercorn's default ``shutdown_trigger=None``
            is used, Hypercorn registers its own SIGTERM/SIGINT handler
            via ``loop.add_signal_handler`` and our ``signal.signal``
            handler is overridden. We register our own
            ``loop.add_signal_handler`` here and pass the resulting wait
            as ``shutdown_trigger`` so Hypercorn uses our event — and we
            get to fire pre-shutdown callbacks synchronously on signal
            receipt, before Hypercorn begins its graceful drain.
            """
            loop = asyncio.get_event_loop()
            signal_event = asyncio.Event()

            def _on_signal() -> None:
                # Run pre-shutdown callbacks BEFORE setting the event so
                # they fire before Hypercorn begins draining connections.
                for cb in self._pre_shutdown_callbacks:
                    try:
                        cb()
                    except Exception:  # pylint: disable=broad-exception-caught
                        logger.warning("Pre-shutdown callback raised", exc_info=True)
                signal_event.set()

            for signal_name in ("SIGINT", "SIGTERM", "SIGBREAK"):
                if hasattr(signal, signal_name):
                    try:
                        loop.add_signal_handler(getattr(signal, signal_name), _on_signal)
                    except NotImplementedError:
                        # Windows fallback — install via signal.signal directly.
                        signal.signal(getattr(signal, signal_name), lambda *_: _on_signal())

            await _hypercorn_serve(self, config, shutdown_trigger=signal_event.wait)  # type: ignore[arg-type]

        asyncio.run(_serve_with_shutdown_trigger())

    async def run_async(self, host: str = "0.0.0.0", port: Optional[int] = None) -> None:
        """Start the server asynchronously (awaitable).

        :param host: Network interface to bind. Defaults to ``"0.0.0.0"``.
        :type host: str
        :param port: Port to bind. Defaults to ``PORT`` env var or 8088.
        :type port: Optional[int]
        """
        from hypercorn.asyncio import serve as _hypercorn_serve

        resolved_port = _config.resolve_port(port)
        logger.info("AgentServerHost starting on %s:%s (async)", host, resolved_port)
        config = self._build_hypercorn_config(host, resolved_port)
        await _hypercorn_serve(self, config)  # type: ignore[arg-type]

    # ------------------------------------------------------------------
    # Health endpoint
    # ------------------------------------------------------------------

    async def _readiness_endpoint(self, request: Request) -> Response:  # pylint: disable=unused-argument
        """GET /readiness — readiness check endpoint.

        :param request: The incoming Starlette request.
        :type request: Request
        :return: The registered handler's response, or the default 200 OK response.
        :rtype: Response
        """
        if self._readiness_fn is not None:
            return await self._readiness_fn(request)
        return Response(_HEALTHY_BODY, media_type="application/json")
