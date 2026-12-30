# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License in the project root for
# license information.
# --------------------------------------------------------------------------

"""Integration tests for FastAPI instrumentation.

Validates that FastAPI produces server spans when instrumented and that hook
kwargs (``server_request_hook``, ``excluded_urls``) are honoured.
"""

import unittest

from fastapi import FastAPI
from fastapi.testclient import TestClient
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from azure.monitor.opentelemetry._constants import _ALL_SUPPORTED_INSTRUMENTED_LIBRARIES


def _make_fastapi_app():
    app = FastAPI()

    @app.get("/hello")
    async def hello():
        return {"message": "ok"}

    @app.get("/health")
    async def health():
        return {"status": "healthy"}

    return app


class TestFastAPIInstrumentationConfig(unittest.TestCase):
    def test_fastapi_in_supported_libraries(self):
        self.assertIn("fastapi", _ALL_SUPPORTED_INSTRUMENTED_LIBRARIES)


class TestFastAPIInstrumentorLifecycle(unittest.TestCase):
    def setUp(self):
        self.instrumentor = FastAPIInstrumentor()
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
        self.assertIn("fastapi", " ".join(deps))


class TestFastAPISpanGeneration(unittest.TestCase):
    def setUp(self):
        self.exporter = InMemorySpanExporter()
        self.provider = TracerProvider(resource=Resource({"service.name": "test"}))
        self.provider.add_span_processor(SimpleSpanProcessor(self.exporter))
        self.app = _make_fastapi_app()

    def tearDown(self):
        FastAPIInstrumentor.uninstrument_app(self.app)
        self.provider.shutdown()

    def _server_spans(self):
        return [span for span in self.exporter.get_finished_spans() if span.attributes.get("http.route") is not None]

    def test_basic_span_creation(self):
        FastAPIInstrumentor.instrument_app(self.app, tracer_provider=self.provider)

        with TestClient(self.app) as client:
            resp = client.get("/hello")
        self.assertEqual(resp.status_code, 200)

        server_spans = self._server_spans()
        self.assertEqual(len(server_spans), 1)
        self.assertEqual(server_spans[0].name, "GET /hello")

    def test_server_request_hook_fires(self):
        def server_request_hook(span, scope):
            span.set_attribute("test.hook", "server-request")

        FastAPIInstrumentor.instrument_app(
            self.app,
            tracer_provider=self.provider,
            server_request_hook=server_request_hook,
        )

        with TestClient(self.app) as client:
            client.get("/hello")

        server_spans = self._server_spans()
        self.assertEqual(len(server_spans), 1)
        self.assertEqual(server_spans[0].attributes.get("test.hook"), "server-request")

    def test_excluded_urls_suppresses_spans(self):
        FastAPIInstrumentor.instrument_app(self.app, tracer_provider=self.provider, excluded_urls="/health")

        with TestClient(self.app) as client:
            client.get("/health")
            client.get("/hello")

        span_names = [span.name for span in self.exporter.get_finished_spans()]
        self.assertTrue(any("/hello" in name for name in span_names), span_names)
        self.assertFalse(any("/health" in name for name in span_names), span_names)


if __name__ == "__main__":
    unittest.main()
