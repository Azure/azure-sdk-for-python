# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for
# license information.
# --------------------------------------------------------------------------

import argparse
import json
import os
import tracemalloc
from collections import Counter
from contextlib import ExitStack
from unittest.mock import patch
from urllib.parse import urlsplit

from devtools_testutils.perfstress_tests import BatchPerfTest

from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import ReadableSpan, TracerProvider
from opentelemetry.sdk.trace.export import SpanExportResult
from opentelemetry.sdk.trace.sampling import ALWAYS_ON

from azure.core.pipeline.transport import HttpRequest, HttpResponse, HttpTransport
from azure.monitor.opentelemetry.exporter import AzureMonitorTraceExporter


class _NoOpResponse(HttpResponse):
    def __init__(self, request):
        super().__init__(request, None)
        self.status_code = 200
        self.headers = {"Content-Type": "application/json"}
        self.content_type = "application/json"

    def body(self):
        return b'{"errors":[]}'

    def json(self):
        return {"errors": []}

    def stream_download(self, pipeline, **kwargs):
        raise NotImplementedError("The benchmark transport does not support streaming responses.")


class _NoOpTransport(HttpTransport):
    def open(self):
        pass

    def close(self):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()

    def send(self, request, **kwargs):
        return _NoOpResponse(request)


class _VerificationTransport(_NoOpTransport):
    def __init__(self) -> None:
        self.delivered: Counter[tuple[str, str, str]] = Counter()

    def send(self, request: HttpRequest, **kwargs) -> HttpResponse:
        url = urlsplit(request.url)
        destination = f"{url.scheme}://{url.netloc}"
        body = request.body
        if not isinstance(body, (str, bytes)):
            raise TypeError("Routing benchmark verification requires a serialized JSON request body.")
        for item in json.loads(body):
            self.delivered[(destination, item["iKey"], item["data"]["baseData"]["properties"]["benchmark.index"])] += 1
        return _NoOpResponse(request)


_BATCH_SIZE = 512


def _create_exporter(transport: HttpTransport | None = None) -> AzureMonitorTraceExporter:
    return AzureMonitorTraceExporter(
        connection_string="InstrumentationKey=00000000-0000-0000-0000-000000000001;"
        "IngestionEndpoint=https://host.example/",
        credential=None,
        disable_offline_storage=True,
        max_envelopes_per_second=0,
        transport=transport if transport is not None else _NoOpTransport(),
        retry_total=0,
    )


def _close_exporter(exporter: AzureMonitorTraceExporter) -> None:
    try:
        exporter.shutdown()
    finally:
        exporter.client.close()


def _export_batch(exporter: AzureMonitorTraceExporter, spans: list[ReadableSpan]) -> None:
    if exporter.export(spans) != SpanExportResult.SUCCESS:
        raise RuntimeError("Routing benchmark export failed.")


