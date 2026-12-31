# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Summarize each operation or page independently of Python logging."""
from __future__ import annotations

import asyncio  # pylint: disable=do-not-import-asyncio
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import datetime, timezone
import inspect
import logging
from math import isfinite
import sys
from threading import Lock
from time import monotonic, time
from typing import Any, Callable, ContextManager, Iterator, Mapping, NamedTuple, Optional, Protocol, TypeVar
from uuid import uuid4
import warnings
from weakref import ref

from azure.core.exceptions import AzureError, ServiceRequestError, ServiceResponseError

from .diagnostics import CosmosDiagnostics, _DiagnosticsMixin, _activity_id, _compact_json, _ms
from ._diagnostic_settings import _Settings, _region_setting
from ._helpers import _caller_stacklevel
from .exceptions import CosmosClientTimeoutError, CosmosHttpResponseError
from ._version import VERSION

_ID_LOCK = Lock()
_DRIVER_VERSION: Optional[str] = None
_CURRENT: ContextVar[Optional[_Summary]] = ContextVar("cosmos_operation_summary", default=None)
# Tasks scheduled by a notification inherit its origin, unlike unrelated tasks on the same thread.
_NOTIFYING: ContextVar[tuple[object, ...]] = ContextVar("cosmos_notification_origins", default=())
_Result = TypeVar("_Result")


class _Routing(NamedTuple):
    retried: bool
    retry_index: Optional[int]
    hedged: bool
    response_region: Optional[str]
    dispatches: int
    replies: int


class _Facts(NamedTuple):
    charge: Optional[float]
    regions: list[str]
    retained: int
    throttled: bool
    failed_over: bool
    throttle_index: Optional[int]
    failover_index: Optional[int]
    driver_wall_ms: Optional[float]
    routing: Optional[tuple[bool, Optional[int], bool, Optional[str], int, int]] = None


class _Attempt(NamedTuple):
    region: Optional[str]
    kind: str
    status: int
    sub_status: Optional[int]
    start_offset_ms: int
    duration_ms: Optional[int]
    charge: Optional[float]
    transport: str
    activity_id: Optional[str]
    request_sent: str
    response_received: Optional[bool]
    timing: tuple[Optional[float], Optional[int], int] = (None, None, 0)


class _HostMetrics(NamedTuple):
    cpu_percent: Optional[list[float]] = None
    available_memory_mb: Optional[int] = None
    processor_count: Optional[int] = None
    cpu_overloaded: Optional[bool] = None


# Match the driver's default monitor cadence without retaining a response context.
_HOST_REFRESH_SECONDS = 5


class _HostReading(NamedTuple):
    captured: float
    read_at: int
    metrics: _HostMetrics


class _Snapshot(Protocol):
    @property
    def regions_truncated(self) -> bool: ...

    def facts(self) -> tuple[
        Optional[float], list[str], int, bool, bool, Optional[int], Optional[int], Optional[float],
        tuple[bool, Optional[int], bool, Optional[str], int, int],
    ]: ...

    def attempts(self) -> list[tuple[
        Optional[str], str, int, Optional[int], int, Optional[int], Optional[float], str, Optional[str], str,
        Optional[bool],
        tuple[Optional[float], Optional[int], int],
    ]]: ...


class _LogDiagnostics(Protocol):
    @property
    def charge(self) -> Optional[float]: ...

    def last_reply(self, status: int) -> Optional[tuple[Optional[str], Optional[bool]]]: ...

    def take(self, previous: Optional[_Snapshot]) -> tuple[_LogDiagnostics, _Snapshot, bool, bool, bool]: ...

    def host_metrics(self) -> Optional[tuple[list[float], Optional[int], Optional[int], Optional[bool]]]: ...


class _PortableSnapshot:
    """Copy the bounded values only when a result is serialized.

    :param _Snapshot snapshot: The operation or page evidence from the Rust binding.
    """

    def __init__(self, snapshot: _Snapshot) -> None:
        self.regions_truncated = snapshot.regions_truncated
        self._facts = snapshot.facts()
        self._attempts = snapshot.attempts()

    def facts(self) -> tuple[Any, ...]:
        return self._facts

    def attempts(self) -> list[Any]:
        return self._attempts


