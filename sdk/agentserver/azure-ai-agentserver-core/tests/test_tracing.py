# ---------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# ---------------------------------------------------------
"""Tests for tracing configuration — not invocation spans (those live in the invocations package)."""

import asyncio
import logging
import os
from concurrent.futures import ThreadPoolExecutor
from functools import partial
from threading import Event, Thread
from typing import Any, Optional
from unittest import mock

import pytest
import httpx
from opentelemetry import baggage as _otel_baggage, context as _otel_context
from opentelemetry._logs import LogRecord
from opentelemetry.sdk._logs import LoggerProvider, LoggingHandler
from opentelemetry.sdk._logs.export import InMemoryLogRecordExporter, SimpleLogRecordProcessor
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor, SpanExporter, SpanExportResult
from opentelemetry.sdk.resources import Resource
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.routing import Route

from azure.ai.agentserver.core import AgentServerHost
from azure.ai.agentserver.core._config import (
    resolve_agent_name,
    resolve_agent_version,
    resolve_appinsights_connection_string,
    resolve_session_id,
)
from azure.ai.agentserver.core._tracing import (
    _BaggageLogRecordProcessor,
    _FoundryEnrichmentSpanProcessor,
)
from azure.ai.agentserver.core import _tracing


class _CollectorExporter(SpanExporter):
    """In-memory span collector for tests."""

    def __init__(self):
        self.spans = []

    def export(self, spans):
        self.spans.extend(spans)
        return SpanExportResult.SUCCESS

    def shutdown(self):
        return True

    def force_flush(self, timeout_millis=30000):
        return True


class TestErrorCapture:
    @pytest.fixture()
    def telemetry(self, monkeypatch):
        monkeypatch.setattr(_tracing, "_configured_sensitive_data_capture", None, raising=False)
        collector = _CollectorExporter()
        provider = TracerProvider(resource=Resource.create({}))
        provider.add_span_processor(SimpleSpanProcessor(collector))
        with mock.patch.object(_tracing, "_setup_distro_export"):
            try:
                yield provider.get_tracer("test-error-capture"), collector
            finally:
                provider.shutdown()

    @pytest.mark.asyncio
    @pytest.mark.parametrize("enabled", [False, True])
    @pytest.mark.parametrize("entry_point", ["record_error", "end_span", "trace_stream"])
    async def test_error_details_follow_explicit_capture_policy(self, telemetry, monkeypatch, enabled, entry_point):
        tracer, collector = telemetry
        monkeypatch.setenv("OTEL_INSTRUMENTATION_GENAI_CAPTURE_MESSAGE_CONTENT", "true")
        _tracing.configure_observability(enable_sensitive_data=enabled)
        error = ValueError("private-error-marker")
        span = tracer.start_span("failed-operation", attributes={"correlation.id": "request-123"})

        if entry_point == "record_error":
            _tracing.record_error(span, error)
            span.end()
        elif entry_point == "end_span":
            _tracing.end_span(span, error)
        else:

            async def chunks():
                yield b"first"
                raise error

            received = []
            with pytest.raises(ValueError) as raised:
                async for chunk in _tracing.trace_stream(chunks(), span):
                    received.append(chunk)
            assert raised.value is error
            assert received == [b"first"]

        assert len(collector.spans) == 1
        exported = collector.spans[0]
        assert exported.status.status_code.name == "ERROR"
        assert exported.attributes["error.type"] == "ValueError"
        assert exported.attributes["correlation.id"] == "request-123"
        if enabled:
            assert exported.status.description == "private-error-marker"
            assert len(exported.events) == 1
            assert exported.events[0].attributes["exception.message"] == "private-error-marker"
            assert "exception.stacktrace" in exported.events[0].attributes
        else:
            assert exported.status.description is None
            assert not exported.events
            assert "private-error-marker" not in exported.to_json()

    def test_environment_opt_out_without_observability_setup(self, telemetry, monkeypatch):
        tracer, collector = telemetry
        monkeypatch.setenv("OTEL_INSTRUMENTATION_GENAI_CAPTURE_MESSAGE_CONTENT", "false")
        span = tracer.start_span("failed-operation")
        _tracing.end_span(span, ValueError("private-error-marker"))
        assert collector.spans[0].status.status_code.name == "ERROR"
        assert collector.spans[0].status.description is None
        assert not collector.spans[0].events

    def test_disabled_capture_never_formats_the_exception(self, telemetry):
        class FormattingError(ValueError):
            def __str__(self):
                raise AssertionError("Exception text must not be evaluated")

        tracer, collector = telemetry
        _tracing.configure_observability(enable_sensitive_data=False)
        span = tracer.start_span("failed-operation")
        _tracing.end_span(span, FormattingError())
        assert collector.spans[0].attributes["error.type"] == "FormattingError"
        assert not collector.spans[0].events

    @pytest.mark.asyncio
    @pytest.mark.parametrize("enabled", [False, True])
    async def test_host_without_setup_inherits_existing_capture_policy(self, telemetry, monkeypatch, enabled):
        tracer, collector = telemetry
        _tracing.configure_observability(enable_sensitive_data=enabled)
        monkeypatch.setenv("OTEL_INSTRUMENTATION_GENAI_CAPTURE_MESSAGE_CONTENT", "false" if enabled else "true")

        async def handle(request: Request):
            _tracing.end_span(tracer.start_span("failed-operation"), ValueError("private-error-marker"))
            return JSONResponse({"ok": True})

        host = AgentServerHost(routes=[Route("/", handle)], configure_observability=None)
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=host), base_url="http://testserver") as client:
            response = await client.get("/")
        assert response.status_code == 200
        assert collector.spans[0].status.status_code.name == "ERROR"
        assert collector.spans[0].status.description == ("private-error-marker" if enabled else None)
        assert bool(collector.spans[0].events) is enabled

    @pytest.mark.asyncio
    async def test_hosts_keep_capture_policy_isolated_during_overlapping_requests(self, telemetry, monkeypatch):
        tracer, collector = telemetry
        monkeypatch.setenv("OTEL_INSTRUMENTATION_GENAI_CAPTURE_MESSAGE_CONTENT", "true")
        disabled_entered = asyncio.Event()
        enabled_finished = asyncio.Event()

        def configure_disabled(**kwargs):
            kwargs["enable_sensitive_data"] = False
            _tracing.configure_observability(**kwargs)

        async def disabled_handler(request: Request):
            disabled_entered.set()
            await enabled_finished.wait()
            _tracing.end_span(tracer.start_span("disabled-host"), ValueError("private-error-marker"))
            return JSONResponse({"ok": True})

        async def enabled_handler(request: Request):
            await disabled_entered.wait()
            try:
                _tracing.end_span(tracer.start_span("enabled-host"), ValueError("private-error-marker"))
                return JSONResponse({"ok": True})
            finally:
                enabled_finished.set()

        disabled_host = AgentServerHost(
            routes=[Route("/", disabled_handler)],
            configure_observability=configure_disabled,
        )
        enabled_host = AgentServerHost(routes=[Route("/", enabled_handler)])
        async with (
            httpx.AsyncClient(transport=httpx.ASGITransport(app=disabled_host), base_url="http://disabled") as disabled,
            httpx.AsyncClient(transport=httpx.ASGITransport(app=enabled_host), base_url="http://enabled") as enabled,
        ):
            responses = await asyncio.gather(disabled.get("/"), enabled.get("/"))

        assert all(response.status_code == 200 for response in responses)
        spans = {span.name: span for span in collector.spans}
        assert spans["disabled-host"].status.description is None
        assert not spans["disabled-host"].events
        assert spans["enabled-host"].status.description == "private-error-marker"
        assert len(spans["enabled-host"].events) == 1
        _tracing.end_span(tracer.start_span("outside-request"), ValueError("private-error-marker"))
        assert collector.spans[-1].status.description == "private-error-marker"


# ------------------------------------------------------------------ #
# Tracing enabled / disabled
# ------------------------------------------------------------------ #


