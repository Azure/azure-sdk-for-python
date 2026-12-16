# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Summarize each operation or page independently of opt-in Python logging."""
from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar
import logging
import sys
from threading import Lock
from time import monotonic
from typing import Any, ContextManager, Iterator, Mapping, NamedTuple, Optional, Protocol, TypeVar
from uuid import UUID
import warnings
from weakref import ref

from azure.core.exceptions import AzureError, ServiceRequestError, ServiceResponseError

from .diagnostics import CosmosDiagnostics, _DiagnosticsMixin

_POINT_OPERATIONS = {"read_item", "create_item", "replace_item", "upsert_item", "patch_item", "delete_item"}
_MAX_ATTEMPTS = 16
_BURST = 8
_ERROR_RESERVE = 2
_CURRENT: ContextVar[Optional[_Summary]] = ContextVar("cosmos_operation_summary", default=None)
_Result = TypeVar("_Result")


class _Facts(NamedTuple):
    charge: float
    regions: list[str]
    retained: int
    throttled: bool
    failed_over: bool
    throttle_index: Optional[int]
    failover_index: Optional[int]


class _Attempt(NamedTuple):
    region: Optional[str]
    kind: str
    status: int
    sub_status: int
    start_offset_ms: int
    duration_ms: Optional[int]
    charge: float
    transport: str
    activity_id: Optional[str]


class _LogDiagnostics(Protocol):
    def take(self, enabled: bool) -> Optional[_LogDiagnostics]: ...

    def facts(self) -> tuple[float, list[str], int, bool, bool, Optional[int], Optional[int]]: ...

    def attempt(
        self, index: int, first: _LogDiagnostics
    ) -> tuple[Optional[str], str, int, int, int, Optional[int], float, str, Optional[str]]: ...


def _logging_errors() -> tuple[type[BaseException], ...]:
    # The extension loads lazily. Its panic type derives directly from BaseException;
    # don't swallow cancellation, KeyboardInterrupt or SystemExit.
    panic = getattr(sys.modules.get("azure.cosmos._rust"), "_PanicException", None)
    return (Exception, panic) if panic is not None else (Exception,)


def _activity_id(value: Optional[str]) -> Optional[str]:
    try:
        return str(UUID(value)) if value else None
    except ValueError:
        return None


def _format_attempt(row: _Attempt) -> str:
    duration = "unfinished" if row.duration_ms is None else str(row.duration_ms)
    return (
        f"region={row.region or 'unknown'} kind={row.kind} status={row.status} sub_status={row.sub_status} "
        f"start_offset_ms={row.start_offset_ms} duration_ms={duration} ru={row.charge:g} transport={row.transport} "
        f"activity_id={_activity_id(row.activity_id) or 'unknown'}"
    )


class _History:
    """Keep totals independent of the bounded sample of retained attempts."""

    def __init__(self) -> None:
        self.charge: Optional[float] = None
        self.regions: dict[str, None] = {}
        self.retained = 0
        self.throttled = False
        self.failed_over = False
        self.facts_missing = False
        self._examples: dict[int, tuple[_LogDiagnostics, int]] = {}
        self._highlights: dict[str, int] = {}
        self._pending: list[_LogDiagnostics] = []

    def add(self, snapshot: _LogDiagnostics) -> None:
        # Wait for the final outcome before reading attempts. Fold long
        # multi-response calls in batches so they cannot retain every page.
        if len(self._pending) == _MAX_ATTEMPTS:
            self.collect()
        self._pending.append(snapshot)

    def collect(self) -> None:
        for snapshot in self._pending:
            try:
                self._merge(snapshot)
            except _logging_errors():
                self.facts_missing = True
        self._pending.clear()

    def _merge(self, snapshot: _LogDiagnostics) -> None:
        facts = _Facts(*snapshot.facts())
        self.charge = (self.charge or 0.0) + facts.charge
        self.throttled |= facts.throttled
        self.failed_over |= facts.failed_over
        for region in facts.regions:
            self.regions[region] = None
        # Keep the first example of each warning reason, even in the middle
        # of a long read. Store references, not formatted rows.
        for reason, position in (("throttle", facts.throttle_index), ("failover", facts.failover_index)):
            if position is not None and reason not in self._highlights:
                self._highlights[reason] = self.retained + position
                self._examples[self.retained + position] = (snapshot, position)
        half = _MAX_ATTEMPTS // 2
        head = min(facts.retained, max(0, half - self.retained))
        for index in range(head):
            self._examples[self.retained + index] = (snapshot, index)
        for index in range(max(head, facts.retained - half), facts.retained):
            self._examples[self.retained + index] = (snapshot, index)
        self.retained += facts.retained
        if len(self._examples) > _MAX_ATTEMPTS:
            for index in list(self._examples):
                if half <= index < self.retained - half and index not in self._highlights.values():
                    del self._examples[index]

    def rows(self) -> tuple[list[str], bool]:
        selected = sorted(self._examples)
        while len(selected) > _MAX_ATTEMPTS:
            middle = len(selected) // 2
            while selected[middle] in self._highlights.values():
                middle -= 1
            del selected[middle]
        rows = []
        for key in selected:
            snapshot, index = self._examples[key]
            try:
                first, _ = self._examples[selected[0]]
                rows.append(_format_attempt(_Attempt(*snapshot.attempt(index, first))))
            except _logging_errors():
                return rows, False
        return rows, True