def _logging_errors() -> tuple[type[BaseException], ...]:
    # The extension loads lazily. Its panic type derives directly from BaseException;
    # don't swallow cancellation, KeyboardInterrupt or SystemExit.
    panic = getattr(sys.modules.get("azure.cosmos._rust"), "_PanicException", None)
    return (Exception, panic) if panic is not None else (Exception,)


def _driver_version() -> Optional[str]:
    global _DRIVER_VERSION  # pylint: disable=global-statement
    if _DRIVER_VERSION is None:
        # An early validation failure can precede the first import of the binding.
        _DRIVER_VERSION = getattr(sys.modules.get("azure.cosmos._rust"), "__driver_version__", None)
    return _DRIVER_VERSION


def _format_attempt(row: _Attempt) -> dict[str, Any]:
    server, headers, local_retries = row.timing
    attempt: dict[str, Any] = {
        "region": row.region, "kind": row.kind, "status": row.status, "sub_status": row.sub_status,
        "start_offset_ms": row.start_offset_ms, "duration_ms": row.duration_ms, "ru": _number(row.charge),
        "transport": row.transport, "activity_id": _activity_id(row.activity_id),
        "request_sent": row.request_sent, "response_received": row.response_received,
        "server_ms": _ms(server), "headers_ms": headers, "local_transport_retries": local_retries,
    }
    if row.response_received is False:
        attempt["status_source"] = "local"
    return attempt


def _reason(error: BaseException, status: Optional[int]) -> str:
    if isinstance(error, (asyncio.CancelledError, KeyboardInterrupt)):
        return "cancelled"
    if isinstance(error, (CosmosClientTimeoutError, TimeoutError, asyncio.TimeoutError)) or status == 408:
        return "timeout"
    if status == 429:
        return "throttled"
    if isinstance(error, (ServiceRequestError, ServiceResponseError, OSError)):
        return "transport"
    return "service" if status is not None else "client"


_LOG_OUTCOMES = {
    "cancelled": "cancelled",
    "timeout": "timed out",
    "throttled": "failed due to throttling",
    "transport": "failed during transport",
    "failover": "succeeded after a region switch",
    "recovered_throttle": "succeeded after throttling",
    "recovered_retry": "succeeded after retry",
}


_SUMMARIES_PER_MINUTE = 100
_DISTINCT_FAILURE_RESERVE = 10