class TestTracingToggle:
    """Observability is configured when App Insights or OTLP endpoint is available."""

    def test_observability_always_called(self) -> None:
        """configure_observability is always called (it handles both logging and tracing)."""
        env = os.environ.copy()
        env.pop("APPLICATIONINSIGHTS_CONNECTION_STRING", None)
        env.pop("OTEL_EXPORTER_OTLP_ENDPOINT", None)
        with mock.patch.dict(os.environ, env, clear=True):
            mock_configure = mock.MagicMock()
            AgentServerHost(configure_observability=mock_configure)
            mock_configure.assert_called_once()

    def test_observability_receives_appinsights_env_var(self) -> None:
        with mock.patch.dict(
            os.environ,
            {"APPLICATIONINSIGHTS_CONNECTION_STRING": "InstrumentationKey=00000000-0000-0000-0000-000000000000"},
        ):
            mock_configure = mock.MagicMock()
            AgentServerHost(configure_observability=mock_configure)
            mock_configure.assert_called_once()
            assert (
                mock_configure.call_args[1]["connection_string"]
                == "InstrumentationKey=00000000-0000-0000-0000-000000000000"
            )

    def test_observability_receives_otlp_env_var(self) -> None:
        with mock.patch.dict(os.environ, {"OTEL_EXPORTER_OTLP_ENDPOINT": "http://localhost:4318"}):
            mock_configure = mock.MagicMock()
            AgentServerHost(configure_observability=mock_configure)
            mock_configure.assert_called_once()

    def test_observability_receives_constructor_connection_string(self) -> None:
        mock_configure = mock.MagicMock()
        AgentServerHost(
            applicationinsights_connection_string="InstrumentationKey=ctor",
            configure_observability=mock_configure,
        )
        mock_configure.assert_called_once_with(
            connection_string="InstrumentationKey=ctor",
            log_level=None,
            enable_sensitive_data=True,
        )

    def test_observability_accepts_configured_callback(self) -> None:
        mock_configure = mock.MagicMock()
        instrumentation_options = {"httpx": {"enabled": True}}
        AgentServerHost(
            configure_observability=partial(
                mock_configure,
                instrumentation_options=instrumentation_options,
            ),
        )
        mock_configure.assert_called_once_with(
            connection_string="",
            log_level=None,
            enable_sensitive_data=True,
            instrumentation_options=instrumentation_options,
        )

    def test_observability_disabled_when_none(self) -> None:
        """Passing configure_observability=None disables all SDK-managed observability."""
        with mock.patch.dict(
            os.environ,
            {"APPLICATIONINSIGHTS_CONNECTION_STRING": "InstrumentationKey=00000000-0000-0000-0000-000000000000"},
        ):
            # Should not raise even with App Insights configured
            AgentServerHost(configure_observability=None)


# ------------------------------------------------------------------ #
# Application Insights connection string resolution
# ------------------------------------------------------------------ #


class TestAppInsightsConnectionString:
    """Tests for resolve_appinsights_connection_string()."""

    def test_explicit_wins(self) -> None:
        assert resolve_appinsights_connection_string("InstrumentationKey=abc") == "InstrumentationKey=abc"

    def test_env_var(self) -> None:
        with mock.patch.dict(
            os.environ,
            {"APPLICATIONINSIGHTS_CONNECTION_STRING": "InstrumentationKey=env"},
        ):
            assert resolve_appinsights_connection_string(None) == "InstrumentationKey=env"

    def test_none_when_unset(self) -> None:
        env = os.environ.copy()
        env.pop("APPLICATIONINSIGHTS_CONNECTION_STRING", None)
        with mock.patch.dict(os.environ, env, clear=True):
            assert resolve_appinsights_connection_string(None) is None

    def test_explicit_overrides_env_var(self) -> None:
        with mock.patch.dict(
            os.environ,
            {"APPLICATIONINSIGHTS_CONNECTION_STRING": "InstrumentationKey=env"},
        ):
            result = resolve_appinsights_connection_string("InstrumentationKey=explicit")
            assert result == "InstrumentationKey=explicit"


# ------------------------------------------------------------------ #
# _setup_distro_export (mocked)
# ------------------------------------------------------------------ #