class MultiEndpointRoutingPerfTest(BatchPerfTest):
    """Export offline 512-span batches; report spans/second and per-batch latency."""

    def __init__(self, arguments: argparse.Namespace) -> None:
        if not arguments.sync:
            raise ValueError("Multi-endpoint routing performance tests require --sync.")
        if arguments.test_proxies:
            raise ValueError("Offline routing benchmarks use a fake transport, not --test-proxies.")
        super().__init__(arguments)
        self._resources = ExitStack()
        self._exporter: AzureMonitorTraceExporter | None = None
        self._spans: list[ReadableSpan] = []

    async def global_setup(self) -> None:
        await super().global_setup()
        # perfstress starts a fresh process for each invocation, isolating cached feature selection.
        self._resources.enter_context(
            patch.dict(
                os.environ,
                {
                    "APPLICATIONINSIGHTS_STATSBEAT_DISABLED_ALL": "true",
                    "APPLICATIONINSIGHTS_SDKSTATS_DISABLED": "true",
                    "APPLICATIONINSIGHTS_CONTROLPLANE_DISABLED": "true",
                    "APPLICATIONINSIGHTS_OPENTELEMETRY_RESOURCE_METRIC_DISABLED": "true",
                    "APPLICATIONINSIGHTS_EXPERIMENTAL_FEATURES": (
                        "multi_endpoint_routing" if self.args.routing_mode == "enabled" else ""
                    ),
                },
            )
        )

    async def setup(self) -> None:
        await super().setup()
        provider = TracerProvider(
            resource=Resource({"service.name": "routing-benchmark", "service.instance.id": "benchmark"}),
            sampler=ALWAYS_ON,
            shutdown_on_exit=False,
        )
        try:
            tracer = provider.get_tracer("routing-benchmark")
            for index in range(_BATCH_SIZE):
                attributes: dict[str, int | str] = {"benchmark.index": index}
                if self.args.routing_mode != "disabled":
                    endpoint = index % self.args.endpoint_count
                    attributes.update(
                        {
                            "microsoft.instrumentation_key": f"key-{endpoint}",
                            "microsoft.ingestion_endpoint": f"https://endpoint-{endpoint}.example/",
                        }
                    )
                with tracer.start_as_current_span("routing-benchmark", attributes=attributes) as span:
                    assert isinstance(span, ReadableSpan)
                    self._spans.append(span)
        finally:
            provider.shutdown()
        self._verify_batch()
        if not self.args.cold_start:
            self._exporter = _create_exporter()
            self._resources.callback(_close_exporter, self._exporter)
            _export_batch(self._exporter, self._spans)

    def _verify_batch(self) -> None:
        """Check delivery with a disposable exporter, without warming the measured exporter."""
        transport = _VerificationTransport()
        exporter = _create_exporter(transport)
        try:
            _export_batch(exporter, self._spans)
        finally:
            _close_exporter(exporter)
        expected: Counter[tuple[str, str, str]] = Counter()
        for index in range(_BATCH_SIZE):
            if self.args.routing_mode == "enabled":
                endpoint = index % self.args.endpoint_count
                destination = f"https://endpoint-{endpoint}.example", f"key-{endpoint}"
            else:
                destination = "https://host.example", "00000000-0000-0000-0000-000000000001"
            expected[(*destination, str(index))] += 1
        if transport.delivered != expected:
            raise RuntimeError(
                "Routing benchmark verification failed: expected all 512 spans exactly once "
                "at their configured destinations."
            )

    def run_batch_sync(self) -> int:
        if self.args.cold_start:
            exporter = _create_exporter()
            try:
                _export_batch(exporter, self._spans)
            finally:
                _close_exporter(exporter)
        else:
            if self._exporter is None:
                raise RuntimeError("The benchmark exporter has not been initialized.")
            _export_batch(self._exporter, self._spans)
        return _BATCH_SIZE

    async def close(self) -> None:
        try:
            self._resources.close()
        finally:
            await super().close()

    @staticmethod
    def add_arguments(parser: argparse.ArgumentParser) -> None:
        BatchPerfTest.add_arguments(parser)
        parser.add_argument(
            "--routing-mode",
            choices=("disabled", "disabled-with-attributes", "enabled"),
            default="enabled",
            help="Routing feature and attribute configuration. Defaults to enabled.",
        )
        parser.add_argument(
            "--endpoint-count",
            type=int,
            choices=(1, 3, 25),
            default=1,
            help="Number of destinations represented in the batch. Defaults to 1.",
        )
        parser.add_argument(
            "--cold-start",
            action="store_true",
            help="Include exporter creation, first export and shutdown in every batch.",
        )


class MultiEndpointRoutingMemoryPerfTest(MultiEndpointRoutingPerfTest):
    """Measure peak traced bytes per batch separately; ignore the runner's timing statistics."""

    def __init__(self, arguments: argparse.Namespace) -> None:
        if arguments.parallel != 1 or arguments.warmup != 0 or arguments.duration <= 0 or arguments.profile:
            raise ValueError("Memory measurements require --parallel 1 --warmup 0 --duration > 0 without --profile.")
        super().__init__(arguments)
        self._retained_traced_bytes = 0
        self._peak_traced_bytes = 0
        self._measured_batches = 0

    def run_batch_sync(self) -> int:
        if tracemalloc.is_tracing():
            raise RuntimeError("Run memory measurements without an existing tracemalloc session.")
        tracemalloc.start()
        try:
            count = super().run_batch_sync()
            current, peak = tracemalloc.get_traced_memory()
        finally:
            tracemalloc.stop()
        self._retained_traced_bytes = max(self._retained_traced_bytes, current)
        self._peak_traced_bytes = max(self._peak_traced_bytes, peak)
        self._measured_batches += 1
        return count

    async def close(self) -> None:
        try:
            if self._measured_batches:
                print(
                    json.dumps(
                        {
                            "benchmark": "routing-memory",
                            "routing_mode": self.args.routing_mode,
                            "endpoint_count": self.args.endpoint_count,
                            "batch_size": _BATCH_SIZE,
                            "cold_start": self.args.cold_start,
                            "measured_batches": self._measured_batches,
                            "retained_traced_bytes": self._retained_traced_bytes,
                            "peak_traced_bytes": self._peak_traced_bytes,
                        }
                    )
                )
        finally:
            await super().close()