class DiagnosticLogging:
    """Per-client settings.

    :param logging.Logger logger: Destination for summaries, or None for ``azure.cosmos.diagnostics``.
    :param handler: Optional synchronous callback for completed operations and pages.
    :type handler: Callable[[CosmosDiagnostics], None] or None
    """

    def __init__(
        self, logger: Optional[logging.Logger], handler: Optional[Callable[[CosmosDiagnostics], None]]
    ) -> None:
        if logger is not None and not isinstance(logger, logging.Logger):
            raise TypeError("logger must be a logging.Logger or None.")
        if handler is not None and (not callable(handler) or any(
            inspect.iscoroutinefunction(fn) or inspect.isasyncgenfunction(fn) or inspect.isgeneratorfunction(fn)
            for fn in (handler, getattr(type(handler), "__call__", None))
        )):
            raise TypeError("diagnostics_handler must be a synchronous callable or None.")
        self.logger = logger if logger is not None else logging.getLogger("azure.cosmos.diagnostics")
        self.handler: Optional[Callable[[CosmosDiagnostics], object]] = handler
        self.host_reading: Optional[_HostReading] = None
        self._lock = Lock()
        self._window_end = 0.0
        self._written = 0
        self._suppressed = 0
        self._failures: set[tuple[str, Optional[int]]] = set()

    def _admit(self, reason: str, status: Optional[int], failure: bool) -> Optional[int]:
        # Reserve space for new failures, not more copies of the failure that filled the window.
        with self._lock:
            now = monotonic()
            if now >= self._window_end:
                self._window_end = now + 60
                self._written = 0
                self._failures.clear()
            key = (reason, status)
            if self._written >= _SUMMARIES_PER_MINUTE and (
                not failure or key in self._failures
                or self._written >= _SUMMARIES_PER_MINUTE + _DISTINCT_FAILURE_RESERVE
            ):
                self._suppressed += 1
                return None
            if failure:
                self._failures.add(key)
            self._written += 1
            suppressed, self._suppressed = self._suppressed, 0
            return suppressed

    def notify(self, details: CosmosDiagnostics, summary: _Summary) -> None:
        handler = self.handler
        if handler is None and summary.reason == "success":
            return
        active = _NOTIFYING.get()
        if summary.reason != "success" and not any(origin is self.logger for origin in active):
            token = _NOTIFYING.set((*active, self.logger))
            try:
                self.write(details, summary)
            except _logging_errors():
                _warn_logging_failure("The Cosmos diagnostic logger failed to write a summary.")
            finally:
                _NOTIFYING.reset(token)
        if handler is None or any(origin is handler for origin in active):
            return
        token = _NOTIFYING.set((*active, handler))
        try:
            result = handler(details)
            if inspect.iscoroutine(result):
                result.close()
                _warn_logging_failure("Cosmos diagnostics_handler returned a coroutine. Use a synchronous callback.")
        except _logging_errors():
            _warn_logging_failure("The Cosmos diagnostics_handler failed.")
        finally:
            _NOTIFYING.reset(token)

    def write(self, details: CosmosDiagnostics, summary: _Summary) -> None:
        reason = summary.reason
        level = logging.WARNING if summary.error_type is not None and reason != "cancelled" else logging.INFO
        if not self.logger.isEnabledFor(level) or not self.logger.hasHandlers():
            return
        suppressed = self._admit(reason, details.status_code, level == logging.WARNING)
        if suppressed is None:
            return
        activity = _activity_id(details.activity_id) if summary.received else None
        extra: dict[str, Any] = {
            "operation_type": details.operation_name, "reason": reason, "activity_id": activity,
            "duration_ms": details.duration_ms, "status_code": details.status_code,
            "request_count": details.request_count,
        }
        fields = summary.failure_fields(details) if level == logging.WARNING else {}
        if suppressed:
            fields["suppressed"] = suppressed
        extra.update(fields)
        suffix = "".join(f", {key}={value}" for key, value in fields.items() if value is not None)
        self.logger.log(
            level, "Cosmos %s %s (status=%s, activity_id=%s, duration_ms=%s%s)",
            details.operation_name, _LOG_OUTCOMES.get(reason, "failed"),
            details.status_code if details.status_code is not None else "unavailable",
            activity or "unavailable", details.duration_ms, suffix, extra=extra,
        )


def _number(value: Any) -> Optional[float]:
    if not isinstance(value, (str, float, int)) or isinstance(value, bool):
        return None
    try:
        number = float(value)
    except (ValueError, OverflowError):
        return None
    return number if isfinite(number) and number >= 0 else None