class TestSetupDistroExport:
    """Verify _configure_tracing calls the distro with the right args."""

    def test_distro_called_when_conn_str_provided(self) -> None:
        with mock.patch("azure.ai.agentserver.core._tracing._setup_distro_export") as mock_distro:
            from azure.ai.agentserver.core import _tracing

            _tracing._configure_tracing(connection_string="InstrumentationKey=00000000-0000-0000-0000-000000000000")
            mock_distro.assert_called_once()
            kwargs = mock_distro.call_args[1]
            assert kwargs["connection_string"] == "InstrumentationKey=00000000-0000-0000-0000-000000000000"
            assert len(kwargs["span_processors"]) >= 1
            assert len(kwargs["log_record_processors"]) >= 1

    def test_distro_called_without_conn_str(self) -> None:
        with mock.patch("azure.ai.agentserver.core._tracing._setup_distro_export") as mock_distro:
            from azure.ai.agentserver.core import _tracing

            _tracing._configure_tracing(connection_string=None)
            mock_distro.assert_called_once()
            kwargs = mock_distro.call_args[1]
            assert kwargs["connection_string"] is None

    def test_plain_otlp_configures_azure_core_opentelemetry(self) -> None:
        with (
            mock.patch("azure.ai.agentserver.core._tracing._setup_distro_export"),
            mock.patch("azure.ai.agentserver.core._tracing._configure_azure_core_opentelemetry") as mock_bridge,
            mock.patch.dict(os.environ, {"OTEL_EXPORTER_OTLP_ENDPOINT": "http://localhost:4318"}, clear=True),
        ):
            _tracing._configure_tracing(connection_string=None)

        mock_bridge.assert_called_once()

    def test_azure_monitor_does_not_reconfigure_azure_core_opentelemetry(self) -> None:
        with (
            mock.patch("azure.ai.agentserver.core._tracing._setup_distro_export"),
            mock.patch("azure.ai.agentserver.core._tracing._configure_azure_core_opentelemetry") as mock_bridge,
            mock.patch.dict(os.environ, {"OTEL_EXPORTER_OTLP_ENDPOINT": "http://localhost:4318"}, clear=True),
        ):
            _tracing._configure_tracing(connection_string="InstrumentationKey=00000000-0000-0000-0000-000000000000")

        mock_bridge.assert_not_called()

    def test_plain_otlp_respects_explicit_azure_sdk_opt_out(self) -> None:
        with (
            mock.patch("azure.ai.agentserver.core._tracing._setup_distro_export"),
            mock.patch("azure.ai.agentserver.core._tracing._configure_azure_core_opentelemetry") as mock_bridge,
            mock.patch.dict(os.environ, {"OTEL_EXPORTER_OTLP_ENDPOINT": "http://localhost:4318"}, clear=True),
        ):
            _tracing._configure_tracing(
                connection_string=None,
                instrumentation_options={"azure_sdk": {"enabled": False}},
            )

        mock_bridge.assert_not_called()

    def test_plain_otlp_respects_environment_azure_sdk_opt_out(self) -> None:
        with (
            mock.patch("azure.ai.agentserver.core._tracing._setup_distro_export"),
            mock.patch("azure.ai.agentserver.core._tracing._configure_azure_core_opentelemetry") as mock_bridge,
            mock.patch.dict(
                os.environ,
                {
                    "OTEL_EXPORTER_OTLP_ENDPOINT": "http://localhost:4318",
                    "OTEL_PYTHON_DISABLED_INSTRUMENTATIONS": "requests, azure_sdk, httpx",
                },
                clear=True,
            ),
        ):
            _tracing._configure_tracing(connection_string=None)

        mock_bridge.assert_not_called()

    def test_explicit_azure_sdk_enablement_overrides_environment_opt_out(self) -> None:
        with (
            mock.patch("azure.ai.agentserver.core._tracing._setup_distro_export"),
            mock.patch("azure.ai.agentserver.core._tracing._configure_azure_core_opentelemetry") as mock_bridge,
            mock.patch.dict(
                os.environ,
                {
                    "OTEL_EXPORTER_OTLP_ENDPOINT": "http://localhost:4318",
                    "OTEL_PYTHON_DISABLED_INSTRUMENTATIONS": "azure_sdk",
                },
                clear=True,
            ),
        ):
            _tracing._configure_tracing(
                connection_string=None,
                instrumentation_options={"azure_sdk": {"enabled": True}},
            )

        mock_bridge.assert_called_once()

    def test_no_telemetry_does_not_configure_azure_core_opentelemetry(self) -> None:
        with (
            mock.patch("azure.ai.agentserver.core._tracing._setup_distro_export"),
            mock.patch("azure.ai.agentserver.core._tracing._configure_azure_core_opentelemetry") as mock_bridge,
            mock.patch.dict(os.environ, {}, clear=True),
        ):
            _tracing._configure_tracing(connection_string=None)

        mock_bridge.assert_not_called()

    def test_grpc_protocol_without_optional_extra_logs_warning(self, caplog) -> None:
        from azure.ai.agentserver.core import _tracing

        original_import = __import__

        def import_without_grpc_exporter(name, *args, **kwargs):
            if name.startswith("opentelemetry.exporter.otlp.proto.grpc"):
                raise ImportError(name)
            return original_import(name, *args, **kwargs)

        with (
            mock.patch.dict(
                os.environ,
                {
                    "OTEL_EXPORTER_OTLP_ENDPOINT": "http://localhost:4317",
                    "OTEL_EXPORTER_OTLP_PROTOCOL": "grpc",
                },
            ),
            mock.patch("builtins.__import__", side_effect=import_without_grpc_exporter),
            caplog.at_level("WARNING", logger="azure.ai.agentserver"),
        ):
            suppress_distro_otlp = _tracing._append_managed_otlp_components([], [], [])

        assert suppress_distro_otlp is True
        assert "azure-ai-agentserver-core[otlp-grpc]" in caplog.text

    def test_signal_specific_otlp_protocol_overrides_global(self) -> None:
        from azure.ai.agentserver.core import _tracing

        with mock.patch.dict(
            os.environ,
            {
                "OTEL_EXPORTER_OTLP_PROTOCOL": "http/protobuf",
                "OTEL_EXPORTER_OTLP_TRACES_PROTOCOL": "grpc",
            },
        ):
            assert _tracing._resolve_otlp_protocol("OTEL_EXPORTER_OTLP_TRACES_PROTOCOL") == "grpc"
            assert _tracing._resolve_otlp_protocol("OTEL_EXPORTER_OTLP_METRICS_PROTOCOL") == "http/protobuf"

    def test_managed_otlp_handles_mixed_signal_protocols(self) -> None:
        from azure.ai.agentserver.core import _tracing

        with mock.patch.dict(
            os.environ,
            {
                "OTEL_EXPORTER_OTLP_ENDPOINT": "http://localhost:4317",
                "OTEL_EXPORTER_OTLP_PROTOCOL": "http/protobuf",
                "OTEL_EXPORTER_OTLP_TRACES_PROTOCOL": "grpc",
            },
        ):
            span_processors = []
            metric_readers = []
            log_record_processors = []
            suppress_distro_otlp = _tracing._append_managed_otlp_components(
                span_processors,
                metric_readers,
                log_record_processors,
            )

        try:
            assert suppress_distro_otlp is True
            assert len(span_processors) == 1
            assert len(metric_readers) == 1
            assert len(log_record_processors) == 1
            assert span_processors[0].span_exporter.__module__.startswith("opentelemetry.exporter.otlp.proto.grpc")
            assert metric_readers[0]._exporter.__module__.startswith("opentelemetry.exporter.otlp.proto.http")
            assert log_record_processors[0]._batch_processor._exporter.__module__.startswith(
                "opentelemetry.exporter.otlp.proto.http"
            )
        finally:
            for processor in span_processors + log_record_processors:
                processor.shutdown()
            for reader in metric_readers:
                reader.shutdown()

    def test_suppressing_distro_otlp_leaves_env_visible(self) -> None:
        from azure.ai.agentserver.core import _tracing

        with mock.patch.dict(
            os.environ,
            {
                "OTEL_EXPORTER_OTLP_ENDPOINT": "http://localhost:4317",
                "OTEL_EXPORTER_OTLP_PROTOCOL": "grpc",
            },
        ):
            with _tracing._suppress_distro_otlp_components():
                import microsoft.opentelemetry as microsoft_opentelemetry

                distro_globals = microsoft_opentelemetry.use_microsoft_opentelemetry.__globals__
                assert distro_globals["is_otlp_enabled"]()
                assert os.environ["OTEL_EXPORTER_OTLP_PROTOCOL"] == "grpc"

    def test_suppressing_distro_otlp_prevents_duplicate_http_and_console_exporters(self) -> None:
        from azure.ai.agentserver.core import _tracing
        from microsoft.opentelemetry import use_microsoft_opentelemetry

        distro_globals = use_microsoft_opentelemetry.__globals__
        configured_kwargs = []

        def capture_setup(_resource, otel_kwargs):
            configured_kwargs.append(otel_kwargs)
            return None

        with (
            mock.patch.dict(
                os.environ,
                {
                    "OTEL_EXPORTER_OTLP_ENDPOINT": "http://localhost:4317",
                    "OTEL_EXPORTER_OTLP_PROTOCOL": "grpc",
                },
            ),
            mock.patch.dict(
                distro_globals,
                {
                    "_setup_tracing": capture_setup,
                    "_setup_metrics": capture_setup,
                    "_setup_logging": capture_setup,
                    "_setup_instrumentations": lambda *_args, **_kwargs: None,
                    "_initialize_sdkstats": lambda _enable_azure_monitor: None,
                },
            ),
        ):
            with _tracing._suppress_distro_otlp_components():
                use_microsoft_opentelemetry()

        exporter_modules = []
        for otel_kwargs in configured_kwargs:
            exporter_modules.extend(
                getattr(processor.span_exporter, "__module__", "")
                for processor in otel_kwargs.get("span_processors") or []
            )
            exporter_modules.extend(
                getattr(reader._exporter, "__module__", "") for reader in otel_kwargs.get("metric_readers") or []
            )
            exporter_modules.extend(
                getattr(processor._batch_processor._exporter, "__module__", "")
                for processor in otel_kwargs.get("log_record_processors") or []
            )

        assert len(configured_kwargs) == 3
        assert not any(module.startswith("opentelemetry.exporter.otlp.proto.http") for module in exporter_modules)
        assert not any(module.startswith("opentelemetry.sdk.trace.export") for module in exporter_modules)
        assert not any(module.startswith("opentelemetry.sdk.metrics.export") for module in exporter_modules)
        assert not any(module.startswith("opentelemetry.sdk._logs.export") for module in exporter_modules)

    def test_suppressing_distro_otlp_serializes_overlapping_contexts(self) -> None:
        from azure.ai.agentserver.core import _tracing
        from microsoft.opentelemetry import use_microsoft_opentelemetry

        distro_globals = use_microsoft_opentelemetry.__globals__
        original_append_otlp_components = distro_globals["_append_otlp_components"]
        first_context_entered = Event()
        release_first_context = Event()
        second_context_entered = Event()
        errors = []

        def first_context():
            try:
                with _tracing._suppress_distro_otlp_components():
                    first_context_entered.set()
                    release_first_context.wait(timeout=5)
            except Exception as exc:  # pylint: disable=broad-exception-caught
                errors.append(exc)

        def second_context():
            try:
                first_context_entered.wait(timeout=5)
                with _tracing._suppress_distro_otlp_components():
                    second_context_entered.set()
            except Exception as exc:  # pylint: disable=broad-exception-caught
                errors.append(exc)

        first_thread = Thread(target=first_context)
        second_thread = Thread(target=second_context)
        first_thread.start()
        assert first_context_entered.wait(timeout=5)
        second_thread.start()

        try:
            assert not second_context_entered.wait(timeout=0.1)
            assert distro_globals["_append_otlp_components"] is not original_append_otlp_components
        finally:
            release_first_context.set()
            first_thread.join(timeout=5)
            second_thread.join(timeout=5)

        assert not first_thread.is_alive()
        assert not second_thread.is_alive()
        assert second_context_entered.is_set()
        assert distro_globals["_append_otlp_components"] is original_append_otlp_components
        assert errors == []

    def test_suppressing_distro_otlp_only_applies_to_current_thread(self) -> None:
        from azure.ai.agentserver.core import _tracing
        from microsoft.opentelemetry import use_microsoft_opentelemetry

        distro_globals = use_microsoft_opentelemetry.__globals__
        other_thread_kwargs = {}
        errors = []

        def fake_append_otlp_components(otel_kwargs):
            otel_kwargs["delegated"] = True

        def call_helper_in_other_thread(helper):
            try:
                helper(other_thread_kwargs)
            except Exception as exc:  # pylint: disable=broad-exception-caught
                errors.append(exc)

        with mock.patch.dict(distro_globals, {"_append_otlp_components": fake_append_otlp_components}):
            with _tracing._suppress_distro_otlp_components():
                active_helper = distro_globals["_append_otlp_components"]
                current_thread_kwargs = {}
                active_helper(current_thread_kwargs)

                other_thread = Thread(target=call_helper_in_other_thread, args=(active_helper,))
                other_thread.start()
                other_thread.join(timeout=5)

        assert current_thread_kwargs == {}
        assert other_thread_kwargs == {"delegated": True}
        assert not other_thread.is_alive()
        assert errors == []


