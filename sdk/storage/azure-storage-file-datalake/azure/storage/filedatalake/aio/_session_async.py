# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for
# license information.
# --------------------------------------------------------------------------

import asyncio  # pylint: disable=do-not-import-asyncio
import copy
import logging
from datetime import datetime, timedelta, timezone
from typing import Any, cast, Dict, Optional, Tuple, TYPE_CHECKING
from urllib.parse import urlparse

from typing_extensions import Protocol

from azure.core.exceptions import AzureError, HttpResponseError
from azure.core.pipeline.policies import AsyncHTTPPolicy
from azure.storage.blob._generated.models import CreateSessionConfiguration, CreateSessionResponse

from .._session import (
    SESSION_BEARER_AUTH_KEY,
    Session,
    SessionContext,
    _apply_session_auth,
    _container_from_url,
    _extract_session,
    _is_cooldown_error,
    _to_service_url,
)
from .._shared.base_client_async import AsyncTransportWrapper

if TYPE_CHECKING:
    from azure.core.credentials_async import AsyncTokenCredential
    from azure.core.pipeline import PipelineRequest, PipelineResponse
    from azure.core.pipeline.transport import AsyncHttpTransport
    from .._shared.base_client import StorageAccountHostsMixin

_LOGGER = logging.getLogger(__name__)
UTC = timezone.utc


def _configure_session(kwargs: Dict[str, Any]) -> None:
    """Pop the session keywords and, if enabled, register a session policy factory for the pipeline.

    :param Dict[str, Any] kwargs: The client constructor keyword arguments. Modified in place.
    """
    use_session = bool(kwargs.pop("use_session", False))
    session_cache: Optional[SessionCache] = kwargs.pop("session_cache", None)
    session_account_name: Optional[str] = kwargs.pop("session_account_name", None)
    if not use_session:
        return

    def _factory(
        client: "StorageAccountHostsMixin",
        credential: Any,
        transport: "AsyncHttpTransport",
        audience: Optional[str],
        pipeline_kwargs: Dict[str, Any],
    ) -> AsyncStorageSessionPolicy:
        cache = session_cache
        if cache is None:
            sub_kwargs = dict(pipeline_kwargs)
            sub_kwargs.pop("_configuration", None)
            sub_kwargs.pop("pipeline", None)
            sub_kwargs.pop("sdk_moniker", None)
            sub_kwargs["transport"] = AsyncTransportWrapper(transport)
            if sub_kwargs.get("retry_policy") is not None:
                sub_kwargs["retry_policy"] = copy.copy(sub_kwargs["retry_policy"])
            sub_kwargs.pop("_additional_pipeline_policies", None)
            cache = TokenCredentialSessionCache(
                f"{client.scheme}://{client.primary_hostname}".replace(".dfs.", ".blob.", 1),
                cast("AsyncTokenCredential", credential),
                audience=audience,
                **sub_kwargs,
            )
        return AsyncStorageSessionPolicy(
            account_name=session_account_name or client.account_name,
            session_cache=cache,
        )

    kwargs["_session_policy_factory"] = _factory


class SessionCache(Protocol):
    """Supplies sessions for session-authenticated requests.

    ``get_session`` returns a Session to sign with session auth, or None to use bearer auth.
    Exceptions propagate and fail the request.
    """

    async def get_session(self, context: SessionContext) -> Optional[Session]: ...

    async def invalidate_session(self, context: SessionContext, current: Session) -> None: ...


