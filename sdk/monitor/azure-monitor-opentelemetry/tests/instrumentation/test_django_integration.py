# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License in the project root for
# license information.
# --------------------------------------------------------------------------

"""Integration tests for Django instrumentation.

Validates that Django is registered in the distro's supported library list
and that the DjangoInstrumentor adds and removes its middleware.
"""

import unittest

from django.conf import settings
from django.http import HttpResponse
from django.test import Client, override_settings
from django.urls import path
from opentelemetry.instrumentation.django import DjangoInstrumentor
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from opentelemetry.trace import SpanKind

from azure.monitor.opentelemetry._constants import _ALL_SUPPORTED_INSTRUMENTED_LIBRARIES


def _hello(request):
    return HttpResponse("ok")


urlpatterns = [path("hello/", _hello)]


class TestDjangoInstrumentationConfig(unittest.TestCase):
    def test_django_in_supported_libraries(self):
        self.assertIn("django", _ALL_SUPPORTED_INSTRUMENTED_LIBRARIES)


class TestDjangoInstrumentorLifecycle(unittest.TestCase):
    def setUp(self):
        _ensure_settings_configured()
        self.instrumentor = DjangoInstrumentor()
        if self.instrumentor.is_instrumented_by_opentelemetry:
            self.instrumentor.uninstrument()

    def tearDown(self):
        if self.instrumentor.is_instrumented_by_opentelemetry:
            self.instrumentor.uninstrument()

    def test_instrument_and_uninstrument(self):
        self.instrumentor.instrument()
        self.assertTrue(self.instrumentor.is_instrumented_by_opentelemetry)
        self.assertTrue(_has_otel_middleware())

        self.instrumentor.uninstrument()
        self.assertFalse(self.instrumentor.is_instrumented_by_opentelemetry)
        self.assertFalse(_has_otel_middleware())

    def test_instrumentation_dependencies(self):
        deps = self.instrumentor.instrumentation_dependencies()
        self.assertIn("django", " ".join(deps).lower())


class TestDjangoSpanGeneration(unittest.TestCase):
    def setUp(self):
        self.exporter = InMemorySpanExporter()
        self.provider = TracerProvider(resource=Resource({"service.name": "test"}))
        self.provider.add_span_processor(SimpleSpanProcessor(self.exporter))
        self.instrumentor = DjangoInstrumentor()
        if self.instrumentor.is_instrumented_by_opentelemetry:
            self.instrumentor.uninstrument()

    def tearDown(self):
        if self.instrumentor.is_instrumented_by_opentelemetry:
            self.instrumentor.uninstrument()
        self.provider.shutdown()

    def test_request_creates_server_span(self):
        _ensure_settings_configured()

        with override_settings(
            ROOT_URLCONF=__name__,
            MIDDLEWARE=(),
            ALLOWED_HOSTS=["testserver"],
        ):
            self.instrumentor.instrument(tracer_provider=self.provider)
            try:
                response = Client().get("/hello/")
            finally:
                self.instrumentor.uninstrument()

        self.assertEqual(response.status_code, 200)
        server_spans = [span for span in self.exporter.get_finished_spans() if span.kind == SpanKind.SERVER]
        self.assertEqual(len(server_spans), 1)
        self.assertIn("GET", server_spans[0].name)


def _has_otel_middleware():
    if not settings.configured:
        return False
    return any("opentelemetry" in middleware for middleware in getattr(settings, "MIDDLEWARE", None) or [])


def _ensure_settings_configured():
    if not settings.configured:
        settings.configure(
            ROOT_URLCONF=__name__,
            MIDDLEWARE=(),
            ALLOWED_HOSTS=["testserver"],
            SECRET_KEY="test",
        )


if __name__ == "__main__":
    unittest.main()