# ------------------------------------------------------------------ #
# Entra-based Azure Monitor export credential
# ------------------------------------------------------------------ #


class TestAzureMonitorDistroExport:
    """Verify Azure Monitor sampling, authentication, and instrumentation configuration."""

    def _run(
        self,
        env: dict,
        instrumentation_options: Optional[dict[str, dict[str, Any]]] = None,
    ) -> dict:
        from azure.ai.agentserver.core import _tracing

        with mock.patch("microsoft.opentelemetry.use_microsoft_opentelemetry") as mock_use, mock.patch.dict(
            os.environ, env, clear=False
        ):
            _tracing._setup_distro_export(
                resource=Resource.create({}),
                span_processors=[],
                metric_readers=[],
                log_record_processors=[],
                connection_string="InstrumentationKey=00000000-0000-0000-0000-000000000000",
                instrumentation_options=instrumentation_options,
            )
            mock_use.assert_called_once()
            return mock_use.call_args[1]

    def test_entra_auth_mode_passes_managed_identity_credential(self) -> None:
        sentinel = object()
        with mock.patch(
            "azure.identity.ManagedIdentityCredential",
            return_value=sentinel,
        ):
            kwargs = self._run({"APPLICATIONINSIGHTS_AUTH_MODE": "Entra"})
        assert kwargs["enable_azure_monitor"] is True
        assert kwargs["azure_monitor_exporter_credential"] is sentinel

    def test_azure_monitor_uses_full_sampling(self) -> None:
        kwargs = self._run({"OTEL_TRACES_SAMPLER": ""})
        assert kwargs["sampling_ratio"] == 1.0

    def test_otel_sampler_env_overrides_full_sampling(self) -> None:
        kwargs = self._run(
            {
                "OTEL_TRACES_SAMPLER": "trace_id_ratio",
                "OTEL_TRACES_SAMPLER_ARG": "0.25",
            }
        )
        assert "sampling_ratio" not in kwargs

    def test_rate_limited_sampler_env_overrides_full_sampling(self) -> None:
        kwargs = self._run(
            {
                "OTEL_TRACES_SAMPLER": "microsoft.rate_limited",
                "OTEL_TRACES_SAMPLER_ARG": "5",
            }
        )
        assert "sampling_ratio" not in kwargs

    def test_http_and_azure_sdk_instrumentations_disabled_by_default(self) -> None:
        kwargs = self._run({})
        assert kwargs["instrumentation_options"] == {
            "azure_sdk": {"enabled": False},
            "httpx": {"enabled": False},
            "requests": {"enabled": False},
            "urllib": {"enabled": False},
            "urllib3": {"enabled": False},
        }

    def test_azure_sdk_policy_does_not_start_span_by_default(self) -> None:
        from azure.ai.agentserver.core import _tracing
        from azure.core.pipeline import PipelineContext, PipelineRequest
        from azure.core.pipeline.policies import DistributedTracingPolicy
        from azure.core.rest import HttpRequest
        from azure.core.settings import settings
        from microsoft.opentelemetry._azure_monitor._configure import (
            _setup_azure_instrumentations,
        )

        # Isolate the process-global Azure Core tracing configuration.
        with mock.patch.dict(os.environ, {}, clear=True), mock.patch.object(
            settings.tracing_implementation, "_user_value", None
        ):
            _setup_azure_instrumentations(
                {
                    "disable_tracing": False,
                    "instrumentation_options": _tracing._resolve_instrumentation_options(None),
                }
            )
            request = PipelineRequest(
                HttpRequest("GET", "https://example.test"),
                PipelineContext(None),
            )
            policy = DistributedTracingPolicy()

            policy.on_request(request)

            assert policy.TRACING_CONTEXT not in request.context

    def test_plain_otlp_bridge_starts_azure_core_spans(self) -> None:
        from azure.core.pipeline import PipelineContext, PipelineRequest
        from azure.core.pipeline.policies import DistributedTracingPolicy
        from azure.core.rest import HttpRequest
        from azure.core.settings import settings

        # Isolate the process-global Azure Core tracing configuration.
        with mock.patch.object(settings.tracing_implementation, "_user_value", None):
            _tracing._configure_azure_core_opentelemetry()
            request = PipelineRequest(
                HttpRequest("GET", "https://example.test"),
                PipelineContext(None),
            )
            policy = DistributedTracingPolicy()

            policy.on_request(request)

            assert policy.TRACING_CONTEXT in request.context

    def test_customer_can_enable_disabled_instrumentations(self) -> None:
        kwargs = self._run(
            {},
            instrumentation_options={
                "azure_sdk": {"enabled": True},
                "httpx": {"enabled": True},
            },
        )
        assert kwargs["instrumentation_options"]["azure_sdk"]["enabled"] is True
        assert kwargs["instrumentation_options"]["httpx"]["enabled"] is True
        assert kwargs["instrumentation_options"]["requests"]["enabled"] is False

    def test_no_sampling_ratio_without_azure_monitor(self) -> None:
        from azure.ai.agentserver.core import _tracing

        with mock.patch("microsoft.opentelemetry.use_microsoft_opentelemetry") as mock_use:
            _tracing._setup_distro_export(
                resource=Resource.create({}),
                span_processors=[],
                metric_readers=[],
                log_record_processors=[],
                connection_string=None,
            )

        mock_use.assert_called_once()
        assert "sampling_ratio" not in mock_use.call_args.kwargs

    def test_entra_auth_mode_case_insensitive(self) -> None:
        sentinel = object()
        with mock.patch(
            "azure.identity.ManagedIdentityCredential",
            return_value=sentinel,
        ):
            kwargs = self._run({"APPLICATIONINSIGHTS_AUTH_MODE": "entra"})
        assert kwargs["azure_monitor_exporter_credential"] is sentinel

    def test_no_credential_when_auth_mode_not_entra(self) -> None:
        env = {"APPLICATIONINSIGHTS_AUTH_MODE": ""}
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("APPLICATIONINSIGHTS_AUTH_MODE", None)
            kwargs = self._run(env)
        assert kwargs["enable_azure_monitor"] is True
        assert "azure_monitor_exporter_credential" not in kwargs

    def test_managed_identity_credential_has_no_client_id(self) -> None:
        with mock.patch("azure.identity.ManagedIdentityCredential") as mock_cred:
            self._run({"APPLICATIONINSIGHTS_AUTH_MODE": "Entra"})
            mock_cred.assert_called_once_with()


# ------------------------------------------------------------------ #
# Constructor passes / skips connection string
# ------------------------------------------------------------------ #


class TestConstructorConnectionString:
    """Verify AgentServerHost forwards the connection string to configure_observability."""

    def test_constructor_passes_connection_string(self) -> None:
        mock_configure = mock.MagicMock()
        AgentServerHost(
            applicationinsights_connection_string="InstrumentationKey=ctor",
            configure_observability=mock_configure,
        )
        mock_configure.assert_called_once_with(
            connection_string="InstrumentationKey=ctor",
            log_level=None,
            enable_sensitive_data=True,
        )


# ------------------------------------------------------------------ #
# FoundryEnrichmentSpanProcessor: attribute timing
# ------------------------------------------------------------------ #