class DiagnosticLogging:
    """Per-client settings and a shared budget for concurrent operations.

    :param logging.Logger logger: Destination for summaries, or None for the Azure Cosmos logger.
    :param bool enabled: Whether to log failed or slow operations unless a call overrides it.
    """

    def __init__(self, logger: Optional[logging.Logger], enabled: bool) -> None:
        if logger is not None and not isinstance(logger, logging.Logger):
            raise TypeError("logger must be a logging.Logger or None.")
        if not isinstance(enabled, bool):
            raise TypeError("enable_diagnostics_logging must be a bool.")
        self.logger = logger if logger is not None else logging.getLogger("azure.cosmos")
        self.enabled = enabled
        self._lock = Lock()
        self._last = 0.0
        self._available = float(_BURST)
        self._reserved = float(_ERROR_RESERVE)
        self._suppressed = 0
        self._suppressed_level = logging.INFO

    def _admit(self, level: int) -> Optional[int]:
        with self._lock:
            now = monotonic()
            elapsed = now - self._last
            self._last = now
            # Refill each allowance by one entry per second. Slow successes
            # and expected responses cannot spend the last two error slots.
            self._available = min(_BURST, self._available + elapsed)
            self._reserved = min(_ERROR_RESERVE, self._reserved + elapsed)
            if self._available >= 1:
                self._available -= 1
            elif level == logging.ERROR and self._reserved >= 1:
                self._reserved -= 1
            else:
                self._suppressed += 1
                self._suppressed_level = max(level, self._suppressed_level)
                return None
            suppressed, self._suppressed = self._suppressed, 0
            self._suppressed_level = logging.INFO
            return suppressed

    def flush_suppressed(self) -> None:
        with self._lock:
            count, self._suppressed = self._suppressed, 0
            level, self._suppressed_level = self._suppressed_level, logging.INFO
        if count:
            try:
                self.logger.log(level, "Cosmos diagnostic summaries suppressed=%d", count, extra={"suppressed": count})
            except _logging_errors():
                _warn_logging_failure()

    def write(self, details: CosmosDiagnostics, error: Optional[Exception], summary: _Summary) -> None:
        if error is None:
            level = logging.WARNING
        elif details.status_code in (304, 404, 409, 412) and not details.sub_status_code:
            level = logging.INFO
        else:
            level = logging.ERROR
        if not self.logger.isEnabledFor(level):
            return
        history = summary.history
        if history is None:
            return
        slow_ms = 1000 if details.operation in _POINT_OPERATIONS else 3000
        if error is None and details.duration_ms < slow_ms:
            history.collect()
            if not history.failed_over:
                return
        suppressed = self._admit(level)
        if suppressed is None:
            return
        history.collect()
        # Never put arbitrary header text, response bodies or exception messages in log records.
        attempts, formatted = history.rows()
        incomplete = not formatted or history.facts_missing or details.request_count != history.retained
        fields = {
            "operation_type": details.operation,
            "status_code": details.status_code,
            "sub_status_code": details.sub_status_code,
            "activity_id": _activity_id(details.activity_id),
            "duration": details.duration_ms,
            "request_count": details.request_count,
            "error_type": type(error).__name__ if error else None,
            "request_charge": None if history.facts_missing else history.charge,
            "regions_contacted": list(history.regions),
            "throttled": history.throttled or (None if incomplete else False),
            "failed_over": history.failed_over or (None if incomplete else False),
            "detail_incomplete": incomplete,
            "attempts": attempts,
            "attempts_omitted": (
                max(0, details.request_count - len(attempts)) if details.request_count is not None else None
            ),
            "suppressed": suppressed,
        }
        self.logger.log(
            level,
            "Cosmos %(operation_type)s status=%(status_code)s sub_status=%(sub_status_code)s "
            "duration_ms=%(duration)s requests=%(request_count)s activity_id=%(activity_id)s error=%(error_type)s "
            "ru=%(request_charge)s regions_contacted=%(regions_contacted)s throttled=%(throttled)s "
            "failed_over=%(failed_over)s detail_incomplete=%(detail_incomplete)s attempts=[%(attempt_text)s] "
            "attempts_omitted=%(attempts_omitted)s suppressed=%(suppressed)s",
            {**fields, "attempt_text": "; ".join(attempts)}, extra=fields,
        )


