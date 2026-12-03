# pylint: disable=line-too-long,useless-suppression,too-many-lines
# coding=utf-8
# --------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for license information.
# --------------------------------------------------------------------------
"""Async convenience methods patched onto FineTuningSessionClient.

All async training operations (create_session, forward_backward, optim_step,
save_weights, save_weights_for_sampler, sample, close_session) are added
directly to the generated ``FineTuningSessionClient`` class via ``patch_sdk()``.

Concurrency:
  - Heartbeat uses an ``asyncio.Task`` per session.
  - Chunked ``forward_backward`` uses ``asyncio.gather``.
  - A configurable ``asyncio.Semaphore`` gates concurrent POSTs to prevent
    connection storms (default: 64).

Usage::

    from azure.ai.finetuningsessions.aio import FineTuningSessionClient
    from azure.ai.finetuningsessions.models import AdamParams, LoRAConfig

    async with FineTuningSessionClient(endpoint, credential) as client:
        session_id = await client.create_session(
            base_model="<supported-base-model>", lora_config=LoRAConfig(rank=16)
        )
        fb = await client.forward_backward(session_id, batch, loss_fn="cross_entropy")
        opt = await client.optim_step(session_id, AdamParams(learning_rate=1e-4))
        await client.close_session(session_id)
"""

from __future__ import annotations

# The public API returns asyncio.Task; create_task, shield, semaphores and
# to_thread require asyncio, not merely a transport-provided sleep method.
import asyncio  # pylint: disable=do-not-import-asyncio
import contextvars as _contextvars
import json as _json
import logging as _logging
import random as _random
import time as _time
from functools import partial as _partial
from typing import (
    Any,
    Awaitable,
    Callable,
    Dict,
    List,
    NamedTuple,
    Optional,
    Union,
    cast,
)

from azure.core.credentials import AzureKeyCredential
from azure.core.credentials_async import AsyncTokenCredential
from azure.core.exceptions import DecodeError as _DecodeError
from azure.core.exceptions import HttpResponseError as _HttpResponseError
from azure.core.exceptions import ServiceRequestError as _ServiceRequestError
from azure.core.exceptions import ServiceResponseError as _ServiceResponseError
from azure.core.rest import HttpRequest as _HttpRequest

from .._capabilities import (
    _CAPABILITIES_REQUEST_HEADER,
    _AdvertisedCapabilities,
    _completion_feed_negotiated,
)
from .._client_options import _default_async_transport, _prepare_client_options
from .._exceptions import (
    MalformedResponseError,
    TextOnlyTrainingChunkError,
    _classify_http_error,
    _classify_poll_failure,
)
from .._exceptions import (
    RequestRetryableError as _RequestRetryableError,
)
from .._experimental import _check_experimental_request, _resolve_experimental_settings
from .._patch import (
    _API_VERSION,
    _DEFAULT_OPERATION_TIMEOUT_SEC,
    _LOOM_SUBPATH_TO_OP_TYPE,
    _MAX_CONCURRENT_SAMPLES,
    _MAX_REQUEST_RETRIES,
    _RETRIEVE_POLL_MAX,
    _RETRIEVE_POLL_MIN,
    _SAMPLE_THROTTLE_TIMEOUT_SEC,
    _TEXT_ONLY_CHUNK_ERRORS,
    _base_headers,
    _BoundedRetryState,
    _canonical_session_id,
    _chunk_data,
    _chunk_text_training_data,
    _clear_poll_log_state,
    _combine_fwd_bwd_results,
    _combine_text_training_results,
    _creation_wait,
    _ErrorBudget,
    _log_http,
    _maybe_log_poll_progress,
    _normalize_loom_result,
    _parse_checkpoint_path,
    _ProxyJwtRetryState,
    _resource_session_id,
    _retryable_resubmit_wait,
)
from .._text_only import (
    _is_protected_mutation,
    _operation_result,
    _text_sample_body,
    _text_training_response,
)
from .._utils.model_base import SdkJSONEncoder as _SdkJSONEncoder
from ..models import (
    AdamParams,
    CreateSessionRequest,
    Datum,
    ForwardBackwardInput,
    ForwardBackwardOperationResult,
    ForwardBackwardRequest,
    ForwardInput,
    ForwardRequest,
    FoundryFeaturesOptInKeys,
    FromCheckpoint,
    LoRAConfig,
    LossFn,
    LossFnConfig,
    ModelInput,
    ModelInputChunk,
    OperationResult,
    OptimStepRequest,
    SampleRequest,
    SamplingParams,
    SaveCheckpointRequest,
    SaveSamplerWeightsRequest,
    TextOnlySampleInput,
    TextOnlyTrainingInput,
    TrainingType,
)
from ._client import FineTuningSessionClient as _GeneratedClient
from ._completion_feed import _CompletionFeed


class _ClientBase(_GeneratedClient):
    """The generated async client with the tested preview authentication policies."""

    _heartbeat_tasks: dict[str, asyncio.Task]
    _heartbeat_shutdowns: dict[str, asyncio.Task]
    _post_semaphore: asyncio.Semaphore
    _sample_semaphore: asyncio.Semaphore
    _sampling_session_seq: dict[str, int]
    _session_resource_ids: dict[str, str]
    _completion_feeds: dict[str, _CompletionFeed]
    _completion_feed_enabled: dict[str, bool]
    _observer_closed: bool

    def __init__(
        self, endpoint: str, credential: Union[AsyncTokenCredential, AzureKeyCredential], **kwargs: Any
    ) -> None:
        options = dict(kwargs)
        settings = _resolve_experimental_settings(options.pop("experimental_settings", None))
        allow_insecure_http = options.pop("allow_insecure_http", False)
        options = _prepare_client_options(
            endpoint,
            credential,
            options,
            allow_insecure_http=allow_insecure_http,
            asynchronous=True,
        )
        if "connection_pool_limit" in options:
            limit = options.pop("connection_pool_limit")
            if isinstance(limit, bool) or not isinstance(limit, int):
                raise TypeError("connection_pool_limit must be a positive integer.")
            if limit <= 0:
                raise ValueError("connection_pool_limit must be a positive integer.")
            if any(options.get(name) is not None for name in ("transport", "pipeline", "session")):
                raise ValueError("connection_pool_limit cannot be combined with transport, pipeline or session.")
            options["transport"] = _default_async_transport(limit, **options)
        super().__init__(endpoint=endpoint, credential=cast(AsyncTokenCredential, credential), **options)
        cast(Any, self._config).allow_insecure_http = allow_insecure_http
        cast(Any, self._config).api_version = kwargs.get("api_version", "v1")
        cast(Any, self._config).experimental_settings = settings

    async def close(self) -> None:
        """Drain observation and heartbeat tasks before closing the HTTP pipeline."""
        _ensure_async_state(cast("FineTuningSessionClient", self))
        self._observer_closed = True
        await asyncio.gather(*(feed.close() for feed in self._completion_feeds.values()))
        for session_id in tuple(self._heartbeat_tasks):
            await _stop_heartbeat(cast("FineTuningSessionClient", self), session_id)
        await super().close()

    async def __aexit__(self, *args: Any) -> None:
        """Close the client and its background heartbeats on context exit.

        :param args: Exception type, value, and traceback supplied by the context manager.
            These arguments are not used when closing the client.
        :type args: ~typing.Any
        """
        await self.close()


_PREVIEW = FoundryFeaturesOptInKeys.FINETUNING_SESSIONS_V1_PREVIEW
_logger = _logging.getLogger(__name__)


_POLL_LOG_DEDUP_SEC = 30.0

# Caller-supplied correlation label copied into background tasks at creation.
operation_label_var: _contextvars.ContextVar[str] = _contextvars.ContextVar("loom_operation_label", default="")


def set_operation_label(label: str) -> "_contextvars.Token[str]":
    """Set the operation timeline label for the current context.

    :param label: Correlation label included in operation timeline logs for this context.
    :type label: str
    :return: A context token that can restore the previous label with ``reset_operation_label``.
    :rtype: ~contextvars.Token[str]
    """
    return operation_label_var.set(label)


def reset_operation_label(token: "_contextvars.Token[str]") -> None:
    """Restore the operation timeline label to its previous value.

    :param token: Context token returned by the corresponding ``set_operation_label`` call.
    :type token: ~contextvars.Token[str]
    """
    operation_label_var.reset(token)


def _label_suffix() -> str:
    label = operation_label_var.get()
    return f" label={label}" if label else ""


async def _to_thread_and_drain_on_cancel(
    function: Callable[..., Any],
    /,
    *args: Any,
    task_name: str,
    **kwargs: Any,
) -> Any:
    """Run work off-loop without orphaning its thread when the caller is cancelled.

    Calls the synchronous ``function`` in a worker thread, forwarding ``args``
    and ``kwargs`` to it. Cancellation waits for the worker to finish before
    propagating to the caller.

    :param args: Positional arguments forwarded to the worker function.
    :type args: ~typing.Any
    :keyword task_name: Name assigned to the worker task for diagnostics.
    :paramtype task_name: str
    :return: The value returned by the worker function.
    :rtype: ~typing.Any
    """
    worker = asyncio.create_task(
        asyncio.to_thread(function, *args, **kwargs),
        name=task_name,
    )
    try:
        return await asyncio.shield(worker)
    except asyncio.CancelledError:
        try:
            await worker
        except Exception:  # pylint: disable=broad-exception-caught
            # Log any worker failure without replacing the caller's cancellation.
            _logger.exception("[%s] worker failed while draining after cancellation", task_name)
        raise


async def _chunk_data_async(batch: List[Datum]) -> List[List[Datum]]:
    """Build chunks off-loop and drain work on cancellation.

    :param batch: Training data to split into request-sized chunks.
    :type batch: list[~azure.ai.finetuningsessions.models.Datum]
    :return: The lists of training data produced by the batch chunker.
    :rtype: list[list[~azure.ai.finetuningsessions.models.Datum]]
    """
    return await _to_thread_and_drain_on_cancel(
        _chunk_data,
        batch,
        task_name="chunk_data",
    )


async def _chunk_text_training_data_async(
    text_only_input: TextOnlyTrainingInput,
    batch: Optional[List[Datum]],
    loss_fn: Union[str, LossFn],
    loss_fn_config: Optional[LossFnConfig],
) -> List[dict]:
    return await _to_thread_and_drain_on_cancel(
        _chunk_text_training_data,
        text_only_input,
        batch,
        loss_fn,
        loss_fn_config,
        task_name="chunk_text_training_data",
    )


async def _completed_result_task(result: OperationResult, name: str) -> "asyncio.Task[OperationResult]":
    """Return the promised Task interface for an already-completed wave.

    :param result: Completed operation result to expose through the task.
    :type result: ~azure.ai.finetuningsessions.models.OperationResult
    :param name: Name assigned to the completed task for diagnostics.
    :type name: str
    :return: An already-completed task whose result is the supplied operation result.
    :rtype: ~asyncio.Task[~azure.ai.finetuningsessions.models.OperationResult]
    """

    async def completed() -> OperationResult:
        return result

    task = asyncio.create_task(completed(), name=name)
    await task
    return task


#: Default maximum concurrent POST requests.
_DEFAULT_POST_CONCURRENCY = 64


# -- Internal state initializer -----------------------------------------------


def _ensure_async_state(self: "FineTuningSessionClient") -> None:
    """Lazily initialize async state on the client instance."""
    # This module owns the private state used by its patched client methods;
    # exposing that state as public attributes would change the API.
    # pylint: disable=protected-access
    if not hasattr(self, "_heartbeat_tasks"):
        self._heartbeat_tasks = {}
    if not hasattr(self, "_heartbeat_shutdowns"):
        self._heartbeat_shutdowns = {}
    if not hasattr(self, "_post_semaphore"):
        self._post_semaphore = asyncio.Semaphore(_DEFAULT_POST_CONCURRENCY)
    if not hasattr(self, "_sampling_session_seq"):
        self._sampling_session_seq = {}
    if not hasattr(self, "_sample_semaphore"):
        # Lifecycle-scoped semaphore bounding concurrent sample() calls across
        # their full submit+poll lifecycle.
        self._sample_semaphore = asyncio.Semaphore(_MAX_CONCURRENT_SAMPLES)
    if not hasattr(self, "_session_resource_ids"):
        self._session_resource_ids = {}
    if not hasattr(self, "_completion_feeds"):
        self._completion_feeds = {}
        self._completion_feed_enabled = {}
        self._observer_closed = False


def _client_resource_session_id(
    self: "FineTuningSessionClient",
    session_id: str,
) -> str:
    _ensure_async_state(self)
    canonical_session_id = _canonical_session_id(session_id)
    # This module owns the client's private canonical-to-resource ID cache.
    return self._session_resource_ids.get(  # pylint: disable=protected-access
        canonical_session_id,
        _resource_session_id(session_id),
    )


def _get_or_create_completion_feed(
    self: FineTuningSessionClient,
    session_id: str,
) -> _CompletionFeed:
    _ensure_async_state(self)
    # This module owns the per-session observer cache, including sync adapters.
    # pylint: disable=protected-access
    if self._observer_closed:
        raise RuntimeError("Fine-tuning session client is closed")
    canonical = _canonical_session_id(session_id)
    feed = self._completion_feeds.get(canonical)
    if feed is None:
        feed = _CompletionFeed(
            self,
            _client_resource_session_id(self, session_id),
            _base_headers({"Content-Type": "application/json"}),
            {"api-version": _API_VERSION},
        )
        self._completion_feeds[canonical] = feed
    # pylint: enable=protected-access
    return feed


def _client_resource_subpath(
    self: "FineTuningSessionClient",
    subpath: str,
) -> str:
    prefix = "/fine_tuning/sessions/"
    if not subpath.startswith(prefix):
        return subpath
    session_id, separator, suffix = subpath[len(prefix) :].partition("/")
    resource_session_id = _client_resource_session_id(self, session_id)
    return f"{prefix}{resource_session_id}{separator}{suffix}"


# -- Background heartbeat -----------------------------------------------------