class TokenCredentialSessionCache:
    """Creates, caches, and invalidates per-container sessions backed by an AsyncTokenCredential.

    A single instance may be shared across multiple clients to keep its sessions
    beyond the lifetime of any one of them. When none is supplied, each client
    creates one scoped to itself. An instance must not be shared across event loops.

    Concurrency: reads never await and never mutate; writes and CreateSession calls
    are serialized per container. Lock creation needs no guard because it has no
    await point, so the coroutine cannot be suspended between lookup and insert.

    :param str service_url: The blob service endpoint. Container and blob path segments
        and all query parameters are stripped.
    :param credential: The credential used to authorize CreateSession calls.
    :type credential: ~azure.core.credentials_async.AsyncTokenCredential
    :keyword str api_version: The Storage API version to use for CreateSession.
    """

    FALLBACK_COOLDOWN: timedelta = timedelta(minutes=5)
    """Cooldown applied to the fallback-to-bearer sentinel after an eligible create session failure."""

    def __init__(self, service_url: str, credential: "AsyncTokenCredential", **kwargs: Any) -> None:
        # module-level import would cycle
        from azure.storage.blob.aio import BlobServiceClient

        if not hasattr(credential, "get_token"):
            raise TypeError(
                f"TokenCredentialSessionCache requires an AsyncTokenCredential; "
                f"received {type(credential).__name__}."
            )
        kwargs["logging_body"] = False
        self._client = BlobServiceClient(_to_service_url(service_url), credential=credential, **kwargs)
        self._locks: Dict[str, asyncio.Lock] = {}
        self._entries: Dict[str, Session] = {}

    async def __aenter__(self) -> "TokenCredentialSessionCache":
        await self._client.__aenter__()
        return self

    async def __aexit__(self, *args: Any) -> None:
        await self._client.__aexit__(*args)

    async def close(self) -> None:
        """Close the client used to issue CreateSession calls.

        Only meaningful for a cache you constructed yourself; one created by a
        client shares that client's transport and closing it is a no-op.
        """
        await self._client.close()

    async def get_session(self, context: SessionContext) -> Optional[Session]:
        """Return a session, creating one on a miss.

        :param context: The outgoing request context.
        :type context: ~azure.storage.filedatalake.SessionContext
        :return: A session, or None if the caller should use bearer auth.
        :rtype: ~azure.storage.filedatalake.Session or None
        """
        container_name = _container_from_url(context.url)
        if container_name is None:
            return None

        session = self._get_cached(container_name)
        if session is None:
            session = await self._acquire(container_name)
        if session is None or session.is_fallback:
            return None
        return session

    async def invalidate_session(self, context: SessionContext, current: Session) -> None:
        """Drop the cached session if it still matches the rejected one.

        :param context: The rejected request context.
        :type context: ~azure.storage.filedatalake.SessionContext
        :param current: The session that was rejected.
        :type current: ~azure.storage.filedatalake.Session
        """
        container_name = _container_from_url(context.url)
        if container_name is not None:
            async with self._lock_container(container_name):
                cached = self._entries.get(container_name)
                if cached is not None and cached.session_token == current.session_token:
                    self._entries.pop(container_name, None)

    def _lock_container(self, container_name: str) -> asyncio.Lock:
        existing_lock = self._locks.get(container_name)
        if existing_lock is not None:
            return existing_lock
        return self._locks.setdefault(container_name, asyncio.Lock())

    def _get_cached(self, container_name: str) -> Optional[Session]:
        cached = self._entries.get(container_name, None)
        if cached is None or cached.expired():
            return None
        return cached

    def _put(self, container_name: str, session: Session) -> None:
        self._entries[container_name] = session

    def _put_fallback(self, container_name: str) -> None:
        self._entries[container_name] = Session(
            None, None, datetime.now(UTC) + self.FALLBACK_COOLDOWN, is_fallback=True
        )

    async def _acquire(self, container_name: str) -> Optional[Session]:
        async with self._lock_container(container_name):
            existing = self._get_cached(container_name)
            if existing is not None:
                return existing
            try:
                token, key, expires_at = await self._create_session(container_name)
            except HttpResponseError as error:
                headers = getattr(error.response, "headers", {})
                error_code = headers.get("x-ms-error-code", "")
                if _is_cooldown_error(error.status_code, error_code):
                    _LOGGER.warning(
                        "CreateSession failed for container '%s' (HTTP %s, %s); "
                        "falling back to bearer for %d seconds.",
                        container_name,
                        error.status_code,
                        error_code,
                        int(self.FALLBACK_COOLDOWN.total_seconds()),
                    )
                    self._put_fallback(container_name)
                else:
                    _LOGGER.warning(
                        "CreateSession failed for container '%s'; using bearer for this request.",
                        container_name,
                        exc_info=True,
                    )
                return None
            except (AzureError, ValueError):
                _LOGGER.warning(
                    "CreateSession failed for container '%s'; using bearer for this request.",
                    container_name,
                    exc_info=True,
                )
                return None
            session = Session(token, key, expires_at)
            self._put(container_name, session)
            return session

    async def _create_session(self, container_name: str) -> Tuple[str, str, datetime]:
        container_client = self._client.get_container_client(container_name)
        response: CreateSessionResponse = (
            await container_client._client.container.create_session(  # pylint: disable=protected-access
                create_session_configuration=CreateSessionConfiguration(authentication_type="HMAC")
            )
        )
        return _extract_session(response)