def _format_report(fields: Mapping[str, Any]) -> str:
    summary = {
        "operation_name": fields["operation_type"], "outcome": fields["outcome"], "reason": fields["reason"],
        "status": fields["status_code"], "sub_status": fields["sub_status_code"],
        "duration_ms": _ms(fields["duration"]), "ru": _number(fields["request_charge"]),
        "activity_id": fields["activity_id"], "final_response_received": fields["final_response_received"],
        "error_type": fields["error_type"], "operation_id": fields["operation_id"], "start_utc": fields["start_utc"],
        "python_package_version": fields["python_package_version"], "driver_version": fields["driver_version"],
    }
    if fields["last_response_status"] is not None and (
        fields["last_response_status"] != fields["status_code"]
        or fields["last_response_activity_id"] != fields["activity_id"]
    ):
        summary["last_response_status"] = fields["last_response_status"]
        summary["last_response_activity_id"] = fields["last_response_activity_id"]
    report: dict[str, Any] = {
        "summary": summary,
        "timing": {
            "timeout_seconds": fields["timeout_seconds"], "driver_wall_ms": _ms(fields["driver_wall_ms"]),
            "server_duration_ms": _ms(fields["server_duration_ms"]),
            "observed_attempt_window_ms": fields["observed_attempt_window_ms"],
        },
        "routing": {
            "requests": fields["request_count"], "regions": fields["regions_contacted"],
            "regions_truncated": fields["regions_truncated"], "retried": fields["retried"],
            "hedged": fields["hedged"], "throttled": fields["throttled"], "failed_over": fields["failed_over"],
            "dispatches": fields["dispatches"], "service_replies": fields["service_replies"],
            "hedge_response_region": fields["hedge_response_region"],
        },
        "attempts": fields["attempts"],
        "host": {
            "metrics_read_unix_ms": fields["host_metrics_read_unix_ms"],
            "available_processors": fields["available_processors"],
            "cpu_percent_oldest_first": fields["host_cpu_percent_oldest_first"],
            "cpu_overloaded": fields["host_cpu_overloaded"], "memory_available_mb": fields["host_memory_available_mb"],
        },
    }
    count = fields["request_count"]
    shown = len(fields["attempts"])
    if fields["evidence_incomplete"] or count != shown:
        summary["evidence_incomplete"] = True
    if count is not None and count > shown:
        report["routing"]["attempts_omitted"] = count - shown
    if fields["configuration"]:
        report.update(fields["configuration"].render())
    if fields["overrides"]:
        report["request_overrides"] = fields["overrides"]
    return _compact_json(report)


class _Report:
    def __init__(self, details: CosmosDiagnostics, summary: _Summary) -> None:
        reason = summary.reason
        snapshot = summary.snapshot
        facts = None
        routing = None
        rows: list[_Attempt] = []
        truncated = False
        incomplete = summary.missing or (snapshot is None and details.request_count != 0)
        if snapshot is not None:
            try:
                facts = _Facts(*snapshot.facts())
                routing = _Routing(*facts.routing) if facts.routing else None
                truncated = snapshot.regions_truncated
                rows = [_Attempt(*row) for row in snapshot.attempts()]
                incomplete |= details.request_count != facts.retained
            except _logging_errors():
                incomplete = True
        outcome = "success" if summary.error_type is None else "error"
        if reason in ("timeout", "cancelled", "transport"):
            outcome = "unknown"
        self.fields: dict[str, Any] = {
            "operation_type": details.operation_name,
            "operation_id": summary.operation_id(),
            "start_utc": datetime.fromtimestamp(summary.start_utc, timezone.utc).isoformat(),
            "timeout_seconds": summary.timeout,
            "python_package_version": VERSION,
            "driver_version": _driver_version(),
            "reason": reason,
            # A page can require several driver calls. Never present their sum as elapsed time.
            "driver_wall_ms": facts.driver_wall_ms if summary.responses == 1 and facts else None,
            "final_response_received": summary.received,
            "last_response_status": summary.last_response_status,
            "last_response_activity_id": _activity_id(summary.last_response_activity),
            "outcome": outcome,
            "status_code": details.status_code,
            "sub_status_code": details.sub_status_code if details.status_code is not None else None,
            "activity_id": _activity_id(details.activity_id) if summary.received else None,
            "server_duration_ms": _number(summary.server_duration_ms) if summary.received else None,
            "duration": details.duration_ms,
            "request_count": details.request_count,
            "error_type": summary.error_type,
            "configuration": summary.configuration,
            "overrides": summary.overrides,
            "request_charge": details.request_charge,
            "throttled": summary.throttled or (None if incomplete else False),
            "failed_over": summary.failed_over or (None if incomplete else False),
            "retried": summary.retried or (False if routing and not incomplete else None),
            "hedged": (routing and routing.hedged) or (False if routing and not incomplete else None),
        }
        host = summary.host
        try:
            window = max(
                (row.start_offset_ms + row.duration_ms for row in rows if row.duration_ms is not None), default=None
            )
        except _logging_errors():
            rows, window, incomplete = [], None, True
        self._rows = tuple(rows)
        self.fields.update({
            "observed_attempt_window_ms": window,
            "host_metrics_read_unix_ms": summary.host_read_at,
            "host_cpu_percent_oldest_first": host.cpu_percent,
            "host_memory_available_mb": host.available_memory_mb,
            "available_processors": host.processor_count,
            "host_cpu_overloaded": host.cpu_overloaded,
            "regions_contacted": facts.regions if facts else [],
            "regions_truncated": truncated,
            "hedge_response_region": routing.response_region if routing else None,
            "dispatches": routing.dispatches if routing and not summary.missing else None,
            "service_replies": routing.replies if routing and not summary.missing else None,
            "evidence_incomplete": incomplete or truncated or reason == "cancelled",
        })

    def render(self) -> dict[str, Any]:
        try:
            return {**self.fields, "attempts": [_format_attempt(row) for row in self._rows]}
        except _logging_errors():
            return {**self.fields, "attempts": [], "evidence_incomplete": True}

    def __str__(self) -> str:
        return _format_report(self.render())