def _start_heartbeat(
    self: "FineTuningSessionClient",
    session_id: str,
    interval_sec: float = 30.0,
) -> None:
    """Start an asyncio task that sends heartbeat every interval_sec.

    :param session_id: Identifier of the session to keep alive.
    :type session_id: str
    :param interval_sec: Seconds between heartbeat sends. Defaults to 30.0.
    :type interval_sec: float
    """
    _ensure_async_state(self)
    session_id = _canonical_session_id(session_id)
    resource_session_id = _client_resource_session_id(self, session_id)

    async def _heartbeat_loop() -> None:
        first_success_logged = False
        while True:
            await asyncio.sleep(interval_sec)
            try:
                hb_req = _HttpRequest(
                    "POST",
                    "{endpoint}" + f"/fine_tuning/sessions/{resource_session_id}/heartbeat",
                    headers=_base_headers(),
                    params={"api-version": _API_VERSION},
                )
                resp = await self.send_request(hb_req)
                if resp.status_code != 200:
                    _logger.warning(
                        "[heartbeat] HTTP failure. status=%d SessionId=%s",
                        resp.status_code,
                        session_id,
                    )
                elif not first_success_logged:
                    _logger.info(
                        "[heartbeat] first HTTP success. SessionId=%s ResourceSessionId=%s status=200",
                        session_id,
                        resource_session_id,
                    )
                    first_success_logged = True
            except asyncio.CancelledError:
                return
            except Exception as exc:  # pylint: disable=broad-exception-caught
                # Keep best-effort heartbeats running after custom transport failures.
                _logger.warning(
                    "[heartbeat] failed. SessionId=%s ErrorType=%s",
                    session_id,
                    type(exc).__name__,
                )

    task = asyncio.create_task(_heartbeat_loop(), name=f"fts-heartbeat-{session_id}")
    # The client lifecycle helpers in this module own this private task registry.
    self._heartbeat_tasks[session_id] = task  # pylint: disable=protected-access
    _logger.info(
        "[heartbeat] task registered; not HTTP confirmation. SessionId=%s ResourceSessionId=%s interval=%.0fs",
        session_id,
        resource_session_id,
        interval_sec,
    )


async def _stop_heartbeat(self: "FineTuningSessionClient", session_id: str) -> None:
    """Cancel once and drain heartbeat cleanup before lifecycle requests.

    Concurrent callers share a shielded shutdown task, so cancelling one waiter
    cannot interrupt transport cleanup or let another waiter send early.

    :param session_id: Identifier of the session whose heartbeat must be cancelled and drained.
    :type session_id: str
    """
    # This lifecycle helper and its drain task own the client's private heartbeat registries.
    # pylint: disable=protected-access
    _ensure_async_state(self)
    session_id = _canonical_session_id(session_id)
    shutdown = self._heartbeat_shutdowns.get(session_id)
    if shutdown is None:
        task = self._heartbeat_tasks.get(session_id)
        if task is None:
            return
        if not task.done():
            task.cancel()

        async def drain() -> None:
            try:
                await task
            except asyncio.CancelledError:
                pass
            except Exception:  # pylint: disable=broad-exception-caught
                # Log any task failure so registry cleanup and lifecycle shutdown can finish.
                _logger.exception("[heartbeat] failed during shutdown. SessionId=%s", session_id)
            finally:
                if self._heartbeat_tasks.get(session_id) is task:
                    self._heartbeat_tasks.pop(session_id, None)
                    _logger.info("[heartbeat] task stopped. SessionId=%s", session_id)
                self._heartbeat_shutdowns.pop(session_id, None)

        shutdown = asyncio.create_task(drain(), name=f"fts-heartbeat-shutdown-{session_id}")
        if not shutdown.done():
            self._heartbeat_shutdowns[session_id] = shutdown
    await asyncio.shield(shutdown)


# -- Low-level helpers ---------------------------------------------------------


def _classify_and_raise(resp: Any, sc: int, *, session_id: Optional[str] = None) -> None:
    """Raise a typed exception for an error response, if one applies.

    Reads the response body (tolerating a non-JSON body) and delegates to
    ``_classify_http_error``. Raises the typed exception when the status is
    specifically classifiable; otherwise returns so the caller can fall
    through to its own ``resp.raise_for_status()``.

    :param resp: HTTP response whose body is inspected for a classifiable service error.
    :type resp: ~typing.Any
    :param sc: HTTP status code used to classify the error.
    :type sc: int
    :keyword session_id: Canonical session identifier to attach to engine errors, if known.
    :type session_id: str or None
    """
    try:
        resp_body = resp.json()
    except Exception:  # pylint: disable=broad-exception-caught
        # Custom response JSON errors must not bypass typed or HTTP-status handling.
        resp_body = None
    typed = _classify_http_error(sc, resp_body, response=resp, session_id=session_id)
    if typed is not None:
        raise typed


async def _post(  # pylint: disable=too-many-locals
    self: "FineTuningSessionClient",
    subpath: str,
    body_model: Any,
    extra_params: Optional[dict] = None,
    *,
    on_submit: Optional[Callable[[str], None]] = None,
) -> tuple[str, str]:
    """POST to enqueue a job.  Returns ``(request_id, op_type)``.

    Gated by ``_post_semaphore`` to prevent connection storms.
    Retries on 408/429/5xx (and unclassified 409s) with exponential backoff.
    A 409 that classifies to a terminal typed error (e.g. engine_dead) is
    non-retryable and raised on the first response.

    :param subpath: Operation path relative to the configured endpoint.
    :type subpath: str
    :param body_model: Request model or JSON-serializable body to encode with the SDK JSON encoder.
    :type body_model: ~typing.Any
    :param extra_params: Additional query parameters merged with the default API version.
        Defaults to ``None``.
    :type extra_params: dict[str, ~typing.Any] or None
    :keyword on_submit: Capture a protected training acknowledgement before
        validating the remaining submission fields.
    :paramtype on_submit: typing.Callable[[str], None] or None
    :return: The server-assigned request ID and the operation type used to interpret its result.
    :rtype: tuple[str, str]
    """
    # Keep the preview submission state machine intact: classification, retry
    # tracking, semaphore lifetime, and backoff ordering must remain unchanged.
    # pylint: disable=too-many-statements,too-many-nested-blocks
    _check_experimental_request(body_model, getattr(getattr(self, "_config", None), "experimental_settings", None))
    _ensure_async_state(self)
    subpath = _client_resource_subpath(self, subpath)
    body_json = _json.dumps(body_model, cls=_SdkJSONEncoder, exclude_readonly=True)
    post_params: dict = {"api-version": _API_VERSION}
    if extra_params:
        post_params.update(extra_params)
    op_type = _LOOM_SUBPATH_TO_OP_TYPE.get(subpath.rsplit("/", 1)[-1], "")
    timeline_session_id = subpath.split("/sessions/", 1)[1].split("/", 1)[0] if "/sessions/" in subpath else ""
    submit_queued = _time.monotonic()
    _logger.info(
        "[operation_timeline] submit_queued session_id=%s op=%s path=%s%s",
        timeline_session_id,
        op_type,
        subpath,
        _label_suffix(),
    )
    _log_http("request", "POST", subpath, body=_json.loads(body_json))

    # Reference-based training POSTs can commit before their response is lost.
    # Poll retries remain safe, but submission must not be replayed.
    max_retries = 0 if _is_protected_mutation(subpath, body_model) else 2
    protected_training = _is_protected_mutation(subpath, body_model)
    _BASE_TIMEOUT_SEC = 100  # per-request timeout; escalated on each retry
    _TIMEOUT_MULTIPLIER = 1.5
    # Non-retryable status codes: deterministic rejections that will
    # never succeed on retry. Surface a typed exception immediately.
    _NON_RETRYABLE = frozenset({400, 413, 422})

    # This module-level client implementation owns the private POST gate.
    async with self._post_semaphore:  # pylint: disable=protected-access
        submit_started = _time.monotonic()
        _logger.info(
            "[operation_timeline] submit_started session_id=%s op=%s path=%s queue_wait_ms=%.1f%s",
            timeline_session_id,
            op_type,
            subpath,
            (submit_started - submit_queued) * 1000.0,
            _label_suffix(),
        )
        last_status: Optional[int] = None
        consecutive_same_status = 0

        for attempt in range(max_retries + 1):
            # Escalate per-request timeout on retries so later attempts
            # aren't doomed to the same cutoff when the server is slow.
            request_timeout = _BASE_TIMEOUT_SEC * (_TIMEOUT_MULTIPLIER**attempt)
            try:
                post_req = _HttpRequest(
                    "POST",
                    "{endpoint}" + subpath,
                    headers=_base_headers({"Content-Type": "application/json"}),
                    params=post_params,
                    content=body_json,
                )
                resp = await self.send_request(post_req, connection_timeout=request_timeout)
                sc = resp.status_code

                # --- Non-retryable: classify and raise immediately ---
                if sc in _NON_RETRYABLE:
                    _classify_and_raise(resp, sc)
                    resp.raise_for_status()

                # --- Terminal 409 (engine dead): non-retryable ---
                # A 409 that classifies to a typed terminal error (e.g.
                # engine_dead) can never succeed on retry, so raise it now
                # instead of consuming the retry budget with duplicate backend
                # calls. An unclassified 409 returns from _classify_and_raise
                # and falls through to the retry tracking below, preserving its
                # existing behavior.
                if sc == 409:
                    _classify_and_raise(resp, sc)

                # --- Track repeated same-status for pattern detection ---
                if sc in (408, 409, 429) or (500 <= sc < 600):
                    if sc == last_status:
                        consecutive_same_status += 1
                    else:
                        consecutive_same_status = 1
                        last_status = sc

                    # After 2 consecutive identical failures, it's likely
                    # persistent — classify and raise typed if possible.
                    if consecutive_same_status >= 2:
                        _classify_and_raise(resp, sc)

                    if attempt < max_retries:
                        # Honor Retry-After header from server (seconds).
                        retry_after = resp.headers.get("Retry-After")
                        if retry_after is not None:
                            try:
                                wait = float(retry_after)
                            except (ValueError, TypeError):
                                wait = min(0.5 * (2**attempt), 10.0)
                        else:
                            wait = min(0.5 * (2**attempt), 10.0)
                        # Add jitter to prevent thundering herd.
                        wait *= 1 - 0.25 * _random.random()
                        _logger.warning(
                            "POST %s returned %d, retry %d/%d in %.1fs",
                            subpath,
                            sc,
                            attempt + 1,
                            max_retries,
                            wait,
                        )
                        await asyncio.sleep(wait)
                        continue

                    # Exhausted retries — classify before raising generic error.
                    _classify_and_raise(resp, sc)

                data = (
                    _text_training_response(resp.json, submission=True, on_submit=on_submit)
                    if protected_training and sc < 400
                    else None
                )
                _log_http(
                    "response",
                    "POST",
                    subpath,
                    status=sc,
                    body=data if data is not None else resp.json() if sc < 400 else None,
                )
                resp.raise_for_status()
                if data is None:
                    data = resp.json()
                _logger.info(
                    "[operation_timeline] submit_completed session_id=%s request_id=%s op=%s elapsed_ms=%.1f%s",
                    data.get("session_id", timeline_session_id),
                    data["request_id"],
                    op_type,
                    (_time.monotonic() - submit_started) * 1000.0,
                    _label_suffix(),
                )
                return (
                    data["request_id"],
                    op_type,
                )

            except _DecodeError as exc:
                if protected_training:
                    raise MalformedResponseError("Protected training returned invalid JSON") from exc
                raise
            except (_ServiceRequestError, _ServiceResponseError) as exc:
                if attempt < max_retries:
                    # Back off longer for network errors (timeout/connection
                    # failures). The actual request timeout is escalated via
                    # connection_timeout above.
                    wait = min(1.0 * (2**attempt), 10.0) * (1 - 0.25 * _random.random())
                    _logger.warning(
                        "POST %s %s(%s), retry %d/%d in %.1fs",
                        subpath,
                        type(exc).__name__,
                        exc,
                        attempt + 1,
                        max_retries,
                        wait,
                    )
                    await asyncio.sleep(wait)
                    continue
                raise

        raise RuntimeError("Submission retry loop ended without a response")