class TestFoundryEnrichmentSpanProcessor:
    """Agent identity attributes are set in _on_ending so that underlying
    frameworks (LangChain, Semantic Kernel, etc.) cannot overwrite them.

    Tests use real OTel spans with an in-memory exporter to verify the
    exported attributes end-to-end.
    """

    @staticmethod
    def _create_provider(processor):
        """Return (TracerProvider, _CollectorExporter) wired with *processor*."""
        collector = _CollectorExporter()
        provider = TracerProvider(resource=Resource.create({}))
        provider.add_span_processor(processor)
        provider.add_span_processor(SimpleSpanProcessor(collector))
        return provider, collector

    def test_agent_attrs_present_on_exported_span(self) -> None:
        proc = _FoundryEnrichmentSpanProcessor(
            agent_name="my-agent",
            agent_version="1.0",
            agent_id="my-agent:1.0",
            project_id="proj-123",
        )
        provider, collector = self._create_provider(proc)
        tracer = provider.get_tracer("test")

        with tracer.start_as_current_span("span"):
            pass

        attrs = dict(collector.spans[0].attributes)
        assert attrs["gen_ai.agent.name"] == "my-agent"
        assert attrs["gen_ai.agent.version"] == "1.0"
        assert attrs["gen_ai.agent.id"] == "my-agent:1.0"
        assert attrs["microsoft.foundry.project.id"] == "proj-123"

    def test_microsoft_foundry_on_parent_and_child_spans(self) -> None:
        """All spans get microsoft.foundry=True, and gen_ai.provider.name is left untouched."""
        provider, collector = self._create_provider(_FoundryEnrichmentSpanProcessor())
        tracer = provider.get_tracer("framework")
        try:
            with tracer.start_as_current_span("parent", attributes={"gen_ai.provider.name": "other-provider"}) as parent:
                assert parent.attributes["microsoft.foundry"] == "True"
                assert parent.attributes["gen_ai.provider.name"] == "other-provider"
                with tracer.start_as_current_span("child") as child:
                    assert child.attributes["microsoft.foundry"] == "True"
                    child.set_attribute("microsoft.foundry", "framework-value")
                parent.set_attribute("microsoft.foundry", "framework-value")

            assert len(collector.spans) == 2
            for span in collector.spans:
                assert span.attributes["microsoft.foundry"] == "True"
        finally:
            provider.shutdown()

    def test_agent_attrs_survive_framework_overwrite(self) -> None:
        """A framework setting agent attrs mid-span must not win."""
        proc = _FoundryEnrichmentSpanProcessor(
            agent_name="my-agent",
            agent_version="1.0",
            agent_id="my-agent:1.0",
            project_id="proj-123",
        )
        provider, collector = self._create_provider(proc)
        tracer = provider.get_tracer("test")

        with tracer.start_as_current_span("span") as span:
            span.set_attribute("gen_ai.agent.name", "framework-agent")
            span.set_attribute("gen_ai.agent.id", "framework-agent:0.1")

        attrs = dict(collector.spans[0].attributes)
        assert attrs["gen_ai.agent.name"] == "my-agent"
        assert attrs["gen_ai.agent.id"] == "my-agent:1.0"

    def test_a2a_span_preserves_agent_card_name_and_version(self) -> None:
        proc = _FoundryEnrichmentSpanProcessor(
            agent_name="foundry-deployment",
            agent_version="7",
            agent_id="foundry-deployment:7",
        )
        provider, collector = self._create_provider(proc)
        tracer = provider.get_tracer("Azure.AI.AgentServer.A2A")

        with tracer.start_as_current_span("SendMessage") as span:
            span.set_attribute("gen_ai.agent.name", "Agent Card Name")
            span.set_attribute("gen_ai.agent.version", "1.2.3")
            span.set_attribute("microsoft.foundry", "framework-value")

        attrs = dict(collector.spans[0].attributes)
        assert attrs["gen_ai.agent.name"] == "Agent Card Name"
        assert attrs["gen_ai.agent.version"] == "1.2.3"
        assert attrs["gen_ai.agent.id"] == "foundry-deployment:7"
        assert attrs["microsoft.foundry"] == "True"

    def test_blueprint_id_uses_correct_attribute_key(self) -> None:
        """agent_blueprint_id must be emitted under microsoft.a365.agent.blueprint.id."""
        proc = _FoundryEnrichmentSpanProcessor(
            agent_name="my-agent",
            agent_version="1.0",
            agent_id="my-agent:1.0",
            agent_blueprint_id="bp-abc-123",
        )
        provider, collector = self._create_provider(proc)
        tracer = provider.get_tracer("test")

        with tracer.start_as_current_span("span"):
            pass

        attrs = dict(collector.spans[0].attributes)
        assert attrs["microsoft.a365.agent.blueprint.id"] == "bp-abc-123"

    def test_none_fields_are_skipped(self) -> None:
        proc = _FoundryEnrichmentSpanProcessor(
            agent_name=None,
            agent_version=None,
            agent_id=None,
            project_id=None,
        )
        provider, collector = self._create_provider(proc)
        tracer = provider.get_tracer("test")

        with tracer.start_as_current_span("span"):
            pass

        attrs = dict(collector.spans[0].attributes)
        assert "gen_ai.agent.name" not in attrs
        assert "gen_ai.agent.version" not in attrs
        assert "gen_ai.agent.id" not in attrs
        assert "microsoft.foundry.project.id" not in attrs

    def test_no_crash_when_span_lacks_attributes(self) -> None:
        """If the SDK changes internals, _on_ending must not raise."""
        proc = _FoundryEnrichmentSpanProcessor(
            agent_name="a",
            agent_version="1",
            agent_id="a:1",
        )
        fake_span = object()  # no _attributes at all
        proc._on_ending(fake_span)  # should not raise

    # -- session ID and conversation ID from baggage -------------------

    def test_session_id_from_baggage(self) -> None:
        """session_id baggage is stamped as microsoft.session.id."""
        proc = _FoundryEnrichmentSpanProcessor()
        provider, collector = self._create_provider(proc)
        tracer = provider.get_tracer("test")

        ctx = _otel_baggage.set_baggage(
            "azure.ai.agentserver.session_id",
            "session-456",
        )
        with tracer.start_as_current_span("span", context=ctx):
            pass

        attrs = dict(collector.spans[0].attributes)
        assert attrs["microsoft.session.id"] == "session-456"
        assert "gen_ai.conversation.id" not in attrs

    def test_conversation_id_from_baggage(self) -> None:
        """conversation_id baggage is stamped as gen_ai.conversation.id."""
        proc = _FoundryEnrichmentSpanProcessor()
        provider, collector = self._create_provider(proc)
        tracer = provider.get_tracer("test")

        ctx = _otel_baggage.set_baggage(
            "azure.ai.agentserver.conversation_id",
            "conv-123",
        )
        with tracer.start_as_current_span("span", context=ctx):
            pass

        attrs = dict(collector.spans[0].attributes)
        assert attrs["gen_ai.conversation.id"] == "conv-123"
        assert "microsoft.session.id" not in attrs

    def test_both_session_and_conversation_set_independently(self) -> None:
        """When both baggage keys are present, both span attrs are set."""
        proc = _FoundryEnrichmentSpanProcessor()
        provider, collector = self._create_provider(proc)
        tracer = provider.get_tracer("test")

        ctx = _otel_baggage.set_baggage(
            "azure.ai.agentserver.session_id",
            "session-456",
        )
        ctx = _otel_baggage.set_baggage(
            "azure.ai.agentserver.conversation_id",
            "conv-123",
            context=ctx,
        )
        with tracer.start_as_current_span("span", context=ctx):
            pass

        attrs = dict(collector.spans[0].attributes)
        assert attrs["microsoft.session.id"] == "session-456"
        assert attrs["gen_ai.conversation.id"] == "conv-123"

    def test_no_ids_when_no_baggage(self) -> None:
        """Neither attr is set when no baggage is present."""
        proc = _FoundryEnrichmentSpanProcessor()
        provider, collector = self._create_provider(proc)
        tracer = provider.get_tracer("test")

        with tracer.start_as_current_span("span"):
            pass

        attrs = dict(collector.spans[0].attributes)
        assert "microsoft.session.id" not in attrs
        assert "gen_ai.conversation.id" not in attrs

    def test_baggage_ids_propagate_to_child_spans(self) -> None:
        """Child spans inherit both IDs from baggage."""
        proc = _FoundryEnrichmentSpanProcessor()
        provider, collector = self._create_provider(proc)
        tracer = provider.get_tracer("test")

        ctx = _otel_baggage.set_baggage(
            "azure.ai.agentserver.session_id",
            "session-456",
        )
        ctx = _otel_baggage.set_baggage(
            "azure.ai.agentserver.conversation_id",
            "conv-789",
            context=ctx,
        )
        token = _otel_context.attach(ctx)
        try:
            with tracer.start_as_current_span("parent"):
                with tracer.start_as_current_span("child"):
                    pass
        finally:
            _otel_context.detach(token)

        spans_by_name = {s.name: dict(s.attributes) for s in collector.spans}
        assert spans_by_name["child"]["microsoft.session.id"] == "session-456"
        assert spans_by_name["child"]["gen_ai.conversation.id"] == "conv-789"
        assert spans_by_name["parent"]["microsoft.session.id"] == "session-456"
        assert spans_by_name["parent"]["gen_ai.conversation.id"] == "conv-789"

    def test_invocation_id_from_baggage(self) -> None:
        """invocation_id baggage is stamped as azure.ai.agentserver.invocations.invocation_id."""
        proc = _FoundryEnrichmentSpanProcessor()
        provider, collector = self._create_provider(proc)
        tracer = provider.get_tracer("test")

        ctx = _otel_baggage.set_baggage(
            "azure.ai.agentserver.invocation_id",
            "inv-abc-123",
        )
        with tracer.start_as_current_span("span", context=ctx):
            pass

        attrs = dict(collector.spans[0].attributes)
        assert attrs["azure.ai.agentserver.invocations.invocation_id"] == "inv-abc-123"

    def test_invocation_id_not_set_when_no_baggage(self) -> None:
        """invocation_id attr is not set when no invocation_id baggage is present."""
        proc = _FoundryEnrichmentSpanProcessor()
        provider, collector = self._create_provider(proc)
        tracer = provider.get_tracer("test")

        with tracer.start_as_current_span("span"):
            pass

        attrs = dict(collector.spans[0].attributes)
        assert "azure.ai.agentserver.invocations.invocation_id" not in attrs

    def test_invocation_id_propagates_to_child_spans(self) -> None:
        """Child spans inherit invocation_id from baggage."""
        proc = _FoundryEnrichmentSpanProcessor()
        provider, collector = self._create_provider(proc)
        tracer = provider.get_tracer("test")

        ctx = _otel_baggage.set_baggage(
            "azure.ai.agentserver.invocation_id",
            "inv-xyz-789",
        )
        token = _otel_context.attach(ctx)
        try:
            with tracer.start_as_current_span("parent"):
                with tracer.start_as_current_span("child"):
                    pass
        finally:
            _otel_context.detach(token)

        spans_by_name = {s.name: dict(s.attributes) for s in collector.spans}
        assert spans_by_name["child"]["azure.ai.agentserver.invocations.invocation_id"] == "inv-xyz-789"
        assert spans_by_name["parent"]["azure.ai.agentserver.invocations.invocation_id"] == "inv-xyz-789"


