# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.
"""Server-sent events helpers for Responses streaming."""

from __future__ import annotations

import asyncio  # pylint: disable=do-not-import-asyncio
import itertools
import json
from contextvars import ContextVar
from copy import deepcopy
from datetime import date, datetime, time, timedelta
from typing import TYPE_CHECKING, Any, AsyncIterator, Mapping, cast

from anyio import CancelScope

from .._egress import strip_internal_metadata
from ..models import _generated as _generated_models
from ..models.runtime import _DEFAULT_FAILED_ERROR_MESSAGE, _apply_failed_terminal
from ._internals import construct_event_model

if TYPE_CHECKING:
    from azure.ai.agentserver.core.streaming import EventStream


_stream_counter_var: ContextVar[itertools.count] = ContextVar("_stream_counter_var")


def _json_default(o: Any) -> Any:
    """JSON encoder default for datetime and bytes.

    Handles datetime objects that leak through model ``as_dict()`` calls
    by serializing to ISO-8601 strings (or Unix timestamps for datetime).

    :param o: The object to encode.
    :type o: Any
    :returns: A JSON-serializable representation.
    :rtype: Any
    :raises TypeError: If the object type is not supported.
    """
    if isinstance(o, datetime):
        return int(o.timestamp())
    if isinstance(o, (date, time)):
        return o.isoformat()
    if isinstance(o, timedelta):
        return o.total_seconds()
    if isinstance(o, (bytes, bytearray)):
        import base64  # pylint: disable=import-outside-toplevel

        return base64.b64encode(o).decode("ascii")
    raise TypeError(f"Object of type {o.__class__.__name__} is not JSON serializable")


def new_stream_counter() -> None:
    """Initialize a fresh per-stream SSE sequence number counter for the current context.

    Call this once at the start of each streaming response so that concurrent
    streams are numbered independently, each starting from 0.

    :rtype: None
    """
    _stream_counter_var.set(itertools.count())


def _next_sequence_number() -> int:
    """Return the next SSE sequence number for the current stream context.

    Initializes a new per-stream counter if none has been set for the current
    context (e.g. direct calls from tests or outside a streaming request).

    :returns: A monotonically increasing integer, starting from 0 for each stream.
    :rtype: int
    """
    counter = _stream_counter_var.get(None)
    if counter is None:
        counter = itertools.count()
        _stream_counter_var.set(counter)
    return next(counter)


def _coerce_payload(event: Any) -> tuple[str, dict[str, Any]]:
    """Extract and normalize event type and payload from an event object.

    Supports dict-like, model-with-``as_dict()``, and plain-object event sources.

    :param event: The SSE event object to coerce.
    :type event: Any
    :returns: A tuple of ``(event_type, payload_dict)``.
    :rtype: tuple[str, dict[str, Any]]
    :raises ValueError: If the event does not include a non-empty ``type``.
    """
    event_type = getattr(event, "type", None)

    if isinstance(event, Mapping):
        payload = dict(event)
        if event_type is None:
            event_type = payload.get("type")
    elif hasattr(event, "as_dict"):
        payload = event.as_dict()  # type: ignore[assignment]
        if event_type is None:
            event_type = payload.get("type")
    else:
        payload = {key: value for key, value in vars(event).items() if not key.startswith("_")}

    if not event_type:
        raise ValueError("SSE event must include a non-empty 'type'")

    payload.pop("type", None)
    return str(event_type), payload


def _ensure_sequence_number(event: Any, payload: dict[str, Any]) -> None:
    """Ensure the payload has a valid ``sequence_number``, assigning one if missing.

    :param event: The original event object (used for attribute fallback).
    :type event: Any
    :param payload: The payload dict to mutate.
    :type payload: dict[str, Any]
    :rtype: None
    """
    explicit = payload.get("sequence_number")
    event_value = getattr(event, "sequence_number", None)
    candidate = explicit if explicit is not None else event_value

    if not isinstance(candidate, int) or candidate < 0:
        candidate = _next_sequence_number()

    payload["sequence_number"] = candidate
    payload.pop("_saved_at", None)


def _build_sse_frame(event_type: str, payload: dict[str, Any]) -> str:
    """Build a single SSE frame string from event type and payload.

    :param event_type: The SSE event type name.
    :type event_type: str
    :param payload: The payload dict to serialize as JSON.
    :type payload: dict[str, Any]
    :returns: A complete SSE frame string with trailing newlines.
    :rtype: str
    """
    # Sanitize event_type to prevent SSE response splitting via newline injection
    event_type = event_type.replace("\n", "").replace("\r", "")
    lines = [f"event: {event_type}"]
    lines.append(f"data: {json.dumps(payload, default=_json_default)}")
    lines.append("")
    lines.append("")
    return "\n".join(lines)


