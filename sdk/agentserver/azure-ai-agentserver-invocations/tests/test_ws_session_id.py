# ---------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# ---------------------------------------------------------
"""Tests for WebSocket session ID resolution.

Parity with :mod:`tests.test_session_id` — covers per-connection UUID
generation and the (deliberate) lack of query-param overrides.  The WS
endpoint always generates a fresh server-side session ID.
"""
import logging
import uuid

from starlette.testclient import TestClient

from conftest import _make_echo_ws_app, _records_with_ws_extras


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _session_ids_from_records(records):
    """Pull ``azure.ai.agentserver.invocations_ws.session_id`` from each structured close-event record."""
    return [getattr(r, "azure.ai.agentserver.invocations_ws.session_id") for r in _records_with_ws_extras(records)]


# ---------------------------------------------------------------------------
# Session ID is a server-generated UUID
# ---------------------------------------------------------------------------

def test_ws_session_id_is_uuid(caplog):
    """The per-connection session ID is a valid UUID string."""
    app = _make_echo_ws_app()
    client = TestClient(app)
    with caplog.at_level(logging.INFO, logger="azure.ai.agentserver"):
        with client.websocket_connect("/invocations_ws") as ws:
            ws.send_text("hi")
            ws.receive_text()

    session_ids = _session_ids_from_records(caplog.records)
    assert session_ids
    # Each must parse as a UUID — the WS endpoint generates one server-side.
    parsed = uuid.UUID(session_ids[-1])
    assert str(parsed) == session_ids[-1]


def test_ws_session_id_is_unique_per_connection(caplog):
    """Each WS connection gets its own session ID (parity with test_invoke_unique_invocation_ids)."""
    app = _make_echo_ws_app()
    client = TestClient(app)

    with caplog.at_level(logging.INFO, logger="azure.ai.agentserver"):
        for _ in range(5):
            with client.websocket_connect("/invocations_ws") as ws:
                ws.send_text("ping")
                ws.receive_text()

    session_ids = _session_ids_from_records(caplog.records)
    # Uniqueness is the meaningful invariant — implies len == 5 too.
    assert len(set(session_ids)) == 5


def test_ws_session_id_ignores_query_param(caplog):
    """Unlike HTTP, the WS endpoint always generates its own session ID."""
    app = _make_echo_ws_app()
    client = TestClient(app)

    with caplog.at_level(logging.INFO, logger="azure.ai.agentserver"):
        with client.websocket_connect(
            "/invocations_ws?agent_session_id=my-custom-session",
        ) as ws:
            ws.send_text("x")
            ws.receive_text()

    session_ids = _session_ids_from_records(caplog.records)
    assert session_ids
    # The client's value MUST NOT leak into the session ID — the WS spec
    # generates a fresh server-side UUID per connection.
    assert session_ids[-1] != "my-custom-session"
    uuid.UUID(session_ids[-1])


def test_ws_session_id_uses_foundry_env_var(caplog, monkeypatch):
    """When ``FOUNDRY_AGENT_SESSION_ID`` is set, every WS session reports it.

    Parity with HTTP ``POST /invocations``: the platform-injected session
    ID must propagate to both transports so cross-transport correlation
    works on the same container.
    """
    monkeypatch.setenv("FOUNDRY_AGENT_SESSION_ID", "platform-session-abc")
    app = _make_echo_ws_app()
    client = TestClient(app)

    with caplog.at_level(logging.INFO, logger="azure.ai.agentserver"):
        for _ in range(3):
            with client.websocket_connect("/invocations_ws") as ws:
                ws.send_text("ping")
                ws.receive_text()

    session_ids = _session_ids_from_records(caplog.records)
    assert session_ids == ["platform-session-abc"] * 3


import pytest


@pytest.mark.parametrize(
    "headers",
    [
        {"x-agent-session-id": "cust-public-01"},
        {"baggage": "azure.ai.agentserver.session_id=cust-public-01"},
        {
            "x-agent-session-id": "cust-public-01",
            "baggage": "azure.ai.agentserver.session_id=other-value-01",
        },
    ],
)
def test_i3_ws_uses_public_session_for_telemetry_and_keeps_handler_context_native(caplog, monkeypatch, headers):
    """I3: invocations_ws reports public session in close-event attribute and handler
    spans while keeping FoundryAgentRequestContext.session_id native and ignoring query."""
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import SimpleSpanProcessor
    from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
    from starlette.websockets import WebSocket
    from azure.ai.agentserver.core import get_request_context
    from azure.ai.agentserver.core._tracing import _FoundryEnrichmentSpanProcessor
    from azure.ai.agentserver.invocations import InvocationAgentServerHost

    monkeypatch.setenv("FOUNDRY_AGENT_SESSION_ID", "wp-native-01")
    exporter = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(_FoundryEnrichmentSpanProcessor())
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    tracer = provider.get_tracer("test.ws.public_session")

    observed_ctx: list[str | None] = []
    app = InvocationAgentServerHost(configure_observability=None)

    @app.ws_handler
    async def ws_echo(websocket: WebSocket) -> None:
        observed_ctx.append(get_request_context().session_id)
        with tracer.start_as_current_span("ws-handler-work"):
            msg = await websocket.receive_text()
            await websocket.send_text(msg)

    client = TestClient(app)
    with caplog.at_level(logging.INFO, logger="azure.ai.agentserver"):
        with client.websocket_connect("/invocations_ws?agent_session_id=ignored-q", headers=headers) as ws:
            ws.send_text("hello")
            assert ws.receive_text() == "hello"

    assert observed_ctx == ["wp-native-01"]
    assert _session_ids_from_records(caplog.records) == ["cust-public-01"]
    spans = [s for s in exporter.get_finished_spans() if s.name == "ws-handler-work"]
    assert len(spans) == 1
    assert dict(spans[0].attributes or {})["microsoft.session.id"] == "cust-public-01"


@pytest.mark.asyncio
async def test_i3_ws_accept_failure_logs_public_session(caplog, monkeypatch):
    """I3: accept-failure close event and error log use the public session."""
    from starlette.websockets import WebSocket
    from azure.ai.agentserver.invocations import InvocationAgentServerHost

    monkeypatch.setenv("FOUNDRY_AGENT_SESSION_ID", "wp-native-01")
    app = InvocationAgentServerHost(configure_observability=None)

    @app.ws_handler
    async def ws_echo(websocket: WebSocket) -> None:
        return None

    async def receive():
        return {"type": "websocket.connect"}

    async def failing_send(message):
        if message["type"] == "websocket.accept":
            raise RuntimeError("accept-boom")

    scope = {
        "type": "websocket",
        "asgi": {"version": "3.0"},
        "scheme": "ws",
        "path": "/invocations_ws",
        "raw_path": b"/invocations_ws",
        "query_string": b"",
        "headers": [(b"x-agent-session-id", b"cust-public-01")],
        "subprotocols": [],
    }
    with caplog.at_level(logging.INFO, logger="azure.ai.agentserver"):
        await app(scope, receive, failing_send)

    assert _session_ids_from_records(caplog.records) == ["cust-public-01"]
    err_recs = [r for r in caplog.records if "WebSocket accept failed" in r.getMessage()]
    assert err_recs and "cust-public-01" in err_recs[0].getMessage()
