# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.
"""Contract tests for distributed tracing on POST /responses.

These tests verify the span display name, GenAI parity tags, additional OTEL
tags, request ID propagation, and baggage items emitted by ``handle_create``.
"""

from __future__ import annotations

from typing import Any

import pytest
from starlette.testclient import TestClient

from azure.ai.agentserver.responses import ResponsesAgentServerHost, ResponsesServerOptions
from azure.ai.agentserver.responses.hosting._observability import InMemoryCreateSpanHook


async def _noop_handler(request: Any, context: Any, cancellation_signal: asyncio.Event):
    async def _events():
        if False:  # pragma: no cover
            yield None

    return _events()


def _build_client(hook: InMemoryCreateSpanHook | None = None) -> TestClient:
    options = ResponsesServerOptions(create_span_hook=hook)
    app = ResponsesAgentServerHost(options=options, configure_observability=None)
    app.response_handler(_noop_handler)
    return TestClient(app)


# ---------------------------------------------------------------------------
# Span display name
# ---------------------------------------------------------------------------


def test_tracing__span_name_includes_model() -> None:
    hook = InMemoryCreateSpanHook()
    client = _build_client(hook)

    client.post(
        "/responses",
        json={"model": "gpt-4o-mini", "input": "hi", "stream": False},
    )

    assert len(hook.spans) == 1
    assert hook.spans[0].name == "create_response"


def test_tracing__span_name_without_model_falls_back_to_create_response() -> None:
    """When model is absent the span name should still be emitted."""
    hook = InMemoryCreateSpanHook()
    client = _build_client(hook)

    client.post(
        "/responses",
        json={"input": "hi", "stream": False},
    )

    # Span must be recorded regardless.
    assert len(hook.spans) == 1
    assert hook.spans[0].name == "create_response"


# ---------------------------------------------------------------------------
# GenAI parity tags
# ---------------------------------------------------------------------------


def test_tracing__span_tags_include_genai_parity_fields() -> None:
    hook = InMemoryCreateSpanHook()
    client = _build_client(hook)

    client.post(
        "/responses",
        json={
            "model": "gpt-4o",
            "input": "hello",
            "stream": False,
            "agent_reference": {"type": "agent_reference", "name": "my-agent", "version": "v2"},
        },
    )

    assert len(hook.spans) == 1
    tags = hook.spans[0].tags

    assert isinstance(tags.get("gen_ai.response.id"), str)
    assert tags["gen_ai.response.id"].startswith("caresp_") or tags["gen_ai.response.id"].startswith("resp_")
    assert tags["gen_ai.agent.name"] == "my-agent"
    assert tags["gen_ai.agent.id"] == "my-agent:v2"
    assert tags["gen_ai.provider.name"] == "AzureAI Hosted Agents"
    assert tags["microsoft.foundry"] == "True"
    assert tags["service.name"] == "azure.ai.agentserver"


# ---------------------------------------------------------------------------
# Additional OTEL tags
# ---------------------------------------------------------------------------


def test_tracing__span_tags_include_operation_name_invoke_agent() -> None:
    hook = InMemoryCreateSpanHook()
    client = _build_client(hook)

    client.post(
        "/responses",
        json={"model": "gpt-4o-mini", "input": "hi", "stream": False},
    )

    assert hook.spans[0].tags["gen_ai.operation.name"] == "invoke_agent"


def test_tracing__span_tags_include_model() -> None:
    hook = InMemoryCreateSpanHook()
    client = _build_client(hook)

    client.post(
        "/responses",
        json={"model": "gpt-4o-mini", "input": "hi", "stream": False},
    )

    assert hook.spans[0].tags["gen_ai.request.model"] == "gpt-4o-mini"


def test_tracing__span_tags_include_conversation_id_when_present() -> None:
    hook = InMemoryCreateSpanHook()
    client = _build_client(hook)

    client.post(
        "/responses",
        json={
            "model": "gpt-4o-mini",
            "input": "hi",
            "stream": False,
            "conversation": "conv_abc123",
        },
    )

    assert hook.spans[0].tags.get("gen_ai.conversation.id") == "conv_abc123"


def test_tracing__span_tags_omit_conversation_id_when_absent() -> None:
    hook = InMemoryCreateSpanHook()
    client = _build_client(hook)

    client.post(
        "/responses",
        json={"model": "gpt-4o-mini", "input": "hi", "stream": False},
    )

    assert "gen_ai.conversation.id" not in hook.spans[0].tags


