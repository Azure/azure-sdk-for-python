# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.

"""Offline span and log throughput benchmarks for the Azure Monitor distro."""

import logging
import os
from contextlib import ExitStack
from unittest.mock import patch

from devtools_testutils.perfstress_tests import PerfStressTest
from opentelemetry._logs import get_logger_provider
from opentelemetry.instrumentation.logging.handler import LoggingHandler
from opentelemetry.sdk._logs import LoggerProvider
from opentelemetry.sdk._logs.export import BatchLogRecordProcessor, LogRecordExportResult, LogRecordExporter
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor, SpanExportResult, SpanExporter
from opentelemetry.sdk.trace.sampling import ALWAYS_ON
from opentelemetry.trace import get_tracer_provider, set_tracer_provider

from azure.core.pipeline.transport import HttpResponse, HttpTransport
from azure.monitor.opentelemetry import configure_azure_monitor
from azure.monitor.opentelemetry._constants import _ALL_SUPPORTED_INSTRUMENTED_LIBRARIES


_LOGGER_NAME = "azure_monitor_perf"


class _IngestionResponse(HttpResponse):
    def __init__(self, request):
        super().__init__(request, None)
        self.status_code = 200
        self.headers = {"Content-Type": "application/json"}
        self.content_type = "application/json"

    def body(self):
        return b'{"errors":[]}'

    def json(self):
        return {"errors": []}


class _OfflineTransport(HttpTransport):
    def open(self):
        pass

    def close(self):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()

    def send(self, request, **kwargs):
        return _IngestionResponse(request)


class _DiscardSpanExporter(SpanExporter):
    def export(self, spans):
        return SpanExportResult.SUCCESS


class _DiscardLogExporter(LogRecordExporter):
    def export(self, batch):
        return LogRecordExportResult.SUCCESS

    def force_flush(self, timeout_millis=30000):
        return True

    def shutdown(self, timeout_millis: float = 30000, **kwargs: object) -> None:
        pass


class _TelemetryPerfTest(PerfStressTest):
    def __init__(self, arguments):
        if not arguments.sync or arguments.test_proxies:
            raise ValueError("Telemetry performance tests require --sync and do not support --test-proxies.")
        super().__init__(arguments)
        self._resources = ExitStack()

    @staticmethod
    def add_arguments(parser):
        if os.getenv("OTEL_SDK_DISABLED", "").strip().lower() == "true":
            parser.error("Telemetry performance tests require the OpenTelemetry SDK. Unset OTEL_SDK_DISABLED.")
        PerfStressTest.add_arguments(parser)
        parser.add_argument("--pipeline", choices=("azure-monitor", "otel"), default="azure-monitor")

    def _configure_monitor(self, *, logs):
        self._resources.enter_context(
            patch.dict(
                os.environ,
                {
                    "APPLICATIONINSIGHTS_CONTROLPLANE_DISABLED": "true",
                    "APPLICATIONINSIGHTS_SDKSTATS_DISABLED": "true",
                    "APPLICATIONINSIGHTS_STATSBEAT_DISABLED_ALL": "true",
                    "APPLICATIONINSIGHTS_OPENTELEMETRY_RESOURCE_METRIC_DISABLED": "true",
                    "OTEL_EXPERIMENTAL_RESOURCE_DETECTORS": "",
                    "OTEL_LOGS_EXPORTER": "" if logs else "none",
                    "OTEL_METRICS_EXPORTER": "none",
                    "OTEL_TRACES_EXPORTER": "none" if logs else "",
                    "OTEL_TRACES_SAMPLER": "always_on",
                },
            )
        )
        configure_azure_monitor(
            connection_string=(
                "InstrumentationKey=00000000-0000-0000-0000-000000000001;IngestionEndpoint=https://ingestion.example/"
            ),
            transport=_OfflineTransport(),
            credential=None,
            disable_offline_storage=True,
            max_envelopes_per_second=0,
            enable_live_metrics=False,
            enable_performance_counters=False,
            browser_sdk_loader_config={"enabled": False},
            instrumentation_options={name: {"enabled": False} for name in _ALL_SUPPORTED_INSTRUMENTED_LIBRARIES},
            logger_name=_LOGGER_NAME,
        )

    async def close(self):
        try:
            self._resources.close()
        finally:
            await super().close()


class SpanOverheadPerfTest(_TelemetryPerfTest):
    """Start and end one span with one attribute per operation."""

    async def global_setup(self):
        await super().global_setup()
        if self.args.pipeline == "azure-monitor":
            self._configure_monitor(logs=False)
            provider = get_tracer_provider()
            if not isinstance(provider, TracerProvider):
                raise RuntimeError("Azure Monitor did not install a tracer provider.")
        else:
            provider = TracerProvider(sampler=ALWAYS_ON, shutdown_on_exit=False)
            provider.add_span_processor(BatchSpanProcessor(_DiscardSpanExporter()))
            set_tracer_provider(provider)
        self._resources.callback(provider.shutdown)

    async def setup(self):
        await super().setup()
        self._tracer = get_tracer_provider().get_tracer(__name__)

    def run_sync(self):
        with self._tracer.start_as_current_span("benchmark") as span:
            span.set_attribute("benchmark.value", 1)


class LogOverheadPerfTest(_TelemetryPerfTest):
    """Emit one INFO-level log record per operation."""

    async def global_setup(self):
        await super().global_setup()
        logger = logging.getLogger(_LOGGER_NAME)
        self._resources.callback(logger.setLevel, logger.level)
        self._resources.enter_context(patch.object(logger, "propagate", False))
        self._resources.enter_context(patch.object(logger, "handlers", []))
        logger.setLevel(logging.INFO)
        if self.args.pipeline == "azure-monitor":
            self._configure_monitor(logs=True)
            provider = get_logger_provider()
            if not isinstance(provider, LoggerProvider):
                raise RuntimeError("Azure Monitor did not install a logger provider.")
        else:
            provider = LoggerProvider(shutdown_on_exit=False)
            provider.add_log_record_processor(BatchLogRecordProcessor(_DiscardLogExporter()))
            logger.addHandler(LoggingHandler(logger_provider=provider))
        self._resources.callback(provider.shutdown)
        if not logger.handlers or not logger.isEnabledFor(logging.INFO):
            raise RuntimeError("The benchmark logger is not configured to emit INFO records.")
        for handler in logger.handlers:
            self._resources.callback(handler.close)

    async def setup(self):
        await super().setup()
        self._logger = logging.getLogger(_LOGGER_NAME)

    def run_sync(self):
        self._logger.info("Benchmark message %s", 1)