# ------------------------------------------------------------------ #
# Agent name / version resolution with new env vars
# ------------------------------------------------------------------ #


class TestAgentIdentityResolution:
    """Tests for agent identity/session resolution helpers."""

    def test_agent_name_from_env(self) -> None:
        with mock.patch.dict(os.environ, {"FOUNDRY_AGENT_NAME": "my-agent"}):
            assert resolve_agent_name() == "my-agent"

    def test_agent_name_default_empty(self) -> None:
        env = os.environ.copy()
        env.pop("FOUNDRY_AGENT_NAME", None)
        with mock.patch.dict(os.environ, env, clear=True):
            assert resolve_agent_name() == ""

    def test_agent_version_from_env(self) -> None:
        with mock.patch.dict(os.environ, {"FOUNDRY_AGENT_VERSION": "2.0"}):
            assert resolve_agent_version() == "2.0"

    def test_agent_version_default_empty(self) -> None:
        env = os.environ.copy()
        env.pop("FOUNDRY_AGENT_VERSION", None)
        with mock.patch.dict(os.environ, env, clear=True):
            assert resolve_agent_version() == ""

    def test_session_id_from_env(self) -> None:
        with mock.patch.dict(os.environ, {"FOUNDRY_AGENT_SESSION_ID": "session-1"}):
            assert resolve_session_id() == "session-1"

    def test_session_id_default_empty(self) -> None:
        env = os.environ.copy()
        env.pop("FOUNDRY_AGENT_SESSION_ID", None)
        with mock.patch.dict(os.environ, env, clear=True):
            assert resolve_session_id() == ""


class _FakeLogRecord:
    def __init__(self, attributes):
        self.attributes = attributes


class _FakeLogData:
    def __init__(self, attributes):
        self.log_record = _FakeLogRecord(attributes)


class TestBaggageLogRecordProcessor:
    @pytest.mark.parametrize("attributes", [None, {}, {"microsoft.foundry": "other-value"}])
    @pytest.mark.parametrize("baggage_provider", [None, "baggage-value"])
    def test_microsoft_foundry_on_all_logs(self, attributes, baggage_provider) -> None:
        proc = _BaggageLogRecordProcessor()
        log_data = _FakeLogData(None if attributes is None else attributes.copy())
        ctx = _otel_context.Context()
        if baggage_provider:
            ctx = _otel_baggage.set_baggage("microsoft.foundry", baggage_provider, context=ctx)
        token = _otel_context.attach(ctx)
        try:
            proc.on_emit(log_data)
        finally:
            _otel_context.detach(token)

        assert log_data.log_record.attributes["microsoft.foundry"] == "True"

    @pytest.mark.parametrize("attributes", [None, {}, {"microsoft.foundry": "other-value"}])
    def test_microsoft_foundry_on_exported_otel_and_python_logs(self, attributes) -> None:
        collector = InMemoryLogRecordExporter()
        provider = LoggerProvider()
        provider.add_log_record_processor(_BaggageLogRecordProcessor())
        provider.add_log_record_processor(SimpleLogRecordProcessor(collector))
        handler = LoggingHandler(logger_provider=provider)
        python_logger = logging.Logger("agentserver.test")
        python_logger.addHandler(handler)
        ctx = _otel_baggage.set_baggage("microsoft.foundry", "baggage-value")
        token = _otel_context.attach(ctx)
        try:
            provider.get_logger("agentserver.test").emit(LogRecord(body="otel log", attributes=attributes))
            python_logger.warning("python log", extra=attributes)

            records = collector.get_finished_logs()
            assert {record.log_record.body for record in records} == {"otel log", "python log"}
            for record in records:
                assert record.log_record.attributes["microsoft.foundry"] == "True"
        finally:
            _otel_context.detach(token)
            python_logger.removeHandler(handler)
            handler.close()
            provider.shutdown()

    def test_adds_agent_and_fallback_session_attributes(self) -> None:
        proc = _BaggageLogRecordProcessor(
            agent_name="agent-a",
            agent_version="1.2.3",
            session_id="session-fallback-1",
        )
        log_data = _FakeLogData({})

        proc.on_emit(log_data)

        attrs = log_data.log_record.attributes
        assert attrs["gen_ai.agent.name"] == "agent-a"
        assert attrs["gen_ai.agent.version"] == "1.2.3"
        assert attrs["microsoft.session.id"] == "session-fallback-1"

    def test_prefers_baggage_session_id_over_fallback(self) -> None:
        proc = _BaggageLogRecordProcessor(
            agent_name="agent-a",
            agent_version="1.2.3",
            session_id="session-fallback-1",
        )
        log_data = _FakeLogData({})

        ctx = _otel_baggage.set_baggage(
            "azure.ai.agentserver.session_id",
            "session-from-baggage",
        )
        token = _otel_context.attach(ctx)
        try:
            proc.on_emit(log_data)
        finally:
            _otel_context.detach(token)

        attrs = log_data.log_record.attributes
        assert attrs["microsoft.session.id"] == "session-from-baggage"

    def test_refreshes_fallback_session_id_from_environment(self) -> None:
        proc = _BaggageLogRecordProcessor(session_id="captured-session")
        log_data = _FakeLogData({})

        with mock.patch.dict(
            os.environ,
            {"FOUNDRY_AGENT_SESSION_ID": "restored-session"},
        ):
            proc.on_emit(log_data)

        assert log_data.log_record.attributes["microsoft.session.id"] == "restored-session"

    def test_does_not_overwrite_existing_log_attributes(self) -> None:
        proc = _BaggageLogRecordProcessor(
            agent_name="agent-a",
            agent_version="1.2.3",
            session_id="session-fallback-1",
        )
        attrs = {
            "gen_ai.agent.name": "existing-name",
            "gen_ai.agent.version": "0.0.1",
            "microsoft.session.id": "existing-session",
        }
        log_data = _FakeLogData(attrs)

        proc.on_emit(log_data)

        assert attrs["gen_ai.agent.name"] == "existing-name"
        assert attrs["gen_ai.agent.version"] == "0.0.1"
        assert attrs["microsoft.session.id"] == "existing-session"


