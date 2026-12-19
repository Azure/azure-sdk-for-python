# The MIT License (MIT)
# Copyright (c) Microsoft Corporation. All rights reserved.
"""Record configured backend identity and available execution counters.

runtime_backend is the class name of the client's item-operation client.
The workload wraps that client's raw send method, which item operations, feed
pages and resource requests use to reach the binding layer, and counts normal
returns: a return for a feed page counts as a page fetch, any other as an execute.
Errors are not counted there.
These Python counts are not proof of successful service operations.

Native counters are process-wide observations at explicit binding sites.
They are available only in extensions built with ``--features test-probes``
(a "probe" build). A "customer" build, made like a released package, has none,
so its rows carry only the Python counts and record -1 for the native ones.
They can include unrelated work, and do not cover every native path.
Their overhead is not measured by this module.
"""

import contextvars
import os
import threading

# The backend label every measurement row records.
BACKEND = "driver"

_lock = threading.Lock()
# A caller sets this to see every binding reply made inside its own task or thread.
reply_observer = contextvars.ContextVar("reply_observer", default=None)
_execute_calls = 0
_page_fetches = 0
_runtime_backend = None


def requested_queue_mode():
    value = os.environ.get("AZURE_COSMOS_ASYNC_COMPLETION_QUEUE_ENABLED")
    if value is None:
        return "default"
    return "disabled" if value.strip().lower() in ("false", "0") else "enabled"


def completion_mode(requested):
    if os.environ.get("WORKLOAD_USE_SYNC", "false").lower() == "true":
        return "sync"
    try:
        from azure.cosmos import _rust
    except ImportError:
        return "unknown"
    read_path = getattr(_rust, "_async_completion_path", None)
    if read_path is None:
        return "unknown"
    path = read_path()
    if path == "bridge":
        return "disabled" if requested == "disabled" else "fallback"
    return path


def record_execute(n: int = 1) -> None:
    """Add n to the Python wrapper's process-wide normal-return count."""
    global _execute_calls
    with _lock:
        _execute_calls += n


def execute_count() -> int:
    """Read the cumulative Python wrapper count for this process."""
    with _lock:
        return _execute_calls


def record_page_fetch() -> None:
    """Count a backend page returned to the wrapper, not its internal requests."""
    global _page_fetches  # pylint: disable=global-statement
    with _lock:
        _page_fetches += 1


def page_fetch_count() -> int:
    with _lock:
        return _page_fetches


def set_runtime_backend(name: str) -> None:
    """Record the class name of the backend the client really built."""
    global _runtime_backend
    _runtime_backend = name or None


def runtime_backend() -> str | None:
    """The concrete backend identity of the live client (not the env flag)."""
    return _runtime_backend


def binding_summary(raw):
    """Return the driver summary text from one binding reply, or None.

    A point or page reply is ``(status, sub_status, headers, body, diagnostics)``;
    a patch reply adds the tracking ID, and a read-many page returns ``(cursor, reply)``.
    ``diagnostics`` is ``(request_count, summary)``, or ``(request_count, summary, log_data)``
    in bindings that also return diagnostic-logging data.
    The binding fills ``summary`` only in builds with ``--features test-probes``.
    """
    if isinstance(raw, tuple) and len(raw) == 2:
        raw = raw[1]
    if not isinstance(raw, tuple) or len(raw) not in (5, 6):
        return None
    diagnostics = raw[4]
    if isinstance(diagnostics, tuple) and len(diagnostics) in (2, 3) and isinstance(diagnostics[1], str):
        return diagnostics[1]
    return None


def reply_headers(raw):
    """Return the service headers of one binding reply, or None.

    An exhausted feed cursor can return an empty envelope without a service request;
    its headers are empty.
    """
    if isinstance(raw, tuple) and len(raw) == 2:
        raw = raw[1]
    if not isinstance(raw, tuple) or len(raw) not in (5, 6):
        return None
    return raw[2] or None


def install_binding_wrapper(client, is_async, on_reply=None):
    """Count normal returns from the client's binding calls and return the wrapped class name.

    Item operations, feed pages and resource requests go through the item-operation
    client's ``_send_raw_async`` (async) or ``_send_raw`` (sync) method. ``on_reply`` and the
    current ``reply_observer`` receive each normal reply in the caller's task, before
    the SDK turns it into a result.
    """
    item_client = getattr(getattr(client, "client_connection", None), "item_client", None)
    name = "_send_raw_async" if is_async else "_send_raw"
    original = getattr(item_client, name, None)
    if original is None:
        raise RuntimeError("The client has no item-operation client to instrument")

    def count(raw, feed_state):
        if feed_state is None:
            record_execute()
        else:
            record_page_fetch()
        if on_reply is not None:
            on_reply(raw)
        observer = reply_observer.get()
        if observer is not None:
            observer(raw)

    if is_async:
        async def wrapped(*args, feed_state=None, **kwargs):
            raw = await original(*args, feed_state=feed_state, **kwargs)
            count(raw, feed_state)
            return raw
    else:
        def wrapped(*args, feed_state=None, **kwargs):
            raw = original(*args, feed_state=feed_state, **kwargs)
            count(raw, feed_state)
            return raw
    setattr(item_client, name, wrapped)
    return type(item_client).__name__


def _native_counter(name: str):
    """Read an exposed native counter as an integer.

    Return None if importing the binding layer, finding the function, calling it,
    or converting its result fails. None therefore means unavailable evidence,
    not just a customer build or a missing binding layer.
    """
    # Imported lazily: the compiled binding layer is absent on hosts that have not
    # built it, and importing it at module load would break those hosts.
    try:
        from azure.cosmos import _rust as module  # type: ignore[attr-defined]
    except Exception:
        return None
    fn = getattr(module, name, None)
    if fn is None:
        return None
    try:
        return int(fn())
    except Exception:
        return None


# Exported by the binding only when it is built with --features test-probes.
PROBE_COUNTERS = ("_debug_operation_count", "_debug_attempt_count", "_debug_retry_count")


def binding_build_kind():
    """Name the kind of binding layer this process loaded.

    "probe": built with --features test-probes, so it exports the three counters and
    puts a diagnostics summary in each reply (the transport check needs both).
    "customer": built without test-probes, like a released package; no counters.
    "unknown": only some of the counters exist. "none": no binding layer is loaded.
    """
    try:
        from azure.cosmos import _rust as module  # type: ignore[attr-defined]
    except Exception:
        return "none"
    present = [callable(getattr(module, name, None)) for name in PROBE_COUNTERS]
    if all(present):
        return "probe"
    return "customer" if not any(present) else "unknown"


def binding_operation_count():
    """Read the process-wide count at instrumented binding entry points.

    Entry can precede failure, and local operations can increment it. A delta
    is not a census of successful operations or HTTP requests.
    """
    return _native_counter("_debug_operation_count")


def binding_attempt_count():
    """Read accumulated request_count values from recorded diagnostics contexts.

    Unrecorded contexts and paths are not covered. This is not a universal
    round-trip count, nor does it establish a fixed number of attempts per PATCH.
    Return None when the counter cannot be read.
    """
    return _native_counter("_debug_attempt_count")


def binding_retry_count():
    """Read non-initial request records counted by the binding.

    Only retained records in diagnostics contexts reaching the recorder are
    examined; compaction or unrecorded paths can leave retries uncounted.
    Zero is therefore not proof that no retry occurred.
    """
    return _native_counter("_debug_retry_count")
