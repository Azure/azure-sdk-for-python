# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License in the project root for
# license information.
# --------------------------------------------------------------------------

"""Integration tests for Flask instrumentation.

Validates that Flask produces server spans when instrumented and that hook
kwargs (``request_hook``, ``response_hook``, ``excluded_urls``) are honoured.
"""

import unittest

import flask
from opentelemetry.instrumentation.flask import FlaskInstrumentor
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from azure.monitor.opentelemetry._constants import _ALL_SUPPORTED_INSTRUMENTED_LIBRARIES


def _make_flask_app():
    app = flask.Flask(__name__)

    @app.route("/hello")
    def hello():
        return "ok"

    @app.route("/health")
    def health():
        return "healthy"

    return app


class TestFlaskInstrumentationConfig(unittest.TestCase):
    def test_flask_in_supported_libraries(self):
        self.assertIn("flask", _ALL_SUPPORTED_INSTRUMENTED_LIBRARIES)


class TestFlaskInstrumentorLifecycle(unittest.TestCase):
    def setUp(self):
        self.instrumentor = FlaskInstrumentor()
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
        self.assertIn("flask", " ".join(deps).lower())


class TestFlaskSpanGeneration(unittest.TestCase):
    def setUp(self):
        self.exporter = InMemorySpanExporter()
        self.provider = TracerProvider(resource=Resource({"service.name": "test"}))
        self.provider.add_span_processor(SimpleSpanProcessor(self.exporter))
        self.instrumentor = FlaskInstrumentor()
        if self.instrumentor.is_instrumented_by_opentelemetry:
            self.instrumentor.uninstrument()

    def tearDown(self):
        if self.instrumentor.is_instrumented_by_opentelemetry:
            self.instrumentor.uninstrument()
        self.provider.shutdown()

    def test_basic_span_creation(self):
        self.instrumentor.instrument(tracer_provider=self.provider)
        app = _make_flask_app()

        with app.test_client() as client:
            resp = client.get("/hello")
        self.assertEqual(resp.status_code, 200)

        spans = self.exporter.get_finished_spans()
        self.assertEqual(len(spans), 1)
        self.assertIn("GET /hello", spans[0].name)

    def test_no_spans_after_uninstrument(self):
        self.instrumentor.instrument(tracer_provider=self.provider)
        self.instrumentor.uninstrument()
        app = _make_flask_app()

        with app.test_client() as client:
            client.get("/hello")

        self.assertEqual(len(self.exporter.get_finished_spans()), 0)

    def test_request_hook_fires(self):
        def request_hook(span, environ):
            span.set_attribute("test.hook", "flask-request")

        app = _make_flask_app()
        # instrument_app keeps hooks on this app; global instrument() leaves them on a shared class.
        FlaskInstrumentor.instrument_app(app, tracer_provider=self.provider, request_hook=request_hook)

        with app.test_client() as client:
            client.get("/hello")
        FlaskInstrumentor.uninstrument_app(app)

        spans = self.exporter.get_finished_spans()
        self.assertEqual(len(spans), 1)
        self.assertEqual(spans[0].attributes.get("test.hook"), "flask-request")

    def test_response_hook_fires(self):
        def response_hook(span, status, response_headers):
            span.set_attribute("test.status_line", status)

        app = _make_flask_app()
        FlaskInstrumentor.instrument_app(app, tracer_provider=self.provider, response_hook=response_hook)

        with app.test_client() as client:
            client.get("/hello")
        FlaskInstrumentor.uninstrument_app(app)

        spans = self.exporter.get_finished_spans()
        self.assertEqual(len(spans), 1)
        self.assertIn("200", spans[0].attributes.get("test.status_line"))

    def test_excluded_urls_suppresses_spans(self):
        self.instrumentor.instrument(tracer_provider=self.provider, excluded_urls="/health")
        app = _make_flask_app()

        with app.test_client() as client:
            client.get("/health")
            client.get("/hello")

        spans = self.exporter.get_finished_spans()
        self.assertEqual(len(spans), 1)
        self.assertIn("/hello", spans[0].name)


if __name__ == "__main__":
    unittest.main()
