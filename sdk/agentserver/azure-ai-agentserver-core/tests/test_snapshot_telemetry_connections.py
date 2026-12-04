# ---------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# ---------------------------------------------------------
"""Telemetry exporter connections across memory snapshot capture and restore.

A local ingestion server stands in for Application Insights. Calling
``restore()`` on it models a restored snapshot: connections opened earlier are
unknown to the peer, so the next request on one of them gets a TCP reset.
"""

import gzip
import json
import os
import socket
import struct
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Iterator
from unittest import mock

import httpx
import pytest
import requests
from opentelemetry._logs import LogRecord
from opentelemetry.sdk._logs import LoggerProvider
from opentelemetry.sdk._logs.export import BatchLogRecordProcessor
from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.metrics.export import PeriodicExportingMetricReader
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor

from azure.ai.agentserver.core import AgentServerHost
from azure.ai.agentserver.core import _tracing

monitor_exporter = pytest.importorskip("azure.monitor.opentelemetry.exporter")

# pylint: disable=redefined-outer-name

_EXPORTER_LOGGER = "azure.monitor.opentelemetry.exporter"
_AFTER_RESTORE = {"session_context": {"session_id": "session-1", "restore_id": "restore-1"}}


class _FakeIngestion:
    """Minimal ``/v2.1/track`` endpoint whose ``restore()`` invalidates existing connections."""

    def __init__(self) -> None:
        self.epoch = 0
        self.messages: list[str] = []
        self.resets = 0
        self.connection_headers: list[str] = []
        self._lock = threading.Lock()
        ingestion = self

        class _Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def setup(self) -> None:
                super().setup()
                self.connection_epoch = ingestion.epoch

            def log_message(self, format: str, *args: Any) -> None:  # pylint: disable=redefined-builtin
                pass

            def do_POST(self) -> None:  # pylint: disable=invalid-name
                if self.connection_epoch != ingestion.epoch:
                    with ingestion._lock:  # pylint: disable=protected-access
                        ingestion.resets += 1
                    self.connection.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("ii", 1, 0))
                    self.close_connection = True
                    self.connection.close()
                    return
                body = self.rfile.read(int(self.headers.get("Content-Length", "0")))
                if self.headers.get("Content-Encoding") == "gzip":
                    body = gzip.decompress(body)
                items = json.loads(body) if body else []
                with ingestion._lock:  # pylint: disable=protected-access
                    ingestion.connection_headers.append(self.headers.get("Connection", ""))
                    for item in items:
                        base_data = (item.get("data") or {}).get("baseData") or {}
                        if "message" in base_data:
                            ingestion.messages.append(base_data["message"])
                payload = json.dumps({"itemsReceived": len(items), "itemsAccepted": len(items), "errors": []}).encode()
                self.send_response(200)
                if self.headers.get("Connection", "").lower() == "close":
                    self.send_header("Connection", "close")
                    self.close_connection = True
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

        self._server = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
        self._server.daemon_threads = True
        self.connection_string = (
            "InstrumentationKey=00000000-0000-0000-0000-000000000000;"
            f"IngestionEndpoint=http://127.0.0.1:{self._server.server_address[1]}/"
        )
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)
        self._thread.start()

    def restore(self) -> None:
        self.epoch += 1

    def close(self) -> None:
        self._server.shutdown()
        self._server.server_close()