def encode_sse_event(event: _generated_models.ResponseStreamEvent) -> str:
    """Encode a response stream event into SSE wire format.

    The serialised payload is passed through :func:`strip_internal_metadata`
    so framework-internal metadata never reaches a client (live and replay
    both route here).

    :param event: Generated response stream event model.
    :type event: ~azure.ai.agentserver.responses.models._generated.ResponseStreamEvent
    :returns: Encoded SSE payload string.
    :rtype: str
    """
    event_any = cast(Any, event)
    if isinstance(event, Mapping):
        wire = dict(event)
        event_type = str(wire.get("type", ""))
        _ensure_sequence_number(event, wire)
        strip_internal_metadata(wire)
        return _build_sse_frame(event_type, wire)
    if hasattr(event_any, "as_dict"):
        wire = event_any.as_dict()
        event_type = str(wire.get("type", ""))
        _ensure_sequence_number(event, wire)
        strip_internal_metadata(wire)
        return _build_sse_frame(event_type, wire)
    # Fallback for non-model event objects (e.g. plain dataclass-like).
    # Deep-copy so stripping cannot mutate a shared/persisted source dict.
    event_type, payload = _coerce_payload(event)
    _ensure_sequence_number(event, payload)
    frame_payload = strip_internal_metadata(deepcopy({"type": event_type, **payload}))
    return _build_sse_frame(event_type, frame_payload)


def encode_sse_any_event(event: _generated_models.ResponseStreamEvent) -> str:
    """Encode a ``ResponseStreamEvent`` model instance to SSE format.

    Delegates to :func:`encode_sse_event`.

    :param event: The event to encode.
    :type event: ResponseStreamEvent
    :returns: Encoded SSE frame string.
    :rtype: str
    """
    return encode_sse_event(event)


async def _encode_replay_stream(stream: EventStream, *, after: int | None = None) -> AsyncIterator[str]:
    """Relay retained events and report replay I/O failures on this connection only."""
    sequence = -1 if after is None else after
    response = None
    terminal_seen = False
    try:
        # Inspect the prefix even on reconnect so we can recognize a response
        # that the client already saw finish at or before its resume cursor.
        async for event in stream.subscribe():
            cursor = int(event["sequence_number"])
            event_type = event["type"]
            if event_type in {"response.created", "response.in_progress"}:
                response = event["response"]
            if event_type in {"response.completed", "response.failed", "response.incomplete", "error"}:
                terminal_seen = True
            sequence = max(sequence, cursor)
            if after is None or cursor > after:
                yield encode_sse_any_event(event)
    except OSError:
        if terminal_seen:
            return
        error = {"code": "server_error", "message": _DEFAULT_FAILED_ERROR_MESSAGE}
        failure: dict[str, Any]
        if response is None:
            failure = {"type": "error", "param": None, **error}
        else:
            failure = {"type": "response.failed", "response": _apply_failed_terminal(response, error=error)}
        failure["sequence_number"] = sequence + 1
        yield encode_sse_any_event(construct_event_model(failure))


def encode_keep_alive_comment(comment: str = "keep-alive") -> str:
    """Encode an SSE comment frame used for keep-alive traffic.

    :param comment: The comment text to include. Defaults to ``"keep-alive"``.
    :type comment: str
    :returns: An SSE comment frame string.
    :rtype: str
    """
    return f": {comment}\n\n"


async def with_keep_alive(
    source: AsyncIterator[str],
    interval_seconds: float | None,
) -> AsyncIterator[str]:
    """Interleave SSE keep-alive comment frames into ``source`` during idle gaps.

    Yields the source unchanged when ``interval_seconds`` is falsy. Otherwise a keep-alive
    comment frame is emitted whenever no upstream item arrives within ``interval_seconds``;
    real items are never dropped or reordered. The source is advanced by a single task, so
    any ``contextvars`` it sets (request context, SSE sequence counter) persist across the
    whole stream.

    :param source: The upstream async iterator of SSE-encoded strings.
    :type source: AsyncIterator[str]
    :param interval_seconds: Idle interval before emitting a keep-alive frame, or ``None`` to disable.
    :type interval_seconds: float | None
    :returns: An async iterator that yields the source's items plus periodic keep-alive frames.
    :rtype: AsyncIterator[str]
    """
    if not interval_seconds:
        async for item in source:
            yield item
        return

    queue: asyncio.Queue[Any] = asyncio.Queue()
    sentinel = object()
    pump_error: BaseException | None = None

    async def _pump() -> None:
        nonlocal pump_error
        try:
            async for item in source:
                queue.put_nowait(item)
        except asyncio.CancelledError as exc:
            pump_error = exc
        except Exception as exc:  # pylint: disable=broad-exception-caught
            pump_error = exc
        finally:
            queue.put_nowait(sentinel)

    pump_task = asyncio.ensure_future(_pump())
    get_task: "asyncio.Future[Any] | None" = None
    try:
        while True:
            if get_task is None:
                get_task = asyncio.ensure_future(queue.get())
            done, _ = await asyncio.wait({get_task}, timeout=interval_seconds)
            if get_task not in done:
                # No item within the interval; emit a heartbeat and keep the pending
                # get_task so the next item is not dropped.
                yield encode_keep_alive_comment()
                continue
            item = get_task.result()
            get_task = None
            if item is sentinel:
                break
            yield item
        if pump_error is not None:
            raise pump_error
    finally:
        # Stop the pump and any pending get, and await them so the source's finally
        # (finalize, request-context reset) runs before returning.
        with CancelScope(shield=True):
            pending = [task for task in (pump_task, get_task) if task is not None]
            for task in pending:
                task.cancel()
            await asyncio.gather(*pending, return_exceptions=True)