async def _post_sample(
    self: "FineTuningSessionClient",
    subpath: str,
    body_model: Any,
    extra_params: Optional[dict] = None,
    *,
    session_id: str,
) -> tuple[str, str]:
    """Submit a ``sample()`` job, holding 429 backpressure in place.

    Behaves like ``_post`` for genuine transient faults — 408/5xx (and
    unclassified 409s) and
    ``ServiceRequestError``/``ServiceResponseError`` get the same bounded
    (``max_retries``) retry with escalating per-request timeout. A 409 that
    classifies to a terminal typed error (e.g. engine_dead) is non-retryable
    and raised on the first response. It also treats a
    ``429`` as healthy throttling rather than a fault: the submit is retried in
    place (honoring ``Retry-After`` + jitter, clamped to the remaining budget)
    until the ``_SAMPLE_THROTTLE_TIMEOUT_SEC`` wall-clock deadline, then
    classified as a typed ``RateLimitedError``.

    The caller (``sample()``) already holds the lifecycle-scoped
    ``_sample_semaphore``; ``_post_semaphore`` is taken only around each
    individual send — never across a throttle sleep or fault backoff — so a
    throttled/backing-off sample never head-of-line-blocks other POSTs.

    :param subpath: Sampling operation path with the resolved wire ID.
    :type subpath: str
    :param body_model: Sampling request model or JSON-serializable request body.
    :type body_model: ~typing.Any
    :param extra_params: Additional query parameters merged with the default API version.
        Defaults to ``None``.
    :type extra_params: dict[str, ~typing.Any] or None
    :keyword session_id: Canonical identifier of the session that owns this sample.
    :paramtype session_id: str
    :return: The server-assigned request ID and the sampling operation type.
    :rtype: tuple[str, str]
    """
    # Preserve the preview ordering of JWT recovery, terminal classification,
    # throttle/fault budgets (including malformed success), and semaphore release before backoff.
    # pylint: disable=too-many-statements,too-many-locals
    _check_experimental_request(body_model, getattr(getattr(self, "_config", None), "experimental_settings", None))
    _ensure_async_state(self)
    body_json = _json.dumps(body_model, cls=_SdkJSONEncoder, exclude_readonly=True)
    post_params: dict = {"api-version": _API_VERSION}
    if extra_params:
        post_params.update(extra_params)
    op_type = _LOOM_SUBPATH_TO_OP_TYPE.get(subpath.rsplit("/", 1)[-1], "")
    _log_http("request", "POST", subpath, body=_json.loads(body_json))

    max_retries = 2
    _BASE_TIMEOUT_SEC = 100  # per-request timeout; escalated on each fault retry
    _TIMEOUT_MULTIPLIER = 1.5
    # Non-retryable status codes: deterministic rejections that will never
    # succeed on retry. Surface a typed exception immediately.
    _NON_RETRYABLE = frozenset({400, 413, 422})

    fault_attempt = 0  # bounds genuine faults (408/409/5xx + network); NOT 429
    throttle_start = _time.monotonic()
    jwt_retry_state = _ProxyJwtRetryState()

    while True:
        # Escalate per-request timeout on fault retries so later attempts aren't
        # doomed to the same cutoff when the server is slow.
        request_timeout = _BASE_TIMEOUT_SEC * (_TIMEOUT_MULTIPLIER ** min(fault_attempt, max_retries))
        post_req = _HttpRequest(
            "POST",
            "{endpoint}" + subpath,
            headers=_base_headers({"Content-Type": "application/json"}),
            params=post_params,
            content=body_json,
        )
        try:
            # Hold _post_semaphore only around the send, never across a sleep.
            # This module's client helpers own the private POST semaphore.
            async with self._post_semaphore:  # pylint: disable=protected-access
                resp = await self.send_request(post_req, connection_timeout=request_timeout)
        except (_ServiceRequestError, _ServiceResponseError) as exc:
            if fault_attempt < max_retries:
                # Back off (outside the semaphore) for network errors.
                wait = min(1.0 * (2**fault_attempt), 10.0) * (1 - 0.25 * _random.random())
                _logger.warning(
                    "POST %s %s(%s), retry %d/%d in %.1fs",
                    subpath,
                    type(exc).__name__,
                    exc,
                    fault_attempt + 1,
                    max_retries,
                    wait,
                )
                fault_attempt += 1
                await asyncio.sleep(wait)
                continue
            raise
        sc = resp.status_code
        retry_wait = jwt_retry_state.update_and_get_delay(resp, method="POST", path=subpath)
        if retry_wait is not None:
            await asyncio.sleep(retry_wait)
            continue

        # --- Non-retryable: classify and raise immediately ---
        if sc in _NON_RETRYABLE:
            _classify_and_raise(resp, sc, session_id=session_id)
            resp.raise_for_status()

        # --- Terminal 409 (engine dead): non-retryable ---
        # A 409 that classifies to a typed terminal error (e.g. engine_dead)
        # can never succeed on retry, so raise it now instead of spending the
        # fault budget on duplicate backend calls. An unclassified 409 returns
        # and falls through to the fault-retry branch below unchanged.
        if sc == 409:
            _classify_and_raise(resp, sc, session_id=session_id)

        # --- Sample throttle: 429 held in-place, wall-clock bounded ---
        # Healthy backpressure, not a fault: retry until the throttle deadline,
        # sleeping OUTSIDE _post_semaphore. Does NOT consume the fault budget.
        if sc == 429:
            elapsed = _time.monotonic() - throttle_start
            if elapsed < _SAMPLE_THROTTLE_TIMEOUT_SEC:
                retry_after = resp.headers.get("Retry-After")
                try:
                    wait = float(retry_after) if retry_after is not None else _RETRIEVE_POLL_MIN
                except (ValueError, TypeError):
                    wait = _RETRIEVE_POLL_MIN
                wait *= 1 - 0.25 * _random.random()  # jitter
                # Clamp to the remaining budget so a large Retry-After can never
                # push the wall-clock cap out; the next iteration then crosses the
                # deadline. Guaranteed > 0 (elapsed < cap here).
                wait = min(wait, _SAMPLE_THROTTLE_TIMEOUT_SEC - elapsed)
                _logger.warning(
                    "POST %s throttled (429), retry in %.1fs (%.0fs/%.0fs)",
                    subpath,
                    wait,
                    elapsed,
                    _SAMPLE_THROTTLE_TIMEOUT_SEC,
                )
                await asyncio.sleep(wait)
                continue
            _logger.warning(
                "POST %s throttled (429) for %.0fs >= cap %.0fs; giving up",
                subpath,
                elapsed,
                _SAMPLE_THROTTLE_TIMEOUT_SEC,
            )
            _classify_and_raise(resp, sc, session_id=session_id)
            resp.raise_for_status()

        # --- Faults: 408/409/5xx, bounded retry (sleep OUTSIDE the semaphore) ---
        if sc in (408, 409) or (500 <= sc < 600):
            if fault_attempt < max_retries:
                # Honor Retry-After header from server (seconds).
                retry_after = resp.headers.get("Retry-After")
                if retry_after is not None:
                    try:
                        wait = float(retry_after)
                    except (ValueError, TypeError):
                        wait = min(0.5 * (2**fault_attempt), 10.0)
                else:
                    wait = min(0.5 * (2**fault_attempt), 10.0)
                wait *= 1 - 0.25 * _random.random()  # jitter
                _logger.warning(
                    "POST %s returned %d, retry %d/%d in %.1fs",
                    subpath,
                    sc,
                    fault_attempt + 1,
                    max_retries,
                    wait,
                )
                fault_attempt += 1
                await asyncio.sleep(wait)
                continue

            # Exhausted retries — classify before raising generic error.
            _classify_and_raise(resp, sc, session_id=session_id)

        resp.raise_for_status()
        data = resp.json()
        try:
            request_id = data["request_id"]
        except KeyError as exc:
            malformed_error = MalformedResponseError(
                "Successful sampling response is missing request_id",
                response=resp,
            )
            if fault_attempt >= max_retries:
                raise malformed_error from exc
            wait = min(0.5 * (2**fault_attempt), 10.0) * (1 - 0.25 * _random.random())
            fault_attempt += 1
            _logger.warning(
                "POST %s returned a malformed success response, retry %d/%d in %.1fs",
                subpath,
                fault_attempt,
                max_retries,
                wait,
            )
            await asyncio.sleep(wait)
            continue
        _log_http("response", "POST", subpath, status=sc, body=data)
        return request_id, op_type


async def _poll(
    self: "FineTuningSessionClient",
    session_id: str,
    request_id: str,
    op_type: str,
    extra_result_fields: Optional[dict] = None,
    error_budget_sec: Optional[float] = None,
    operation_started_at: Optional[float] = None,
    poll_started_at: Optional[float] = None,
    poll_min_sec: Optional[float] = None,
    poll_max_sec: Optional[float] = None,
    protected_training: bool = False,
    _pending_once: bool = False,
    *,
    _wire_session_id: Optional[str] = None,
) -> OperationResult:
    """Short-poll the envelope endpoint until the request resolves.

    Adaptive backoff defaults to ``_RETRIEVE_POLL_MIN`` through
    ``_RETRIEVE_POLL_MAX``. Callers may override those bounds, including setting
    them equal for a fixed cadence. Retries 5xx and transient network errors.

    ``error_budget_sec`` is an ERROR budget, not a wall-clock budget (matching
    the sync ``_post_and_poll``): healthy pending progress is unbounded and
    CLEARS the budget, while a sustained streak of 5xx / 408 / 429 / transient
    network errors longer than the budget raises ``TimeoutError``. Pass ``None``
    to disable it (retry forever).

    :param session_id: Identifier of the session that owns the queued request.
    :type session_id: str
    :param request_id: Identifier of the submitted request to poll.
    :type request_id: str
    :param op_type: Operation type used for result normalization and diagnostics.
    :type op_type: str
    :param extra_result_fields: Fallback result fields used when a normalized field is missing
        or evaluates to false. Defaults to ``None``.
    :type extra_result_fields: dict[str, ~typing.Any] or None
    :param error_budget_sec: Maximum seconds in a continuous transient-error streak.
        ``None`` disables this error budget.
    :type error_budget_sec: float or None
    :param operation_started_at: Monotonic timestamp for the start of the overall operation,
        used to log total latency. ``None`` reports only the polling duration.
    :type operation_started_at: float or None
    :param poll_started_at: Monotonic timestamp for the start of polling, retained across
        resubmissions. ``None`` uses the current time.
    :type poll_started_at: float or None
    :param poll_min_sec: Minimum pending-result poll interval in seconds.
        ``None`` uses the default minimum interval.
    :type poll_min_sec: float or None
    :param poll_max_sec: Maximum pending-result poll interval in seconds.
        ``None`` uses the default maximum interval.
    :type poll_max_sec: float or None
    :param protected_training: Validate reference-training envelopes without changing native polling.
    :type protected_training: bool
    :param _pending_once: Return control to the observer after a healthy pending response.
    :type _pending_once: bool
    :keyword _wire_session_id: Resource ID already resolved by the sampling caller, if supplied.
    :paramtype _wire_session_id: str or None
    :return: The normalized and deserialized result of the completed operation.
    :rtype: ~azure.ai.finetuningsessions.models.OperationResult
    """
    # Preserve the preview poll state machine: pending progress resets the
    # error budget, while retry classification and result normalization stay ordered.
    # pylint: disable=too-many-locals,too-many-branches,too-many-statements,too-many-nested-blocks
    effective_poll_min = _RETRIEVE_POLL_MIN if poll_min_sec is None else poll_min_sec
    effective_poll_max = _RETRIEVE_POLL_MAX if poll_max_sec is None else poll_max_sec
    if effective_poll_min <= 0:
        raise ValueError("poll_min_sec must be greater than zero")
    if effective_poll_max < effective_poll_min:
        raise ValueError("poll_max_sec must be greater than or equal to poll_min_sec")

    resource_session_id = _client_resource_session_id(self, session_id) if _wire_session_id is None else _wire_session_id
    poll_path = f"/fine_tuning/sessions/{resource_session_id}/request/{request_id}"
    conn_backoff = 1.0
    poll_backoff = effective_poll_min
    error_budget = _ErrorBudget.for_polling(error_budget_sec, op_type=op_type, request_id=request_id)
    poll_start = poll_started_at if poll_started_at is not None else _time.monotonic()
    request_not_found_retry = _BoundedRetryState(
        limit_sec=120.0,
        base_delay_sec=1.0,
        max_delay_sec=10.0,
    )
    jwt_retry_state = _ProxyJwtRetryState()
    poll_attempts = 0

    while True:
        try:
            poll_attempts += 1
            poll_req = _HttpRequest(
                "GET",
                "{endpoint}" + f"/fine_tuning/sessions/{resource_session_id}/request/{request_id}",
                headers=_base_headers(),
                params={"api-version": _API_VERSION},
            )
            _log_http("request", "GET", poll_path)
            resp = await self.send_request(poll_req)
            retry_wait = jwt_retry_state.update_and_get_delay(resp, method="GET", path=poll_path)
            if retry_wait is not None:
                await asyncio.sleep(retry_wait)
                continue

            if resp.status_code == 200:
                envelope = _text_training_response(resp.json, submission=False) if protected_training else resp.json()
                _log_http("response", "GET", poll_path, status=200, body=envelope)
                conn_backoff = 1.0

                status = envelope.get("status")
                if status == "pending":
                    elapsed = _time.monotonic() - poll_start
                    _maybe_log_poll_progress(envelope, session_id, request_id, op_type, elapsed)
                    error_budget.clear()
                    if _pending_once:
                        return None  # type: ignore[return-value]
                    await asyncio.sleep(poll_backoff)
                    poll_backoff = min(poll_backoff * 2, effective_poll_max)
                    continue
                if status == "failed":
                    _clear_poll_log_state(session_id, request_id, op_type)
                    typed = _classify_poll_failure(envelope, session_id=session_id)
                    if typed is not None:
                        raise typed
                    raise RuntimeError(
                        f"{op_type} request {request_id} failed "
                        f"[{envelope.get('error_code') or envelope.get('code') or 'unknown'}]: "
                        f"{envelope.get('error')} "
                        f"(debug_ref={envelope.get('debug_ref') or 'n/a'})"
                    )
                if status != "completed":
                    _clear_poll_log_state(session_id, request_id, op_type)
                    raise RuntimeError(
                        f"Unexpected envelope status {status!r} for " f"{op_type} request {request_id}: {envelope}"
                    )

                # completed -- normalize and deserialize.
                _clear_poll_log_state(session_id, request_id, op_type)
                consumed_at = _time.monotonic()
                poll_elapsed_ms = (consumed_at - poll_start) * 1000.0
                operation_elapsed_ms = (
                    (consumed_at - operation_started_at) * 1000.0
                    if operation_started_at is not None
                    else poll_elapsed_ms
                )
                _logger.info(
                    "[operation_timeline] result_consumed session_id=%s request_id=%s "
                    "op=%s poll_attempts=%d elapsed_ms=%.1f poll_elapsed_ms=%.1f%s",
                    session_id,
                    request_id,
                    op_type,
                    poll_attempts,
                    operation_elapsed_ms,
                    poll_elapsed_ms,
                    _label_suffix(),
                )
                raw = envelope.get("result") or {}
                normalized = _normalize_loom_result(raw, op_type, request_id)
                if extra_result_fields:
                    for k, v in extra_result_fields.items():
                        if not normalized.get(k):
                            normalized[k] = v
                return _operation_result(normalized)

            if resp.status_code == 404:
                wait = request_not_found_retry.next_delay()
                if wait is not None:
                    log = _logger.warning if request_not_found_retry.attempts == 1 else _logger.debug
                    log(
                        "[poller] transient request-store 404 for %s/%s "
                        "(op=%s, %.1fs/%.1fs grace); retrying in %.1fs",
                        session_id,
                        request_id,
                        op_type,
                        request_not_found_retry.elapsed,
                        request_not_found_retry.limit_sec,
                        wait,
                    )
                    await asyncio.sleep(wait)
                    continue

            # Retryable HTTP status.
            if 500 <= resp.status_code < 600 or resp.status_code in (408, 429):
                body: Optional[Any] = None
                try:
                    body = resp.json()
                except Exception:  # pylint: disable=broad-exception-caught
                    # Custom response JSON failures must not change status-based retry/backoff.
                    body = None
                _log_http(
                    "response",
                    "GET",
                    poll_path,
                    status=resp.status_code,
                    body=body,
                )
                elapsed = _time.monotonic() - poll_start
                _logger.debug(
                    "[poller] retry on %s/%s after HTTP %d (%.0fs elapsed)",
                    session_id,
                    request_id,
                    resp.status_code,
                    elapsed,
                )
                error_budget.consume(f"HTTP {resp.status_code}")
                conn_backoff = 1.0
                # Honor Retry-After header if present.
                retry_after = resp.headers.get("Retry-After")
                if retry_after is not None:
                    try:
                        poll_wait = float(retry_after)
                    except (ValueError, TypeError):
                        poll_wait = _RETRIEVE_POLL_MIN
                else:
                    poll_wait = _RETRIEVE_POLL_MIN
                await asyncio.sleep(error_budget.clamp_delay(poll_wait))
                continue

            # Non-retryable HTTP error.
            _log_http(
                "response",
                "GET",
                poll_path,
                status=resp.status_code,
                body=None,
            )
            try:
                poll_body = resp.json()
            except Exception:  # pylint: disable=broad-exception-caught
                # Preserve typed/status error fallthrough for any custom response JSON failure.
                poll_body = None
            typed = _classify_http_error(resp.status_code, poll_body, response=resp, session_id=session_id)
            if typed is not None:
                raise typed
            resp.raise_for_status()

        except _DecodeError as exc:
            if protected_training:
                raise MalformedResponseError("Protected training returned invalid JSON") from exc
            raise
        except (_ServiceRequestError, _ServiceResponseError) as exc:
            elapsed = _time.monotonic() - poll_start
            _logger.warning(
                "[poller] retry on %s/%s after %s(%s) (%.0fs elapsed), backoff %.1fs",
                session_id,
                request_id,
                type(exc).__name__,
                exc,
                elapsed,
                conn_backoff,
            )
            error_budget.consume(type(exc).__name__)
            await asyncio.sleep(error_budget.clamp_delay(conn_backoff))
            conn_backoff = min(conn_backoff * 2, 30.0)
            continue


