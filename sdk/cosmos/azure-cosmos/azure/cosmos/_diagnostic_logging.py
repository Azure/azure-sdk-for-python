# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Summarize each operation or page independently of opt-in Python logging."""
from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar
import logging
from threading import Lock
from time import monotonic
from typing import Any, ContextManager, Iterator, Mapping, Optional, TypeVar
from uuid import UUID
import warnings
from weakref import ref

from azure.core.exceptions import AzureError, ServiceRequestError, ServiceResponseError

from .diagnostics import CosmosDiagnostics, _DiagnosticsMixin

_SLOW_MS = 1000
_MAX_PER_SECOND = 10
_CURRENT: ContextVar[Optional[_Summary]] = ContextVar("cosmos_operation_summary", default=None)
_Result = TypeVar("_Result")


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
        self._start = 0.0
        self._count = 0

    def _allow(self, now: float) -> bool:
        with self._lock:
            if now - self._start >= 1:
                self._start = now
                self._count = 0
            if self._count >= _MAX_PER_SECOND:
                return False
            self._count += 1
            return True

    def write(self, details: CosmosDiagnostics, error: Optional[Exception]) -> None:
        if error is None and details.duration_ms < _SLOW_MS:
            return
        if not self.logger.isEnabledFor(logging.INFO) or not self._allow(monotonic()):
            return
        # Never put arbitrary header text, response bodies or exception messages in log records.
        try:
            activity = str(UUID(details.activity_id)) if details.activity_id else None
        except ValueError:
            activity = None
        fields = {
            "operation_type": details.operation,
            "status_code": details.status_code,
            "sub_status_code": details.sub_status_code,
            "activity_id": activity,
            "duration": details.duration_ms,
            "request_count": details.request_count,
            "error_type": type(error).__name__ if error else None,
        }
        try:
            self.logger.info(
                "Cosmos %(operation_type)s status=%(status_code)s sub_status=%(sub_status_code)s "
                "duration_ms=%(duration)s requests=%(request_count)s activity_id=%(activity_id)s error=%(error_type)s",
                fields, extra=fields,
            )
        except Exception:  # pylint: disable=broad-exception-caught
            # A customer handler must not replace a successful result or the original service error.
            try:
                warnings.warn("The Cosmos diagnostic logger failed to write a summary.", RuntimeWarning, stacklevel=2)
            except RuntimeWarning:
                # Applications can turn warnings into errors. Preserve the operation outcome there too.
                return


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
        if self.settings:
            self.settings.write(details, error)

    def complete(self, result: _Result, *, pager: bool) -> _Result:
        if pager:
            if isinstance(result, _DiagnosticsMixin):
                self.pager = ref(result)
        else:
            # Create operations optionally return (proxy, properties).
            self.finish(result[1] if isinstance(result, tuple) and len(result) == 2 else result)
        return result


def record_transport_failure(count: Optional[int]) -> None:
    # A previous successful metadata read does not describe the failed request.
    record_response(None, None, {}, count)


def record_response(
    status: Optional[int], sub_status: Optional[int], headers: Mapping[str, Any], count: Optional[int]
) -> None:
    summary = _CURRENT.get()
    if summary is None:
        return
    summary.status = status
    summary.sub_status = sub_status
    if count is not None:
        summary.requests = (summary.requests or 0) + count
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
