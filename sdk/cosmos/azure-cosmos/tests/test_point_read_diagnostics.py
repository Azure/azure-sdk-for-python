# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.

import asyncio
from concurrent.futures import Future
import logging
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest

from azure.cosmos._backend.point_read import PointReadClient
from azure.cosmos.aio._container import ContainerProxy as AsyncContainerProxy
from azure.cosmos.container import ContainerProxy
from azure.cosmos.exceptions import CosmosClientTimeoutError, CosmosHttpResponseError, CosmosResourceNotFoundError

pytestmark = pytest.mark.cosmosEmulator


_SUCCESS = (200, 0, {}, b'{"id":"private-item"}', "diagnostics text")
_MISSING = (404, 1002, {}, b'{"message":"private-service-message"}', "diagnostics text")


@pytest.fixture(params=[False, True], ids=["sync", "async"])
def read(request):
    def run(outcome, *, defaults=None, **options):
        client = PointReadClient(defaults or {})
        connection = SimpleNamespace(default_headers={}, session=None, _container_properties_cache={},
                                     point_read_client=client)
        proxy = SimpleNamespace(container_link="dbs/db1/colls/coll1", client_connection=connection)
        future = Future()
        future.set_result(1)
        call = AsyncMock() if request.param else Mock()
        if isinstance(outcome, Exception):
            call.side_effect = outcome
        else:
            call.return_value = outcome
        binding = SimpleNamespace(read_item=call, read_item_async=call, _DriverResponseError=_ResponseError,
                                  _DriverTransportError=ConnectionError)
        client._acquire = lambda *_: (binding, future)
        if request.param:
            result = asyncio.run(AsyncContainerProxy.read_item(proxy, "private-item", "private-key", **options))
        else:
            result = ContainerProxy.read_item(proxy, "private-item", "private-key", **options)
        return result, call.call_args.kwargs

    return run


class _ResponseError(Exception):
    pass


def test_read_item_diagnostics_logging(read, caplog):
    logger = logging.getLogger("test.read.override")
    caplog.set_level(logging.DEBUG)
    defaults = {"logger": logging.getLogger("test.read.client"), "logging_enable": True}
    item, options = read(_SUCCESS, defaults=defaults, logger=logger)
    assert item["id"] == "private-item"
    assert item.get_response_headers()["x-ms-cosmos-sdk-diagnostics"] == "diagnostics text"
    assert "include_attempts" not in options
    with pytest.raises(CosmosResourceNotFoundError):
        read(_ResponseError(_MISSING), defaults={**defaults, "enable_diagnostics_logging": True}, logger=logger)
    read(_SUCCESS, defaults=defaults, logging_enable=False)
    records = [r for r in caplog.records if hasattr(r, "diagnostics")]
    assert [(r.name, r.levelno, r.status_code, r.sub_status_code, r.operation_type) for r in records] == [
        (logger.name, logging.DEBUG, 200, 0, "read_item"), (logger.name, logging.INFO, 404, 1002, "read_item")
    ]
    assert all(r.diagnostics == "diagnostics text" and "private" not in r.getMessage() for r in records)


def test_timeout_inner_exception(read):
    _, options = read(_SUCCESS, timeout=1)
    assert 0 < options["timeout_seconds"] <= 1
    timeout_error = TimeoutError("deadline expired")
    with pytest.raises(CosmosClientTimeoutError) as ordinary:
        read(timeout_error, timeout=1)
    assert ordinary.value.inner_exception is timeout_error
    timeout_error._cosmos_timeout_throttle_status = (429, 3200)
    with pytest.raises(CosmosClientTimeoutError) as throttled:
        read(timeout_error, timeout=1)
    assert throttled.value.__cause__ is timeout_error
    cause = throttled.value.inner_exception
    assert isinstance(cause, CosmosHttpResponseError)
    assert (cause.status_code, cause.sub_status, cause.response) == (429, 3200, None)
    timeout_error._cosmos_timeout_throttle_status = (429, False)
    with pytest.raises(RuntimeError, match="invalid throttling information"):
        read(timeout_error, timeout=1)
    timeout_error._cosmos_credential_error = True
    with pytest.raises(TimeoutError) as credential:
        read(timeout_error, timeout=1)
    assert credential.value is timeout_error


def test_read_item_attempt_spans(read, monkeypatch, request):
    trace = pytest.importorskip("opentelemetry.trace")
    sdk = pytest.importorskip("opentelemetry.sdk.trace")
    instrumentation = pytest.importorskip("azure.core.instrumentation")
    from opentelemetry.sdk.trace.export import SimpleSpanProcessor
    from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

    provider = sdk.TracerProvider()
    exporter = InMemorySpanExporter()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    monkeypatch.setattr(trace, "get_tracer_provider", lambda: provider)
    instrumentation._get_tracer_cached.cache_clear()
    request.addfinalizer(instrumentation._get_tracer_cached.cache_clear)
    request.addfinalizer(provider.shutdown)
    payload = {
        "schema_version": 2, "request_count": 3, "retained_request_count": 2, "complete": False,
        "incomplete_reasons": ["metadata_diagnostics_unavailable"], "status_code": 200,
        "attempts": [{"start_ns": 10, "end_ns": 20, "failed": True, "driver_status_code": 429,
                      "request_charge": 0.1, "execution_context": "hedging", "region": "westus"},
                     {"start_ns": 20, "end_ns": None}],
    }
    kwargs = {"tracing_options": {"enabled": True, "attributes": {"custom": "value"}}}
    _, options = read((_SUCCESS, payload), **kwargs)
    assert options["include_attempts"] is True
    attempt, operation = exporter.get_finished_spans()
    assert attempt.name == "cosmosdb.request" and attempt.parent == operation.context
    assert attempt.kind == trace.SpanKind.CLIENT and attempt.status.status_code == trace.StatusCode.ERROR
    assert (attempt.start_time, attempt.end_time) == (10, 20)
    assert attempt.attributes["custom"] == "value" and attempt.attributes["db.response.status_code"] == "429"
    assert operation.attributes["db.namespace"] == "db1" and operation.attributes["db.collection.name"] == "coll1"
    assert operation.attributes["azure.cosmosdb.operation.diagnostics_complete"] is False
    assert "azure.cosmosdb.operation.request_count" not in operation.attributes
    exporter.clear()
    exc = _ResponseError(_MISSING)
    exc._cosmos_attempt_payload = payload
    with pytest.raises(CosmosResourceNotFoundError):
        read(exc, **kwargs)
    attempt, operation = exporter.get_finished_spans()
    assert attempt.parent == operation.context
    item, _ = read((_SUCCESS, {"schema_version": 99}), **kwargs)
    assert item["id"] == "private-item"
    exporter.clear()
    with trace.get_tracer("test").start_as_current_span("application"):
        _, options = read(_SUCCESS, tracing_options={"enabled": False})
        assert "include_attempts" not in options
    assert [s.name for s in exporter.get_finished_spans()] == ["application"]