async def _poll_with_resubmit(
    self: "FineTuningSessionClient",
    session_id: str,
    request_id: str,
    op_type: str,
    subpath: str,
    body_model: Any,
    extra_params: Optional[dict] = None,
    extra_result_fields: Optional[dict] = None,
    post_fn: Optional[Callable[..., Awaitable[tuple[str, str]]]] = None,
    operation_started_at: Optional[float] = None,
    poll_min_sec: Optional[float] = None,
    poll_max_sec: Optional[float] = None,
    _feed: _CompletionFeed | None = None,
    _registration: int = 0,
    *,
    _wire_session_id: Optional[str] = None,
) -> OperationResult:
    """Poll an already-POSTed request, resubmitting on retryable failures.

    Shared by :func:`_post_and_poll` and :meth:`PendingRequests.poll_result`
    so every public surface (direct calls AND the pipelined ``*_post`` /
    ``*_async`` handles) honors the server's ``should_retry`` signal
    identically. On :class:`RequestRetryableError` (the server flagged the
    failure safe to retry — e.g. a drained pod, an orphan-sweep reclaim, or an
    upstream read timeout) we POST a **fresh request id** and poll again, up to
    ``_MAX_REQUEST_RETRIES`` times, honoring ``retry_after_sec`` with jitter.
    ``post_fn`` preserves specialized submit behavior, such as sample 429
    throttling, on every resubmit.

    Token-native retry remains driven by the flag. Reference-based text-only
    training is never resubmitted, even when the server flags a failure safe
    to retry; polling GETs remain retryable.

    :param session_id: Identifier of the session that owns the queued request.
    :type session_id: str
    :param request_id: Identifier of the request already accepted by the service.
    :type request_id: str
    :param op_type: Operation type used for result normalization and diagnostics.
    :type op_type: str
    :param subpath: Original operation path, relative to the endpoint, reused on resubmission.
    :type subpath: str
    :param body_model: Original request body reused when the service permits resubmission.
    :type body_model: ~typing.Any
    :param extra_params: Additional query parameters reused on resubmission. Defaults to ``None``.
    :type extra_params: dict[str, ~typing.Any] or None
    :param extra_result_fields: Fallback result fields used when a normalized field is missing
        or evaluates to false. Defaults to ``None``.
    :type extra_result_fields: dict[str, ~typing.Any] or None
    :param post_fn: Async submit callable used for resubmissions. ``None`` uses ``_post``.
    :type post_fn: ~typing.Callable[..., ~typing.Awaitable[tuple[str, str]]] or None
    :param operation_started_at: Monotonic timestamp for the original operation start,
        used to log total latency. ``None`` reports only polling latency.
    :type operation_started_at: float or None
    :param poll_min_sec: Minimum pending-result poll interval in seconds.
        ``None`` uses the default minimum interval.
    :type poll_min_sec: float or None
    :param poll_max_sec: Maximum pending-result poll interval in seconds.
        ``None`` uses the default maximum interval.
    :type poll_max_sec: float or None
    :param _feed: Client-owned completion observer, if sampling negotiated one.
    :type _feed: ~azure.ai.finetuningsessions.aio._completion_feed._CompletionFeed or None
    :param _registration: Submission registration owned by the observer.
    :type _registration: int
    :keyword _wire_session_id: Resource ID to reuse in result URLs without changing error identity.
    :paramtype _wire_session_id: str or None
    :return: The completed operation result from the original request or a successful resubmission.
    :rtype: ~azure.ai.finetuningsessions.models.OperationResult
    """
    attempt = 0
    poll_started_at = _time.monotonic()
    while True:
        try:
            poll_kwargs: dict[str, Any] = {
                "error_budget_sec": _DEFAULT_OPERATION_TIMEOUT_SEC,
                "operation_started_at": operation_started_at,
                "poll_started_at": poll_started_at,
            }
            if poll_min_sec is not None:
                poll_kwargs["poll_min_sec"] = poll_min_sec
            if poll_max_sec is not None:
                poll_kwargs["poll_max_sec"] = poll_max_sec
            if _wire_session_id is not None:
                poll_kwargs["_wire_session_id"] = _wire_session_id
            if _is_protected_mutation(subpath, body_model):
                poll_kwargs["protected_training"] = True
            if _feed is not None:
                # The observer owns the next fetch time. A pending GET must return control
                # instead of restarting ordinary polling while holding a fetch slot.
                poll_kwargs["_pending_once"] = True
            retrieve = _partial(
                _poll,
                self,
                session_id,
                request_id,
                op_type,
                extra_result_fields,
                **poll_kwargs,
            )
            if _feed is not None:
                return await _feed.wait(request_id, retrieve, _registration)
            return await retrieve()
        except _RequestRetryableError as exc:
            if _is_protected_mutation(subpath, body_model) or attempt >= _MAX_REQUEST_RETRIES:
                # Exhausted resubmits — surface the typed terminal error.
                raise
            attempt += 1
            wait = _retryable_resubmit_wait(exc.retry_after_sec)
            _logger.warning(
                "[resubmit] %s/%s failed retryably [%s]; resubmit %d/%d in %.1fs",
                session_id,
                request_id,
                exc.error_code or "unknown",
                attempt,
                _MAX_REQUEST_RETRIES,
                wait,
            )
            if _feed is not None:
                await _feed.call(_partial(asyncio.sleep, wait))
            else:
                await asyncio.sleep(wait)
            submit = post_fn or _post
            if _feed is not None:
                _registration = _feed.begin()
            try:
                submit_call = _partial(submit, self, subpath, body_model, extra_params)
                request_id, op_type = await (_feed.call(submit_call) if _feed is not None else submit_call())
            except BaseException:
                if _feed is not None:
                    _feed.end(_registration)
                raise


async def _post_and_poll(
    self: "FineTuningSessionClient",
    session_id: str,
    subpath: str,
    body_model: Any,
    extra_params: Optional[dict] = None,
    extra_result_fields: Optional[dict] = None,
) -> OperationResult:
    """POST to enqueue a job, then poll until it completes.

    Retryable-by-design failures (``RequestRetryableError`` — the server set
    ``should_retry`` on a failed request, e.g. a drained pod, an orphan-sweep
    reclaim, or an upstream read timeout) are resubmitted with a **fresh
    request id**, up to ``_MAX_REQUEST_RETRIES`` times, honoring the server's
    ``retry_after_sec`` hint with jitter. Retry is driven purely by the
    server's ``should_retry`` signal for token-native operations. Reference-based
    text-only training is never automatically re-POSTed.

    :param session_id: Identifier of the session that owns the operation.
    :type session_id: str
    :param subpath: Operation path relative to the configured endpoint.
    :type subpath: str
    :param body_model: Request model or JSON-serializable body to submit.
    :type body_model: ~typing.Any
    :param extra_params: Additional query parameters used for submission and resubmission.
        Defaults to ``None``.
    :type extra_params: dict[str, ~typing.Any] or None
    :param extra_result_fields: Fallback result fields used when a normalized field is missing
        or evaluates to false. Defaults to ``None``.
    :type extra_result_fields: dict[str, ~typing.Any] or None
    :return: The normalized and deserialized result of the completed operation.
    :rtype: ~azure.ai.finetuningsessions.models.OperationResult
    """
    operation_started_at = _time.monotonic()
    request_id, op_type = await _post(self, subpath, body_model, extra_params)
    return await _poll_with_resubmit(
        self,
        session_id,
        request_id,
        op_type,
        subpath,
        body_model,
        extra_params,
        extra_result_fields,
        operation_started_at=operation_started_at,
    )


# -- Public methods patched onto FineTuningSessionClient -----------------------


async def create_session(
    self: "FineTuningSessionClient",
    *,
    base_model: str,
    lora_config: LoRAConfig,
    type: str = "training",
    from_checkpoint: Optional[FromCheckpoint] = None,
    timeout_sec: float = 600.0,
    user_metadata: Optional[dict[str, Any]] = None,
    training_type: Optional[Union[str, TrainingType]] = None,
    text_only: bool = False,
) -> str:
    """Create a fine-tuning session and wait until the model is loaded.

    :keyword base_model: Name of the base model to load.
    :paramtype base_model: str
    :keyword lora_config: Required LoRA adapter configuration, including rank.
    :paramtype lora_config: ~azure.ai.finetuningsessions.models.LoRAConfig
    :keyword type: Session type string. Defaults to ``"training"``.
    :paramtype type: str
    :keyword from_checkpoint: Optional checkpoint to resume from.
    :paramtype from_checkpoint: ~azure.ai.finetuningsessions.models.FromCheckpoint or None
    :keyword timeout_sec: Maximum seconds to wait for model load.
    :paramtype timeout_sec: float
    :keyword user_metadata: Optional key/value metadata stored on the session
        record.
    :paramtype user_metadata: dict[str, ~typing.Any] or None
    :keyword training_type: Training tier, specified as a string or :class:`TrainingType`.
        Set this explicitly to select a tier; omission leaves selection to the service.
        Global jobs can run on
        any worker; datazone jobs require a worker in the same datazone as the
        API's region; Developer Tier jobs use eligible development capacity.
    :paramtype training_type: str or ~azure.ai.finetuningsessions.models.TrainingType or None
    :keyword text_only: Opt in to immutable public text/function-tool mode.
        Omission preserves token-native behavior.
    :paramtype text_only: bool
    :return: The ``session_id`` string (e.g. ``"session_abc12345"``).
    :rtype: str
    """
    # Preserve the preview create/load state machine, including deadline checks,
    # resource-ID mapping, error classification, and heartbeat startup ordering.
    # pylint: disable=too-many-locals,too-many-branches,too-many-statements
    _ensure_async_state(self)

    body = _json.loads(
        _json.dumps(
            CreateSessionRequest(
                type=type,
                base_model=base_model,
                lora_config=lora_config,
                user_metadata=user_metadata,
                training_type=training_type,
            ),
            cls=_SdkJSONEncoder,
            exclude_readonly=True,
        )
    )
    if not isinstance(text_only, bool):
        raise ValueError("text_only must be a bool")
    if text_only:
        body["text_only"] = True
    if from_checkpoint is not None:
        body["from_checkpoint"] = _json.loads(_json.dumps(from_checkpoint, cls=_SdkJSONEncoder, exclude_readonly=True))
        body["from_checkpoint"]["source_session_id"] = _canonical_session_id(
            body["from_checkpoint"]["source_session_id"]
        )

    body_json = _json.dumps(body)
    post_req = _HttpRequest(
        "POST",
        "{endpoint}/fine_tuning/sessions",
        headers=_base_headers(
            {
                "Content-Type": "application/json",
                _CAPABILITIES_REQUEST_HEADER: _AdvertisedCapabilities.COMPLETION_FEED,
            }
        ),
        params={"api-version": _API_VERSION},
        content=body_json,
    )
    _log_http("request", "POST", "/fine_tuning/sessions", body=_json.loads(body_json))
    post_resp = await self.send_request(post_req)
    _log_http(
        "response",
        "POST",
        "/fine_tuning/sessions",
        status=post_resp.status_code,
        body=post_resp.json() if post_resp.status_code < 400 else None,
    )
    if post_resp.status_code >= 400:
        try:
            resp_body = post_resp.json()
        except Exception:  # pylint: disable=broad-exception-caught
            # Preserve create-response HTTP classification if a custom JSON decoder fails.
            resp_body = None
        typed = _classify_http_error(post_resp.status_code, resp_body, response=post_resp)
        if typed is not None:
            raise typed
        post_resp.raise_for_status()
    data = post_resp.json()
    raw_session_id: str = data["session_id"]
    request_id: str = data["request_id"]
    _logger.info(
        "[create_session] POST response: raw_session_id=%s, request_id=%s",
        raw_session_id,
        request_id,
    )

    session_id = _canonical_session_id(raw_session_id)
    resource_session_id = _resource_session_id(raw_session_id)
    # Bound below as a client method; maintain its own private resource-ID map.
    self._session_resource_ids[session_id] = resource_session_id  # pylint: disable=protected-access
    self._completion_feed_enabled.setdefault(  # pylint: disable=protected-access
        session_id,
        _completion_feed_negotiated(post_resp.headers),
    )
    _logger.info(
        "[create_session] session_id transformed: raw=%s -> session_id=%s, resource_session_id=%s",
        raw_session_id,
        session_id,
        resource_session_id,
    )

    # Poll until model load completes.
    deadline = _time.monotonic() + timeout_sec
    conn_backoff = 1.0
    poll_backoff = _RETRIEVE_POLL_MIN
    _create_poll_start = _time.monotonic()
    not_found_retry = _BoundedRetryState(limit_sec=120.0, base_delay_sec=1.0, max_delay_sec=10.0)
    while True:
        _creation_wait(deadline, 0, timeout_sec, raw_session_id)
        try:
            poll_req = _HttpRequest(
                "GET",
                "{endpoint}" + f"/fine_tuning/sessions/{resource_session_id}/request/{request_id}",
                headers=_base_headers(),
                params={"api-version": _API_VERSION},
            )
            poll_path = f"/fine_tuning/sessions/{resource_session_id}/request/{request_id}"
            _log_http("request", "GET", poll_path)
            poll_resp = await self.send_request(poll_req)
            envelope = poll_resp.json() if poll_resp.status_code == 200 else None
            _log_http(
                "response",
                "GET",
                poll_path,
                status=poll_resp.status_code,
                body=envelope,
            )

            if poll_resp.status_code == 200:
                if not isinstance(envelope, dict):
                    raise RuntimeError(f"Unexpected response envelope for create request {request_id}")
                env_status = envelope.get("status")
                if env_status == "completed":
                    _logger.info(
                        "[create_session] model load completed: session_id=%s request_id=%s", session_id, request_id
                    )
                    _clear_poll_log_state(session_id, request_id, "create_session")
                    break
                if env_status == "failed":
                    _clear_poll_log_state(session_id, request_id, "create_session")
                    typed = _classify_poll_failure(envelope, session_id=session_id)
                    if typed is not None:
                        raise typed
                    raise RuntimeError(
                        f"Model load failed for session_id={raw_session_id} "
                        f"[{envelope.get('error_code') or envelope.get('code') or 'unknown'}]: "
                        f"{envelope.get('error') or 'unknown error'} "
                        f"(debug_ref={envelope.get('debug_ref') or 'n/a'})"
                    )
                if env_status != "pending":
                    raise RuntimeError(f"Unexpected envelope status {env_status!r} for create request {request_id}")
                # pending -> adaptive backoff
                if _time.monotonic() > deadline:
                    raise RuntimeError(
                        f"Timed out after {timeout_sec}s waiting for " f"session_id={raw_session_id} to become ready"
                    )
                elapsed = _time.monotonic() - _create_poll_start
                _maybe_log_poll_progress(envelope, session_id, request_id, "create_session", elapsed)
                conn_backoff = 1.0
                await asyncio.sleep(_creation_wait(deadline, poll_backoff, timeout_sec, raw_session_id))
                poll_backoff = min(poll_backoff * 2, _RETRIEVE_POLL_MAX)
                continue

            if poll_resp.status_code == 404:
                wait = not_found_retry.next_delay()
                if wait is not None:
                    await asyncio.sleep(_creation_wait(deadline, wait, timeout_sec, raw_session_id))
                    continue

            # Retryable HTTP status codes.
            if 500 <= poll_resp.status_code < 600 or poll_resp.status_code in (408, 429):
                if _time.monotonic() > deadline:
                    raise RuntimeError(
                        f"Timed out after {timeout_sec}s waiting for " f"session_id={raw_session_id} to become ready"
                    )
                elapsed = _time.monotonic() - _create_poll_start
                _logger.debug(
                    "[poller] retry on %s/%s after HTTP %d (%.0fs elapsed)",
                    session_id,
                    request_id,
                    poll_resp.status_code,
                    elapsed,
                )
                conn_backoff = 1.0
                retry_after = poll_resp.headers.get("Retry-After")
                try:
                    wait = float(retry_after) if retry_after is not None else _RETRIEVE_POLL_MIN
                except (TypeError, ValueError):
                    wait = _RETRIEVE_POLL_MIN
                await asyncio.sleep(_creation_wait(deadline, wait, timeout_sec, raw_session_id))
                continue

            # Non-retryable error.
            try:
                poll_body = poll_resp.json()
            except Exception:  # pylint: disable=broad-exception-caught
                # Keep model-load HTTP error fallthrough for any custom response JSON failure.
                poll_body = None
            typed = _classify_http_error(poll_resp.status_code, poll_body, response=poll_resp, session_id=session_id)
            if typed is not None:
                raise typed
            poll_resp.raise_for_status()

        except (_ServiceRequestError, _ServiceResponseError) as exc:
            if _time.monotonic() > deadline:
                raise RuntimeError(
                    f"Timed out after {timeout_sec}s waiting for " f"session_id={raw_session_id} to become ready"
                ) from exc
            elapsed = _time.monotonic() - _create_poll_start
            _logger.warning(
                "[poller] retry on %s/%s after %s(%s) (%.0fs elapsed), backoff %.1fs",
                session_id,
                request_id,
                exc.__class__.__name__,
                exc,
                elapsed,
                conn_backoff,
            )
            await asyncio.sleep(_creation_wait(deadline, conn_backoff, timeout_sec, raw_session_id))
            conn_backoff = min(conn_backoff * 2, 30.0)
            continue

    _start_heartbeat(self, session_id)
    return session_id