# ------------------------------------------------------------------ #
# flush_spans_async / schedule_flush_spans (non-blocking flush)
# ------------------------------------------------------------------ #


class _BlockingFlushProvider:
    """Fake TracerProvider whose force_flush blocks until released.

    Records each timeout it is called with so tests can assert pass-through
    and coalescing behaviour.
    """

    def __init__(self, block_first: bool = False) -> None:
        self.calls: list = []
        self._block_first = block_first
        self.started = Event()
        self.release = Event()

    def force_flush(self, timeout_millis: int = 30000) -> bool:
        first = len(self.calls) == 0
        self.calls.append(timeout_millis)
        if first:
            self.started.set()
            if self._block_first:
                self.release.wait(5)
        return True


async def _wait_for(flag: Event, *, timeout_s: float = 5.0) -> None:
    """Yield to the event loop until *flag* is set (proves the loop is free)."""
    deadline = asyncio.get_running_loop().time() + timeout_s
    while not flag.is_set():
        assert asyncio.get_running_loop().time() < deadline, "flag never set"
        await asyncio.sleep(0.001)


class TestFlushSpansAsync:
    """`flush_spans_async` offloads the blocking export off the event loop."""

    @pytest.mark.asyncio
    async def test_does_not_block_event_loop_and_passes_timeout(self) -> None:
        provider = _BlockingFlushProvider(block_first=True)
        with mock.patch.object(_tracing.trace, "get_tracer_provider", return_value=provider):
            flush_task = asyncio.create_task(_tracing.flush_spans_async(1234))
            # If force_flush ran inline it would block here; instead this
            # coroutine keeps running while the export blocks in a worker thread.
            await _wait_for(provider.started)
            assert not flush_task.done(), "flush should still be draining off-loop"
            provider.release.set()
            await flush_task
        assert provider.calls == [1234]  # timeout argument forwarded

    @pytest.mark.asyncio
    @pytest.mark.parametrize("queued", [False, True])
    @pytest.mark.parametrize("exporter_fails", [False, True])
    async def test_cancellation_drains_queued_or_running_flush(self, queued: bool, exporter_fails: bool) -> None:
        provider = _BlockingFlushProvider(block_first=True)
        worker_started = Event()
        release_worker = Event()
        loop = asyncio.get_running_loop()

        def occupy_worker() -> None:
            worker_started.set()
            assert release_worker.wait(5)

        def force_flush(timeout_millis: int) -> None:
            provider.force_flush(timeout_millis)
            if exporter_fails:
                raise RuntimeError("export failed during cancellation")

        with ThreadPoolExecutor(max_workers=1) as executor:
            loop.set_default_executor(executor)
            blocker = loop.run_in_executor(None, occupy_worker) if queued else None
            with mock.patch.object(
                _tracing.trace, "get_tracer_provider", return_value=mock.Mock(force_flush=force_flush)
            ):
                flush_task = asyncio.create_task(_tracing.flush_spans_async(1234))
                try:
                    await asyncio.sleep(0)
                    if queued:
                        await _wait_for(worker_started)
                    else:
                        await _wait_for(provider.started)
                    for _ in range(2):
                        flush_task.cancel()
                        await asyncio.sleep(0)
                    assert not flush_task.done()
                    if queued:
                        assert not provider.started.is_set()
                    release_worker.set()
                    await _wait_for(provider.started)
                    assert not flush_task.done()
                finally:
                    release_worker.set()
                    provider.release.set()
                    if blocker is not None:
                        await blocker
                    result = (await asyncio.gather(flush_task, return_exceptions=True))[0]
                assert isinstance(result, asyncio.CancelledError)
                assert provider.calls == [1234]

    @pytest.mark.asyncio
    async def test_swallows_exceptions(self) -> None:
        class _BoomProvider:
            def force_flush(self, timeout_millis: int = 30000) -> bool:
                raise RuntimeError("boom")

        with mock.patch.object(_tracing.trace, "get_tracer_provider", return_value=_BoomProvider()):
            await _tracing.flush_spans_async()  # must not raise

    @pytest.mark.asyncio
    async def test_noop_when_provider_has_no_force_flush(self) -> None:
        class _NoFlushProvider:
            pass

        with mock.patch.object(_tracing.trace, "get_tracer_provider", return_value=_NoFlushProvider()):
            await _tracing.flush_spans_async()  # must not raise


class TestScheduleFlushSpans:
    """`schedule_flush_spans` runs a single coalesced background flush."""

    def setup_method(self) -> None:
        _tracing._bg_flush_task = None
        _tracing._bg_flush_pending = False
        _tracing._bg_flush_pending_timeout_millis = 0

    def teardown_method(self) -> None:
        _tracing._bg_flush_task = None
        _tracing._bg_flush_pending = False
        _tracing._bg_flush_pending_timeout_millis = 0

    def test_falls_back_to_sync_without_running_loop(self) -> None:
        with mock.patch.object(_tracing, "flush_spans") as m_sync:
            _tracing.schedule_flush_spans(777)
        m_sync.assert_called_once_with(777)
        assert _tracing._bg_flush_task is None

    @pytest.mark.asyncio
    async def test_coalesces_concurrent_requests_into_one_followup(self) -> None:
        provider = _BlockingFlushProvider(block_first=True)
        with mock.patch.object(_tracing.trace, "get_tracer_provider", return_value=provider):
            # First call spawns exactly one background flush task.
            _tracing.schedule_flush_spans()
            task = _tracing._bg_flush_task
            assert task is not None
            await _wait_for(provider.started)
            # 50 requests arrive while the flush is in flight. They must NOT
            # each spawn a task (bounded); they coalesce into one pending pass.
            for _ in range(50):
                _tracing.schedule_flush_spans()
            assert _tracing._bg_flush_task is task
            assert _tracing._bg_flush_pending is True
            provider.release.set()
            await task
        # Initial flush + one coalesced follow-up == 2 exports, not 51.
        assert len(provider.calls) == 2
        assert _tracing._bg_flush_pending is False

    @pytest.mark.asyncio
    async def test_coalesced_followup_uses_max_requested_timeout(self) -> None:
        provider = _BlockingFlushProvider(block_first=True)
        with mock.patch.object(_tracing.trace, "get_tracer_provider", return_value=provider):
            # First caller starts the in-flight flush with its own timeout.
            _tracing.schedule_flush_spans(10)
            task = _tracing._bg_flush_task
            assert task is not None
            await _wait_for(provider.started)
            # Two callers coalesce while the flush is in flight, requesting
            # different bounds. The follow-up must honour the largest (5000) so
            # the 1 ms caller cannot shrink the batch's timeout.
            _tracing.schedule_flush_spans(1)
            _tracing.schedule_flush_spans(5000)
            assert _tracing._bg_flush_pending is True
            provider.release.set()
            await task
        # First caller's own timeout, then the max of the coalesced batch.
        assert provider.calls == [10, 5000]
        assert _tracing._bg_flush_pending is False

    @pytest.mark.asyncio
    async def test_single_request_flushes_once(self) -> None:
        provider = _BlockingFlushProvider(block_first=False)
        with mock.patch.object(_tracing.trace, "get_tracer_provider", return_value=provider):
            _tracing.schedule_flush_spans()
            await _tracing._bg_flush_task
        assert len(provider.calls) == 1


# ------------------------------------------------------------------ #
# Public session baggage propagation (C1-C4, C8)
# ------------------------------------------------------------------ #