class AsyncStorageSessionPolicy(AsyncHTTPPolicy):
    """
    A pipeline policy that selects between session token and bearer token authentication.

    Eligible requests are authenticated with a session token obtained from the
    session cache. Everything else is left to the bearer token policy that
    sits earlier in the pipeline.
    """

    def __init__(
        self,
        *,
        account_name: Optional[str],
        session_cache: SessionCache,
    ) -> None:
        """Constructs an AsyncStorageSessionPolicy.

        :keyword str account_name: Storage account name; used as the signer
            identity when signing session-authenticated requests.
        :keyword session_cache: Supplies sessions for session-authenticated requests.
        :paramtype session_cache: ~azure.storage.filedatalake.aio.SessionCache
        :raises ValueError: if `account_name` is `None`.
        """
        if account_name is None:
            raise ValueError(
                "Unable to determine the account name from the service URL. "
                "Supply session_account_name when using a custom endpoint."
            )
        super().__init__()
        self._account_name = account_name
        self._session_cache = session_cache

    def is_request_eligible(self, request: "PipelineRequest") -> bool:
        """Checks whether the request can be signed with a session token.

        :param ~azure.core.pipeline.PipelineRequest request: The outgoing request.
        :return: True if the request can be signed with a session token.
        :rtype: bool
        """
        http_request = request.http_request
        if http_request.method != "GET":
            return False
        parsed = urlparse(http_request.url)
        segments = [seg for seg in parsed.path.split("/") if seg]
        if len(segments) < 2:
            return False
        query = http_request.query
        if "comp" in query or query.get("restype") == "container":
            return False
        return True

    async def send(self, request: "PipelineRequest") -> "PipelineResponse":
        """Orchestrate session auth.

        :param ~azure.core.pipeline.PipelineRequest request: The outgoing request.
        :return: The pipeline response.
        :rtype: ~azure.core.pipeline.PipelineResponse
        """
        if not self.is_request_eligible(request):
            return await self.next.send(request)
        context = SessionContext(url=request.http_request.url)
        session = await self.on_request(request, context)
        response = await self.next.send(request)
        return await self.on_response(request, response, session, context)

    async def on_request(self, request: "PipelineRequest", context: SessionContext) -> Optional[Session]:
        """Sign with session auth if the cache returns a session; otherwise leave the bearer header intact.

        :param ~azure.core.pipeline.PipelineRequest request: The request to (maybe) sign.
        :param context: The session context for this request.
        :type context: ~azure.storage.filedatalake.SessionContext
        :return: The session that was applied, else None.
        :rtype: Session or None
        """
        session = await self._session_cache.get_session(context)
        if session is None or not session.session_token or not session.session_key:
            return None

        # Kept so a 401 can serve this request with bearer instead of re-signing.
        request.context[SESSION_BEARER_AUTH_KEY] = request.http_request.headers.get("Authorization")
        _apply_session_auth(request, session.session_token, session.session_key, self._account_name)
        return session

    async def on_response(
        self,
        request: "PipelineRequest",
        response: "PipelineResponse",
        session: Optional[Session],
        context: SessionContext,
    ) -> "PipelineResponse":
        """On 401, invalidate the cached session and serve the request with bearer.

        :param ~azure.core.pipeline.PipelineRequest request: The original request.
        :param ~azure.core.pipeline.PipelineResponse response: The response to inspect.
        :param session: The session that signed the request, or `None` if bearer was used.
        :type session: Session or None
        :param context: The session context for this request.
        :type context: ~azure.storage.filedatalake.SessionContext
        :return: The final response.
        :rtype: ~azure.core.pipeline.PipelineResponse
        """
        if session is None:
            return response  # bearer was used; nothing session-related to react to

        if response.http_response.status_code == 401:
            _LOGGER.info("Session authentication: HTTP 401; invalidating session and retrying with bearer.")
            await self._session_cache.invalidate_session(context, session)
            bearer = request.context.get(SESSION_BEARER_AUTH_KEY)
            if bearer:
                request.http_request.headers["Authorization"] = bearer
                await response.http_response.close()
                return await self.next.send(request)

        return response