async def create_session_from_checkpoint(
    self: "FineTuningSessionClient",
    *,
    checkpoint_path: str,
    base_model: str,
    lora_config: LoRAConfig,
    type: str = "training",
    timeout_sec: float = 600.0,
) -> str:
    """Create a session resumed from a previously saved training checkpoint.

    :keyword checkpoint_path: Source checkpoint reference in the form
        ``"<source_session_id>/<checkpoint_name>"``.
    :paramtype checkpoint_path: str
    :keyword base_model: Base model name.
    :paramtype base_model: str
    :keyword lora_config: Required LoRA configuration matching the checkpoint.
    :paramtype lora_config: ~azure.ai.finetuningsessions.models.LoRAConfig
    :keyword type: Session type. Defaults to ``"training"``.
    :paramtype type: str
    :keyword timeout_sec: Maximum seconds to wait for model load.
    :paramtype timeout_sec: float
    :return: The ``session_id`` string.
    :rtype: str
    """
    source_session_id, checkpoint_id = _parse_checkpoint_path(checkpoint_path)
    return await create_session(
        self,
        base_model=base_model,
        lora_config=lora_config,
        type=type,
        from_checkpoint=FromCheckpoint(
            source_session_id=source_session_id,
            checkpoint_id=checkpoint_id,
        ),
        timeout_sec=timeout_sec,
    )


# -- Training ------------------------------------------------------------------


async def forward_backward(
    self: "FineTuningSessionClient",
    session_id: str,
    batch: Optional[List[Datum]] = None,
    *,
    loss_fn: Union[str, LossFn] = LossFn.CROSS_ENTROPY,
    loss_fn_config: Optional[LossFnConfig] = None,
    text_only_input: Optional[TextOnlyTrainingInput] = None,
) -> OperationResult:
    """Submit a mini-batch for a forward + backward pass.

    Automatically chunks large batches and submits chunks in parallel
    using ``asyncio.gather``.

    :param session_id: The session ID returned by ``create_session``.
    :type session_id: str
    :param batch: List of Datum.
    :type batch: list[~azure.ai.finetuningsessions.models.Datum]
    :keyword loss_fn: Loss function name. Defaults to ``"cross_entropy"``.
    :paramtype loss_fn: str or ~azure.ai.finetuningsessions.models.LossFn
    :keyword loss_fn_config: Optional per-loss hyper-parameters.
    :paramtype loss_fn_config: ~azure.ai.finetuningsessions.models.LossFnConfig or None
    :keyword text_only_input: Reference samples and scalar advantages instead of
        a token-native batch. Loss settings belong inside this object.
        Reference training is never automatically re-POSTed.
    :paramtype text_only_input: ~azure.ai.finetuningsessions.models.TextOnlyTrainingInput or None
    :return: OperationResult.
    :rtype: ~azure.ai.finetuningsessions.models.OperationResult
    """
    if text_only_input is not None:
        pending = await forward_backward_post(
            self,
            session_id,
            batch,
            loss_fn=loss_fn,
            loss_fn_config=loss_fn_config,
            text_only_input=text_only_input,
        )
        return await pending.poll_result()
    if batch is None:
        raise ValueError("Supply exactly one of batch or text_only_input")
    chunks = await _chunk_data_async(batch)
    if len(chunks) <= 1:
        return await _post_and_poll(
            self,
            session_id,
            f"/fine_tuning/sessions/{session_id}/forward_backward",
            ForwardBackwardRequest(
                forward_backward_input=ForwardBackwardInput(
                    data=batch,
                    loss_fn=loss_fn,
                    loss_fn_config=loss_fn_config,
                )
            ),
        )

    _logger.info(
        "[forward_backward] batch of %d datums split into %d chunks: %s",
        len(batch),
        len(chunks),
        [len(c) for c in chunks],
    )

    async def _submit_chunk(i: int, chunk: List[Datum]) -> ForwardBackwardOperationResult:
        _logger.info(
            "[forward_backward] sending chunk %d/%d (%d datums)",
            i + 1,
            len(chunks),
            len(chunk),
        )
        result = await _post_and_poll(
            self,
            session_id,
            f"/fine_tuning/sessions/{session_id}/forward_backward",
            ForwardBackwardRequest(
                forward_backward_input=ForwardBackwardInput(
                    data=chunk,
                    loss_fn=loss_fn,
                    loss_fn_config=loss_fn_config,
                )
            ),
        )
        if isinstance(result, ForwardBackwardOperationResult):
            return result
        return ForwardBackwardOperationResult(
            total_loss=getattr(result, "total_loss", None),
            per_datum_logprobs=getattr(result, "per_datum_logprobs", None),
            metrics=getattr(result, "metrics", None),
        )

    # Fire all chunks in parallel.
    chunk_results = await asyncio.gather(*(_submit_chunk(i, chunk) for i, chunk in enumerate(chunks)))
    chunk_sizes = [len(c) for c in chunks]
    return _combine_fwd_bwd_results(list(chunk_results), chunk_sizes)


async def forward(
    self: "FineTuningSessionClient",
    session_id: str,
    batch: List[Datum],
    *,
    loss_fn: Union[str, LossFn] = LossFn.CROSS_ENTROPY,
    loss_fn_config: Optional[LossFnConfig] = None,
) -> OperationResult:
    """Submit a mini-batch for a forward-only pass (no gradients).

    Automatically chunks large batches and submits chunks in parallel
    using ``asyncio.gather``.

    :param session_id: The session ID returned by ``create_session``.
    :type session_id: str
    :param batch: List of Datum.
    :type batch: list[~azure.ai.finetuningsessions.models.Datum]
    :keyword loss_fn: Loss function name. Defaults to ``"cross_entropy"``.
    :paramtype loss_fn: str or ~azure.ai.finetuningsessions.models.LossFn
    :keyword loss_fn_config: Optional per-loss hyper-parameters.
    :paramtype loss_fn_config: ~azure.ai.finetuningsessions.models.LossFnConfig or None
    :return: ForwardBackwardOperationResult with per-datum loss outputs.
        ``total_loss`` is None for forward-only operations.
    :rtype: ~azure.ai.finetuningsessions.models.OperationResult
    """
    chunks = await _chunk_data_async(batch)
    if len(chunks) <= 1:
        return await _post_and_poll(
            self,
            session_id,
            f"/fine_tuning/sessions/{session_id}/forward",
            ForwardRequest(
                forward_input=ForwardInput(
                    data=batch,
                    loss_fn=loss_fn,
                    loss_fn_config=loss_fn_config,
                )
            ),
        )

    _logger.info(
        "[forward] batch of %d datums split into %d chunks: %s",
        len(batch),
        len(chunks),
        [len(c) for c in chunks],
    )

    async def _submit_chunk(i: int, chunk: List[Datum]) -> ForwardBackwardOperationResult:
        _logger.info(
            "[forward] sending chunk %d/%d (%d datums)",
            i + 1,
            len(chunks),
            len(chunk),
        )
        result = await _post_and_poll(
            self,
            session_id,
            f"/fine_tuning/sessions/{session_id}/forward",
            ForwardRequest(
                forward_input=ForwardInput(
                    data=chunk,
                    loss_fn=loss_fn,
                    loss_fn_config=loss_fn_config,
                )
            ),
        )
        if isinstance(result, ForwardBackwardOperationResult):
            return result
        return ForwardBackwardOperationResult(
            total_loss=getattr(result, "total_loss", None),
            loss_fn_output_type=getattr(result, "loss_fn_output_type", None),
            loss_fn_outputs=getattr(result, "loss_fn_outputs", None),
            per_datum_logprobs=getattr(result, "per_datum_logprobs", None),
            metrics=getattr(result, "metrics", None),
        )

    # Fire all chunks in parallel.
    chunk_results = await asyncio.gather(*(_submit_chunk(i, chunk) for i, chunk in enumerate(chunks)))
    chunk_sizes = [len(c) for c in chunks]
    return _combine_fwd_bwd_results(list(chunk_results), chunk_sizes)


async def forward_post(
    self: "FineTuningSessionClient",
    session_id: str,
    batch: List[Datum],
    *,
    loss_fn: Union[str, LossFn] = LossFn.CROSS_ENTROPY,
    loss_fn_config: Optional[LossFnConfig] = None,
) -> "PendingRequests":
    """POST a forward-only pass without polling for completion.

    Automatically chunks large batches.  Each chunk's POST is awaited
    sequentially so the server assigns monotonically increasing UUID v7
    request IDs.  Returns a :class:`PendingRequests` handle whose
    ``poll_result()`` can be awaited later.

    :param session_id: The session ID.
    :type session_id: str
    :param batch: List of Datum.
    :type batch: list[~azure.ai.finetuningsessions.models.Datum]
    :keyword loss_fn: Loss function name.
    :paramtype loss_fn: str or ~azure.ai.finetuningsessions.models.LossFn
    :keyword loss_fn_config: Optional per-loss hyper-parameters.
    :paramtype loss_fn_config: ~azure.ai.finetuningsessions.models.LossFnConfig or None
    :return: PendingRequests handle.
    :rtype: ~azure.ai.finetuningsessions.aio._patch.PendingRequests
    """
    subpath = f"/fine_tuning/sessions/{session_id}/forward"
    chunks = await _chunk_data_async(batch)

    if len(chunks) > 1:
        _logger.info(
            "[forward_post] batch of %d datums split into %d chunks: %s",
            len(batch),
            len(chunks),
            [len(c) for c in chunks],
        )

    posted: List[_PostSpec] = []
    for chunk in chunks:
        body = ForwardRequest(
            forward_input=ForwardInput(
                data=chunk,
                loss_fn=loss_fn,
                loss_fn_config=loss_fn_config,
            )
        )
        operation_started_at = _time.monotonic()
        request_id, op_type = await _post(self, subpath, body)
        posted.append(
            _PostSpec(
                request_id,
                op_type,
                subpath,
                body,
                operation_started_at=operation_started_at,
            )
        )

    return PendingRequests(self, session_id, posted, chunks)