def _warn_logging_failure(message: str) -> None:
    try:
        warnings.warn(message, RuntimeWarning, stacklevel=_caller_stacklevel())
    except _logging_errors():
        # Even a failing warning handler cannot replace the operation outcome.
        pass


_EMPTY_HOST = _HostMetrics()


class _Summary:  # pylint: disable=too-many-instance-attributes
    __slots__ = (
        "settings", "operation", "start", "start_utc", "timeout", "received", "last_response_status",
        "last_response_activity", "last_failure", "charge", "server_duration_ms", "pager", "status", "sub_status",
        "activity_id", "requests", "responses", "snapshot", "_latest", "missing", "throttled", "failed_over",
        "retried", "reason", "error_type", "configuration", "overrides", "host", "host_read_at", "_operation_id",
    )

    def __init__(self, settings: Optional[DiagnosticLogging], operation: str, timeout: Optional[float]) -> None:
        self.settings = settings
        self.operation = operation
        self.start = monotonic()
        self.start_utc = time()
        self.timeout = timeout
        self.received: Optional[bool] = False
        self.last_response_status: Optional[int] = None
        self.last_response_activity: Optional[str] = None
        self.last_failure: Optional[tuple[int, Optional[str], Optional[bool], Optional[str | float]]] = None
        self.charge: Optional[float] = None
        self.server_duration_ms: Optional[str | float] = None
        self.pager: Optional[ref[_DiagnosticsMixin]] = None
        self.status: Optional[int] = None
        self.sub_status: Optional[int] = None
        self.activity_id: Optional[str] = None
        self.requests: Optional[int] = None
        self.responses = 0
        self.snapshot: Optional[_Snapshot] = None
        self._latest: Optional[_LogDiagnostics] = None
        self.missing = self.throttled = self.failed_over = self.retried = False
        self.reason = "success"
        self.error_type: Optional[str] = None
        self.configuration: Optional[_Settings] = None
        self.overrides: Optional[dict[str, Any]] = None
        self.host = _EMPTY_HOST
        self.host_read_at: Optional[int] = None
        self._operation_id: Optional[str] = None

    def operation_id(self) -> str:
        if self._operation_id is None:
            with _ID_LOCK:
                if self._operation_id is None:
                    self._operation_id = uuid4().hex
        return self._operation_id

    def describe(self, details: CosmosDiagnostics) -> str:
        return str(_Report(details, self))

    def __getstate__(self) -> tuple[None, dict[str, Any]]:
        self.operation_id()
        state = {key: getattr(self, key) for key in self.__slots__}
        if self.snapshot is not None:
            state["snapshot"] = _PortableSnapshot(self.snapshot)
        return None, state

    def add_snapshot(self, snapshot: Optional[_LogDiagnostics]) -> Optional[float]:
        self._latest = None
        if snapshot is None:
            self.missing = True
            return None
        try:
            self._latest, self.snapshot, self.throttled, self.failed_over, self.retried = snapshot.take(self.snapshot)
            # Only this response's total is new. The merged snapshot includes earlier responses.
            return _number(self._latest.charge)
        except _logging_errors():
            self.missing = True
            return None

    def recover_reply(self, status: int) -> None:
        # Only consult this response's context, never an earlier page or retry.
        if self._latest is None:
            return
        try:
            reply = self._latest.last_reply(status)
            if reply is not None:
                request_id, confirmed = reply
                if self.received is None:
                    self.received = confirmed
                if confirmed:
                    self.activity_id = _activity_id(request_id)
        except _logging_errors():
            self.missing = True

    def _requires_complete_charge(self) -> bool:
        # A retry charge cannot stand in for a missing response charge.
        if self.operation in ("get_throughput", "begin_replace_throughput", "read_offer"):
            return True
        return self.operation == "read_items" and self.status is not None and 200 <= self.status < 300

    def record_charge(self, header: Optional[float], total: Optional[float]) -> Optional[float]:
        current = total if total is not None else header
        if header is None and self._requires_complete_charge():
            current = None
        if self.responses == 1:
            self.charge = current
        elif self.charge is not None:
            self.charge = self.charge + current if current is not None else None
        return current

    def _request_charge(self) -> Optional[float]:
        charge = _number(self.charge)
        if charge is not None or self._requires_complete_charge() or self.snapshot is None or self.missing:
            return charge
        try:
            return _number(_Facts(*self.snapshot.facts()).charge)
        except _logging_errors():
            self.missing = True
            return None

    def failure_fields(self, details: CosmosDiagnostics) -> dict[str, Any]:
        fields: dict[str, Any] = {
            "sub_status": details.sub_status_code, "requests": details.request_count,
            "ru": details.request_charge, "cpu_overloaded": self.host.cpu_overloaded,
        }
        if self.snapshot is not None:
            try:
                facts = _Facts(*self.snapshot.facts())
                if facts.regions:
                    fields["regions"] = ",".join(facts.regions)
            except _logging_errors():
                # Keep the response fields even if the driver summary is unavailable.
                fields["evidence_incomplete"] = True
        if self.retried:
            fields["retried"] = True
        if self.throttled or details.status_code == 429:
            fields["throttled"] = True
        if self.failed_over:
            fields["failed_over"] = True
        return fields

    def _capture_host(
        self, latest: Optional[_LogDiagnostics], settings: Optional[DiagnosticLogging], finished: float
    ) -> None:
        reading = settings.host_reading if settings is not None else None
        if reading is not None and 0 <= finished - reading.captured < _HOST_REFRESH_SECONDS:
            self.host, self.host_read_at = reading.metrics, reading.read_at
            if self.reason == "success":
                return
        if latest is None:
            return
        try:
            metrics = latest.host_metrics()
            if metrics is not None:
                cpu, memory, processors, overloaded = metrics
                host = _HostMetrics(cpu or None, memory, processors, overloaded)
                if host != _EMPTY_HOST:
                    self.host, self.host_read_at = host, int(time() * 1000)
                    if settings is not None:
                        settings.host_reading = _HostReading(finished, self.host_read_at, host)
        except _logging_errors():
            # A failed refresh must not discard a recent reading or the operation result.
            return

    def finish(self, result: Any, error: Optional[BaseException] = None) -> None:
        if self.status is None and error is None and self.requests != 0:
            return
        cosmos_error = error if isinstance(error, _DiagnosticsMixin) else None
        if isinstance(error, CosmosHttpResponseError) and error.status_code != self.status:
            # A metadata refresh can succeed before the original offer error is re-raised.
            status, activity_id, received, duration = self.last_failure or (None, None, False, None)
            if status is not None and status == error.status_code:
                self.activity_id, self.received, self.server_duration_ms = activity_id, received, duration
            else:
                self.activity_id = self.server_duration_ms = None
                self.received = False
        self.last_failure = None
        finished = monotonic()
        details = CosmosDiagnostics(
            self.operation, round((finished - self.start) * 1000, 2),
            getattr(cosmos_error, "status_code", None) if error is not None else self.status,
            getattr(cosmos_error, "sub_status", None) if error is not None else self.sub_status,
            self.activity_id, self.requests, self._request_charge(),
        )
        if isinstance(result, _DiagnosticsMixin):
            result._diagnostics = details  # pylint: disable=protected-access
        elif isinstance(result, (ServiceRequestError, ServiceResponseError)) or type(result) in (
            TimeoutError, asyncio.CancelledError, KeyboardInterrupt
        ):
            # Do not invoke customer-defined attribute hooks or replace their diagnostics during error handling.
            attach_diagnostics(BaseException.__dict__["__dict__"].__get__(result), details)
        settings, self.settings = self.settings, None
        latest, self._latest = self._latest, None
        self.pager = None
        if error is not None:
            self.error_type = type(error).__name__
            self.reason = _reason(error, details.status_code)
            if isinstance(error, CosmosClientTimeoutError):
                previous = error.inner_exception
                if isinstance(previous, CosmosHttpResponseError) and previous.status_code == 429:
                    self.throttled = True
                    self.last_response_status = 429
                    self.last_response_activity = None
            if self.reason == "service" and self.received is False:
                self.reason = "client"
        elif self.failed_over:
            self.reason = "failover"
        elif self.throttled:
            self.reason = "recovered_throttle"
        elif self.retried:
            self.reason = "recovered_retry"
        self._capture_host(latest, settings, finished)
        object.__setattr__(details, "_report", self)
        if settings is not None:
            settings.notify(details, self)

    def complete(self, result: _Result, *, pager: bool) -> _Result:
        if pager:
            if isinstance(result, _DiagnosticsMixin):
                self.pager = ref(result)
        else:
            # Create operations optionally return (proxy, properties).
            self.finish(result[1] if isinstance(result, tuple) and len(result) == 2 else result)
        return result