def test_tracing__span_tags_include_agent_version() -> None:
    hook = InMemoryCreateSpanHook()
    client = _build_client(hook)

    client.post(
        "/responses",
        json={
            "model": "gpt-4o-mini",
            "input": "hi",
            "stream": False,
            "agent_reference": {"type": "agent_reference", "name": "bot", "version": "1.0"},
        },
    )

    assert hook.spans[0].tags.get("gen_ai.agent.version") == "1.0"


# ---------------------------------------------------------------------------
# Request ID propagation
# ---------------------------------------------------------------------------


def test_tracing__span_tags_include_request_id_from_header() -> None:
    hook = InMemoryCreateSpanHook()
    client = _build_client(hook)

    client.post(
        "/responses",
        json={"model": "gpt-4o-mini", "input": "hi", "stream": False},
        headers={"X-Request-Id": "req-abc-123"},
    )

    assert hook.spans[0].tags.get("request.id") == "req-abc-123"


def test_tracing__request_id_truncated_to_256_characters() -> None:
    hook = InMemoryCreateSpanHook()
    client = _build_client(hook)

    long_id = "x" * 300

    client.post(
        "/responses",
        json={"model": "gpt-4o-mini", "input": "hi", "stream": False},
        headers={"X-Request-Id": long_id},
    )

    value = hook.spans[0].tags.get("request.id")
    assert value is not None
    assert len(value) == 256
    assert value == "x" * 256


def test_tracing__span_tags_omit_request_id_when_header_absent() -> None:
    hook = InMemoryCreateSpanHook()
    client = _build_client(hook)

    client.post(
        "/responses",
        json={"model": "gpt-4o-mini", "input": "hi", "stream": False},
    )

    assert "request.id" not in hook.spans[0].tags


# ---------------------------------------------------------------------------
# Incoming W3C baggage propagation
# ---------------------------------------------------------------------------


def test_tracing__incoming_baggage_merged_into_context() -> None:
    """Incoming W3C baggage header entries are merged into OTel context."""
    try:
        from opentelemetry import baggage as _otel_baggage
    except ImportError:
        pytest.skip("opentelemetry SDK not installed")

    captured_baggage: dict = {}

    async def _baggage_capture_handler(request, context, cancellation_signal):
        captured_baggage.update(_otel_baggage.get_all())

        async def _events():
            if False:  # pragma: no cover
                yield None

        return _events()

    options = ResponsesServerOptions()
    app = ResponsesAgentServerHost(options=options)
    app.response_handler(_baggage_capture_handler)
    client = TestClient(app)

    client.post(
        "/responses",
        json={"model": "gpt-4o-mini", "input": "hi", "stream": False},
        headers={"baggage": "user.id=test-user-789,custom.key=custom-value"},
    )

    # Incoming baggage entries should be present
    assert captured_baggage.get("user.id") == "test-user-789"
    assert captured_baggage.get("custom.key") == "custom-value"


def test_tracing__framework_span_parented_under_incoming_traceparent() -> None:
    """A span created inside the handler is parented directly under the
    incoming traceparent — no intermediate invoke_agent span.

    Uses a real OTel span + ``inject(headers)`` instead of a synthetic
    traceparent string so that the trace context is always propagated
    correctly regardless of which TracerProvider or auto-instrumentation
    is active in the process (e.g. CI environments with
    microsoft-opentelemetry installed).
    """
    try:
        from opentelemetry import trace
        from opentelemetry.propagate import inject
        from opentelemetry.sdk.trace import TracerProvider as SdkTracerProvider
        from opentelemetry.sdk.trace.export import SimpleSpanProcessor
        from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
    except ImportError:
        pytest.skip("opentelemetry SDK not installed")

    exporter = InMemorySpanExporter()
    existing = trace.get_tracer_provider()
    if hasattr(existing, "add_span_processor"):
        existing.add_span_processor(SimpleSpanProcessor(exporter))
    else:
        provider = SdkTracerProvider()
        provider.add_span_processor(SimpleSpanProcessor(exporter))
        trace.set_tracer_provider(provider)

    captured_trace_id = None
    captured_parent_id = None

    async def _span_handler(request, context, cancellation_signal):
        nonlocal captured_trace_id, captured_parent_id
        tracer = trace.get_tracer("test.framework")
        with tracer.start_as_current_span("framework_create_response") as span:
            captured_trace_id = format(span.context.trace_id, "032x")
            captured_parent_id = format(span.parent.span_id, "016x") if span.parent else None

        async def _events():
            if False:  # pragma: no cover
                yield None

        return _events()

    options = ResponsesServerOptions()
    app = ResponsesAgentServerHost(options=options, configure_observability=None)
    app.response_handler(_span_handler)
    client = TestClient(app)

    # Create a real caller span and inject its trace context into headers.
    caller_tracer = trace.get_tracer("test.caller")
    with caller_tracer.start_as_current_span("CallerOperation") as caller_span:
        caller_trace_id = format(caller_span.context.trace_id, "032x")
        caller_span_id = format(caller_span.context.span_id, "016x")

        headers: dict[str, str] = {"baggage": "user.id=test-user-parenting"}
        inject(headers)

        resp = client.post(
            "/responses",
            json={"model": "gpt-4o-mini", "input": "hi", "stream": False},
            headers=headers,
        )
    assert resp.status_code == 200

    # Framework span should share the same trace ID as the caller span
    assert captured_trace_id == caller_trace_id
    # Framework span should be parented directly under the caller span
    assert captured_parent_id == caller_span_id

    # Verify via exporter as well
    spans = exporter.get_finished_spans()
    fw_spans = [s for s in spans if s.name == "framework_create_response"]
    assert len(fw_spans) == 1
    fw = fw_spans[0]
    assert format(fw.context.trace_id, "032x") == caller_trace_id
    assert fw.parent is not None
    assert format(fw.parent.span_id, "016x") == caller_span_id