async def forward_async(
    self: "FineTuningSessionClient",
    session_id: str,
    batch: List[Datum],
    *,
    loss_fn: Union[str, LossFn] = LossFn.CROSS_ENTROPY,
    loss_fn_config: Optional[LossFnConfig] = None,
) -> "asyncio.Task[OperationResult]":
    """Submit a forward-only pass, return an asyncio Task for the result.

    Awaits all POSTs (with chunking) so that the server assigns UUID v7
    request IDs *before* this method returns.

    **Multi-chunk correctness:** When the batch is split into multiple HTTP
    chunks, this method awaits GPU completion of *all* chunks before
    returning, matching the forward_backward_async behavior.

    :param session_id: The session ID.
    :type session_id: str
    :param batch: List of Datum.
    :type batch: list[~azure.ai.finetuningsessions.models.Datum]
    :keyword loss_fn: Loss function name. Defaults to ``"cross_entropy"``.
    :paramtype loss_fn: str or ~azure.ai.finetuningsessions.models.LossFn
    :keyword loss_fn_config: Optional per-loss hyper-parameters.
    :paramtype loss_fn_config: ~azure.ai.finetuningsessions.models.LossFnConfig or None
    :return: An asyncio.Task whose result is an OperationResult.
    :rtype: ~asyncio.Task[~azure.ai.finetuningsessions.models.OperationResult] or
        ~asyncio.Future[~azure.ai.finetuningsessions.models.OperationResult]
    """
    # PendingRequests is this module's opaque handle; its private posted list
    # keeps the existing multi-chunk completion barrier without a new public API.
    # pylint: disable=protected-access
    pending = await forward_post(self, session_id, batch, loss_fn=loss_fn, loss_fn_config=loss_fn_config)

    if len(pending._posted) > 1:
        _logger.info(
            "[forward_async] multi-chunk (%d): awaiting all chunk results before returning",
            len(pending._posted),
        )
        result = await pending.poll_result()
        return await _completed_result_task(result, "fwd_poll_completed")

    return asyncio.create_task(pending.poll_result(), name="fwd_poll")


async def optim_step(
    self: "FineTuningSessionClient",
    session_id: str,
    adam_params: AdamParams,
) -> OperationResult:
    """Apply accumulated gradients with Adam.

    :param session_id: The session ID.
    :type session_id: str
    :param adam_params: Optimizer hyper-parameters.
    :type adam_params: ~azure.ai.finetuningsessions.models.AdamParams
    :return: OperationResult.
    :rtype: ~azure.ai.finetuningsessions.models.OperationResult
    """
    return await _post_and_poll(
        self,
        session_id,
        f"/fine_tuning/sessions/{session_id}/optim_step",
        OptimStepRequest(adam_params=adam_params),
    )


# -- POST-only variants (for pipelined training) -------------------------------


class _PostSpec(NamedTuple):
    """Everything needed to poll a POSTed request AND resubmit it if the server
    marks the failure retryable (``should_retry``).

    ``subpath`` / ``body_model`` / ``extra_params`` capture the original POST so
    :func:`_poll_with_resubmit` can re-issue it with a fresh request id.
    """

    request_id: str
    op_type: str
    subpath: str
    body_model: Any
    extra_params: Optional[dict] = None
    operation_started_at: Optional[float] = None


class PendingRequests:
    """Opaque handle returned by ``*_post`` methods.

    Holds the request IDs assigned by the server so that
    ``poll_result`` can wait for completion later.  This lets callers
    guarantee POST ordering (UUID v7) while backgrounding the poll.
    """

    def __init__(
        self,
        client: "FineTuningSessionClient",
        session_id: str,
        posted: List[_PostSpec],
        chunks: Optional[List[List[Datum]]] = None,
        extra_result_fields: Optional[dict] = None,
    ):
        self._client = client
        self._session_id = session_id
        self._posted = posted  # list of _PostSpec
        self._chunks = chunks  # only set for chunked forward_backward
        self._extra_result_fields = extra_result_fields

    async def poll_result(
        self,
        *,
        poll_min_sec: Optional[float] = None,
        poll_max_sec: Optional[float] = None,
    ) -> OperationResult:
        """Poll until all POSTed requests complete and return the combined result.

        Uses :func:`_poll_with_resubmit` so retryable (``should_retry``) failures
        are resubmitted here too — the pipelined ``*_post`` / ``*_async`` public
        surfaces get the same recovery as the direct ``_post_and_poll`` path.
        ``poll_min_sec`` and ``poll_max_sec`` override the default pending-result
        backoff bounds.

        :keyword poll_min_sec: Minimum pending-result poll interval in seconds.
            ``None`` uses the default minimum interval.
        :paramtype poll_min_sec: float or None
        :keyword poll_max_sec: Maximum pending-result poll interval in seconds.
            ``None`` uses the default maximum interval.
        :paramtype poll_max_sec: float or None
        :return: The operation result, combined across chunks when needed.
        :rtype: ~azure.ai.finetuningsessions.models.OperationResult
        """
        poll_kwargs: dict[str, float] = {}
        if poll_min_sec is not None:
            poll_kwargs["poll_min_sec"] = poll_min_sec
        if poll_max_sec is not None:
            poll_kwargs["poll_max_sec"] = poll_max_sec
        chunk_results = await self._poll_chunk_results(**poll_kwargs)
        if len(chunk_results) == 1:
            return chunk_results[0]

        chunk_sizes = [len(c) for c in self._chunks] if self._chunks else [1] * len(self._posted)
        return _combine_fwd_bwd_results(cast(List[ForwardBackwardOperationResult], chunk_results), chunk_sizes)

    async def _poll_chunk_results(
        self,
        *,
        poll_min_sec: Optional[float] = None,
        poll_max_sec: Optional[float] = None,
    ) -> List[OperationResult]:
        """Poll all requests and return their uncombined results in POST order.

        :keyword poll_min_sec: Minimum pending-result poll interval in seconds.
            ``None`` uses the default minimum interval.
        :paramtype poll_min_sec: float or None
        :keyword poll_max_sec: Maximum pending-result poll interval in seconds.
            ``None`` uses the default maximum interval.
        :paramtype poll_max_sec: float or None
        :return: Uncombined operation results in the order their requests were posted.
        :rtype: list[~azure.ai.finetuningsessions.models.OperationResult]
        """
        poll_kwargs: dict[str, float] = {}
        if poll_min_sec is not None:
            poll_kwargs["poll_min_sec"] = poll_min_sec
        if poll_max_sec is not None:
            poll_kwargs["poll_max_sec"] = poll_max_sec

        if len(self._posted) == 1:
            spec = self._posted[0]
            result = await _poll_with_resubmit(
                self._client,
                self._session_id,
                spec.request_id,
                spec.op_type,
                spec.subpath,
                spec.body_model,
                spec.extra_params,
                extra_result_fields=self._extra_result_fields,
                operation_started_at=spec.operation_started_at,
                poll_min_sec=poll_min_sec,
                poll_max_sec=poll_max_sec,
            )
            return [result]  # type: ignore[list-item]

        # Multiple chunks — poll in parallel, retaining POST order.
        async def _poll_one(spec: _PostSpec) -> OperationResult:
            result = await _poll_with_resubmit(
                self._client,
                self._session_id,
                spec.request_id,
                spec.op_type,
                spec.subpath,
                spec.body_model,
                spec.extra_params,
                extra_result_fields=self._extra_result_fields,
                operation_started_at=spec.operation_started_at,
                poll_min_sec=poll_min_sec,
                poll_max_sec=poll_max_sec,
            )
            if isinstance(result, ForwardBackwardOperationResult):
                return result
            return ForwardBackwardOperationResult(
                total_loss=getattr(result, "total_loss", None),
                loss_fn_output_type=getattr(result, "loss_fn_output_type", None),
                loss_fn_outputs=getattr(result, "loss_fn_outputs", None),
                per_datum_logprobs=getattr(result, "per_datum_logprobs", None),
                metrics=getattr(result, "metrics", None),
            )

        return list(await asyncio.gather(*(_poll_one(spec) for spec in self._posted)))


class _TextOnlyPendingRequests(PendingRequests):
    """Protected polling keeps accepted identities and never replays gradients."""

    def __init__(
        self,
        client: "FineTuningSessionClient",
        session_id: str,
        posted: List[_PostSpec],
        chunk_sizes: List[int],
        request_ids: List[str],
        chunk_offset: int,
        multi_chunk: bool,
    ):
        super().__init__(client, session_id, posted)
        self._text_chunk_sizes = chunk_sizes
        self._text_request_ids = request_ids
        self._text_chunk_offset = chunk_offset
        self._text_multi_chunk = multi_chunk

    async def _poll_chunk_results(
        self,
        *,
        poll_min_sec: Optional[float] = None,
        poll_max_sec: Optional[float] = None,
    ) -> List[OperationResult]:
        results: List[OperationResult] = []
        for index, spec in enumerate(self._posted):
            try:
                result = await _poll_with_resubmit(
                    self._client,
                    self._session_id,
                    spec.request_id,
                    spec.op_type,
                    spec.subpath,
                    spec.body_model,
                    spec.extra_params,
                    operation_started_at=spec.operation_started_at,
                    poll_min_sec=poll_min_sec,
                    poll_max_sec=poll_max_sec,
                )
            except asyncio.CancelledError:
                _logger.warning(
                    "Protected training polling cancelled; reconcile request IDs %s without replay",
                    self._text_request_ids,
                )
                raise
            except _TEXT_ONLY_CHUNK_ERRORS as exc:
                if not self._text_multi_chunk:
                    raise
                raise TextOnlyTrainingChunkError(
                    self._text_request_ids,
                    self._text_chunk_offset + index,
                    "poll",
                ) from exc
            results.append(result)
        return results

    async def poll_result(
        self,
        *,
        poll_min_sec: Optional[float] = None,
        poll_max_sec: Optional[float] = None,
    ) -> OperationResult:
        results = await self._poll_chunk_results(poll_min_sec=poll_min_sec, poll_max_sec=poll_max_sec)
        if len(results) == 1:
            return results[0]
        return _combine_text_training_results(results, self._text_chunk_sizes)


async def _forward_backward_text_chunks_post(
    self: "FineTuningSessionClient",
    session_id: str,
    chunks: List[dict],
    *,
    request_ids: Optional[List[str]] = None,
    chunk_offset: int = 0,
    multi_chunk: bool = False,
) -> _TextOnlyPendingRequests:
    subpath = f"/fine_tuning/sessions/{session_id}/forward_backward"
    known_ids = request_ids if request_ids is not None else []
    multi_chunk = multi_chunk or len(chunks) > 1
    posted: List[_PostSpec] = []
    for index, body in enumerate(chunks):
        operation_started_at = _time.monotonic()
        try:
            request_id, op_type = await _post(self, subpath, body, on_submit=known_ids.append)
        except asyncio.CancelledError:
            _logger.warning(
                "Protected training submission cancelled; reconcile known request IDs %s; "
                "the current submission may also have committed. Do not replay",
                known_ids,
            )
            raise
        except _TEXT_ONLY_CHUNK_ERRORS as exc:
            if not multi_chunk:
                raise
            raise TextOnlyTrainingChunkError(known_ids, chunk_offset + index, "submit") from exc
        posted.append(_PostSpec(request_id, op_type, subpath, body, None, operation_started_at))
    return _TextOnlyPendingRequests(
        self,
        session_id,
        posted,
        [len(body["text_only_input"]["samples"]) for body in chunks],
        known_ids,
        chunk_offset,
        multi_chunk,
    )


async def forward_backward_post(
    self: "FineTuningSessionClient",
    session_id: str,
    batch: Optional[List[Datum]] = None,
    *,
    loss_fn: Union[str, LossFn] = LossFn.CROSS_ENTROPY,
    loss_fn_config: Optional[LossFnConfig] = None,
    text_only_input: Optional[TextOnlyTrainingInput] = None,
) -> PendingRequests:
    """POST a forward+backward pass without polling for completion.

    Automatically chunks large batches.  Each chunk's POST is awaited
    sequentially so the server assigns monotonically increasing UUID v7
    request IDs.  Returns a :class:`PendingRequests` handle whose
    ``poll_result()`` can be awaited later.

    Use this instead of :meth:`forward_backward` when you need to
    guarantee that all forward_backward requests are registered on the
    server *before* a subsequent ``optim_step_post``.

    :param session_id: The session ID.
    :type session_id: str
    :param batch: List of Datum.
    :type batch: list[~azure.ai.finetuningsessions.models.Datum]
    :keyword loss_fn: Loss function name.
    :paramtype loss_fn: str or ~azure.ai.finetuningsessions.models.LossFn
    :keyword loss_fn_config: Optional per-loss hyper-parameters.
    :paramtype loss_fn_config: ~azure.ai.finetuningsessions.models.LossFnConfig or None
    :keyword text_only_input: Reference samples instead of a token-native batch.
        The returned handle polls without automatically re-POSTing reference training.
    :paramtype text_only_input: ~azure.ai.finetuningsessions.models.TextOnlyTrainingInput or None
    :return: PendingRequests handle.
    :rtype: ~azure.ai.finetuningsessions.aio._patch.PendingRequests
    """
    if text_only_input is not None:
        text_chunks = await _chunk_text_training_data_async(text_only_input, batch, loss_fn, loss_fn_config)
        return await _forward_backward_text_chunks_post(self, session_id, text_chunks)
    if batch is None:
        raise ValueError("Supply exactly one of batch or text_only_input")
    chunks = await _chunk_data_async(batch)
    if len(chunks) > 1:
        _logger.info(
            "[forward_backward_post] batch of %d datums split into %d chunks: %s",
            len(batch),
            len(chunks),
            [len(c) for c in chunks],
        )

    return await _forward_backward_chunks_post(
        self,
        session_id,
        chunks,
        loss_fn=loss_fn,
        loss_fn_config=loss_fn_config,
    )