class _Telemetry:
    """Trace, log and metric providers exporting to Azure Monitor, patched in as the globals."""

    def __init__(self, connection_string: str, storage: Path) -> None:
        options = {"connection_string": connection_string, "storage_directory": str(storage)}
        self.log_exporter = monitor_exporter.AzureMonitorLogExporter(**options)
        self.tracer_provider = TracerProvider()
        self.tracer_provider.add_span_processor(
            BatchSpanProcessor(monitor_exporter.AzureMonitorTraceExporter(**options))
        )
        self.logger_provider = LoggerProvider()
        self.logger_provider.add_log_record_processor(BatchLogRecordProcessor(self.log_exporter))
        self.meter_provider = MeterProvider(
            metric_readers=[
                PeriodicExportingMetricReader(
                    monitor_exporter.AzureMonitorMetricExporter(**options), export_interval_millis=3_600_000
                )
            ]
        )
        self.storage = storage

    def log(self, message: str) -> None:
        self.logger_provider.get_logger("test").emit(LogRecord(body=message))
        assert self.logger_provider.force_flush(10_000)

    def export_all_signals(self) -> None:
        self.tracer_provider.get_tracer("test").start_span("span").end()
        self.meter_provider.get_meter("test").create_counter("counter").add(1)
        assert self.tracer_provider.force_flush(10_000)
        assert self.meter_provider.force_flush(10_000)
        self.log("all-signals")

    @property
    def log_session(self) -> requests.Session:
        return self.log_exporter.client._client._pipeline._transport.session  # pylint: disable=protected-access

    def stored_files(self) -> list[Path]:
        return [path for path in self.storage.rglob("*") if path.is_file()]

    def shutdown(self) -> None:
        self.tracer_provider.shutdown()
        self.logger_provider.shutdown()
        self.meter_provider.shutdown()


def _pooled_connections(session: requests.Session) -> int:
    """Count idle pooled connections that still hold an open socket."""
    adapters = {id(adapter): adapter for adapter in session.adapters.values()}
    return sum(
        1
        for adapter in adapters.values()
        for pool in adapter.poolmanager.pools._container.values()  # pylint: disable=protected-access
        for connection in list(pool.pool.queue if pool.pool is not None else ())
        if connection is not None and connection.sock is not None
    )


@pytest.fixture(autouse=True)
def restore_process_environment() -> Iterator[None]:
    captured_environment = dict(os.environ)
    yield
    os.environ.clear()
    os.environ.update(captured_environment)


@pytest.fixture()
def ingestion() -> Iterator[_FakeIngestion]:
    server = _FakeIngestion()
    yield server
    server.close()