def test_tracing__incoming_baggage_empty_header_no_error() -> None:
    """Empty baggage header does not cause errors."""
    client = _build_client()
    resp = client.post(
        "/responses",
        json={"model": "gpt-4o-mini", "input": "hi", "stream": False},
        headers={"baggage": ""},
    )
    assert resp.status_code == 200


def test_tracing__sdk_set_baggage_available_in_handler() -> None:
    """SDK-set baggage entries (response_id, conversation_id, streaming)
    and incoming caller baggage are available inside the response handler."""
    try:
        from opentelemetry import baggage as _otel_baggage
    except ImportError:
        pytest.skip("opentelemetry SDK not installed")

    captured_baggage: dict = {}

    async def _baggage_capture_handler(request, context, cancellation_signal):
        captured_baggage.update(_otel_baggage.get_all())

        async def _events():
            if False:  # pragma: no cover
                yield None

        return _events()

    options = ResponsesServerOptions()
    app = ResponsesAgentServerHost(options=options)
    app.response_handler(_baggage_capture_handler)
    client = TestClient(app)

    client.post(
        "/responses",
        json={"model": "gpt-4o-mini", "input": "hi", "stream": False},
        headers={"baggage": "caller.key=caller-value"},
    )

    # SDK-set baggage entries
    assert "azure.ai.agentserver.response_id" in captured_baggage
    assert "azure.ai.agentserver.conversation_id" in captured_baggage
    assert "azure.ai.agentserver.streaming" in captured_baggage
    # Incoming caller baggage is also preserved
    assert captured_baggage.get("caller.key") == "caller-value"


# ---------------------------------------------------------------------------
# Public session name telemetry tests (R1-R6)
# ---------------------------------------------------------------------------


def test_r1_r2_r6_pooled_and_body_override_telemetry_keeps_handler_session_unchanged(monkeypatch) -> None:
    """R1, R2, R6: header drives baggage and span microsoft.session.id while
    request context, x-agent-session-id response header, and snapshot stay unchanged."""
    from opentelemetry import baggage as _otel_baggage
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import SimpleSpanProcessor
    from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
    from azure.ai.agentserver.core import get_request_context
    from azure.ai.agentserver.core._tracing import _FoundryEnrichmentSpanProcessor
    from azure.ai.agentserver.responses.streaming._event_stream import ResponseEventStream

    monkeypatch.setenv("FOUNDRY_AGENT_SESSION_ID", "wp-native-01")
    exporter = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(_FoundryEnrichmentSpanProcessor())
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    tracer = provider.get_tracer("test.responses.public_session")

    observed: list[dict[str, Any]] = []

    async def _handler(request: Any, context: Any, cancellation_signal: Any):
        observed.append(
            {
                "baggage": _otel_baggage.get_baggage("azure.ai.agentserver.session_id"),
                "ctx_session": get_request_context().session_id,
            }
        )
        with tracer.start_as_current_span("responses-handler-work"):
            pass

        async def _events():
            stream = ResponseEventStream(response_id=context.response_id, model=getattr(request, "model", None))
            yield stream.emit_created()
            yield stream.emit_completed()

        return _events()

    app = ResponsesAgentServerHost(options=ResponsesServerOptions(), configure_observability=None)
    app.response_handler(_handler)
    client = TestClient(app)

    # R1: pooled non-stream create (header + env, no body agent_session_id)
    r1 = client.post(
        "/responses",
        json={"model": "gpt-4o-mini", "input": "hi", "stream": False},
        headers={"x-agent-session-id": "cust-public-01"},
    )
    assert r1.status_code == 200
    assert r1.headers.get("x-agent-session-id") == "wp-native-01"
    assert r1.json().get("agent_session_id") == "wp-native-01"
    assert observed[0] == {"baggage": "cust-public-01", "ctx_session": "wp-native-01"}

    # R2: explicit body agent_session_id=X + header
    r2 = client.post(
        "/responses",
        json={"model": "gpt-4o-mini", "input": "hi", "stream": False, "agent_session_id": "body-session-x"},
        headers={"x-agent-session-id": "cust-public-01"},
    )
    assert r2.status_code == 200
    assert r2.headers.get("x-agent-session-id") == "body-session-x"
    assert r2.json().get("agent_session_id") == "body-session-x"
    assert observed[1] == {"baggage": "cust-public-01", "ctx_session": "body-session-x"}

    # R6: handler-created spans carry microsoft.session.id == cust-public-01
    handler_spans = [s for s in exporter.get_finished_spans() if s.name == "responses-handler-work"]
    assert len(handler_spans) == 2
    for sp in handler_spans:
        assert dict(sp.attributes or {})["microsoft.session.id"] == "cust-public-01"