@contextmanager
def detached_operation() -> Iterator[None]:
    token = _CURRENT.set(None)
    try:
        yield
    finally:
        _CURRENT.reset(token)


def capture_log_diagnostics() -> bool:
    return _CURRENT.get() is not None


def record_timeout(timeout: Optional[float]) -> None:
    summary = _CURRENT.get()
    if summary is not None and timeout is not None and not summary.responses:
        summary.timeout = timeout


def record_excluded_locations(regions: tuple[str, ...]) -> None:
    summary = _CURRENT.get()
    if summary is not None and not summary.responses:
        summary.overrides = {**(summary.overrides or {}), **_region_setting("excluded_locations", regions)}


def record_no_requests() -> None:
    summary = _CURRENT.get()
    if summary is not None and not summary.responses:
        summary.requests = 0


def attach_diagnostics(attributes: dict[str, Any], details: CosmosDiagnostics) -> None:
    """Add diagnostics to an error that has none, and remember that they came from this client.

    :param dict[str, Any] attributes: The error's own attribute dictionary.
    :param ~azure.cosmos.CosmosDiagnostics details: The operation's diagnostics.
    """
    if "diagnostics" not in attributes:
        attributes["diagnostics"] = attributes["_cosmos_attached_diagnostics"] = details


def discard_attached_diagnostics(attributes: dict[str, Any]) -> None:
    """Remove diagnostics that an earlier operation added. Diagnostics from any other source are kept.

    :param dict[str, Any] attributes: The error's own attribute dictionary.
    """
    attached = attributes.pop("_cosmos_attached_diagnostics", None)
    if attached is not None and attributes.get("diagnostics") is attached:
        del attributes["diagnostics"]


