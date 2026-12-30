# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License in the project root for
# license information.
# --------------------------------------------------------------------------

"""Integration tests for httpx and httpx2 instrumentation.

Validates that ``httpx`` and ``httpx2`` clients produce HTTP client spans when
instrumented, that hook kwargs (``request_hook``, ``response_hook``) are
honoured, and that ``OTEL_PYTHON_HTTPX_EXCLUDED_URLS`` suppresses spans.
"""

import os
import unittest
from unittest.mock import patch

import httpx
import httpx2
import pytest
from opentelemetry.instrumentation.httpx import HTTPX2ClientInstrumentor, HTTPXClientInstrumentor
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from azure.monitor.opentelemetry._constants import _ALL_SUPPORTED_INSTRUMENTED_LIBRARIES


class TestHttpxInstrumentationConfig(unittest.TestCase):
    def test_httpx_in_supported_libraries(self):
        self.assertIn("httpx", _ALL_SUPPORTED_INSTRUMENTED_LIBRARIES)
        self.assertIn("httpx2", _ALL_SUPPORTED_INSTRUMENTED_LIBRARIES)


class _HttpxIntegrationMixin:
    """Shared lifecycle and span tests; subclasses set the instrumentor and client module."""

    instrumentor_cls = HTTPXClientInstrumentor
    client_module = httpx
    dependency = "httpx"
    base_url: str

    def setUp(self):
        self.exporter = InMemorySpanExporter()
        self.provider = TracerProvider(resource=Resource({"service.name": "test"}))
        self.provider.add_span_processor(SimpleSpanProcessor(self.exporter))
        self.instrumentor = self.instrumentor_cls()
        if self.instrumentor.is_instrumented_by_opentelemetry:
            self.instrumentor.uninstrument()

    def tearDown(self):
        if self.instrumentor.is_instrumented_by_opentelemetry:
            self.instrumentor.uninstrument()
        self.provider.shutdown()

    def _get(self, path):
        with self.client_module.Client() as client:
            return client.get(f"{self.base_url}{path}")

    def test_instrument_and_uninstrument(self):
        self.instrumentor.instrument()
        self.assertTrue(self.instrumentor.is_instrumented_by_opentelemetry)
        self.instrumentor.uninstrument()
        self.assertFalse(self.instrumentor.is_instrumented_by_opentelemetry)

    def test_instrumentation_dependencies(self):
        deps = self.instrumentor.instrumentation_dependencies()
        self.assertIn(self.dependency, " ".join(deps))

    def test_basic_span_creation(self):
        self.instrumentor.instrument(tracer_provider=self.provider)

        self.assertEqual(self._get("/hello").status_code, 200)

        spans = self.exporter.get_finished_spans()
        self.assertEqual(len(spans), 1)
        self.assertEqual(spans[0].name, "GET")

    def test_no_spans_after_uninstrument(self):
        self.instrumentor.instrument(tracer_provider=self.provider)
        self.instrumentor.uninstrument()

        self._get("/hello")

        self.assertEqual(len(self.exporter.get_finished_spans()), 0)

    def test_request_hook_fires(self):
        def request_hook(span, request):
            span.set_attribute("test.hook", "request")

        self.instrumentor.instrument(tracer_provider=self.provider, request_hook=request_hook)

        self._get("/hook")

        spans = self.exporter.get_finished_spans()
        self.assertEqual(len(spans), 1)
        self.assertEqual(spans[0].attributes.get("test.hook"), "request")

    def test_response_hook_fires(self):
        def response_hook(span, request, response):
            span.set_attribute("test.status", response.status_code)

        self.instrumentor.instrument(tracer_provider=self.provider, response_hook=response_hook)

        self._get("/hook")

        spans = self.exporter.get_finished_spans()
        self.assertEqual(len(spans), 1)
        self.assertEqual(spans[0].attributes.get("test.status"), 200)

    def test_excluded_urls_env_var_suppresses_spans(self):
        with patch.dict(os.environ, {"OTEL_PYTHON_HTTPX_EXCLUDED_URLS": f"{self.base_url}/health"}):
            self.instrumentor.instrument(tracer_provider=self.provider)

        self._get("/health")
        self._get("/api")

        spans = self.exporter.get_finished_spans()
        self.assertEqual(len(spans), 1)
        attrs = spans[0].attributes
        self.assertIn("/api", str(attrs.get("http.url", attrs.get("url.full", ""))))


@pytest.mark.usefixtures("local_http_server")
class TestHttpxIntegration(_HttpxIntegrationMixin, unittest.TestCase):
    instrumentor_cls = HTTPXClientInstrumentor
    client_module = httpx
    dependency = "httpx"


@pytest.mark.usefixtures("local_http_server")
class TestHttpx2Integration(_HttpxIntegrationMixin, unittest.TestCase):
    instrumentor_cls = HTTPX2ClientInstrumentor
    client_module = httpx2
    dependency = "httpx2"


if __name__ == "__main__":
    unittest.main()
