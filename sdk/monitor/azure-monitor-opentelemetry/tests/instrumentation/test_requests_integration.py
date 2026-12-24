# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License in the project root for
# license information.
# --------------------------------------------------------------------------

"""Integration tests for requests instrumentation.

Validates that ``requests`` produces HTTP client spans when instrumented and
that hook kwargs (``request_hook``, ``response_hook``, ``excluded_urls``) are
honoured.
"""

import unittest

import pytest
import requests
from opentelemetry.instrumentation.requests import RequestsInstrumentor
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from azure.monitor.opentelemetry._constants import _ALL_SUPPORTED_INSTRUMENTED_LIBRARIES


class TestRequestsInstrumentationConfig(unittest.TestCase):
    def test_requests_in_supported_libraries(self):
        self.assertIn("requests", _ALL_SUPPORTED_INSTRUMENTED_LIBRARIES)


class TestRequestsInstrumentorLifecycle(unittest.TestCase):
    def setUp(self):
        self.instrumentor = RequestsInstrumentor()
        if self.instrumentor.is_instrumented_by_opentelemetry:
            self.instrumentor.uninstrument()

    def tearDown(self):
        if self.instrumentor.is_instrumented_by_opentelemetry:
            self.instrumentor.uninstrument()

    def test_instrument_and_uninstrument(self):
        self.instrumentor.instrument()
        self.assertTrue(self.instrumentor.is_instrumented_by_opentelemetry)
        self.instrumentor.uninstrument()
        self.assertFalse(self.instrumentor.is_instrumented_by_opentelemetry)

    def test_instrumentation_dependencies(self):
        deps = self.instrumentor.instrumentation_dependencies()
        self.assertIn("requests", " ".join(deps))


@pytest.mark.usefixtures("local_http_server")
class TestRequestsSpanGeneration(unittest.TestCase):
    base_url: str

    def setUp(self):
        self.exporter = InMemorySpanExporter()
        self.provider = TracerProvider(resource=Resource({"service.name": "test"}))
        self.provider.add_span_processor(SimpleSpanProcessor(self.exporter))
        self.instrumentor = RequestsInstrumentor()
        if self.instrumentor.is_instrumented_by_opentelemetry:
            self.instrumentor.uninstrument()

    def tearDown(self):
        if self.instrumentor.is_instrumented_by_opentelemetry:
            self.instrumentor.uninstrument()
        self.provider.shutdown()

    def test_basic_span_creation(self):
        self.instrumentor.instrument(tracer_provider=self.provider)

        resp = requests.get(f"{self.base_url}/hello", timeout=10)
        self.assertEqual(resp.status_code, 200)

        spans = self.exporter.get_finished_spans()
        self.assertEqual(len(spans), 1)
        self.assertEqual(spans[0].name, "GET")

    def test_no_spans_after_uninstrument(self):
        self.instrumentor.instrument(tracer_provider=self.provider)
        self.instrumentor.uninstrument()

        requests.get(f"{self.base_url}/hello", timeout=10)

        self.assertEqual(len(self.exporter.get_finished_spans()), 0)

    def test_request_hook_fires(self):
        def request_hook(span, request):
            span.set_attribute("test.hook", "request")

        self.instrumentor.instrument(tracer_provider=self.provider, request_hook=request_hook)

        requests.get(f"{self.base_url}/hook", timeout=10)

        spans = self.exporter.get_finished_spans()
        self.assertEqual(len(spans), 1)
        self.assertEqual(spans[0].attributes.get("test.hook"), "request")

    def test_response_hook_fires(self):
        def response_hook(span, request, response):
            span.set_attribute("test.status", response.status_code)

        self.instrumentor.instrument(tracer_provider=self.provider, response_hook=response_hook)

        requests.get(f"{self.base_url}/hook", timeout=10)

        spans = self.exporter.get_finished_spans()
        self.assertEqual(len(spans), 1)
        self.assertEqual(spans[0].attributes.get("test.status"), 200)

    def test_excluded_urls_suppresses_spans(self):
        self.instrumentor.instrument(tracer_provider=self.provider, excluded_urls=f"{self.base_url}/health")

        requests.get(f"{self.base_url}/health", timeout=10)
        requests.get(f"{self.base_url}/api", timeout=10)

        spans = self.exporter.get_finished_spans()
        self.assertEqual(len(spans), 1)
        attrs = spans[0].attributes
        self.assertIn("/api", str(attrs.get("http.url", attrs.get("url.full", ""))))


if __name__ == "__main__":
    unittest.main()