def record_transport_failure(
    count: Optional[int], snapshot: Optional[_LogDiagnostics] = None,
    offer_metrics: Optional[tuple[Optional[str], int]] = None,
) -> None:
    # A previous successful metadata read does not describe the failed request.
    charge = offer_metrics[0] if offer_metrics is not None else None
    record_response(None, None, {"x-ms-request-charge": charge}, count, snapshot, False)


def record_response(
    status: Optional[int], sub_status: Optional[int], headers: Mapping[str, Any], count: Optional[int],
    snapshot: Optional[_LogDiagnostics] = None, received: Optional[bool] = None,
) -> Optional[float]:
    # Return a charge only when retries make the total differ from the one in the headers.
    summary = _CURRENT.get()
    if summary is None:
        return None
    summary.status = status
    summary.responses += 1
    summary.sub_status = sub_status
    summary.received = received
    summary.server_duration_ms = headers.get("x-ms-request-duration-ms")
    current = _number(headers.get("x-ms-request-charge"))
    contribution = summary.record_charge(current, summary.add_snapshot(snapshot))
    if summary.responses == 1:
        summary.requests = count
    elif summary.requests is not None:
        summary.requests = summary.requests + count if count is not None else None
    activity = headers.get("x-ms-activity-id")
    summary.activity_id = activity if isinstance(activity, str) else None
    # A buffered query page can carry a zero charge without a new service request.
    buffered = count == 0 and current == 0
    if received is None and (
        summary.activity_id or _number(summary.server_duration_ms) is not None or (current is not None and not buffered)
    ):
        summary.received = True
    if not summary.activity_id and received is not False and status is not None:
        summary.recover_reply(status)
    if summary.received is None and buffered:
        summary.received = False
    if summary.received:
        summary.last_response_status = status
        summary.last_response_activity = summary.activity_id
    if status is not None and status >= 400:
        summary.last_failure = (status, summary.activity_id, summary.received, summary.server_duration_ms)
    return contribution if current is not None and contribution != current else None


