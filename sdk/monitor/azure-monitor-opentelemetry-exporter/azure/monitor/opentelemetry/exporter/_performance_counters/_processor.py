# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.

from typing import Any

from opentelemetry.sdk._logs import LogRecordProcessor, ReadWriteLogRecord
from opentelemetry.sdk.trace import ReadableSpan, SpanProcessor

from azure.monitor.opentelemetry.exporter._performance_counters._manager import _PerformanceCountersManager


# pylint: disable=protected-access
class _PerformanceCountersLogRecordProcessor(LogRecordProcessor):
    def __init__(self):
        super().__init__()
        self.call_on_emit = hasattr(super(), "on_emit")

    def on_emit(self, log_record: ReadWriteLogRecord) -> None:  # type: ignore # pylint: disable=arguments-renamed
        pcm = _PerformanceCountersManager()
        if pcm:
            pcm._record_log_record(log_record)
        if self.call_on_emit:
            super().on_emit(log_record)  # type: ignore[safe-super]
        else:
            # this method was removed in opentelemetry-sdk and replaced with on_emit
            super().emit(log_record)  # type: ignore[safe-super,misc] # pylint: disable=no-member

    def emit(self, log_record: ReadWriteLogRecord) -> None:
        self.on_emit(log_record)

    def shutdown(self, timeout_millis: float = 30_000, **kwargs: Any) -> None:
        pass

    def force_flush(self, timeout_millis: int = 30000):
        super().force_flush(timeout_millis=timeout_millis)  # type: ignore[safe-super]


# pylint: disable=protected-access
class _PerformanceCountersSpanProcessor(SpanProcessor):
    def on_end(self, span: ReadableSpan) -> None:
        pcm = _PerformanceCountersManager()
        if pcm:
            pcm._record_span(span)
        return super().on_end(span)  # type: ignore