async def _forward_backward_chunks_post(
    self: "FineTuningSessionClient",
    session_id: str,
    chunks: List[List[Datum]],
    *,
    loss_fn: Union[str, LossFn],
    loss_fn_config: Optional[LossFnConfig],
) -> PendingRequests:
    """POST precomputed forward/backward chunks sequentially.

    :param session_id: Identifier of the training session that will process the chunks.
    :type session_id: str
    :param chunks: Precomputed request-sized chunks of training data. The list and each
        chunk must be nonempty.
    :type chunks: list[list[~azure.ai.finetuningsessions.models.Datum]]
    :keyword loss_fn: Loss function applied to each chunk.
    :paramtype loss_fn: str or ~azure.ai.finetuningsessions.models.LossFn
    :keyword loss_fn_config: Optional per-loss hyperparameters applied to each chunk.
    :paramtype loss_fn_config: ~azure.ai.finetuningsessions.models.LossFnConfig or None
    :return: A handle for polling the submitted chunks and combining their results.
    :rtype: ~azure.ai.finetuningsessions.aio._patch.PendingRequests
    """
    if not chunks or any(not chunk for chunk in chunks):
        raise ValueError("Training batch must not be empty")
    subpath = f"/fine_tuning/sessions/{session_id}/forward_backward"

    posted: List[_PostSpec] = []
    for chunk in chunks:
        body = ForwardBackwardRequest(
            forward_backward_input=ForwardBackwardInput(
                data=chunk,
                loss_fn=loss_fn,
                loss_fn_config=loss_fn_config,
            )
        )
        operation_started_at = _time.monotonic()
        request_id, op_type = await _post(self, subpath, body)
        posted.append(
            _PostSpec(
                request_id,
                op_type,
                subpath,
                body,
                operation_started_at=operation_started_at,
            )
        )

    return PendingRequests(self, session_id, posted, chunks)


async def forward_backward_async(
    self: "FineTuningSessionClient",
    session_id: str,
    batch: Optional[List[Datum]] = None,
    *,
    loss_fn: Union[str, LossFn] = LossFn.CROSS_ENTROPY,
    loss_fn_config: Optional[LossFnConfig] = None,
    text_only_input: Optional[TextOnlyTrainingInput] = None,
    poll_min_sec: Optional[float] = None,
    poll_max_sec: Optional[float] = None,
    max_chunks_per_wave: Optional[int] = None,
) -> "asyncio.Task[OperationResult]":
    """Submit a forward+backward pass, return an asyncio Task for the result.

    Awaits all POSTs (with chunking) so that the server assigns UUID v7
    request IDs *before* this method returns.

    **Multi-chunk correctness:** When the batch is split into multiple HTTP
    chunks, this method awaits GPU completion of *all* chunks before
    returning.  This ensures that a subsequent ``optim_step_async`` POST
    cannot reach the engine until every chunk's gradients have been
    accumulated.  The returned task resolves immediately with the combined
    result.

    For single-chunk batches (the common case), only the poll phase runs
    in the background — fully pipelined, no extra latency.

    When ``max_chunks_per_wave`` is set, at most that many HTTP chunks are
    registered at once. Each wave completes before the next is posted. This
    bounds the worker's pre-optimizer batch while preserving one logical
    forward/backward operation and one subsequent optimizer step.

    :param session_id: The session ID.
    :type session_id: str
    :param batch: List of Datum.
    :type batch: list[~azure.ai.finetuningsessions.models.Datum]
    :keyword loss_fn: Loss function name. Defaults to ``"cross_entropy"``.
    :paramtype loss_fn: str or ~azure.ai.finetuningsessions.models.LossFn
    :keyword loss_fn_config: Optional per-loss hyper-parameters.
    :paramtype loss_fn_config: ~azure.ai.finetuningsessions.models.LossFnConfig or None
    :keyword text_only_input: Reference samples instead of a token-native batch.
        Whole reference entries are chunked by serialized size and count,
        without automatic gradient replay. Multi-chunk calls complete before
        returning; max_chunks_per_wave also bounds reference submissions.
    :paramtype text_only_input: ~azure.ai.finetuningsessions.models.TextOnlyTrainingInput or None
    :keyword poll_min_sec: Optional minimum pending-result poll interval.
    :paramtype poll_min_sec: float or None
    :keyword poll_max_sec: Optional maximum pending-result poll interval.
    :paramtype poll_max_sec: float or None
    :keyword max_chunks_per_wave: Maximum number of chunks to post before waiting
        for their completion. ``None`` preserves the existing all-at-once behavior.
    :paramtype max_chunks_per_wave: int or None
    :return: An asyncio.Task whose result is an OperationResult.
    :rtype: ~asyncio.Task[~azure.ai.finetuningsessions.models.OperationResult] or
        ~asyncio.Future[~azure.ai.finetuningsessions.models.OperationResult]
    """
    # PendingRequests is this module's opaque handle; its private chunk poller
    # and posted list preserve wave aggregation and completion ordering.
    # pylint: disable=protected-access
    if max_chunks_per_wave is not None and max_chunks_per_wave <= 0:
        raise ValueError("max_chunks_per_wave must be positive when set")

    poll_kwargs: dict[str, float] = {}
    if poll_min_sec is not None:
        poll_kwargs["poll_min_sec"] = poll_min_sec
    if poll_max_sec is not None:
        poll_kwargs["poll_max_sec"] = poll_max_sec

    if text_only_input is not None:
        text_chunks = await _chunk_text_training_data_async(text_only_input, batch, loss_fn, loss_fn_config)
        if len(text_chunks) == 1:
            pending_text = await _forward_backward_text_chunks_post(self, session_id, text_chunks)
            return asyncio.create_task(pending_text.poll_result(**poll_kwargs), name="fts-text-only-forward-backward")
        text_results: List[OperationResult] = []
        request_ids: List[str] = []
        wave_size = max_chunks_per_wave or len(text_chunks)
        for start in range(0, len(text_chunks), wave_size):
            pending_text = await _forward_backward_text_chunks_post(
                self,
                session_id,
                text_chunks[start : start + wave_size],
                request_ids=request_ids,
                chunk_offset=start,
                multi_chunk=True,
            )
            text_results.extend(await pending_text._poll_chunk_results(**poll_kwargs))
        combined_text = _combine_text_training_results(
            text_results,
            [len(body["text_only_input"]["samples"]) for body in text_chunks],
        )
        return await _completed_result_task(combined_text, "fts-text-only-forward-backward-completed")
    if batch is None:
        raise ValueError("Supply exactly one of batch or text_only_input")
    chunks = await _chunk_data_async(batch)
    if max_chunks_per_wave is not None and len(chunks) > max_chunks_per_wave:
        _logger.info(
            "[forward_backward_async] processing %d chunks in waves of at most %d",
            len(chunks),
            max_chunks_per_wave,
        )
        chunk_results: List[ForwardBackwardOperationResult] = []
        chunk_sizes: List[int] = []
        for start in range(0, len(chunks), max_chunks_per_wave):
            wave = chunks[start : start + max_chunks_per_wave]
            pending = await _forward_backward_chunks_post(
                self,
                session_id,
                wave,
                loss_fn=loss_fn,
                loss_fn_config=loss_fn_config,
            )
            chunk_results.extend(
                cast(List[ForwardBackwardOperationResult], await pending._poll_chunk_results(**poll_kwargs))
            )
            chunk_sizes.extend(len(chunk) for chunk in wave)

        wave_result = _combine_fwd_bwd_results(chunk_results, chunk_sizes)
        return await _completed_result_task(wave_result, "fwd_bwd_wave_completed")

    pending = await _forward_backward_chunks_post(
        self,
        session_id,
        chunks,
        loss_fn=loss_fn,
        loss_fn_config=loss_fn_config,
    )

    if len(pending._posted) > 1:
        # Multiple chunks: await GPU completion of all chunks NOW so that
        # the caller can safely post optim_step after this returns.
        #
        # Await every chunk before the caller can apply an optimizer step;
        # otherwise gradients from an incomplete batch could be applied.
        _logger.info(
            "[forward_backward_async] multi-chunk (%d): awaiting all chunk results before returning",
            len(pending._posted),
        )
        result = await pending.poll_result(**poll_kwargs)
        return await _completed_result_task(result, "fwd_bwd_poll_completed")

    return asyncio.create_task(
        pending.poll_result(**poll_kwargs),
        name="fwd_bwd_poll",
    )


async def optim_step_post(
    self: "FineTuningSessionClient",
    session_id: str,
    adam_params: AdamParams,
) -> PendingRequests:
    """POST an optim_step without polling for completion.

    Returns a :class:`PendingRequests` handle whose ``poll_result()``
    can be awaited later.

    :param session_id: The session ID.
    :type session_id: str
    :param adam_params: Optimizer hyper-parameters.
    :type adam_params: ~azure.ai.finetuningsessions.models.AdamParams
    :return: PendingRequests handle.
    :rtype: ~azure.ai.finetuningsessions.aio._patch.PendingRequests
    """
    subpath = f"/fine_tuning/sessions/{session_id}/optim_step"
    body = OptimStepRequest(adam_params=adam_params)
    operation_started_at = _time.monotonic()
    request_id, op_type = await _post(self, subpath, body)
    return PendingRequests(
        self,
        session_id,
        [
            _PostSpec(
                request_id,
                op_type,
                subpath,
                body,
                operation_started_at=operation_started_at,
            )
        ],
    )


async def optim_step_async(
    self: "FineTuningSessionClient",
    session_id: str,
    adam_params: AdamParams,
    *,
    poll_min_sec: Optional[float] = None,
    poll_max_sec: Optional[float] = None,
) -> "asyncio.Task[OperationResult]":
    """Submit an optim_step, return an asyncio Task for the result.

    Awaits the POST so the server assigns a UUID v7 *after* all preceding
    forward_backward_async calls.  Only the poll runs in the background.

    :param session_id: The session ID.
    :type session_id: str
    :param adam_params: Optimizer hyper-parameters.
    :type adam_params: ~azure.ai.finetuningsessions.models.AdamParams
    :keyword poll_min_sec: Optional minimum pending-result poll interval.
    :paramtype poll_min_sec: float or None
    :keyword poll_max_sec: Optional maximum pending-result poll interval.
    :paramtype poll_max_sec: float or None
    :return: An asyncio.Task whose result is an OperationResult.
    :rtype: ~asyncio.Task[~azure.ai.finetuningsessions.models.OperationResult]
    """
    pending = await optim_step_post(self, session_id, adam_params)
    poll_kwargs: dict[str, float] = {}
    if poll_min_sec is not None:
        poll_kwargs["poll_min_sec"] = poll_min_sec
    if poll_max_sec is not None:
        poll_kwargs["poll_max_sec"] = poll_max_sec
    return asyncio.create_task(
        pending.poll_result(**poll_kwargs),
        name="optim_poll",
    )


# -- Checkpoints ---------------------------------------------------------------


async def save_weights(
    self: "FineTuningSessionClient",
    session_id: str,
    path: str,
) -> OperationResult:
    """Save a training checkpoint (LoRA weights + optimizer state).

    :param session_id: The session ID.
    :type session_id: str
    :param path: Checkpoint name/path.
    :type path: str
    :return: OperationResult.
    :rtype: ~azure.ai.finetuningsessions.models.OperationResult
    """
    return await _post_and_poll(
        self,
        session_id,
        f"/fine_tuning/sessions/{session_id}/checkpoint",
        SaveCheckpointRequest(path=path),
        extra_result_fields={"checkpoint_id": path},
    )


async def save_weights_post(
    self: "FineTuningSessionClient",
    session_id: str,
    path: str,
    *,
    step_number: Optional[int] = None,
    metrics: Optional[Dict[str, Any]] = None,
) -> "PendingRequests":
    """POST a save-weights request without polling for completion.

    :param session_id: The session ID.
    :type session_id: str
    :param path: Checkpoint name/path.
    :type path: str
    :keyword step_number: Training step number for this checkpoint.
    :paramtype step_number: int or None
    :keyword metrics: Evaluation metrics at checkpoint time.
    :paramtype metrics: dict[str, ~typing.Any] or None
    :return: PendingRequests handle.
    :rtype: ~azure.ai.finetuningsessions.aio._patch.PendingRequests
    """
    subpath = f"/fine_tuning/sessions/{session_id}/checkpoint"
    body = SaveCheckpointRequest(path=path, step_number=step_number, metrics=metrics)
    operation_started_at = _time.monotonic()
    request_id, op_type = await _post(self, subpath, body)
    return PendingRequests(
        self,
        session_id,
        [
            _PostSpec(
                request_id,
                op_type,
                subpath,
                body,
                operation_started_at=operation_started_at,
            )
        ],
        extra_result_fields={"checkpoint_id": path},
    )


async def save_weights_async(
    self: "FineTuningSessionClient",
    session_id: str,
    path: str,
    *,
    step_number: Optional[int] = None,
    metrics: Optional[Dict[str, Any]] = None,
) -> "asyncio.Task[OperationResult]":
    """Submit a save-weights request, return an asyncio Task for the result.

    Awaits the POST so the server assigns a UUID v7 *after* all preceding
    requests.  Only the poll runs in the background.

    :param session_id: The session ID.
    :type session_id: str
    :param path: Checkpoint name/path.
    :type path: str
    :keyword step_number: Training step number for this checkpoint.
    :paramtype step_number: int or None
    :keyword metrics: Evaluation metrics at checkpoint time.
    :paramtype metrics: dict[str, ~typing.Any] or None
    :return: An asyncio.Task whose result is an OperationResult.
    :rtype: ~asyncio.Task[~azure.ai.finetuningsessions.models.OperationResult]
    """
    pending = await save_weights_post(self, session_id, path, step_number=step_number, metrics=metrics)
    return asyncio.create_task(pending.poll_result(), name=f"save_{path}")