def _warn_logging_failure() -> None:
    try:
        warnings.warn("The Cosmos diagnostic logger failed to write a summary.", RuntimeWarning, stacklevel=3)
    except _logging_errors():
        # Even a failing warning handler cannot replace the operation outcome.
        pass


class _Summary:
    def __init__(self, settings: Optional[DiagnosticLogging], operation: str) -> None:
        self.settings = settings
        self.operation = operation
        self.start = monotonic()
        self.pager: Optional[ref[_DiagnosticsMixin]] = None
        self.status: Optional[int] = None
        self.sub_status: Optional[int] = None
        self.activity_id: Optional[str] = None
        self.requests: Optional[int] = None
        self.history: Optional[_History] = None
        if settings:
            try:
                if settings.logger.isEnabledFor(logging.ERROR):
                    self.history = _History()
            except _logging_errors():
                _warn_logging_failure()

    def finish(self, result: Any, error: Optional[Exception] = None) -> None:
        if self.status is None and error is None:
            return
        details = CosmosDiagnostics(
            self.operation, round((monotonic() - self.start) * 1000, 2),
            getattr(error, "status_code", None) if error else self.status,
            getattr(error, "sub_status", None) or self.sub_status, self.activity_id, self.requests,
        )
        if isinstance(result, _DiagnosticsMixin):
            result._diagnostics = details  # pylint: disable=protected-access
        elif isinstance(result, (ServiceRequestError, ServiceResponseError)):
            # Keep Azure Core's original exception type and cause.
            result.diagnostics = details  # type: ignore[union-attr]
        if self.settings and self.history is not None:
            try:
                self.settings.write(details, error, self)
            except _logging_errors():
                _warn_logging_failure()
            finally:
                self.history = None

    def complete(self, result: _Result, *, pager: bool) -> _Result:
        if pager:
            if isinstance(result, _DiagnosticsMixin):
                self.pager = ref(result)
        else:
            # Create operations optionally return (proxy, properties).
            self.finish(result[1] if isinstance(result, tuple) and len(result) == 2 else result)
        return result


def capture_log_diagnostics() -> bool:
    summary = _CURRENT.get()
    return summary is not None and summary.history is not None


def record_transport_failure(count: Optional[int], snapshot: Optional[_LogDiagnostics] = None) -> None:
    # A previous successful metadata read does not describe the failed request.
    record_response(None, None, {}, count, snapshot)


def record_response(
    status: Optional[int], sub_status: Optional[int], headers: Mapping[str, Any], count: Optional[int],
    snapshot: Optional[_LogDiagnostics] = None,
) -> None:
    summary = _CURRENT.get()
    if summary is None:
        return
    summary.status = status
    summary.sub_status = sub_status
    if count is not None:
        summary.requests = (summary.requests or 0) + count
    if snapshot is not None:
        try:
            data = snapshot.take(summary.history is not None)
            if summary.history is not None and data is not None:
                summary.history.add(data)
        except _logging_errors():
            if summary.history is not None:
                summary.history.facts_missing = True
    activity = headers.get("x-ms-activity-id")
    summary.activity_id = activity if isinstance(activity, str) else None


@contextmanager
def _measure(summary: _Summary) -> Iterator[_Summary]:
    token = _CURRENT.set(summary)
    try:
        yield summary
    except (AzureError, OSError, RuntimeError, ValueError) as error:
        if isinstance(error, ValueError) and summary.status is None:
            raise
        summary.finish(error, error)
        raise
    finally:
        _CURRENT.reset(token)


def operation_logging(owner: Any, operation: str, override: Optional[bool]) -> ContextManager[_Summary]:
    if override is not None and not isinstance(override, bool):
        raise TypeError("enable_diagnostics_logging must be a bool or None.")
    settings = getattr(getattr(owner, "client_connection", None), "_diagnostic_logging", None)
    if not isinstance(settings, DiagnosticLogging) or not (settings.enabled if override is None else override):
        settings = None
    return _measure(_Summary(settings, operation))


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
        with _measure(_Summary(parent.settings, parent.operation)) as page:
            yield
            page.finish(parent.pager() if parent.pager else None)