@pytest.mark.parametrize("background", [False, True])
def test_r3_streaming_direct_background_shape_propagates_public_session(monkeypatch, caplog, background: bool) -> None:
    """R3: header with no incoming baggage propagates into streaming handler spans and logs."""
    import logging
    from opentelemetry import baggage as _otel_baggage
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import SimpleSpanProcessor
    from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
    from azure.ai.agentserver.core._tracing import _BaggageLogRecordProcessor, _FoundryEnrichmentSpanProcessor
    from azure.ai.agentserver.responses.streaming._event_stream import ResponseEventStream

    monkeypatch.setenv("FOUNDRY_AGENT_SESSION_ID", "wp-native-01")
    exporter = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(_FoundryEnrichmentSpanProcessor())
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    tracer = provider.get_tracer("test.responses.stream")

    log_proc = _BaggageLogRecordProcessor(session_id="wp-native-01")
    observed_log_sessions: list[str] = []

    class _FakeRec:
        def __init__(self) -> None:
            self.attributes: dict[str, Any] = {}

    class _FakeData:
        def __init__(self) -> None:
            self.log_record = _FakeRec()

    async def _stream_handler(request: Any, context: Any, cancellation_signal: Any):
        async def _events():
            with tracer.start_as_current_span("stream-chunk-span"):
                data = _FakeData()
                log_proc.on_emit(data)
                observed_log_sessions.append(data.log_record.attributes.get("microsoft.session.id", ""))
            stream = ResponseEventStream(response_id=context.response_id, model=getattr(request, "model", None))
            yield stream.emit_created()
            yield stream.emit_completed()

        return _events()

    app = ResponsesAgentServerHost(options=ResponsesServerOptions(), configure_observability=None)
    app.response_handler(_stream_handler)
    with caplog.at_level(logging.ERROR):
        with TestClient(app) as client:
            resp = client.post(
                "/responses",
                json={"model": "gpt-4o-mini", "input": "hi", "stream": True, "background": background, "store": True},
                headers={"x-agent-session-id": "cust-public-01"},
            )
            assert resp.status_code == 200
            _ = resp.text

    chunk_spans = [s for s in exporter.get_finished_spans() if s.name == "stream-chunk-span"]
    assert chunk_spans
    assert dict(chunk_spans[0].attributes or {})["microsoft.session.id"] == "cust-public-01"
    assert observed_log_sessions == ["cust-public-01"]
    assert "Failed to detach context" not in caplog.text