@pytest.fixture()
def telemetry(ingestion: _FakeIngestion, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[_Telemetry]:
    for name in (
        "APPLICATIONINSIGHTS_STATSBEAT_DISABLED_ALL",
        "APPLICATIONINSIGHTS_SDKSTATS_DISABLED",
        "APPLICATIONINSIGHTS_CONTROLPLANE_DISABLED",
    ):
        monkeypatch.setenv(name, "true")
    providers = _Telemetry(ingestion.connection_string, tmp_path / "storage")
    with mock.patch.object(_tracing.trace, "get_tracer_provider", return_value=providers.tracer_provider), mock.patch(
        "opentelemetry._logs.get_logger_provider", return_value=providers.logger_provider
    ), mock.patch("opentelemetry.metrics.get_meter_provider", return_value=providers.meter_provider):
        yield providers
    providers.shutdown()


@pytest.fixture()
def lifecycle_client() -> httpx.AsyncClient:
    return httpx.AsyncClient(
        transport=httpx.ASGITransport(app=AgentServerHost(configure_observability=None)),
        base_url="http://testserver",
    )


def _retry_warnings(caplog: pytest.LogCaptureFixture) -> list[str]:
    return [
        r.getMessage() for r in caplog.records if r.name.startswith(_EXPORTER_LOGGER) and "Retrying" in r.getMessage()
    ]


def test_fake_ingestion_reproduces_stale_socket_failure(
    ingestion: _FakeIngestion, telemetry: _Telemetry, caplog: pytest.LogCaptureFixture
) -> None:
    telemetry.log("before-snapshot")
    ingestion.restore()

    telemetry.log("after-restore")

    assert ingestion.resets == 1
    assert "after-restore" not in ingestion.messages
    assert _retry_warnings(caplog)
    assert telemetry.stored_files()


@pytest.mark.asyncio
async def test_restore_exports_on_new_connection_without_local_storage(
    ingestion: _FakeIngestion,
    telemetry: _Telemetry,
    lifecycle_client: httpx.AsyncClient,
    caplog: pytest.LogCaptureFixture,
) -> None:
    telemetry.log("before-snapshot")
    assert _pooled_connections(telemetry.log_session) == 1

    assert (await lifecycle_client.post("/_agent/before-snapshot", json={})).status_code == 200
    ingestion.restore()
    assert (await lifecycle_client.post("/_agent/after-restore", json=_AFTER_RESTORE)).status_code == 200

    assert _pooled_connections(telemetry.log_session) == 0
    telemetry.log("after-restore")

    assert ingestion.messages == ["before-snapshot", "after-restore"]
    assert ingestion.resets == 0
    assert not _retry_warnings(caplog)
    assert not telemetry.stored_files()
    assert telemetry.log_session.headers["Connection"] == "keep-alive"


@pytest.mark.asyncio
async def test_exports_during_capture_window_leave_no_pooled_socket(
    ingestion: _FakeIngestion,
    telemetry: _Telemetry,
    lifecycle_client: httpx.AsyncClient,
    caplog: pytest.LogCaptureFixture,
) -> None:
    telemetry.log("before-snapshot")
    assert (await lifecycle_client.post("/_agent/before-snapshot", json={})).status_code == 200

    telemetry.log("capture-window")
    assert ingestion.connection_headers[-1] == "close"
    assert _pooled_connections(telemetry.log_session) == 0

    ingestion.restore()
    # The batch thread may export captured records before the after-restore request arrives.
    telemetry.log("thawed")
    assert (await lifecycle_client.post("/_agent/after-restore", json=_AFTER_RESTORE)).status_code == 200
    telemetry.log("after-restore")

    assert ingestion.messages == ["before-snapshot", "capture-window", "thawed", "after-restore"]
    assert ingestion.resets == 0
    assert not _retry_warnings(caplog)
    assert not telemetry.stored_files()
    assert ingestion.connection_headers[-1] == "keep-alive"


@pytest.mark.asyncio
async def test_capture_window_covers_exporter_that_has_not_exported_yet(
    ingestion: _FakeIngestion,
    telemetry: _Telemetry,
    lifecycle_client: httpx.AsyncClient,
    caplog: pytest.LogCaptureFixture,
) -> None:
    assert (await lifecycle_client.post("/_agent/before-snapshot", json={})).status_code == 200

    telemetry.log("first-export-in-capture-window")
    assert ingestion.connection_headers == ["close"]
    assert _pooled_connections(telemetry.log_session) == 0

    ingestion.restore()
    telemetry.log("thawed")

    assert ingestion.messages == ["first-export-in-capture-window", "thawed"]
    assert ingestion.resets == 0
    assert not _retry_warnings(caplog)
    assert not telemetry.stored_files()


@pytest.mark.asyncio
async def test_accepted_restore_reenables_keep_alive(
    ingestion: _FakeIngestion, telemetry: _Telemetry, lifecycle_client: httpx.AsyncClient
) -> None:
    assert (await lifecycle_client.post("/_agent/before-snapshot", json={})).status_code == 200
    assert telemetry.log_session.headers["Connection"] == "close"

    assert (await lifecycle_client.post("/_agent/after-restore", json=_AFTER_RESTORE)).status_code == 200
    telemetry.log("after-restore")

    assert telemetry.log_session.headers["Connection"] == "keep-alive"
    assert ingestion.connection_headers == ["keep-alive"]


@pytest.mark.asyncio
async def test_retried_completed_restore_after_new_before_snapshot_keeps_connection_close(
    ingestion: _FakeIngestion, telemetry: _Telemetry, lifecycle_client: httpx.AsyncClient
) -> None:
    assert (await lifecycle_client.post("/_agent/before-snapshot", json={})).status_code == 200
    assert (await lifecycle_client.post("/_agent/after-restore", json=_AFTER_RESTORE)).status_code == 200
    assert (await lifecycle_client.post("/_agent/before-snapshot", json={})).status_code == 200

    # A delayed retry of the completed restore must not re-enable keep-alive for the next capture.
    assert (await lifecycle_client.post("/_agent/after-restore", json=_AFTER_RESTORE)).status_code == 200
    telemetry.log("capture-window")

    assert telemetry.log_session.headers["Connection"] == "close"
    assert ingestion.connection_headers == ["close"]
    assert _pooled_connections(telemetry.log_session) == 0


@pytest.mark.asyncio
async def test_rejected_restore_leaves_connection_header_unchanged(
    ingestion: _FakeIngestion, telemetry: _Telemetry, lifecycle_client: httpx.AsyncClient
) -> None:
    assert (await lifecycle_client.post("/_agent/before-snapshot", json={})).status_code == 200
    assert (await lifecycle_client.post("/_agent/after-restore", json=_AFTER_RESTORE)).status_code == 200
    assert (await lifecycle_client.post("/_agent/before-snapshot", json={})).status_code == 200

    other_session = {"session_context": {"session_id": "session-2", "restore_id": "restore-2"}}
    response = await lifecycle_client.post("/_agent/after-restore", json=other_session)
    telemetry.log("capture-window")

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "session_mismatch"
    assert telemetry.log_session.headers["Connection"] == "close"
    assert ingestion.connection_headers == ["close"]


def test_reset_without_keep_alive_mode_clears_pools_and_keeps_header(
    ingestion: _FakeIngestion, telemetry: _Telemetry
) -> None:
    telemetry.log("keep-alive")
    assert _pooled_connections(telemetry.log_session) == 1

    assert _tracing.reset_telemetry_connections(keep_alive=None) == 1
    assert _pooled_connections(telemetry.log_session) == 0
    assert telemetry.log_session.headers["Connection"] == "keep-alive"

    _tracing.reset_telemetry_connections(keep_alive=False)
    telemetry.log("close")
    assert _tracing.reset_telemetry_connections(keep_alive=None) == 3
    telemetry.log("still-close")

    assert telemetry.log_session.headers["Connection"] == "close"
    assert ingestion.connection_headers == ["keep-alive", "close", "close"]


def test_reset_clears_every_azure_monitor_exporter_session(telemetry: _Telemetry) -> None:
    telemetry.export_all_signals()

    assert _tracing.reset_telemetry_connections() == 3
    assert _pooled_connections(telemetry.log_session) == 0


def test_reset_is_noop_without_exporters() -> None:
    with mock.patch.object(_tracing.trace, "get_tracer_provider", return_value=object()), mock.patch(
        "opentelemetry._logs.get_logger_provider", return_value=object()
    ), mock.patch("opentelemetry.metrics.get_meter_provider", return_value=object()):
        assert _tracing.reset_telemetry_connections() == 0
        assert _tracing.reset_telemetry_connections(keep_alive=False) == 0


def test_reset_never_raises_and_continues_after_session_failure() -> None:
    failing = mock.Mock(spec=requests.Session, headers={})
    failing.close.side_effect = RuntimeError("boom")
    healthy = requests.Session()
    exporters = [
        SimpleNamespace(_session=failing),
        SimpleNamespace(_session=healthy),
        SimpleNamespace(_session=healthy),
    ]

    with mock.patch.object(_tracing, "_iter_global_exporters", return_value=iter(exporters)):
        assert _tracing.reset_telemetry_connections(keep_alive=False) == 1
    assert healthy.headers["Connection"] == "close"

    with mock.patch.object(_tracing.trace, "get_tracer_provider", side_effect=RuntimeError("boom")):
        assert _tracing.reset_telemetry_connections() == 0


@pytest.mark.asyncio
async def test_lifecycle_endpoints_succeed_when_reset_is_unavailable(lifecycle_client: httpx.AsyncClient) -> None:
    with mock.patch.object(_tracing.trace, "get_tracer_provider", side_effect=RuntimeError("boom")):
        assert (await lifecycle_client.post("/_agent/before-snapshot", json={})).status_code == 200
        assert (await lifecycle_client.post("/_agent/after-restore", json=_AFTER_RESTORE)).status_code == 200