async def _save_weights_for_sampler_post(
    self: "FineTuningSessionClient",
    session_id: str,
    *,
    sampling_session_seq_id: Optional[int] = None,
    path: Optional[str] = None,
) -> "PendingRequests":
    """Internal: POST a save-weights-for-sampler request without polling.

    :param session_id: Identifier of the session whose weights are saved for sampling.
    :type session_id: str
    :keyword sampling_session_seq_id: Sequence ID for an ephemeral sampler update.
        ``None`` requests a persisted sampler checkpoint.
    :paramtype sampling_session_seq_id: int or None
    :keyword path: Optional checkpoint name/path, also used as a fallback checkpoint
        identifier in the result. Defaults to ``None``.
    :paramtype path: str or None
    :return: A handle for polling the submitted sampler-weight save operation.
    :rtype: ~azure.ai.finetuningsessions.aio._patch.PendingRequests
    """
    subpath = f"/fine_tuning/sessions/{session_id}/checkpoint_sample"
    body = SaveSamplerWeightsRequest(
        seq_id=0,
        sampling_session_seq_id=sampling_session_seq_id,
        path=path,
    )
    operation_started_at = _time.monotonic()
    request_id, op_type = await _post(self, subpath, body)
    return PendingRequests(
        self,
        session_id,
        [
            _PostSpec(
                request_id,
                op_type,
                subpath,
                body,
                operation_started_at=operation_started_at,
            )
        ],
        extra_result_fields={"checkpoint_id": path or ""},
    )


async def save_weights_for_sampler_async(
    self: "FineTuningSessionClient",
    session_id: str,
    name: str,
) -> "asyncio.Task[OperationResult]":
    """Save a named, persisted sampler checkpoint.

    Await the returned task before using the checkpoint for sampling.

    :param session_id: The session ID.
    :type session_id: str
    :param name: Checkpoint name/identifier.
    :type name: str
    :return: An asyncio.Task whose result is an OperationResult with
        ``checkpoint_id`` set to *name*.
    :rtype: ~asyncio.Task[~azure.ai.finetuningsessions.models.OperationResult]
    """
    _ensure_async_state(self)
    pending = await _save_weights_for_sampler_post(
        self,
        session_id,
        path=name,
    )
    return asyncio.create_task(pending.poll_result(), name=f"sampler_{name}")


async def save_weights_and_get_sampling_client_async(
    self: "FineTuningSessionClient",
    session_id: str,
    name: str,
) -> "asyncio.Task[OperationResult]":
    """Make current LoRA weights available to the sampler without persisting them.

    Await the returned task before using the updated sampling weights.

    :param session_id: The session ID.
    :type session_id: str
    :param name: Checkpoint name/identifier (e.g. ``"step5"``).
    :type name: str
    :return: An asyncio.Task whose result is an OperationResult with
        ``checkpoint_id`` set to *name*.
    :rtype: ~asyncio.Task[~azure.ai.finetuningsessions.models.OperationResult]
    """
    # Preserve the existing 42-character public preview API name for callers.
    # Bound below as a client method; its per-session sequence counter stays private.
    # pylint: disable=name-too-long,protected-access
    _ensure_async_state(self)
    seq = self._sampling_session_seq.get(session_id, 0) + 1
    self._sampling_session_seq[session_id] = seq
    pending = await _save_weights_for_sampler_post(
        self,
        session_id,
        sampling_session_seq_id=seq,
        path=name,
    )
    return asyncio.create_task(pending.poll_result(), name=f"sync_sampler_{name}")


# -- Sampling ------------------------------------------------------------------


async def sample(
    self: "FineTuningSessionClient",
    session_id: str,
    prompt_tokens: Optional[List[int] | ModelInput] = None,
    sampling_params: Optional[SamplingParams] = None,
    *,
    checkpoint_id: str,
    text_only_input: Optional[TextOnlySampleInput] = None,
    num_samples: int = 1,
    sampling_session_id: Optional[str] = None,
    seq_id: Optional[int] = None,
    prompt_logprobs: bool = False,
    topk_prompt_logprobs: int = 0,
) -> OperationResult:
    """Generate completions using current LoRA weights.

    :param session_id: The session ID.
    :type session_id: str
    :param prompt_tokens: Tokenised prompt as a list of integer IDs, or a
        structured ``ModelInput`` for multimodal prompts.
    :type prompt_tokens: list[int] or ~azure.ai.finetuningsessions.models.ModelInput
    :param sampling_params: Generation parameters.
    :type sampling_params: ~azure.ai.finetuningsessions.models.SamplingParams
    :keyword checkpoint_id: Sampler checkpoint ID from ``save_weights_for_sampler``.
    :paramtype checkpoint_id: str
    :keyword text_only_input: Complete editable public message/tool history,
        instead of prompt_tokens. Results contain choices, not token sequences.
    :paramtype text_only_input: ~azure.ai.finetuningsessions.models.TextOnlySampleInput or None
    :keyword num_samples: Number of completions. Default 1.
    :paramtype num_samples: int
    :keyword sampling_session_id: Optional sampling session ID sent with the request.
    :paramtype sampling_session_id: str or None
    :keyword seq_id: Optional sequence ID sent with the sampling request.
    :paramtype seq_id: int or None
    :keyword prompt_logprobs: If True, return per-token log-probabilities for the prompt.
    :paramtype prompt_logprobs: bool
    :keyword topk_prompt_logprobs: Top-k log-probabilities per prompt token. 0 = none. Must be between 0 and 20 (default 0).
    :paramtype topk_prompt_logprobs: int
    :return: OperationResult.
    :rtype: ~azure.ai.finetuningsessions.models.OperationResult

    Concurrency is bounded by a lifecycle-scoped semaphore (size
    ``_MAX_CONCURRENT_SAMPLES``). The permit is held for the FULL submit+poll
    lifecycle so a throttled or slow-generating sample does not release capacity
    to a burst queued behind it. A 429 on submit is treated as healthy
    backpressure and retried in place — honoring ``Retry-After`` + jitter — until
    ``_SAMPLE_THROTTLE_TIMEOUT_SEC``, then a typed ``RateLimitedError`` is raised.
    """
    _ensure_async_state(self)
    if sampling_params is None:
        raise ValueError("sampling_params is required")
    body: Any
    if text_only_input is not None:
        body = _text_sample_body(
            text_only_input,
            prompt_tokens,
            sampling_params,
            num_samples=num_samples,
            sampling_session_id=sampling_session_id,
            seq_id=seq_id,
            prompt_logprobs=prompt_logprobs,
            topk_prompt_logprobs=topk_prompt_logprobs,
        )
    else:
        if prompt_tokens is None:
            raise ValueError("Supply exactly one of prompt_tokens or text_only_input")
        body = SampleRequest(
            num_samples=num_samples,
            prompt=(
                prompt_tokens
                if isinstance(prompt_tokens, ModelInput)
                else ModelInput(chunks=[ModelInputChunk(tokens=prompt_tokens)])
            ),
            sampling_params=sampling_params,
            topk_prompt_logprobs=topk_prompt_logprobs,
            sampling_session_id=sampling_session_id,
            seq_id=seq_id,
            prompt_logprobs=prompt_logprobs,
        )
    canonical = _canonical_session_id(session_id)
    # Resolve the original alias first: an uncached bare/model_ ID may route
    # differently from the canonical ID, which is used only as operation context.
    resource_id = _client_resource_session_id(self, session_id)
    subpath = f"/fine_tuning/sessions/{resource_id}/sample"
    submit = _partial(_post_sample, session_id=canonical)
    operation_started_at = _time.monotonic()
    # Hold the lifecycle-scoped permit across BOTH submit and poll: releasing it
    # after submit would let a queued burst starve slow/throttled in-flight
    # samples. Permit is released only when this sample fully resolves (success,
    # throttle-cap, or error) — samples are independent, so there is no
    # hold-and-wait cycle and thus no deadlock.
    # Bound below as a client method; this is its own lifecycle semaphore.
    async with self._sample_semaphore:  # pylint: disable=protected-access
        feed = None
        registration = 0
        if self._completion_feed_enabled.get(canonical, False):  # pylint: disable=protected-access
            feed = _get_or_create_completion_feed(self, session_id)
            registration = feed.begin()
            feed.pending_samples += 1
        try:
            try:
                submit_call = _partial(
                    submit,
                    self,
                    subpath,
                    body,
                    extra_params={"checkpoint_id": checkpoint_id},
                )
                request_id, op_type = await (feed.call(submit_call) if feed is not None else submit_call())
            except BaseException:
                if feed is not None:
                    feed.end(registration)
                raise
            result = await _poll_with_resubmit(
                self,
                canonical,
                request_id,
                op_type,
                subpath,
                body,
                extra_params={"checkpoint_id": checkpoint_id},
                post_fn=submit,
                operation_started_at=operation_started_at,
                _feed=feed,
                _registration=registration,
                _wire_session_id=resource_id,
            )
        except Exception:
            if feed is not None:
                feed.failed_samples += 1
            raise
        else:
            if feed is not None:
                feed.completed_samples += 1
            return result
        finally:
            if feed is not None:
                feed.pending_samples -= 1


# -- Session lifecycle ---------------------------------------------------------


async def attach_session(
    self: "FineTuningSessionClient",
    session_id: str,
) -> None:
    """Keep an existing session alive using this client's background heartbeat.

    Starts the existing 30-second, best-effort heartbeat without creating,
    loading, polling, or validating the session. Repeated attachment on this
    client is a no-op while the session's heartbeat remains registered.
    Client close/context exit stops heartbeats without unloading the session;
    ``close_session`` and ``delete_session`` retain their existing behavior.

    :param session_id: Existing session ID, using the same canonical or legacy
        ID forms as other session lifecycle methods.
    :type session_id: str
    :return: None.
    :rtype: None
    """
    # The same per-client registries are owned by creation and shutdown.
    # pylint: disable=protected-access
    _ensure_async_state(self)
    canonical_id = _canonical_session_id(session_id)
    if canonical_id in self._heartbeat_tasks:
        return
    self._session_resource_ids.setdefault(canonical_id, _resource_session_id(session_id))
    _start_heartbeat(self, canonical_id)


async def close_session(
    self: "FineTuningSessionClient",
    session_id: str,
) -> None:
    """Unload the session from the GPU engine.

    Stops the background heartbeat, then issues the complete request.
    Known service errors retain the canonical session ID; a failed close does
    not confirm that the session was unloaded.

    :param session_id: The session ID to close.
    :type session_id: str
    :return: None.
    :rtype: None
    """
    resource_session_id = _client_resource_session_id(self, session_id)
    await _stop_heartbeat(self, session_id)
    close_req = _HttpRequest(
        "POST",
        "{endpoint}" + f"/fine_tuning/sessions/{resource_session_id}/complete",
        headers=_base_headers(),
        params={"api-version": _API_VERSION},
    )
    resp = await self.send_request(close_req)
    if resp.status_code >= 400:
        _classify_and_raise(resp, resp.status_code, session_id=_canonical_session_id(session_id))
    resp.raise_for_status()


async def delete_session(
    self: "FineTuningSessionClient",
    session_id: str,
) -> None:
    """Delete a session and cascade-delete its models, checkpoints, and sampling sessions.

    Stops the background heartbeat, then issues an HTTP DELETE against the
    session resource; the cascade is performed server-side.

    Idempotent — a 404 (session already gone) is swallowed.  Any other
    non-2xx surfaces via the standard SDK error path.

    :param session_id: The session ID to delete.
    :type session_id: str
    :return: None.
    :rtype: None
    """
    # Bound below as a client method; both delete paths clear its private resource-ID cache.
    # pylint: disable=protected-access
    session_id = _canonical_session_id(session_id)
    resource_session_id = _client_resource_session_id(self, session_id)
    await _stop_heartbeat(self, session_id)
    del_req = _HttpRequest(
        "DELETE",
        "{endpoint}" + f"/fine_tuning/sessions/{resource_session_id}",
        headers=_base_headers(),
        params={"api-version": _API_VERSION},
    )
    resp = await self.send_request(del_req)
    if resp.status_code == 404:
        self._session_resource_ids.pop(session_id, None)
        return
    if resp.status_code >= 400:
        try:
            resp_body = resp.json()
        except Exception:  # pylint: disable=broad-exception-caught
            # Preserve delete-response HTTP classification if a custom JSON decoder fails.
            resp_body = None
        typed = _classify_http_error(resp.status_code, resp_body, response=resp)
        if typed is not None:
            raise typed
        resp.raise_for_status()
    if not 200 <= resp.status_code < 300:
        raise _HttpResponseError(response=resp)
    self._session_resource_ids.pop(session_id, None)


# -- Statically visible supported public client -------------------------------


class FineTuningSessionClient(_ClientBase):
    """Async fine-tuning client with token/key authentication and training APIs.

    :param endpoint: Foundry project endpoint.
    :type endpoint: str
    :param credential: Token credential or API key for the endpoint.
    :type credential: ~azure.core.credentials_async.AsyncTokenCredential or ~azure.core.credentials.AzureKeyCredential
    """

    # azure-pylint-guidelines-checker 0.5.7 treats these method aliases as
    # constants. They bind the existing snake_case public methods, not constants.
    # pylint: disable=client-incorrect-naming-convention
    create_session = create_session
    create_session_from_checkpoint = create_session_from_checkpoint
    attach_session = attach_session
    forward_backward = forward_backward
    forward_backward_post = forward_backward_post
    forward_backward_async = forward_backward_async
    forward = forward
    forward_post = forward_post
    forward_async = forward_async
    optim_step = optim_step
    optim_step_post = optim_step_post
    optim_step_async = optim_step_async
    save_weights = save_weights
    save_weights_post = save_weights_post
    save_weights_async = save_weights_async
    save_weights_for_sampler_async = save_weights_for_sampler_async
    save_weights_and_get_sampling_client_async = save_weights_and_get_sampling_client_async
    sample = sample
    close_session = close_session
    delete_session = delete_session
    # pylint: enable=client-incorrect-naming-convention


# -- Patch private compatibility imports ---------------------------------------

__all__: list[str] = ["FineTuningSessionClient"]


def patch_sdk():
    """Patch async convenience methods onto FineTuningSessionClient."""
    from .._client_options import _patch_configuration
    from . import _configuration

    _patch_configuration(_configuration, asynchronous=True)

    # Preserve the original private import path used by the upstream tests and
    # existing callers, while public construction uses the supported subclass.
    for name in (
        "create_session",
        "create_session_from_checkpoint",
        "attach_session",
        "forward_backward",
        "forward_backward_post",
        "forward_backward_async",
        "forward",
        "forward_post",
        "forward_async",
        "optim_step",
        "optim_step_post",
        "optim_step_async",
        "save_weights",
        "save_weights_post",
        "save_weights_async",
        "save_weights_for_sampler_async",
        "save_weights_and_get_sampling_client_async",
        "sample",
        "close_session",
        "delete_session",
    ):
        setattr(_GeneratedClient, name, getattr(FineTuningSessionClient, name))