class TestPublicSessionBaggageMiddleware:
    """Verify TraceContextMiddleware HTTP/WebSocket session baggage overlay."""

    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        "headers,expected",
        [
            # Pooled: valid header overrides env
            ([(b"x-agent-session-id", b"cust-public-01")], "cust-public-01"),
            # Baggage-only: incoming session baggage preserved
            (
                [(b"baggage", b"azure.ai.agentserver.session_id=cust-public-01,caller.k=v1"), (b"x-request-id", b"r1")],
                "cust-public-01",
            ),
            # Header over baggage
            (
                [
                    (b"x-agent-session-id", b"cust-public-01"),
                    (b"baggage", b"azure.ai.agentserver.session_id=other-value-01,keep=1"),
                ],
                "cust-public-01",
            ),
            # Invalid headers with valid baggage -> valid baggage wins
            (
                [(b"x-agent-session-id", b"a" * 257), (b"baggage", b"azure.ai.agentserver.session_id=cust-public-01")],
                "cust-public-01",
            ),
            (
                [(b"x-agent-session-id", b"bad+id"), (b"baggage", b"azure.ai.agentserver.session_id=cust-public-01")],
                "cust-public-01",
            ),
            (
                [(b"x-agent-session-id", b"bad\nid"), (b"baggage", b"azure.ai.agentserver.session_id=cust-public-01")],
                "cust-public-01",
            ),
            (
                [
                    (b"x-agent-session-id", "café".encode("latin-1")),
                    (b"baggage", b"azure.ai.agentserver.session_id=cust-public-01"),
                ],
                "cust-public-01",
            ),
            # Invalid header with no baggage -> none
            ([(b"x-agent-session-id", b"bad+id")], None),
            # Local: no header, no baggage -> none
            ([], None),
            # Invalid incoming baggage with no header -> passes through unchanged
            ([(b"baggage", b"azure.ai.agentserver.session_id=bad%2Bval")], "bad+val"),
        ],
    )
    async def test_http_session_baggage_shapes(self, headers, expected, caplog) -> None:
        observed: dict[str, Any] = {}

        async def app(scope, receive, send):
            observed["session"] = _otel_baggage.get_baggage(_tracing._BAGGAGE_SESSION_ID)
            observed["all"] = dict(_otel_baggage.get_all())

        middleware = _tracing.TraceContextMiddleware(app)
        scope = {"type": "http", "headers": headers}
        with caplog.at_level(logging.ERROR):
            await middleware(scope, None, None)

        assert observed["session"] == expected
        if any(k == b"x-request-id" for k, _ in headers):
            assert observed["all"].get("x_request_id") == "r1"
            assert observed["all"].get("caller.k") == "v1"
        if any(b"keep=1" in v for _, v in headers):
            assert observed["all"].get("keep") == "1"
        assert _otel_baggage.get_baggage(_tracing._BAGGAGE_SESSION_ID) is None
        assert "Failed to detach context" not in caplog.text

    def test_valid_session_id_type_and_format_guards(self) -> None:
        assert _tracing._valid_session_id("cust-public_01.a:b") == "cust-public_01.a:b"
        assert _tracing._valid_session_id("a" * 256) == "a" * 256
        assert _tracing._valid_session_id("a" * 257) is None
        assert _tracing._valid_session_id("") is None
        assert _tracing._valid_session_id("bad+id") is None
        assert _tracing._valid_session_id("bad\nid") is None
        assert _tracing._valid_session_id("cust-public-01\n") is None
        assert _tracing._valid_session_id("café") is None
        assert _tracing._valid_session_id(None) is None
        assert _tracing._valid_session_id(123) is None
        assert _tracing._valid_session_id(["cust-public-01"]) is None

    @pytest.mark.asyncio
    async def test_request_boundary_logs_carry_public_session(self, monkeypatch, caplog) -> None:
        from starlette.responses import JSONResponse
        from starlette.routing import Route
        from starlette.testclient import TestClient
        from azure.ai.agentserver.core import AgentServerHost

        monkeypatch.setenv("FOUNDRY_AGENT_SESSION_ID", "wp-native-01")

        async def ping(_request):
            return JSONResponse({"ok": True})

        host = AgentServerHost(routes=[Route("/ping", ping)], configure_observability=None)
        proc = _BaggageLogRecordProcessor(session_id="wp-native-01")
        captured_attrs: list[tuple[str, dict[str, Any]]] = []

        class _CapturingHandler(logging.Handler):
            def emit(self, record: logging.LogRecord) -> None:
                log_data = _FakeLogData({})
                proc.on_emit(log_data)
                captured_attrs.append((record.getMessage(), dict(log_data.log_record.attributes)))

        req_logger = logging.getLogger("azure.ai.agentserver")
        handler = _CapturingHandler()
        req_logger.addHandler(handler)
        prev_level = req_logger.level
        req_logger.setLevel(logging.INFO)
        try:
            with caplog.at_level(logging.ERROR):
                with TestClient(host) as client:
                    resp = client.get("/ping", headers={"x-agent-session-id": "cust-public-01"})
                    assert resp.status_code == 200
        finally:
            req_logger.removeHandler(handler)
            req_logger.setLevel(prev_level)

        ping_logs = [(msg, attrs) for msg, attrs in captured_attrs if "/ping" in msg]
        assert len(ping_logs) >= 2
        for _msg, attrs in ping_logs:
            assert attrs["microsoft.session.id"] == "cust-public-01"
        assert "Failed to detach context" not in caplog.text

    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        "headers,expected",
        [
            ([(b"x-agent-session-id", b"cust-public-01")], "cust-public-01"),
            (
                [
                    (b"traceparent", b"00-4bf92f3577b34da6a3ce929d0e0e4736-00f067aa0ba902b7-01"),
                    (b"baggage", b"azure.ai.agentserver.session_id=cust-public-01"),
                ],
                "cust-public-01",
            ),
            (
                [
                    (b"baggage", b"azure.ai.agentserver.session_id=cust-public-01"),
                    (b"baggage", b"caller.key=value"),
                ],
                "cust-public-01",
            ),
            (
                [
                    (b"baggage", b"caller.key=value"),
                    (b"baggage", b""),
                    (b"baggage", b"azure.ai.agentserver.session_id=cust-public-01"),
                ],
                "cust-public-01",
            ),
            (
                [(b"x-agent-session-id", b"cust-public-01"), (b"baggage", b"azure.ai.agentserver.session_id=other-01")],
                "cust-public-01",
            ),
            ([(b"x-agent-session-id", b"bad+id")], None),
            ([(b"baggage", b"azure.ai.agentserver.session_id=bad%2Bid")], None),
            ([], None),
        ],
    )
    async def test_websocket_session_only_overlay_and_clean_caller_context(self, headers, expected, caplog) -> None:
        observed: dict[str, Any] = {}

        async def app(scope, receive, send):
            observed["session"] = _otel_baggage.get_baggage(_tracing._BAGGAGE_SESSION_ID)
            observed["span_valid"] = _tracing.trace.get_current_span().get_span_context().is_valid

        middleware = _tracing.TraceContextMiddleware(app)
        assert _otel_baggage.get_baggage(_tracing._BAGGAGE_SESSION_ID) is None
        with caplog.at_level(logging.ERROR):
            await middleware({"type": "websocket", "headers": headers}, None, None)

        assert observed["session"] == expected
        assert observed["span_valid"] is False
        assert _otel_baggage.get_baggage(_tracing._BAGGAGE_SESSION_ID) is None
        assert "Failed to detach context" not in caplog.text

    @pytest.mark.asyncio
    async def test_lifespan_scope_passes_through(self) -> None:
        called = False

        async def app(scope, receive, send):
            nonlocal called
            called = scope["type"] == "lifespan"
            assert _otel_baggage.get_baggage(_tracing._BAGGAGE_SESSION_ID) is None

        middleware = _tracing.TraceContextMiddleware(app)
        await middleware({"type": "lifespan"}, None, None)
        assert called

    @pytest.mark.asyncio
    async def test_concurrent_http_requests_isolate_session_baggage(self, caplog) -> None:
        both_entered = asyncio.Event()
        entered = 0
        observed: dict[str, Any] = {}

        async def app(scope, receive, send):
            nonlocal entered
            key = scope["req_key"]
            before = _otel_baggage.get_baggage(_tracing._BAGGAGE_SESSION_ID)
            entered += 1
            if entered == 2:
                both_entered.set()
            await both_entered.wait()
            after = _otel_baggage.get_baggage(_tracing._BAGGAGE_SESSION_ID)
            observed[key] = (before, after)

        middleware = _tracing.TraceContextMiddleware(app)
        with caplog.at_level(logging.ERROR):
            await asyncio.gather(
                middleware(
                    {"type": "http", "req_key": "a", "headers": [(b"x-agent-session-id", b"cust-a")]}, None, None
                ),
                middleware(
                    {"type": "http", "req_key": "b", "headers": [(b"x-agent-session-id", b"cust-b")]}, None, None
                ),
            )

        assert observed["a"] == ("cust-a", "cust-a")
        assert observed["b"] == ("cust-b", "cust-b")
        assert "Failed to detach context" not in caplog.text