def _is_argument_error(error: Exception, summary: _Summary) -> bool:
    if isinstance(error, ValueError):
        # A credential can also raise ValueError, after the operation has recorded its requests.
        return summary.status is None and not summary.responses
    # Query argument validation can raise an HTTP 400 without a service response.
    return (
        isinstance(error, CosmosHttpResponseError) and error.status_code == 400
        and error.response is None and not summary.responses
    )


@contextmanager
def _measure(summary: _Summary) -> Iterator[_Summary]:
    token = _CURRENT.set(summary)
    try:
        try:
            yield summary
        finally:
            _CURRENT.reset(token)
    except (asyncio.CancelledError, KeyboardInterrupt) as error:
        summary.finish(error, error)
        raise
    except (AzureError, OSError, RuntimeError, ValueError) as error:
        if _is_argument_error(error, summary):
            raise
        summary.finish(error, error)
        raise


def operation_logging(
    owner: Any, operation: str, *, timeout: Optional[float] = None,
    overrides: Optional[dict[str, Any]] = None,
) -> ContextManager[_Summary]:
    connection = getattr(owner, "client_connection", None)
    settings = getattr(connection, "_diagnostic_logging", None)
    if timeout is None:
        timeout = getattr(getattr(connection, "item_client", None), "_default_timeout", None)
    if not isinstance(settings, DiagnosticLogging):
        settings = None
    summary = _Summary(settings, operation, _number(timeout))
    configuration = getattr(connection, "diagnostic_settings", None)
    if isinstance(configuration, _Settings) and configuration.entries:
        summary.configuration = configuration
    summary.overrides = overrides
    return _measure(summary)


class PageLogging:
    """Capture the operation's choice, not its timer, when constructing a lazy pager."""

    def __init__(self) -> None:
        self._parent = _CURRENT.get()

    @contextmanager
    def fetch(self) -> Iterator[None]:
        parent = self._parent
        if parent is None:
            yield
            return
        with _measure(_Summary(parent.settings, parent.operation, parent.timeout)) as page:
            page.configuration = parent.configuration
            page.overrides = parent.overrides
            yield
        page.finish(parent.pager() if parent.pager else None)