@pytest.mark.asyncio
async def test_r4_r5_resilient_background_persists_slot_and_recovers_public_session(tmp_path, monkeypatch) -> None:
    """R4 & R5: background store=true uses resilient TaskManager, persists slot,
    and recovers public session baggage in a bare context."""
    import asyncio
    import contextvars
    import datetime as dt
    import httpx
    from opentelemetry import baggage as _otel_baggage
    import azure.ai.agentserver.core.tasks._manager as mgr_mod
    from azure.ai.agentserver.core.tasks._local_provider import LocalFileTaskProvider
    from azure.ai.agentserver.core.tasks._manager import TaskManager, _TELEMETRY_SESSION_KEY
    from azure.ai.agentserver.responses.store._file import FileResponseStore
    from azure.ai.agentserver.responses.streaming._event_stream import ResponseEventStream

    monkeypatch.setenv("FOUNDRY_AGENT_SESSION_ID", "wp-native-01")
    monkeypatch.setenv("FOUNDRY_AGENT_NAME", "resp-agent")

    task_provider = LocalFileTaskProvider(base_dir=tmp_path / "tasks")
    resp_provider = FileResponseStore(tmp_path / "responses")

    fresh_entered = asyncio.Event()
    observed_baggage: list[tuple[bool, str | None]] = []

    async def _resilient_handler(request: Any, context: Any, cancellation_signal: Any):
        is_recovery = bool(getattr(context, "is_recovery", False))
        observed_baggage.append((is_recovery, _otel_baggage.get_baggage("azure.ai.agentserver.session_id")))

        async def _events():
            stream = ResponseEventStream(response_id=context.response_id, model=getattr(request, "model", None))
            yield stream.emit_created()
            if not is_recovery:
                fresh_entered.set()
                await context.shutdown.wait()
                await context.exit_for_recovery()
            yield stream.emit_completed()

        return _events()

    options = ResponsesServerOptions(resilient_background=True)
    app = ResponsesAgentServerHost(
        store=resp_provider,
        options=options,
        configure_observability=None,
    )
    app.response_handler(_resilient_handler)

    # Boot TaskManager 1 explicitly backed by LocalFileTaskProvider (proving resilient path, not fallback)
    mgr1 = TaskManager(config=app.config, provider=task_provider)
    mgr_mod._manager = mgr1
    app._task_manager = mgr1  # pylint: disable=protected-access
    app._register_task_callbacks(mgr1)  # pylint: disable=protected-access
    await mgr1.startup()

    try:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
            resp = await client.post(
                "/responses",
                json={
                    "model": "gpt-4o-mini",
                    "input": "hello",
                    "stream": False,
                    "background": True,
                    "store": True,
                },
                headers={"x-agent-session-id": "cust-public-01"},
            )
            assert resp.status_code == 200
            response_id = resp.json()["id"]
            assert resp.headers.get("x-agent-session-id") == "wp-native-01"

        await asyncio.wait_for(fresh_entered.wait(), timeout=5.0)
        # Verify TaskManager persisted the task with telemetry_session_id slot (R4)
        stored_tasks = await task_provider.list(agent_name="resp-agent", session_id="wp-native-01", limit=None)
        assert stored_tasks, "Expected resilient TaskManager task to be persisted"
        task_rec = next(
            t
            for t in stored_tasks
            if t.id == response_id or (t.payload or {}).get("input", {}).get("response_id") == response_id
        )
        assert (task_rec.payload or {}).get(_TELEMETRY_SESSION_KEY) == "cust-public-01"
        assert observed_baggage[0] == (False, "cust-public-01")
    finally:
        # Shut down mgr1 cleanly -> handler calls exit_for_recovery(), leaving task & response in_progress
        await mgr1.shutdown()

    # Expire the persisted task's lease and recover in a fresh process/bare context (R5)
    stale_info = await task_provider.get(task_rec.id)
    assert stale_info is not None and stale_info.status == "in_progress" and stale_info.lease is not None
    stale_info.lease.expires_at = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(seconds=300)).isoformat()
    task_provider._write_task(stale_info)  # pylint: disable=protected-access

    recovered_done = asyncio.Event()

    async def _recovered_handler(request: Any, context: Any, cancellation_signal: Any):
        observed_baggage.append((True, _otel_baggage.get_baggage("azure.ai.agentserver.session_id")))
        recovered_done.set()

        async def _events():
            stream = ResponseEventStream(response_id=context.response_id, model=getattr(request, "model", None))
            yield stream.emit_created()
            yield stream.emit_completed()

        return _events()

    app2 = ResponsesAgentServerHost(
        store=resp_provider,
        options=options,
        configure_observability=None,
    )
    app2.response_handler(_recovered_handler)

    mgr2 = TaskManager(config=app2.config, provider=task_provider)
    mgr_mod._manager = mgr2
    app2._task_manager = mgr2  # pylint: disable=protected-access
    app2._register_task_callbacks(mgr2)  # pylint: disable=protected-access
    try:
        await contextvars.Context().run(asyncio.create_task, mgr2.startup())
        await asyncio.wait_for(recovered_done.wait(), timeout=5.0)
    finally:
        await mgr2.shutdown()
        mgr_mod._manager = None

    assert observed_baggage[-1] == (True, "cust-public-01")
