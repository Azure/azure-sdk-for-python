# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for
# license information.
# -------------------------------------------------------------------------
"""Exercise public telemetry offline with real tracing and controlled binding results."""

import asyncio
import builtins
from copy import deepcopy
from dataclasses import FrozenInstanceError, replace
from contextlib import contextmanager
from contextvars import copy_context
from concurrent.futures import ThreadPoolExecutor
import json
import logging
import re
import sys
import time
from types import SimpleNamespace
from threading import Barrier
from unittest.mock import AsyncMock, Mock

import pytest
from common.async_test_helpers import run_async
from common.telemetry_payload import expected_attempt_attributes, fill_payload_defaults
from common.typed_requests import wire_headers

pytest.importorskip("opentelemetry.sdk.trace")
# Optional dependency checks must run before the tracing imports.
# pylint: disable=wrong-import-position
from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from opentelemetry.sdk.trace.sampling import ALWAYS_OFF
from azure.core import instrumentation
from azure.core.exceptions import ClientAuthenticationError, ServiceResponseError
from azure.core.settings import settings
from azure.core.tracing.decorator_async import distributed_trace_async
from azure.core.tracing.decorator import distributed_trace
from azure.cosmos._backend.binding_adapter import BindingAdapter
from azure.cosmos._backend import binding_adapter as sync_binding_adapter
from azure.cosmos._backend.errors import BindingProtocolError
from azure.cosmos._helpers._client_context import CosmosClientContext
from azure.cosmos.aio._container import ContainerProxy
from azure.cosmos.container import ContainerProxy as SyncContainerProxy
from azure.cosmos.database import DatabaseProxy as SyncDatabaseProxy
from azure.cosmos.cosmos_client import CosmosClient as SyncCosmosClient
from azure.cosmos.aio._cosmos_client import CosmosClient as AsyncCosmosClient
from azure.cosmos.aio._database import DatabaseProxy
from azure.cosmos.aio._backend import binding_adapter
from azure.cosmos import _telemetry as telemetry
from azure.cosmos import PartitionKey
from azure.cosmos import _operation_deadline
from azure.cosmos._helpers import _item_prep, _request_database
from azure.cosmos.exceptions import (
    CosmosAccessConditionFailedError,
    CosmosClientTimeoutError,
    CosmosHttpResponseError,
    CosmosResourceExistsError,
    CosmosResourceNotFoundError,
)

# pylint: enable=wrong-import-position

ORDER = {"id": "order-17", "customerId": "customer-17", "total": 125.5}
DATABASE_PROPERTIES = {"id": "sales", "_rid": "database-rid", "nested": {"value": 17}}
CONTAINER_PROPERTIES = {
    "id": "orders",
    "_rid": "container-rid",
    "partitionKey": {"paths": ["/customerId"], "kind": "Hash"},
    "indexingPolicy": {"indexingMode": "consistent", "includedPaths": [{"path": "/*"}]},
}


class FakeTransportError(RuntimeError):
    pass


@pytest.fixture(name="recording", params=["native", "plugin"])
def recording_setup(request, monkeypatch):
    implementation = None
    if request.param == "plugin":
        implementation = pytest.importorskip("azure.core.tracing.ext.opentelemetry_span").OpenTelemetrySpan
    enabled, previous_implementation = (
        settings.tracing_enabled(),
        settings.tracing_implementation(),
    )
    provider = TracerProvider()
    exporter = InMemorySpanExporter()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    # Inject a provider without replacing OpenTelemetry's process-global provider.
    monkeypatch.setattr(trace, "get_tracer_provider", lambda: provider)
    instrumentation._get_tracer_cached.cache_clear()
    settings.tracing_enabled = True
    settings.tracing_implementation = implementation
    try:
        yield SimpleNamespace(provider=provider, exporter=exporter)
    finally:
        settings.tracing_enabled = enabled
        settings.tracing_implementation = previous_implementation
        instrumentation._get_tracer_cached.cache_clear()
        provider.shutdown()


@pytest.fixture(name="create")
def item_harness(recording, monkeypatch):  # pylint: disable=unused-argument
    backend = binding_adapter.AsyncBindingAdapter("https://example.documents.azure.com", master_key="unused")
    container = ContainerProxy(None, "dbs/sales", "orders", _client_context=CosmosClientContext(backend))
    harness = SimpleNamespace(
        backend=backend,
        container=container,
        calls=[],
        payloads=[],
        prepared_requests=[],
        operations=[],
        targets=[],
        transform=lambda result: result,
        error=None,
        gate=None,
        response_status=201,
        omit_body=False,
        driver_error=None,
        driver_error_type=FakeTransportError,
    )
    monkeypatch.setattr(backend, "_ensure_driver_handle", AsyncMock(return_value="test-driver"))
    monkeypatch.setattr(binding_adapter, "_DRIVER_TRANSPORT_ERROR", FakeTransportError)

    async def binding(driver_handle, prepared, *, timeout_seconds=None, include_attempts=False):
        assert driver_handle == "test-driver"
        assert prepared.container_link == (
            ""
            if prepared.op
            in (
                "create_container",
                "read_database",
                "create_database",
                "delete_database",
            )
            else "dbs/sales/colls/orders"
        )
        harness.calls.append((include_attempts, timeout_seconds, dict(prepared.headers)))
        harness.prepared_requests.append(prepared)
        harness.operations.append(prepared.op)
        harness.targets.append((prepared.item_id, prepared.item_self_link))
        start = time.time_ns()
        if harness.gate is not None:
            harness.gate.set()
            await asyncio.Future()
        await asyncio.sleep(0)
        if harness.error is not None:
            raise harness.error
        end = time.time_ns()
        payload = fill_payload_defaults({
            "schema_version": 2,
            "complete": True,
            "incomplete_reasons": [],
            "request_count": 5,
            "retained_request_count": 2,
            "error": None,
            "attempts": [
                {
                    "start_ns": start,
                    "end_ns": end,
                    "driver_status_code": 503,
                    "execution_context": "initial",
                },
                {
                    "start_ns": start,
                    "end_ns": end,
                    "driver_status_code": harness.response_status,
                    "execution_context": "operation_retry",
                },
            ],
        })
        harness.payloads.append(payload)
        if harness.response_status == 408:
            # This is a driver error without a service response, not an HTTP 408 response.
            harness.driver_error = harness.driver_error_type("driver failure")
            if include_attempts:
                _, payload = harness.transform((None, payload))
                if payload is not None:
                    harness.driver_error._cosmos_attempt_payload = payload
            raise harness.driver_error
        if harness.response_status == 201:
            body = (
                json.dumps(
                    {
                        **(DATABASE_PROPERTIES if prepared.op == "create_database" else CONTAINER_PROPERTIES),
                        **json.loads(prepared.body_bytes),
                    }
                ).encode()
                if prepared.op in ("create_container", "create_database")
                else prepared.body_bytes
            )
        elif harness.response_status == 200:
            body = (
                prepared.body_bytes
                if prepared.op in ("upsert_item", "replace_item")
                else json.dumps(CONTAINER_PROPERTIES if prepared.op == "read_container" else ORDER).encode()
            )
            if prepared.op == "replace_container":
                body = json.dumps({**CONTAINER_PROPERTIES, **json.loads(prepared.body_bytes)}).encode()
            elif prepared.op == "read_database":
                body = json.dumps(DATABASE_PROPERTIES).encode()
        elif harness.response_status in (204, 304):
            body = b""
        elif harness.response_status == 404:
            body = b'{"message":"not found"}'
        else:
            body = b'{"message":"conflict"}'
        if harness.omit_body and harness.response_status in (200, 201):
            body = b""
        response = (
            harness.response_status,
            0,
            {"x-ms-request-charge": "5.0"},
            body,
            "diagnostic-text",
        )
        return harness.transform((response, payload)) if include_attempts else response

    monkeypatch.setattr(
        binding_adapter,
        "_rust_module",
        SimpleNamespace(
            create_item_async=binding,
            read_item_async=binding,
            delete_item_async=binding,
            upsert_item_async=binding,
            replace_item_async=binding,
            patch_item_async=binding,
            read_container_async=binding,
            delete_container_async=binding,
            create_container_async=binding,
            replace_container_async=binding,
            read_database_async=binding,
            create_database_async=binding,
            delete_database_async=binding,
        ),
    )
    yield harness
    asyncio.run(backend.close())


def operation_spans(recording):
    return [span for span in recording.exporter.get_finished_spans() if span.name == "ContainerProxy.create_item"]


def attempt_spans(recording):
    return [span for span in recording.exporter.get_finished_spans() if span.name == "cosmosdb.request"]


@pytest.mark.parametrize(
    "operation",
    [
        "create_item",
        "read_item",
        "delete_item",
        "upsert_item",
        "replace_item",
        "patch_item",
    ],
)
@pytest.mark.usefixtures("recording")
def test_missing_adapter_does_not_create_telemetry_state_rust(operation):
    container = SimpleNamespace(_client_context=SimpleNamespace(adapter=None))
    assert telemetry._new_operation(container, operation, {}) is None
    assert telemetry._OPERATION.get() is None


def test_create_preserves_result_and_records_exact_sibling_attempts_rust(create, recording):
    hooks = []
    body = deepcopy(ORDER)

    async def run():
        with trace.get_tracer("customer").start_as_current_span("checkout") as checkout:
            result = await create.container.create_item(
                body,
                timeout=10,
                response_hook=lambda headers, item: hooks.append((headers, item)),
            )
            assert trace.get_current_span() is checkout
        return result, checkout

    result, checkout = asyncio.run(run())
    assert result == body == ORDER
    assert len(hooks) == 1
    assert hooks[0][1] == ORDER
    assert result.get_response_headers()["x-ms-cosmos-sdk-diagnostics"] == "diagnostic-text"
    assert create.calls[0][0] is True
    assert 0 < create.calls[0][1] <= 10
    assert not any("attempt" in key or "telemetry" in key for key in create.calls[0][2])
    (operation,) = operation_spans(recording)
    assert operation.parent.span_id == checkout.get_span_context().span_id
    assert operation.attributes["azure.cosmosdb.operation.request_count"] == 5
    assert operation.attributes["azure.cosmosdb.operation.retained_request_count"] == 2
    assert operation.status.status_code is trace.StatusCode.UNSET
    children = sorted(
        attempt_spans(recording),
        key=lambda span: span.attributes["db.response.status_code"],
        reverse=True,
    )
    assert len(children) == 2
    for child, row in zip(children, create.payloads[0]["attempts"]):
        assert child.parent.span_id == operation.context.span_id
        assert child.context.trace_id == operation.context.trace_id
        assert child.start_time == row["start_ns"]
        assert child.end_time == row["end_ns"]
        assert operation.start_time <= child.start_time <= child.end_time <= operation.end_time
        assert child.kind is trace.SpanKind.CLIENT
        assert dict(child.attributes) == expected_attempt_attributes(row, "create_item")
    assert telemetry._OPERATION.get() is None


def test_failed_operation_keeps_exception_class_error_type_rust(create, recording):
    # The operation span's error.type is the exception class, even without a driver status.
    create.response_status = 409
    create.transform = lambda result: (result[0], {**result[1], "status_code": None, "failed": True})
    with pytest.raises(CosmosResourceExistsError):
        asyncio.run(create.container.create_item(deepcopy(ORDER)))
    (operation,) = operation_spans(recording)
    assert operation.attributes["error.type"] == "azure.cosmos.exceptions.CosmosResourceExistsError"
    assert "db.response.status_code" not in operation.attributes


@pytest.mark.parametrize("mode", ["disabled", "global-disabled", "merged", "nested", "sampled-out"])
@pytest.mark.parametrize("response_status", [201, 409, 408])
def test_no_attempts_without_a_new_recording_operation_rust(create, recording, mode, response_status):
    create.response_status = response_status

    async def run():
        with trace.get_tracer("customer").start_as_current_span("checkout") as checkout:
            kwargs = {}
            if mode == "disabled":
                kwargs["tracing_options"] = {"enabled": False}
            elif mode == "global-disabled":
                settings.tracing_enabled = False
            elif mode == "merged":
                kwargs["merge_span"] = True
            elif mode == "sampled-out":
                recording.provider.sampler = ALWAYS_OFF

            async def call():
                if mode == "nested":

                    @distributed_trace_async
                    async def outer():
                        return await create.container.create_item(ORDER)

                    return await outer()
                return await create.container.create_item(ORDER, **kwargs)

            if response_status == 409:
                with pytest.raises(CosmosResourceExistsError, match="conflict") as error:
                    await call()
                assert error.value.headers["x-ms-request-charge"] == "5.0"
            elif response_status == 408:
                with pytest.raises(ServiceResponseError, match="driver failure") as error:
                    await call()
                assert error.value.__cause__ is create.driver_error
                assert not hasattr(create.driver_error, "_cosmos_attempt_payload")
            else:
                assert await call() == ORDER
            assert not any(key.startswith("azure.cosmosdb.") for key in checkout.attributes)

    asyncio.run(run())
    assert len(create.calls) == 1
    assert create.calls[0][0] is False
    assert not attempt_spans(recording)


@pytest.mark.parametrize(
    "defect",
    [
        "schema",
        "count",
        "rows",
        "start",
        "end",
        "backwards",
        "status",
        "reason",
        "charge",
        "failed",
        "operation-failed",
        "regions",
        "region-total",
        "binding-error",
        "conversion-error",
    ],
)
@pytest.mark.parametrize("response_status", [201, 409, 408])
def test_invalid_detail_reports_without_changing_the_write_rust(create, recording, caplog, defect, response_status):
    create.response_status = response_status

    def corrupt(result):
        response, payload = result
        if defect == "schema":
            payload["schema_version"] = True
        elif defect == "count":
            payload["request_count"] = 1
        elif defect == "rows":
            payload["attempts"] = "PRIVATE"
        elif defect == "start":
            payload["attempts"][0]["start_ns"] = -1
        elif defect == "end":
            payload["attempts"][0]["end_ns"] = 1 << 64
        elif defect == "backwards":
            payload["attempts"][0]["end_ns"] = payload["attempts"][0]["start_ns"] - 1
        elif defect == "status":
            payload["attempts"][0]["driver_status_code"] = 65536
        elif defect == "reason":
            payload["attempts"][0]["execution_context"] = ""
        elif defect == "charge":
            payload["attempts"][0]["request_charge"] = -1.0
        elif defect == "failed":
            payload["attempts"][0]["failed"] = "yes"
        elif defect == "operation-failed":
            payload["failed"] = 1
        elif defect == "regions":
            payload["contacted_regions"] = "West US 2"
        elif defect == "region-total":
            payload.update(requested_regions=["West US 2", "East US"], requested_regions_total=1)
        elif defect == "binding-error":
            payload["error"] = "PRIVATE"
        else:
            payload = "PRIVATE"
        return response, payload

    create.transform = corrupt
    with caplog.at_level(logging.WARNING):
        if response_status == 409:
            with pytest.raises(CosmosResourceExistsError, match="conflict") as error:
                asyncio.run(create.container.create_item(ORDER))
            assert error.value.status_code == 409
            assert error.value.headers["x-ms-request-charge"] == "5.0"
            assert error.value.headers["x-ms-cosmos-sdk-diagnostics"] == "diagnostic-text"
        elif response_status == 408:
            with pytest.raises(ServiceResponseError, match="driver failure") as error:
                asyncio.run(create.container.create_item(ORDER))
            assert error.value.__cause__ is create.driver_error
            assert create.driver_error.args == ("driver failure",)
        else:
            assert asyncio.run(create.container.create_item(ORDER)) == ORDER
    assert len(create.calls) == 1
    assert not attempt_spans(recording)
    assert "could not read the request diagnostics" in caplog.text
    assert "PRIVATE" not in caplog.text


@pytest.mark.parametrize("shape", ["four", "five", "one", "three"])
def test_recoverable_envelope_preserves_the_response_rust(create, recording, caplog, shape):
    def reshape(result):
        response, payload = result
        return {
            "four": response[:4],
            "five": response,
            "one": (response,),
            "three": (response, payload, "PRIVATE"),
        }[shape]

    create.transform = reshape
    with caplog.at_level(logging.WARNING):
        result = asyncio.run(create.container.create_item(ORDER))
    assert result == ORDER
    assert len(create.calls) == 1
    assert not attempt_spans(recording)
    expected_warning = (
        "No diagnostics were available for this response. The response is unchanged."
        if shape in ("four", "five")
        else "The SDK could not read diagnostics for this response. The response is unchanged."
    )
    assert any(
        record.levelno == logging.WARNING and record.getMessage() == expected_warning
        for record in caplog.records
    )
    assert "PRIVATE" not in caplog.text


def test_missing_database_response_is_not_reported_as_success_rust(create):
    create.transform = lambda _: ("invalid", None)
    with pytest.raises(BindingProtocolError):
        asyncio.run(create.container.create_item(ORDER))
    assert len(create.calls) == 1


@pytest.mark.parametrize("response_status", [201, 408])
def test_incomplete_attempt_keeps_counts_without_inventing_end_time_rust(create, recording, caplog, response_status):
    create.response_status = response_status

    def incomplete(result):
        result[1]["attempts"][0]["end_ns"] = None
        return result

    create.transform = incomplete
    with caplog.at_level(logging.WARNING):
        if response_status == 408:
            with pytest.raises(ServiceResponseError, match="driver failure") as error:
                asyncio.run(create.container.create_item(ORDER))
            assert error.value.__cause__ is create.driver_error
        else:
            assert asyncio.run(create.container.create_item(ORDER)) == ORDER
    assert len(attempt_spans(recording)) == 1
    (operation,) = operation_spans(recording)
    assert operation.attributes["azure.cosmosdb.operation.request_count"] == 5
    assert operation.attributes["azure.cosmosdb.operation.retained_request_count"] == 2
    assert "without a completion time" in caplog.text


@pytest.mark.parametrize("failure", ["tracer", "start", "end", "attribute"])
@pytest.mark.parametrize("response_status", [201, 409, 408])
def test_instrumentation_exception_does_not_replace_write_result_rust(
    create, recording, monkeypatch, caplog, failure, response_status
):
    create.response_status = response_status
    original_get_tracer = trace.get_tracer

    def fail(*_args, **_kwargs):
        raise RuntimeError("PRIVATE")

    def get_tracer(instrumenting_module_name, *args, **kwargs):
        tracer = original_get_tracer(instrumenting_module_name, *args, **kwargs)
        if instrumenting_module_name != "azure.cosmos":
            return tracer
        if failure == "tracer":
            fail()
        if failure == "start":
            monkeypatch.setattr(tracer, "start_span", fail)
        elif failure == "end":
            original_start = tracer.start_span

            def start(*args, **kwargs):
                span = original_start(*args, **kwargs)
                monkeypatch.setattr(span, "end", fail)
                return span

            monkeypatch.setattr(tracer, "start_span", start)
        return tracer

    monkeypatch.setattr(trace, "get_tracer", get_tracer)
    if failure == "attribute":
        original_emit = telemetry.emit_attempts

        def emit(parent, payload, attributes=None, **kwargs):
            original_set = parent.set_attribute

            def set_attribute(name, value):
                if name.startswith("azure.cosmosdb."):
                    fail()
                return original_set(name, value)

            monkeypatch.setattr(parent, "set_attribute", set_attribute)
            original_emit(parent, payload, attributes, **kwargs)

        monkeypatch.setattr(telemetry, "emit_attempts", emit)
    with caplog.at_level(logging.WARNING):
        if response_status == 409:
            with pytest.raises(CosmosResourceExistsError, match="conflict") as error:
                asyncio.run(create.container.create_item(ORDER))
            assert error.value.status_code == 409
            assert error.value.headers["x-ms-request-charge"] == "5.0"
            assert error.value.headers["x-ms-cosmos-sdk-diagnostics"] == "diagnostic-text"
        elif response_status == 408:
            with pytest.raises(ServiceResponseError, match="driver failure") as error:
                asyncio.run(create.container.create_item(ORDER))
            assert error.value.__cause__ is create.driver_error
            assert create.driver_error.args == ("driver failure",)
        else:
            assert asyncio.run(create.container.create_item(ORDER)) == ORDER
    assert len(create.calls) == 1
    assert "could not emit all attempt spans" in caplog.text
    assert "PRIVATE" not in caplog.text
    expected_status = trace.StatusCode.UNSET if response_status == 201 else trace.StatusCode.ERROR
    assert operation_spans(recording)[0].status.status_code is expected_status


def test_response_hook_error_remains_the_public_failure_rust(create, recording):
    def hook(_headers, _item):
        raise ValueError("hook failed")

    with pytest.raises(ValueError, match="hook failed"):
        asyncio.run(create.container.create_item(ORDER, response_hook=hook))
    assert len(create.calls) == 1
    assert len(attempt_spans(recording)) == 2
    assert operation_spans(recording)[0].status.status_code is trace.StatusCode.ERROR


class PreservedCredentialError(RuntimeError):
    """A customer credential error that the binding preserved and marked, so it can carry attempt diagnostics."""

    def __init__(self, *args):
        super().__init__(*args)
        self._cosmos_credential_error = True


@pytest.mark.parametrize("has_diagnostics", [True, False])
@pytest.mark.parametrize(
    "response_status, exception_type",
    [
        (409, CosmosResourceExistsError),
        (408, ServiceResponseError),
        (408, ClientAuthenticationError),
        (408, ValueError),
        (408, PreservedCredentialError),
    ],
)
def test_failed_create_preserves_exception_and_diagnostics_rust(
    create, recording, has_diagnostics, response_status, exception_type
):
    create.response_status = response_status
    if exception_type in (ClientAuthenticationError, ValueError, PreservedCredentialError):
        create.driver_error_type = exception_type
    message = "conflict" if response_status == 409 else "driver failure"
    if not has_diagnostics:
        create.transform = lambda result: (result[0], None)

    async def run():
        with trace.get_tracer("customer").start_as_current_span("checkout") as checkout:
            with pytest.raises(exception_type, match=message) as error:
                await create.container.create_item(ORDER)
            assert trace.get_current_span() is checkout
        return error.value, checkout

    error, checkout = asyncio.run(run())
    if response_status == 409:
        assert error.status_code == 409
        assert error.headers["x-ms-request-charge"] == "5.0"
        assert error.headers["x-ms-cosmos-sdk-diagnostics"] == "diagnostic-text"
    else:
        if exception_type in (ClientAuthenticationError, ValueError, PreservedCredentialError):
            assert error is create.driver_error
        else:
            assert error.__cause__ is create.driver_error
        assert create.driver_error.args == ("driver failure",)
        assert str(error) == str(create.driver_error)
    assert len(create.calls) == 1
    assert create.calls[0][0] is True
    (operation,) = operation_spans(recording)
    assert operation.parent.span_id == checkout.get_span_context().span_id
    assert operation.status.status_code is trace.StatusCode.ERROR
    children = attempt_spans(recording)
    if has_diagnostics:
        assert operation.attributes["azure.cosmosdb.operation.request_count"] == 5
        assert operation.attributes["azure.cosmosdb.operation.retained_request_count"] == 2
        assert len(children) == 2
        for child, row in zip(children, create.payloads[0]["attempts"]):
            assert child.parent.span_id == operation.context.span_id
            assert child.context.trace_id == operation.context.trace_id
            assert child.start_time == row["start_ns"]
            assert child.end_time == row["end_ns"]
            assert operation.start_time <= child.start_time <= child.end_time <= operation.end_time
            assert child.kind is trace.SpanKind.CLIENT
            assert dict(child.attributes) == expected_attempt_attributes(row, "create_item")
    else:
        assert not children
    assert telemetry._OPERATION.get() is None


def test_unreadable_error_diagnostics_preserve_exception_rust(create, recording, caplog):
    class UnreadableDiagnostics(FakeTransportError):
        @property
        def _cosmos_attempt_payload(self):
            raise RuntimeError("PRIVATE")

    create.error = UnreadableDiagnostics("driver failure")
    with caplog.at_level(logging.WARNING), pytest.raises(ServiceResponseError, match="driver failure") as error:
        asyncio.run(create.container.create_item(ORDER))
    assert error.value.__cause__ is create.error
    assert len(create.calls) == 1
    assert not attempt_spans(recording)
    assert "could not read error diagnostics" in caplog.text
    assert "PRIVATE" not in caplog.text
    assert operation_spans(recording)[0].status.status_code is trace.StatusCode.ERROR
    assert telemetry._OPERATION.get() is None


def test_disabled_error_never_reads_private_diagnostics_rust(create, recording):
    class UnreadableDiagnostics(FakeTransportError):
        @property
        def _cosmos_attempt_payload(self):
            raise AssertionError("Ordinary create must not inspect tracing diagnostics")

    create.error = UnreadableDiagnostics("driver failure")
    with pytest.raises(ServiceResponseError, match="driver failure") as error:
        asyncio.run(create.container.create_item(ORDER, tracing_options={"enabled": False}))
    assert error.value.__cause__ is create.error
    assert create.calls[0][0] is False
    assert not attempt_spans(recording)


def failure_payload(reason, count):
    stamp = time.time_ns()
    return fill_payload_defaults({
        "schema_version": 2,
        "complete": False,
        "incomplete_reasons": [reason],
        "request_count": count,
        "retained_request_count": count,
        "error": None,
        "attempts": [
            {
                "start_ns": stamp + index,
                "end_ns": stamp + index + 1,
                "driver_status_code": 503,
                "execution_context": "initial",
            }
            for index in range(count)
        ],
    })


def converted_setup_error():
    """Mirror the adapter: a binding setup error becomes the cause of an azure-core error."""
    cause = FakeTransportError("driver setup failure")
    cause._cosmos_attempt_payload = failure_payload("setup_diagnostics_partial", 2)
    error = ServiceResponseError(message="driver setup failure")
    error.__cause__ = cause
    return error, cause


def assert_setup_diagnostics(diagnostics):
    assert diagnostics.request_count == 2
    assert not diagnostics.complete
    assert "setup_diagnostics_partial" in diagnostics.incomplete_reasons
    assert "missing_contribution" not in diagnostics.incomplete_reasons


def test_shared_driver_setup_failure_is_counted_once_rust(create, recording):
    error, cause = converted_setup_error()
    # Calls waiting for one driver setup receive the same error object.
    create.backend._ensure_driver_handle.side_effect = error
    seen = []
    create.container._client_context = replace(
        create.container._client_context,
        telemetry_handlers=(telemetry.CompletionHandler(seen.append, collect_attempts=True),),
    )

    async def save_two_orders():
        return await asyncio.gather(
            create.container.create_item(ORDER),
            create.container.create_item({**ORDER, "id": "order-18"}),
            return_exceptions=True,
        )

    assert asyncio.run(save_two_orders()) == [error, error]
    assert not create.calls
    assert len(seen) == 2 and all(completion.outcome == "error" for completion in seen)
    (owner,) = [completion for completion in seen if completion.diagnostics is not None]
    assert_setup_diagnostics(owner.diagnostics)
    assert len(attempt_spans(recording)) == 2
    assert not hasattr(cause, "_cosmos_attempt_payload")
    assert telemetry._OPERATION.get() is None


def test_sync_driver_setup_failure_keeps_setup_diagnostics_rust(sync_create, recording):
    error, _ = converted_setup_error()
    sync_create.backend._ensure_driver_handle.side_effect = error
    seen = []
    sync_create.container._client_context = replace(
        sync_create.container._client_context,
        telemetry_handlers=(telemetry.CompletionHandler(seen.append, collect_attempts=True),),
    )
    with pytest.raises(ServiceResponseError) as caught:
        sync_create.container.create_item(ORDER)
    assert caught.value is error
    assert not sync_create.calls
    (completion,) = seen
    assert_setup_diagnostics(completion.diagnostics)
    assert len(attempt_spans(recording)) == 2
    assert telemetry._OPERATION.get() is None


@pytest.mark.parametrize("enabled", [False, True])
@pytest.mark.parametrize("failure_kind", ["response", "transport"])
def test_async_client_entry_failure_records_setup_attempts_rust(recording, monkeypatch, enabled, failure_kind):
    settings.tracing_enabled = enabled
    logger = Mock(spec=logging.Logger)
    client = AsyncCosmosClient(
        "https://example.invalid", "ZmFrZQ==",  logger=logger, enable_diagnostics_logging=True
    )
    seen, failures = [], []
    client._client_context = replace(
        client._client_context, telemetry_handlers=(telemetry.CompletionHandler(seen.append),)
    )

    def fail_acquisition(*_args, **_kwargs):
        error = (
            binding_adapter._DRIVER_RESPONSE_ERROR((401, 0, {}, b'{"message":"setup failed"}', "setup summary"))
            if failure_kind == "response"
            else binding_adapter._DRIVER_TRANSPORT_ERROR("setup failed")
        )
        error._cosmos_attempt_payload = failure_payload("setup_diagnostics_partial", 2)
        failures.append(error)
        raise error

    acquire = Mock(side_effect=fail_acquisition)
    monkeypatch.setattr(binding_adapter._rust_module, "acquire_driver_handle", acquire)
    expected = CosmosHttpResponseError if failure_kind == "response" else ServiceResponseError

    async def enter():
        with trace.get_tracer("customer").start_as_current_span("startup") as parent:
            with pytest.raises(expected) as caught:
                async with client:
                    pytest.fail("Setup failure must prevent entry")
            assert trace.get_current_span() is parent
        return caught.value, parent

    try:
        error, parent = asyncio.run(enter())
        assert error.__cause__ is failures[0]
        if failure_kind == "response":
            assert error.status_code == 401
            assert error.headers["x-ms-cosmos-sdk-diagnostics"] == "setup summary"
        acquire.assert_called_once()
        assert logger.log.call_count == (1 if failure_kind == "response" else 0)
        assert client._adapter._closing
        assert len(seen) == 1
        completion = seen[0]
        assert completion.operation == "initialize" and completion.outcome == "error"
        spans = [s for s in recording.exporter.get_finished_spans() if s.name == "CosmosClient.__aenter__"]
        assert len(spans) == int(enabled)
        assert len(attempt_spans(recording)) == (2 if enabled else 0)
        if enabled:
            assert_setup_diagnostics(completion.diagnostics)
            (span,) = spans
            assert span.parent.span_id == parent.get_span_context().span_id
            assert span.status.status_code is trace.StatusCode.ERROR
            assert span.attributes["azure.cosmosdb.operation.diagnostics_complete"] is False
            assert span.attributes["azure.cosmosdb.operation.diagnostics_incomplete_reasons"] == (
                "setup_diagnostics_partial",
            )
            assert "azure.cosmosdb.operation.request_count" not in span.attributes
            assert all(child.parent.span_id == span.context.span_id for child in attempt_spans(recording))
        else:
            assert completion.diagnostics is None
        assert hasattr(failures[0], "_cosmos_attempt_payload") is not enabled
        assert telemetry._OPERATION.get() is None
    finally:
        asyncio.run(client.close())


@pytest.mark.parametrize("cancelled", [False, True])
def test_async_client_entry_without_failure_diagnostics_does_not_invent_attempts_rust(
    recording, monkeypatch, cancelled
):
    client = AsyncCosmosClient("https://example.invalid", "ZmFrZQ==")
    seen = []
    client._client_context = replace(
        client._client_context, telemetry_handlers=(telemetry.CompletionHandler(seen.append, collect_attempts=True),)
    )
    cancellation = asyncio.CancelledError()
    monkeypatch.setattr(
        client._adapter, "_ensure_driver_handle",
        AsyncMock(side_effect=cancellation) if cancelled else AsyncMock(return_value="unused-handle"),
    )

    async def enter():
        if cancelled:
            with pytest.raises(asyncio.CancelledError) as caught:
                await client.__aenter__()
            assert caught.value is cancellation
        else:
            assert await client.__aenter__() is client

    try:
        asyncio.run(enter())
        assert len(seen) == 1
        completion = seen[0]
        assert completion.operation == "initialize"
        assert completion.outcome == ("cancelled" if cancelled else "success")
        assert completion.diagnostics is None
        (span,) = [s for s in recording.exporter.get_finished_spans() if s.name == "CosmosClient.__aenter__"]
        assert "azure.cosmosdb.operation.request_count" not in span.attributes
        assert not attempt_spans(recording)
        assert telemetry._OPERATION.get() is None
    finally:
        asyncio.run(client.close())


@pytest.mark.parametrize("asynchronous", [True, False], ids=["async", "sync"])
def test_read_items_lookup_failure_keeps_lookup_diagnostics_rust(request, monkeypatch, recording, asynchronous):
    harness = request.getfixturevalue("create" if asynchronous else "sync_create")
    module = binding_adapter if asynchronous else sync_binding_adapter
    lookups = []

    def fail(container_link, timeout_seconds, include_attempts):
        lookups.append((container_link, include_attempts))
        error = FakeTransportError("lookup failure")
        if include_attempts:
            error._cosmos_attempt_payload = failure_payload("metadata_diagnostics_unavailable", 3)
        raise error

    def lookup(_driver_handle, container_link, *, timeout_seconds=None, include_attempts=False):
        fail(container_link, timeout_seconds, include_attempts)

    async def lookup_async(_driver_handle, container_link, *, timeout_seconds=None, include_attempts=False):
        fail(container_link, timeout_seconds, include_attempts)

    name, fake = ("get_container_metadata_async", lookup_async) if asynchronous else ("get_container_metadata", lookup)
    monkeypatch.setattr(module._rust_module, name, fake, raising=False)
    seen = []
    harness.container._client_context = replace(
        harness.container._client_context,
        telemetry_handlers=(telemetry.CompletionHandler(seen.append, collect_attempts=True),),
    )
    with pytest.raises(ServiceResponseError, match="lookup failure"):
        result = harness.container.read_items([("order-17", "customer-17")])
        if asynchronous:
            asyncio.run(result)
    assert lookups == [("dbs/sales/colls/orders", True)]
    assert not harness.calls
    (completion,) = seen
    assert completion.operation == "read_items" and completion.outcome == "error"
    assert completion.diagnostics.request_count == 3
    assert completion.diagnostics.incomplete_reasons == ("metadata_diagnostics_unavailable",)
    (operation,) = [span for span in recording.exporter.get_finished_spans() if span.name == "ContainerProxy.read_items"]
    spans = attempt_spans(recording)
    assert len(spans) == 3
    assert all(span.parent.span_id == operation.context.span_id for span in spans)
    assert telemetry._OPERATION.get() is None


class FakeItemFeedCursor:
    def __init__(self):
        self.has_more = True
        self.continuation_supported = True


TWO_ORDERS = [("order-17", "customer-17"), ("order-18", "customer-18")]


def page_payload(stamp, index, status):
    return fill_payload_defaults({
        "schema_version": 2,
        "complete": True,
        "incomplete_reasons": [],
        "request_count": 2,
        "retained_request_count": 2,
        "error": None,
        "attempts": [
            {
                "start_ns": stamp + 10 * index + attempt,
                "end_ns": stamp + 10 * index + attempt + 1,
                "driver_status_code": status,
                "execution_context": "initial",
            }
            for attempt in range(2)
        ],
    })


def fake_read_items_pages(request, monkeypatch, asynchronous, fail_page=None):
    """Serve each order as its own read_items page. The page at ``fail_page`` raises a driver error."""
    harness = request.getfixturevalue("create" if asynchronous else "sync_create")
    module = binding_adapter if asynchronous else sync_binding_adapter
    pages = [[{"id": item_id, "customer": key}] for item_id, key in TWO_ORDERS]
    fetches = []
    stamp = time.time_ns()

    def metadata(_driver_handle, _container_link, *, timeout_seconds=None, include_attempts=False):
        return "rid", ("/customer",), "Hash", None

    def fetch(_driver_handle, prepared, cursor, *, timeout_seconds=None, include_attempts=False):
        index = len(fetches)
        fetches.append((prepared.op, include_attempts))
        cursor.has_more = index + 1 < len(pages)
        if index == fail_page:
            error = FakeTransportError("page failure")
            if include_attempts:
                error._cosmos_attempt_payload = page_payload(stamp, index, 503)
            raise error
        response = (200, 0, {"x-ms-request-charge": "1.0"}, json.dumps({"Documents": pages[index]}).encode(), None)
        return (response, page_payload(stamp, index, 200)) if include_attempts else response

    async def metadata_async(*args, **kwargs):
        return metadata(*args, **kwargs)

    async def fetch_async(*args, **kwargs):
        return fetch(*args, **kwargs)

    suffix = "_async" if asynchronous else ""
    for name, fake in (
        ("get_container_metadata" + suffix, metadata_async if asynchronous else metadata),
        ("fetch_page_with_cursor" + suffix, fetch_async if asynchronous else fetch),
        ("_ItemFeedCursor", FakeItemFeedCursor),
    ):
        monkeypatch.setattr(module._rust_module, name, fake, raising=False)
    seen = []
    harness.container._client_context = replace(
        harness.container._client_context,
        telemetry_handlers=(telemetry.CompletionHandler(seen.append, collect_attempts=True),),
    )
    return harness, fetches, seen


def read_two_orders(harness, asynchronous):
    result = harness.container.read_items(TWO_ORDERS)
    return asyncio.run(result) if asynchronous else result


@pytest.mark.parametrize("asynchronous", [True, False], ids=["async", "sync"])
def test_read_items_pages_form_one_operation_rust(request, monkeypatch, recording, asynchronous):
    harness, fetches, seen = fake_read_items_pages(request, monkeypatch, asynchronous)
    result = read_two_orders(harness, asynchronous)
    assert [item["id"] for item in result] == ["order-17", "order-18"]
    assert fetches == [("read_items", True), ("read_items", True)]
    # One call is one operation: both pages are added together.
    (completion,) = seen
    assert completion.operation == "read_items" and completion.outcome == "success"
    assert completion.diagnostics.complete
    assert completion.diagnostics.request_count == 4
    finished = recording.exporter.get_finished_spans()
    assert not [span for span in finished if span.name == "ContainerProxy.read_items.fetch"]
    (operation,) = [span for span in finished if span.name == "ContainerProxy.read_items"]
    assert operation.attributes["azure.cosmosdb.operation.request_count"] == 4
    spans = attempt_spans(recording)
    assert len(spans) == 4
    assert all(span.parent.span_id == operation.context.span_id for span in spans)
    assert telemetry._OPERATION.get() is None


@pytest.mark.parametrize("asynchronous", [True, False], ids=["async", "sync"])
def test_read_items_second_page_failure_keeps_both_pages_rust(request, monkeypatch, recording, asynchronous):
    harness, fetches, seen = fake_read_items_pages(request, monkeypatch, asynchronous, fail_page=1)
    with pytest.raises(ServiceResponseError, match="page failure"):
        read_two_orders(harness, asynchronous)
    assert fetches == [("read_items", True), ("read_items", True)]
    # The failed call still reports the first page's requests with the failed page's requests.
    (completion,) = seen
    assert completion.operation == "read_items" and completion.outcome == "error"
    assert completion.diagnostics.complete
    assert completion.diagnostics.request_count == 4
    assert [attempt.driver_status_code for attempt in completion.diagnostics.attempts] == [200, 200, 503, 503]
    (operation,) = [span for span in recording.exporter.get_finished_spans() if span.name == "ContainerProxy.read_items"]
    assert operation.status.status_code is trace.StatusCode.ERROR
    assert operation.attributes["azure.cosmosdb.operation.request_count"] == 4
    spans = attempt_spans(recording)
    assert len(spans) == 4
    assert all(span.parent.span_id == operation.context.span_id for span in spans)
    assert telemetry._OPERATION.get() is None


def test_timeout_preserves_exception_without_replaying_rust(create, recording):
    create.error = TimeoutError("driver timeout")
    with pytest.raises(CosmosClientTimeoutError):
        asyncio.run(create.container.create_item(ORDER, timeout=10))
    assert len(create.calls) == 1
    assert not attempt_spans(recording)
    assert telemetry._OPERATION.get() is None


def test_cancellation_is_not_swallowed_rust(create, recording):
    async def run():
        create.gate = asyncio.Event()
        task = asyncio.create_task(create.container.create_item(ORDER))
        await create.gate.wait()
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert telemetry._OPERATION.get() is None

    asyncio.run(run())
    assert len(create.calls) == 1
    assert not attempt_spans(recording)


def test_concurrent_calls_keep_their_own_parents_rust(create, recording):
    async def write(index):
        with trace.get_tracer("customer").start_as_current_span(f"checkout-{index}"):
            await create.container.create_item(dict(ORDER, id=f"order-{index}"))

    async def run():
        await asyncio.gather(*(write(index) for index in range(4)))

    asyncio.run(run())
    operations = operation_spans(recording)
    assert len(operations) == len(create.calls) == 4
    assert len(attempt_spans(recording)) == 8
    assert len({span.context.trace_id for span in operations}) == 4
    for operation in operations:
        children = [span for span in attempt_spans(recording) if span.parent.span_id == operation.context.span_id]
        assert len(children) == 2
        assert all(child.context.trace_id == operation.context.trace_id for child in children)


def test_child_task_has_its_own_public_operation_rust(create, recording):
    async def run():
        with telemetry._operation_scope(create.container, "create_item", {}):
            state = telemetry._OPERATION.get()
            await asyncio.create_task(create.container.create_item(ORDER))
            assert telemetry._OPERATION.get() is state
            assert state.collector.diagnostics is None
            assert not state.closed

    asyncio.run(run())
    assert create.calls[0][0] is True
    assert len(attempt_spans(recording)) == 2


def test_ordinary_create_needs_no_opentelemetry_import_rust(create, monkeypatch):
    original_import = builtins.__import__

    def import_without_opentelemetry(name, *args, **kwargs):
        if name.startswith("opentelemetry"):
            raise AssertionError("Ordinary create imported optional telemetry")
        return original_import(name, *args, **kwargs)

    settings.tracing_enabled = False
    monkeypatch.setattr(builtins, "__import__", import_without_opentelemetry)
    assert asyncio.run(create.container.create_item(ORDER)) == ORDER
    assert create.calls[0][0] is False


def test_span_capture_failure_skips_only_attempt_detail_rust(create, recording, monkeypatch, caplog):
    original_record = telemetry._record_operation
    original_current = trace.get_current_span

    @contextmanager
    def broken_record():
        def broken_current():
            raise RuntimeError("PRIVATE")

        with monkeypatch.context() as scoped:
            scoped.setattr(trace, "get_current_span", broken_current)
            with original_record():
                yield

    monkeypatch.setattr(telemetry, "_record_operation", broken_record)
    with caplog.at_level(logging.WARNING):
        assert asyncio.run(create.container.create_item(ORDER)) == ORDER
    assert trace.get_current_span is original_current
    assert create.calls[0][0] is False
    assert not attempt_spans(recording)
    assert "could not capture the operation span" in caplog.text
    assert "PRIVATE" not in caplog.text


def test_empty_success_body_keeps_diagnostics_and_attempts_rust(create, recording):
    def empty_body(result):
        response, payload = result
        return (*response[:3], b"", response[4]), payload

    create.transform = empty_body
    result = asyncio.run(create.container.create_item(ORDER, no_response=True))
    assert result == {}
    assert result.get_response_headers()["x-ms-cosmos-sdk-diagnostics"] == "diagnostic-text"
    assert len(attempt_spans(recording)) == 2


def test_instrumentation_does_not_swallow_cancellation_rust(create, monkeypatch):
    original_get = trace.get_tracer

    def get_tracer(instrumenting_module_name, *args, **kwargs):
        if instrumenting_module_name == "azure.cosmos":
            raise asyncio.CancelledError()
        return original_get(instrumenting_module_name, *args, **kwargs)

    monkeypatch.setattr(trace, "get_tracer", get_tracer)
    with pytest.raises(asyncio.CancelledError):
        asyncio.run(create.container.create_item(ORDER))
    assert len(create.calls) == 1
    assert telemetry._OPERATION.get() is None


def traced_read(harness, **kwargs):
    return harness.container.read_item(ORDER["id"], partition_key=ORDER["customerId"], **kwargs)


@pytest.mark.parametrize("status", [200, 304, 404, 408])
def test_read_preserves_outcome_and_exact_attempts_rust(create, recording, status):
    create.response_status = status
    hooks = []

    async def run():
        with trace.get_tracer("customer").start_as_current_span("checkout") as checkout:
            call = traced_read(
                create,
                timeout=10,
                response_hook=lambda headers, item: hooks.append((headers, item)),
            )
            if status in (200, 304):
                result = await call
                assert result == (ORDER if status == 200 else {})
                assert result.get_response_headers()["x-ms-cosmos-sdk-diagnostics"] == "diagnostic-text"
            else:
                exception = CosmosResourceNotFoundError if status == 404 else ServiceResponseError
                with pytest.raises(exception) as error:
                    await call
                if status == 404:
                    assert error.value.status_code == 404
                    assert error.value.headers["x-ms-cosmos-sdk-diagnostics"] == "diagnostic-text"
                else:
                    assert error.value.__cause__ is create.driver_error
            assert trace.get_current_span() is checkout
        return checkout

    checkout = asyncio.run(run())
    assert len(hooks) == (1 if status in (200, 304) else 0)
    if hooks:
        assert hooks[0][1] == (ORDER if status == 200 else {})
    assert create.operations == ["read_item"]
    assert create.calls[0][0] is True
    assert 0 < create.calls[0][1] <= 10
    assert not any("attempt" in key or "telemetry" in key for key in create.calls[0][2])
    (operation,) = [s for s in recording.exporter.get_finished_spans() if s.name == "ContainerProxy.read_item"]
    assert operation.parent.span_id == checkout.get_span_context().span_id
    assert operation.status.status_code is (trace.StatusCode.UNSET if status in (200, 304) else trace.StatusCode.ERROR)
    assert operation.attributes["azure.cosmosdb.operation.request_count"] == 5
    assert operation.attributes["azure.cosmosdb.operation.retained_request_count"] == 2
    children = attempt_spans(recording)
    assert len(children) == 2
    for span, row in zip(children, create.payloads[0]["attempts"]):
        assert span.parent.span_id == operation.context.span_id
        assert span.context.trace_id == operation.context.trace_id
        assert span.start_time == row["start_ns"]
        assert span.end_time == row["end_ns"]
        assert operation.start_time <= span.start_time <= span.end_time <= operation.end_time
        assert span.kind is trace.SpanKind.CLIENT
        assert dict(span.attributes) == expected_attempt_attributes(row, "read_item")
    assert telemetry._OPERATION.get() is None


@pytest.mark.parametrize("mode", ["disabled", "global-disabled", "sampled-out", "merged", "nested"])
def test_read_does_not_opt_in_without_recording_rust(create, recording, mode):
    create.response_status = 200
    if mode == "global-disabled":
        settings.tracing_enabled = False
    elif mode == "sampled-out":
        recording.provider.sampler = ALWAYS_OFF
    if mode == "merged":
        call = traced_read(create, merge_span=True)
    elif mode == "nested":

        @distributed_trace_async
        async def outer():
            return await traced_read(create)

        call = outer()
    else:
        call = traced_read(
            create,
            **({"tracing_options": {"enabled": False}} if mode == "disabled" else {}),
        )
    assert asyncio.run(call) == ORDER
    assert create.calls[0][0] is False
    assert not attempt_spans(recording)
    assert telemetry._OPERATION.get() is None


@pytest.mark.parametrize("status", [200, 404, 408])
def test_bad_read_diagnostics_preserve_outcome_rust(create, recording, caplog, status):
    create.response_status = status
    create.transform = lambda result: (result[0], "PRIVATE")
    with caplog.at_level(logging.WARNING):
        if status == 200:
            assert asyncio.run(traced_read(create)) == ORDER
        else:
            with pytest.raises(CosmosResourceNotFoundError if status == 404 else ServiceResponseError):
                asyncio.run(traced_read(create))
    assert len(create.calls) == 1
    assert not attempt_spans(recording)
    assert "could not read the request diagnostics" in caplog.text
    assert "PRIVATE" not in caplog.text
    assert telemetry._OPERATION.get() is None


def test_read_hook_failure_preserves_attempts_and_exception_rust(create, recording):
    create.response_status = 200

    def hook(_headers, _item):
        raise ValueError("read hook failed")

    with pytest.raises(ValueError, match="read hook failed"):
        asyncio.run(traced_read(create, response_hook=hook))
    assert len(create.calls) == 1
    assert len(attempt_spans(recording)) == 2
    assert telemetry._OPERATION.get() is None


def test_read_operation_timeout_and_cancellation_reset_opt_in_rust(create, recording):
    create.error = TimeoutError("binding deadline")
    with pytest.raises(CosmosClientTimeoutError):
        asyncio.run(traced_read(create, timeout=10))
    assert telemetry._OPERATION.get() is None
    create.error = None

    async def run():
        create.gate = asyncio.Event()
        task = asyncio.create_task(traced_read(create))
        await create.gate.wait()
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    asyncio.run(run())
    assert len(create.calls) == 2
    assert not attempt_spans(recording)
    assert telemetry._OPERATION.get() is None


@pytest.mark.parametrize("selected", ["create_item", "read_item"])
def test_other_public_operation_does_not_use_inherited_state_rust(create, recording, selected):
    async def run():
        with telemetry._operation_scope(create.container, selected, {}):
            state = telemetry._OPERATION.get()
            if selected == "create_item":
                create.response_status = 200
                await create.container.read_item(ORDER["id"], partition_key=ORDER["customerId"])
            else:
                await create.container.create_item(ORDER)
            assert telemetry._OPERATION.get() is state
            assert state.collector.diagnostics is None
            assert not state.closed

    asyncio.run(run())
    assert create.calls[0][0] is True
    assert len(attempt_spans(recording)) == 2


def test_concurrent_read_and_create_keep_separate_parents_rust(create, recording):
    # The fake binding can return the same successful body for either operation.
    create.response_status = 200

    async def run_read():
        with trace.get_tracer("customer").start_as_current_span("read-checkout"):
            return await traced_read(create)

    async def run_create():
        with trace.get_tracer("customer").start_as_current_span("create-checkout"):
            return await create.container.create_item(ORDER)

    async def run():
        assert await asyncio.gather(run_read(), run_create()) == [ORDER, ORDER]

    asyncio.run(run())
    operations = [s for s in recording.exporter.get_finished_spans() if s.name.startswith("ContainerProxy.")]
    assert {s.name for s in operations} == {
        "ContainerProxy.create_item",
        "ContainerProxy.read_item",
    }
    assert len({s.context.trace_id for s in operations}) == 2
    assert len(create.calls) == 2
    for operation in operations:
        children = [s for s in attempt_spans(recording) if s.parent.span_id == operation.context.span_id]
        assert len(children) == 2
        assert all(s.context.trace_id == operation.context.trace_id for s in children)


def test_ordinary_read_does_not_import_optional_telemetry_rust(create, monkeypatch):
    create.response_status = 200
    settings.tracing_enabled = False
    original_import = builtins.__import__

    def guarded_import(name, *args, **kwargs):
        if name.startswith("opentelemetry"):
            raise AssertionError("Ordinary read imported optional telemetry")
        return original_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", guarded_import)
    assert asyncio.run(create.container.read_item(ORDER["id"], partition_key=ORDER["customerId"])) == ORDER
    assert create.calls[0][0] is False


def test_read_mapping_target_is_preserved_rust(create, recording):
    create.response_status = 200
    target = {"_self": "dbs/sales/colls/orders/docs/order-17/"}
    original = dict(target)
    result = asyncio.run(create.container.read_item(target, partition_key=ORDER["customerId"]))
    assert result == ORDER
    assert target == original
    assert create.targets == [(None, target["_self"])]
    assert create.calls[0][0] is True
    assert len(attempt_spans(recording)) == 2


def test_child_task_read_has_its_own_public_operation_rust(create, recording):
    create.response_status = 200

    async def run():
        with telemetry._operation_scope(create.container, "read_item", {}):
            state = telemetry._OPERATION.get()
            await asyncio.create_task(create.container.read_item(ORDER["id"], partition_key=ORDER["customerId"]))
            assert telemetry._OPERATION.get() is state
            assert state.collector.diagnostics is None
            assert not state.closed

    asyncio.run(run())
    assert create.calls[0][0] is True
    assert len(attempt_spans(recording)) == 2


@pytest.fixture(name="sync_create")
def sync_item_harness(recording, monkeypatch):  # pylint: disable=unused-argument
    backend = BindingAdapter("https://example.documents.azure.com", master_key="unused")
    container = SyncContainerProxy(None, "dbs/sales", "orders", _client_context=CosmosClientContext(backend))
    harness = SimpleNamespace(
        backend=backend,
        container=container,
        calls=[],
        payloads=[],
        prepared_requests=[],
        states=[],
        response_status=201,
        omit_body=False,
        error=None,
        barrier=None,
        driver_error=None,
        driver_error_type=FakeTransportError,
        transform=lambda result: result,
    )
    monkeypatch.setattr(backend, "_ensure_driver_handle", Mock(return_value="test-driver"))
    monkeypatch.setattr(sync_binding_adapter, "_DRIVER_TRANSPORT_ERROR", FakeTransportError)

    def binding(driver_handle, prepared, *, timeout_seconds=None, include_attempts=False):
        assert driver_handle == "test-driver"
        harness.calls.append((include_attempts, timeout_seconds, prepared))
        harness.prepared_requests.append(prepared)
        harness.states.append(telemetry._OPERATION.get())
        start = time.time_ns()
        if harness.barrier is not None:
            harness.barrier.wait(timeout=5)
        if harness.error is not None:
            raise harness.error
        payload = fill_payload_defaults({
            "schema_version": 2,
            "complete": True,
            "incomplete_reasons": [],
            "request_count": 1,
            "retained_request_count": 1,
            "error": None,
            "attempts": [
                {
                    "start_ns": start,
                    "end_ns": time.time_ns(),
                    "driver_status_code": harness.response_status,
                    "execution_context": "initial",
                }
            ],
        })
        harness.payloads.append(payload)
        if harness.response_status == 408:
            harness.driver_error = harness.driver_error_type("driver failure")
            if include_attempts:
                _, diagnostics = harness.transform((None, payload))
                harness.driver_error._cosmos_attempt_payload = diagnostics
            raise harness.driver_error
        if harness.response_status in (200, 201):
            body = (
                prepared.body_bytes
                if prepared.op in ("create_item", "upsert_item", "replace_item")
                else json.dumps(CONTAINER_PROPERTIES if prepared.op == "read_container" else ORDER).encode()
            )
            if prepared.op in ("create_container", "replace_container"):
                body = json.dumps({**CONTAINER_PROPERTIES, **json.loads(prepared.body_bytes)}).encode()
            elif prepared.op == "read_database":
                body = json.dumps(DATABASE_PROPERTIES).encode()
            elif prepared.op == "create_database":
                body = json.dumps({**DATABASE_PROPERTIES, **json.loads(prepared.body_bytes)}).encode()
        elif harness.response_status in (204, 304):
            body = b""
        else:
            body = b'{"message":"service failure"}'
        if harness.omit_body and harness.response_status in (200, 201):
            body = b""
        response = (
            harness.response_status,
            0,
            {"x-ms-request-charge": "5.0"},
            body,
            "diagnostic-text",
        )
        return harness.transform((response, payload)) if include_attempts else response

    monkeypatch.setattr(
        sync_binding_adapter,
        "_rust_module",
        SimpleNamespace(
            create_item=binding,
            read_item=binding,
            delete_item=binding,
            upsert_item=binding,
            replace_item=binding,
            patch_item=binding,
            read_container=binding,
            delete_container=binding,
            create_container=binding,
            replace_container=binding,
            read_database=binding,
            create_database=binding,
            delete_database=binding,
        ),
    )
    yield harness
    backend.close()


def sync_call(harness, operation, **kwargs):
    if operation == "create_item":
        return harness.container.create_item(deepcopy(ORDER), **kwargs)
    return harness.container.read_item(ORDER["id"], partition_key=ORDER["customerId"], **kwargs)


@pytest.mark.parametrize("operation,status", [("create_item", 201), ("read_item", 200), ("read_item", 304)])
def test_sync_public_success_preserves_hook_snapshots_and_span_lifetime_rust(sync_create, recording, operation, status):
    sync_create.response_status = status
    seen = []

    def response_hook(headers, item):
        state = telemetry._OPERATION.get()
        assert state is not None and not state.closed
        assert state.collector.received == 1
        assert not attempt_spans(recording)
        seen.append((dict(headers), dict(item)))
        headers["x-ms-request-charge"] = "999"
        item["id"] = "hook-only"

    with trace.get_tracer("customer").start_as_current_span("read-or-save") as parent:
        result = sync_call(sync_create, operation, timeout=10, response_hook=response_hook)
        assert trace.get_current_span() is parent
    assert result == ({} if status == 304 else ORDER)
    assert len(seen) == 1
    assert seen[0][1] == ({} if status == 304 else ORDER)
    assert result.get_response_headers()["x-ms-request-charge"] == "5.0"
    assert result.get_response_headers()["x-ms-cosmos-sdk-diagnostics"] == "diagnostic-text"
    enabled, budget, prepared = sync_create.calls[0]
    assert enabled and 0 < budget <= 10
    assert not any("telemetry" in key or "attempt" in key for key in prepared.headers)
    (span,) = [s for s in recording.exporter.get_finished_spans() if s.name == f"ContainerProxy.{operation}"]
    (attempt,) = attempt_spans(recording)
    row = sync_create.payloads[0]["attempts"][0]
    assert span.parent.span_id == parent.get_span_context().span_id
    assert attempt.parent.span_id == span.context.span_id
    assert span.start_time <= attempt.start_time == row["start_ns"]
    assert attempt.end_time == row["end_ns"] <= span.end_time
    assert span.status.status_code is trace.StatusCode.UNSET
    assert sync_create.states[0].closed and sync_create.states[0].collector.diagnostics is None
    assert telemetry._OPERATION.get() is None


@pytest.mark.parametrize(
    "operation,status,exception",
    [
        ("create_item", 409, CosmosResourceExistsError),
        ("read_item", 404, CosmosResourceNotFoundError),
        ("create_item", 408, ServiceResponseError),
        ("read_item", 408, ServiceResponseError),
        ("create_item", 408, ValueError),
    ],
)
def test_sync_public_failures_preserve_errors_and_do_not_invoke_hook_rust(
    sync_create, recording, operation, status, exception
):
    sync_create.response_status = status
    if exception is ValueError:
        sync_create.driver_error_type = ValueError
    hook = Mock()
    with pytest.raises(exception) as error:
        sync_call(sync_create, operation, response_hook=hook)
    hook.assert_not_called()
    assert len(sync_create.calls) == 1
    if exception is ValueError:
        assert error.value is sync_create.driver_error
    elif status == 408:
        assert error.value.__cause__ is sync_create.driver_error
    else:
        assert error.value.status_code == status
        assert error.value.headers["x-ms-cosmos-sdk-diagnostics"] == "diagnostic-text"
    (span,) = [s for s in recording.exporter.get_finished_spans() if s.name == f"ContainerProxy.{operation}"]
    assert span.status.status_code is trace.StatusCode.ERROR
    assert len(attempt_spans(recording)) == 1
    assert sync_create.states[0].closed
    assert telemetry._OPERATION.get() is None


@pytest.mark.parametrize("operation", ["create_item", "read_item"])
def test_sync_response_hook_exception_is_not_replayed_or_replaced_rust(sync_create, recording, operation):
    sync_create.response_status = 201 if operation == "create_item" else 200
    failure = ValueError("response hook failure")
    hook = Mock(side_effect=failure)
    with pytest.raises(ValueError) as error:
        sync_call(sync_create, operation, response_hook=hook)
    assert error.value is failure
    hook.assert_called_once()
    assert len(sync_create.calls) == len(attempt_spans(recording)) == 1
    (span,) = [s for s in recording.exporter.get_finished_spans() if s.name == f"ContainerProxy.{operation}"]
    assert span.status.status_code is trace.StatusCode.ERROR
    assert telemetry._OPERATION.get() is None


@pytest.mark.parametrize("operation", ["create_item", "read_item"])
@pytest.mark.parametrize("mode", ["disabled", "global-disabled", "sampled-out", "merged", "nested"])
def test_sync_calls_without_owned_recording_span_do_not_collect_attempts_rust(sync_create, recording, operation, mode):
    sync_create.response_status = 201 if operation == "create_item" else 200
    if mode == "global-disabled":
        settings.tracing_enabled = False
    elif mode == "sampled-out":
        recording.provider.sampler = ALWAYS_OFF
    kwargs = {"tracing_options": {"enabled": False}} if mode == "disabled" else {}
    if mode == "merged":
        kwargs["merge_span"] = True
    if mode == "nested":

        @distributed_trace
        def outer():
            return sync_call(sync_create, operation)

        result = outer()
    else:
        result = sync_call(sync_create, operation, **kwargs)
    assert result == ORDER
    assert sync_create.calls[0][0] is False
    assert not attempt_spans(recording)
    assert telemetry._OPERATION.get() is None


@pytest.mark.parametrize("operation", ["create_item", "read_item"])
def test_sync_timeout_preserves_exception_and_cleans_state_rust(sync_create, recording, operation):
    sync_create.error = TimeoutError("binding timeout")
    with pytest.raises(CosmosClientTimeoutError) as error:
        sync_call(sync_create, operation, timeout=10)
    assert error.value.__cause__ is sync_create.error
    assert len(sync_create.calls) == 1
    assert not attempt_spans(recording)
    assert sync_create.states[0].closed
    assert telemetry._OPERATION.get() is None


@pytest.mark.parametrize("operation", ["create_item", "read_item"])
def test_sync_disabled_calls_do_not_import_opentelemetry_rust(sync_create, monkeypatch, operation):
    settings.tracing_enabled = False
    sync_create.response_status = 201 if operation == "create_item" else 200
    original_import = builtins.__import__

    def guarded_import(name, *args, **kwargs):
        if name.startswith("opentelemetry"):
            raise AssertionError("Disabled call imported optional telemetry")
        return original_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", guarded_import)
    assert sync_call(sync_create, operation) == ORDER
    assert sync_create.calls[0][0] is False


def test_sync_threads_have_independent_operation_state_rust(sync_create, recording):
    sync_create.barrier = Barrier(4)

    def save(index):
        with trace.get_tracer("customer").start_as_current_span(f"save-{index}"):
            return sync_call(sync_create, "create_item")

    with ThreadPoolExecutor(max_workers=4) as pool:
        assert list(pool.map(save, range(8))) == [ORDER] * 8
    operations = operation_spans(recording)
    assert len(operations) == len(attempt_spans(recording)) == 8
    assert len({s.context.trace_id for s in operations}) == 8
    assert len({id(state) for state in sync_create.states}) == 8
    assert len({state.thread for state in sync_create.states}) == 4
    for operation in operations:
        assert len([s for s in attempt_spans(recording) if s.parent.span_id == operation.context.span_id]) == 1
    assert all(state.closed and state.collector.diagnostics is None for state in sync_create.states)


def test_operation_state_rejects_wrong_backend_task_thread_and_completed_work_rust(
    sync_create,
):
    with trace.get_tracer("customer").start_as_current_span("owner") as span:
        state = telemetry._Operation(
            "create_item",
            sync_create.backend,
            telemetry._current_task(),
            telemetry.get_ident(),
            "create_item",
            handlers=(telemetry.CompletionHandler(lambda _: None, collect_attempts=True),),
        )
        token = telemetry._OPERATION.set(state)
        try:
            assert telemetry.get_operation(sync_create.backend, "create_item") is state
            assert telemetry.get_operation(object(), "create_item") is None
            assert telemetry.get_operation(sync_create.backend, "read_item") is None
            context = copy_context()
            with ThreadPoolExecutor(max_workers=1) as pool:
                assert (
                    pool.submit(
                        context.run,
                        telemetry.get_operation,
                        sync_create.backend,
                        "create_item",
                    ).result()
                    is None
                )

            async def child():
                assert telemetry.get_operation(sync_create.backend, "create_item") is None

            asyncio.run(child())
            state.finish()
            assert telemetry.get_operation(sync_create.backend, "create_item") is None
        finally:
            telemetry._OPERATION.reset(token)


@pytest.mark.parametrize("runtime", ["sync", "async"])
@pytest.mark.parametrize("operation", ["create_item", "read_item"])
def test_per_call_enablement_overrides_global_disable_rust(create, sync_create, recording, runtime, operation):
    settings.tracing_enabled = False
    harness = sync_create if runtime == "sync" else create
    harness.response_status = 201 if operation == "create_item" else 200
    options = {"tracing_options": {"enabled": True}}
    if runtime == "sync":
        result = sync_call(harness, operation, **options)
    elif operation == "create_item":
        result = asyncio.run(harness.container.create_item(ORDER, **options))
    else:
        result = asyncio.run(harness.container.read_item(ORDER["id"], partition_key=ORDER["customerId"], **options))
    assert result == ORDER
    assert harness.calls[0][0] is True
    assert attempt_spans(recording)
    assert telemetry._OPERATION.get() is None


def test_nested_response_hook_call_does_not_consume_outer_state_rust(sync_create, recording):
    states = []

    def response_hook(_headers, _item):
        state = telemetry._OPERATION.get()
        states.append(state)
        assert sync_call(sync_create, "create_item") == ORDER
        assert telemetry._OPERATION.get() is state
        assert state.collector.received == 1 and not state.closed

    assert sync_call(sync_create, "create_item", response_hook=response_hook) == ORDER
    assert [call[0] for call in sync_create.calls] == [True, False]
    assert len(operation_spans(recording)) == len(attempt_spans(recording)) == 1
    assert states[0].closed
    assert telemetry._OPERATION.get() is None


class FailingTelemetryLogHandler(logging.Handler):
    def emit(self, record):
        raise RuntimeError("PRIVATE logging failure")


@pytest.mark.parametrize("runtime", ["sync", "async"])
@pytest.mark.parametrize("status", [201, 409])
def test_telemetry_reporting_failure_preserves_public_outcome_rust(
    create, sync_create, runtime, status, monkeypatch, capfd
):
    harness = sync_create if runtime == "sync" else create
    harness.response_status = status
    harness.transform = lambda result: (result[0], {"schema_version": 999})
    logger = telemetry._LOGGER
    handler = FailingTelemetryLogHandler()
    monkeypatch.setattr(logger, "level", logging.WARNING)
    before = telemetry._REPORTING_FAILURES
    logger.addHandler(handler)
    try:

        def call():
            if runtime == "sync":
                return sync_call(harness, "create_item")
            return asyncio.run(harness.container.create_item(ORDER))

        if status == 409:
            with pytest.raises(CosmosResourceExistsError) as error:
                call()
            assert error.value.status_code == 409
        else:
            assert call() == ORDER
        assert len(harness.calls) == 1
        assert telemetry._REPORTING_FAILURES > before
        assert telemetry._OPERATION.get() is None
        stderr = capfd.readouterr().err
        assert "Cosmos telemetry reporting failed" in stderr
        assert "PRIVATE" not in stderr
    finally:
        logger.removeHandler(handler)


def test_failed_logging_and_stderr_leave_a_reporting_failure_count_rust(monkeypatch):
    logger = telemetry._LOGGER
    handler = FailingTelemetryLogHandler()
    monkeypatch.setattr(logger, "level", logging.WARNING)
    monkeypatch.setattr(sys, "__stderr__", SimpleNamespace(write=Mock(side_effect=OSError("PRIVATE"))))
    before = telemetry._REPORTING_FAILURES
    logger.addHandler(handler)
    try:
        telemetry._report("Sanitized diagnostics failure")
    finally:
        logger.removeHandler(handler)
    assert telemetry._REPORTING_FAILURES == before + 1


def contribution_response(total, start=None, count=2):
    """Sample real timestamps unless a test supplies an explicit synthetic timeline."""
    payload = fill_payload_defaults({
        "schema_version": 2,
        "complete": True,
        "incomplete_reasons": [],
        "request_count": total,
        "retained_request_count": count,
        "error": None,
        "attempts": [
            {
                "start_ns": time.time_ns() if start is None else start + index,
                "end_ns": time.time_ns() if start is None else start + index + 1,
                "driver_status_code": 200,
                "execution_context": "initial",
            }
            for index in range(count)
        ],
    })
    return (200, 0, {}, b"{}", None), payload


def test_aggregation_counts_once_keeps_all_detail_and_rejects_late_delivery_rust(recording, caplog):
    received = []
    with trace.get_tracer("test").start_as_current_span("combined") as parent:
        state = telemetry._Operation(
            "read_items",
            object(),
            None,
            telemetry.get_ident(),
            "read_item",
            handlers=(
                telemetry.CompletionHandler(received.append),
                telemetry.CompletionHandler(
                    telemetry._AttemptSpanRecorder(parent.get_span_context(), {}, parent).record,
                    collect_attempts=True,
                ),
            ),
            collector=telemetry._DiagnosticCollector(contribution_limit=2),
        )
        first, second = state.begin_contribution(), state.begin_contribution()
        stamp = time.time_ns()
        left, right = contribution_response(5, stamp), contribution_response(7, stamp + 10)
        second.response(right)
        first.response(left)
        first.response(left)
        state.finish()
        state.finish()
        second.response(right)
    assert len(received) == 1
    completion = received[0]
    assert completion.operation == "read_items"
    assert completion.diagnostics.complete
    assert completion.diagnostics.request_count == 12
    assert sorted(attempt.start_ns for attempt in completion.diagnostics.attempts) == [
        stamp,
        stamp + 1,
        stamp + 10,
        stamp + 11,
    ]
    spans = recording.exporter.get_finished_spans()
    operation = next(span for span in spans if span.name == "combined")
    assert operation.attributes["azure.cosmosdb.operation.request_count"] == 12
    assert operation.attributes["azure.cosmosdb.operation.retained_request_count"] == 4
    assert len(attempt_spans(recording)) == 4
    assert "duplicate, late" in caplog.text
    assert state.closed and state.collector.diagnostics is None
    assert not state.handlers
    with pytest.raises(FrozenInstanceError):
        completion.outcome = "error"


@pytest.mark.parametrize("defect", ["missing", "invalid", "unfinished", "unbounded"])
def test_incomplete_contributions_do_not_publish_partial_counts_as_totals_rust(recording, defect, caplog):
    received = []
    with trace.get_tracer("test").start_as_current_span("combined") as parent:
        state = telemetry._Operation(
            "read_items",
            object(),
            None,
            telemetry.get_ident(),
            "read_item",
            handlers=(
                telemetry.CompletionHandler(received.append),
                telemetry.CompletionHandler(
                    telemetry._AttemptSpanRecorder(parent.get_span_context(), {}, parent).record,
                    collect_attempts=True,
                ),
            ),
            collector=telemetry._DiagnosticCollector(contribution_limit=None if defect == "unbounded" else 2),
        )
        state.begin_contribution().response(contribution_response(5))
        second = state.begin_contribution()
        if defect == "missing":
            second.response(((200, 0, {}, b"{}", None), None))
        elif defect == "invalid":
            second.response(((200, 0, {}, b"{}", None), {"schema_version": True}))
        elif defect == "unbounded":
            assert second is None
        state.finish("error")
    assert len(received) == 1
    completion = received[0]
    assert not completion.diagnostics.complete
    assert completion.diagnostics.request_count == 5
    operation = next(span for span in recording.exporter.get_finished_spans() if span.name == "combined")
    assert "azure.cosmosdb.operation.request_count" not in operation.attributes
    assert "azure.cosmosdb.operation.retained_request_count" not in operation.attributes
    expected_reason = "excess_contribution" if defect == "unbounded" else "missing_contribution"
    assert expected_reason in completion.diagnostics.incomplete_reasons
    assert operation.attributes["azure.cosmosdb.operation.diagnostics_complete"] is False


def test_explicit_contributions_can_complete_on_other_threads_without_sharing_span_state_rust():
    collector = telemetry._DiagnosticCollector(contribution_limit=8)
    contributions = [collector.reserve() for _ in range(8)]
    gate = Barrier(4)
    stamp = time.time_ns()

    def complete(index):
        gate.wait(timeout=5)
        contributions[index].response(contribution_response(5, stamp + index * 10))

    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(complete, range(8)))
    first, diagnostics = collector.close()
    assert first and diagnostics.complete
    assert diagnostics.request_count == 40
    assert sorted(attempt.start_ns for attempt in diagnostics.attempts) == [
        stamp + index * 10 + offset for index in range(8) for offset in range(2)
    ]
    assert collector.close() == (False, None)


@pytest.mark.parametrize("limit", [-1, True, "3"])
def test_invalid_aggregate_limits_fail_at_internal_configuration_rust(limit):
    with pytest.raises(ValueError):
        telemetry._DiagnosticCollector(contribution_limit=limit)


@pytest.mark.parametrize("runtime", ["sync", "async"])
@pytest.mark.parametrize("mode", ["disabled", "sampled-out"])
@pytest.mark.parametrize("collect", [False, True])
@pytest.mark.parametrize("status", [201, 409])
def test_completion_handlers_are_independent_of_trace_recording_rust(
    create, sync_create, recording, runtime, mode, collect, status
):
    harness = sync_create if runtime == "sync" else create
    harness.response_status = status
    seen = []
    registration = telemetry.CompletionHandler(seen.append, collect_attempts=collect)
    harness.container._client_context = replace(harness.container._client_context, telemetry_handlers=(registration,))
    if mode == "disabled":
        settings.tracing_enabled = False
    else:
        recording.provider.sampler = ALWAYS_OFF

    def call():
        if runtime == "sync":
            return sync_call(harness, "create_item")
        return asyncio.run(harness.container.create_item(ORDER))

    if status == 409:
        with pytest.raises(CosmosResourceExistsError):
            call()
    else:
        assert call() == ORDER
    assert len(seen) == 1
    completion = seen[0]
    assert completion.operation == "create_item"
    assert completion.outcome == ("success" if status == 201 else "error")
    assert completion.execution_duration_ns >= 0
    assert (completion.diagnostics is not None) is collect
    assert harness.calls[0][0] is collect
    assert not attempt_spans(recording)
    assert telemetry._OPERATION.get() is None


@pytest.mark.parametrize("options", [{}, {"tracing_options": {"enabled": False}}])
def test_disabled_recording_skips_adapter_lookup_rust(options):
    settings.tracing_enabled = bool(options)

    class Context:
        @property
        def adapter(self):
            raise AssertionError("Disabled recording inspected the adapter")

    assert telemetry._new_operation(SimpleNamespace(_client_context=Context()), "create_item", options) is None


def test_handler_only_completion_does_not_import_opentelemetry_rust(sync_create, monkeypatch):
    settings.tracing_enabled = False
    seen = []
    sync_create.container._client_context = replace(
        sync_create.container._client_context,
        telemetry_handlers=(telemetry.CompletionHandler(seen.append, collect_attempts=True),),
    )
    original_import = builtins.__import__

    def guarded_import(name, *args, **kwargs):
        if name.startswith("opentelemetry"):
            raise AssertionError("Handler-only completion imported tracing")
        return original_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", guarded_import)
    assert sync_call(sync_create, "create_item") == ORDER
    assert seen[0].diagnostics.request_count == 1


def test_handler_failure_does_not_replace_hook_failure_or_stop_other_handlers_rust(sync_create, monkeypatch, caplog):
    seen = []
    hook_failure = ValueError("response hook failure")
    clock = [100]
    monkeypatch.setattr(telemetry, "perf_counter_ns", lambda: clock[0])

    def bad_handler(_completion):
        clock[0] = 1000
        raise RuntimeError("PRIVATE handler failure")

    sync_create.container._client_context = replace(
        sync_create.container._client_context,
        telemetry_handlers=(
            telemetry.CompletionHandler(bad_handler),
            telemetry.CompletionHandler(seen.append),
        ),
    )

    def response_hook(_headers, _item):
        clock[0] = 200
        raise hook_failure

    with pytest.raises(ValueError) as error:
        sync_call(sync_create, "create_item", response_hook=response_hook)
    assert error.value is hook_failure
    assert len(seen) == 1
    completion = seen[0]
    assert completion.outcome == "error"
    assert completion.execution_duration_ns == 100
    assert completion.diagnostics.request_count == 1
    assert "completion handler failed" in caplog.text
    assert "PRIVATE" not in caplog.text


def test_cancelled_public_call_notifies_independent_handlers_rust(create):
    seen = []
    create.container._client_context = replace(
        create.container._client_context,
        telemetry_handlers=(telemetry.CompletionHandler(seen.append),),
    )

    async def run():
        create.gate = asyncio.Event()
        task = asyncio.create_task(create.container.create_item(ORDER))
        await create.gate.wait()
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert telemetry._OPERATION.get() is None

    asyncio.run(run())
    assert len(seen) == 1
    completion = seen[0]
    assert completion.outcome == "cancelled"
    assert completion.diagnostics is None


def test_public_identity_can_differ_from_binding_operation_rust(sync_create, recording):
    sync_call(sync_create, "create_item", tracing_options={"enabled": False})
    prepared = sync_create.calls[0][2]
    seen = []
    context = replace(
        sync_create.container._client_context,
        telemetry_handlers=(telemetry.CompletionHandler(seen.append),),
    )

    class PublicOperation:
        _client_context = context

        @telemetry.trace_operation(binding_operation="create_item")
        def save_order(self):
            return sync_create.backend.execute(prepared)

    assert PublicOperation().save_order().status_code == 201
    assert sync_create.calls[-1][0] is True
    assert seen[0].operation == "save_order"
    assert len(attempt_spans(recording)) == 1


def test_collector_snapshots_input_rust():
    collector = telemetry._DiagnosticCollector()
    payload = contribution_response(5, count=4)
    contribution = collector.reserve()
    contribution.response(payload)
    payload[1]["attempts"].clear()
    first, diagnostics = collector.close()
    assert first and diagnostics.complete
    assert diagnostics.request_count == 5
    assert len(diagnostics.attempts) == 4


def test_contribution_cannot_be_completed_by_an_unrelated_collector_rust(caplog):
    owner = telemetry._DiagnosticCollector()
    other = telemetry._DiagnosticCollector()
    contribution = owner.reserve()
    other.accept(contribution, telemetry._Diagnostics(1, (), complete=True))
    assert not contribution.consumed
    assert other.diagnostics is None
    contribution.response(contribution_response(5))
    assert owner.close()[1].request_count == 5
    assert "different operation" in caplog.text


def test_completion_reporting_failure_preserves_original_response_hook_error_rust(sync_create, monkeypatch, capfd):
    failure = ValueError("customer response hook failure")
    logger = telemetry._LOGGER
    monkeypatch.setattr(logger, "level", logging.WARNING)
    handler = FailingTelemetryLogHandler()
    monkeypatch.setattr(
        telemetry,
        "emit_attempts",
        Mock(side_effect=RuntimeError("PRIVATE emitter failure")),
    )
    logger.addHandler(handler)
    try:
        with pytest.raises(ValueError) as caught:
            sync_call(sync_create, "create_item", response_hook=Mock(side_effect=failure))
        assert caught.value is failure
        assert len(sync_create.calls) == 1
        assert telemetry._OPERATION.get() is None
        assert "PRIVATE" not in capfd.readouterr().err
    finally:
        logger.removeHandler(handler)


@pytest.fixture(name="item_runtime", params=["sync", "async"])
def item_runtime_harness(request, recording):  # pylint: disable=unused-argument
    harness = request.getfixturevalue("sync_create" if request.param == "sync" else "create")

    def invoke(method, *args, **kwargs):
        result = method(*args, **kwargs)
        return result if request.param == "sync" else run_async(result)

    harness.invoke = invoke
    return harness


@pytest.fixture(name="range_discovery")
def range_discovery_harness(item_runtime, monkeypatch):
    harness = item_runtime
    harness.asynchronous = isinstance(harness.backend, binding_adapter.AsyncBindingAdapter)
    harness.connection = SimpleNamespace(_adapter=harness.backend, last_response_headers={"previous": "response"})
    harness.container._response_state = harness.connection
    harness.body = {
        "PartitionKeyRanges": [
            {"minInclusive": "", "maxExclusive": "3f"},
            {"minInclusive": "3f", "maxExclusive": "FF"},
        ]
    }
    harness.status = 200
    harness.payload = None
    harness.gate = None
    harness.states = []
    harness.forbidden = Mock(side_effect=AssertionError("Rust discovery used Python metadata"))
    monkeypatch.setattr(harness.container, "_get_properties_with_options", harness.forbidden)
    module = binding_adapter if harness.asynchronous else sync_binding_adapter

    def dispatch(handle, prepared, timeout_seconds, include_attempts):
        assert handle == "test-driver" and prepared.op == "read_feed_ranges"
        harness.calls.append((include_attempts, timeout_seconds, json.loads(prepared.body_bytes)))
        harness.states.append(telemetry._OPERATION.get())
        harness.prepared_requests.append(prepared)

    def complete(include_attempts):
        if harness.error is not None:
            if include_attempts and harness.payload is not None:
                harness.error._cosmos_attempt_payload = harness.payload
            raise harness.error
        response = (
            harness.status,
            0,
            {"owned-header": "discovery"},
            json.dumps(harness.body).encode(),
            None,
        )
        response, payload = harness.transform((response, deepcopy(harness.payload)))
        return (response, payload) if include_attempts else response

    def native(handle, prepared, *, timeout_seconds=None, include_attempts=False):
        dispatch(handle, prepared, timeout_seconds, include_attempts)
        return complete(include_attempts)

    async def native_async(handle, prepared, *, timeout_seconds=None, include_attempts=False):
        dispatch(handle, prepared, timeout_seconds, include_attempts)
        if harness.gate is not None:
            harness.gate.set()
            await asyncio.Future()
        await asyncio.sleep(0)
        return complete(include_attempts)

    monkeypatch.setattr(
        module._rust_module,
        "read_feed_ranges_async" if harness.asynchronous else "read_feed_ranges",
        native_async if harness.asynchronous else native,
        raising=False,
    )

    async def collect_async(pager):
        return [value async for value in pager]

    async def replay_async(pager):
        return [value async for value in await pager.by_page().__anext__()]

    harness.collect = lambda pager: (asyncio.run(collect_async(pager)) if harness.asynchronous else list(pager))
    harness.replay = lambda pager: (
        asyncio.run(replay_async(pager)) if harness.asynchronous else list(next(pager.by_page()))
    )
    return harness


def discovery_spans(recording):
    return [s for s in recording.exporter.get_finished_spans() if s.name == "ContainerProxy.read_feed_ranges.fetch"]


@pytest.mark.parametrize("refresh", [False, True])
@pytest.mark.parametrize("mode", ["enabled", "disabled", "handler-only", "sampled-out", "no-handlers"])
def test_feed_range_discovery_belongs_to_consumer_and_finishes_once(range_discovery, recording, refresh, mode):
    harness = range_discovery
    seen = []
    collect = mode != "disabled"
    harness.container._client_context = replace(
        harness.container._client_context,
        telemetry_handlers=(
            () if mode == "no-handlers" else (telemetry.CompletionHandler(seen.append, collect_attempts=collect),)
        ),
    )
    if mode in ("disabled", "handler-only"):
        settings.tracing_enabled = False
    if mode == "sampled-out":
        recording.provider.sampler = ALWAYS_OFF
    with trace.get_tracer("customer").start_as_current_span("prepare_scan") as producer:
        pager = harness.container.read_feed_ranges(force_refresh=refresh)
    assert not harness.calls and not seen and not discovery_spans(recording)
    assert pager.get_response_headers() == {}
    assert telemetry._OPERATION.get() is None
    with trace.get_tracer("customer").start_as_current_span("discover_scan") as consumer:
        values = harness.collect(pager)
        assert trace.get_current_span() is consumer
    expected = [
        {
            "Range": {
                "min": "",
                "max": "3F",
                "isMinInclusive": True,
                "isMaxInclusive": False,
            }
        },
        {
            "Range": {
                "min": "3F",
                "max": "FF",
                "isMinInclusive": True,
                "isMaxInclusive": False,
            }
        },
    ]
    assert values == expected
    assert harness.calls == [(collect, None, {"forceRefresh": refresh})]
    assert len(seen) == int(mode != "no-handlers")
    if seen:
        assert seen[0].operation == "read_feed_ranges" and seen[0].outcome == "success"
        assert seen[0].diagnostics is None
    values[0]["Range"]["max"] = "customer mutation"
    assert harness.replay(pager) == expected
    assert len(harness.calls) == 1 and len(seen) == int(mode != "no-handlers")
    headers = pager.get_response_headers()
    headers["owned-header"] = "customer mutation"
    harness.connection.last_response_headers["owned-header"] = "another operation"
    assert pager.get_response_headers()["owned-header"] == "discovery"
    creation = [s for s in recording.exporter.get_finished_spans() if s.name == "ContainerProxy.read_feed_ranges"]
    fetch = discovery_spans(recording)
    assert len(creation) == len(fetch) == int(mode in ("enabled", "no-handlers"))
    if fetch:
        assert creation[0].parent.span_id == producer.get_span_context().span_id
        assert fetch[0].parent.span_id == consumer.get_span_context().span_id
        assert fetch[0].start_time >= creation[0].end_time
        assert fetch[0].status.status_code is trace.StatusCode.UNSET
        assert not any(key.startswith("azure.cosmosdb.") for key in fetch[0].attributes)
    assert not attempt_spans(recording)
    harness.forbidden.assert_not_called()
    assert telemetry._OPERATION.get() is None


def test_feed_range_discovery_partial_consumption_has_no_open_operation(range_discovery, recording):
    harness = range_discovery
    seen = []
    harness.container._client_context = replace(
        harness.container._client_context,
        telemetry_handlers=(telemetry.CompletionHandler(seen.append),),
    )
    pager = harness.container.read_feed_ranges()
    first = asyncio.run(pager.__anext__()) if harness.asynchronous else next(pager)
    assert first["Range"]["max"] == "3F"
    assert len(harness.calls) == len(seen) == len(discovery_spans(recording)) == 1
    assert harness.states[0].closed
    assert telemetry._OPERATION.get() is None
    assert harness.collect(pager)[0]["Range"]["min"] == "3F"
    assert len(discovery_spans(recording)) == 1


@pytest.mark.parametrize(
    "failure",
    ["service", "transport", "timeout", "parse", "malformed-diagnostics", "stop"],
)
def test_feed_range_discovery_failure_preserves_attempts_and_public_error(range_discovery, recording, failure):
    harness = range_discovery
    seen = []
    harness.container._client_context = replace(
        harness.container._client_context,
        telemetry_handlers=(telemetry.CompletionHandler(seen.append),),
    )
    _, harness.payload = contribution_response(5)
    harness.payload["complete"] = False
    harness.payload["incomplete_reasons"] = ["metadata_diagnostics_unavailable"]
    expected = None
    if failure == "service":
        harness.status, harness.body = 404, {"message": "not found"}
        expected = CosmosResourceNotFoundError
    elif failure == "transport":
        harness.error, expected = (
            FakeTransportError("discovery failure"),
            ServiceResponseError,
        )
    elif failure == "timeout":
        harness.error, expected = TimeoutError("discovery timeout"), TimeoutError
    elif failure == "parse":
        harness.body, expected = {"PartitionKeyRanges": []}, ValueError
    elif failure == "stop":
        harness.error, expected = StopAsyncIteration("no result"), RuntimeError
    else:
        harness.payload = {"schema_version": 99}
    pager = harness.container.read_feed_ranges()
    if expected:
        with pytest.raises(expected) as caught:
            harness.collect(pager)
        if failure == "timeout":
            assert caught.value is harness.error
        if failure in ("transport", "stop"):
            assert caught.value.__cause__ is harness.error
        assert pager.get_response_headers() == {}
    else:
        assert len(harness.collect(pager)) == 2
    assert len(harness.calls) == len(seen) == len(discovery_spans(recording)) == 1
    assert seen[0].outcome == ("error" if expected else "success")
    (span,) = discovery_spans(recording)
    assert (span.status.status_code == trace.StatusCode.ERROR) == (expected is not None)
    assert "azure.cosmosdb.operation.request_count" not in span.attributes
    assert "azure.cosmosdb.operation.retained_request_count" not in span.attributes
    assert len(attempt_spans(recording)) == (0 if failure in ("stop", "malformed-diagnostics") else 2)
    assert all(child.parent.span_id == span.context.span_id for child in attempt_spans(recording))
    assert telemetry._OPERATION.get() is None


@pytest.mark.parametrize(
    "case",
    ["unconsumed", "bad-refresh", "continuation", "unsupported", "disabled-option"],
)
def test_feed_range_discovery_does_not_run_for_construction_or_rejected_inputs(range_discovery, recording, case):
    harness = range_discovery
    seen = []
    harness.container._client_context = replace(
        harness.container._client_context,
        telemetry_handlers=(telemetry.CompletionHandler(seen.append),),
    )
    if case == "bad-refresh":
        with pytest.raises(TypeError, match="force_refresh"):
            harness.container.read_feed_ranges(force_refresh="true")
    elif case in ("unsupported", "disabled-option"):
        kwargs = (
            {"unsupported_option": True} if case == "unsupported" else {"tracing_options": {"enabled": False}}
        )
        with pytest.raises(TypeError, match="read_feed_ranges"):
            harness.container.read_feed_ranges(**kwargs)
    else:
        pager = harness.container.read_feed_ranges()
        assert not seen
        if case == "continuation":
            with pytest.raises(ValueError, match="continuation"):
                pages = pager.by_page(continuation_token="not-supported")
                if harness.asynchronous:
                    asyncio.run(pages.__anext__())
                else:
                    next(pages)
    assert not harness.calls
    assert not seen
    assert not discovery_spans(recording)
    assert telemetry._OPERATION.get() is None


@pytest.mark.parametrize("failure", ["handler", "emitter", "optional-import"])
def test_feed_range_discovery_reporting_never_repeats_fetch(range_discovery, recording, monkeypatch, failure):
    harness = range_discovery
    seen = []
    handlers = (telemetry.CompletionHandler(seen.append, collect_attempts=True),)
    if failure == "handler":
        handlers = (telemetry.CompletionHandler(Mock(side_effect=ValueError("reporting"))),) + handlers
    elif failure == "emitter":
        monkeypatch.setattr(telemetry, "emit_attempts", Mock(side_effect=ValueError("reporting")))
    else:
        importer = builtins.__import__

        def without_otel(name, *args, **kwargs):
            if name == "opentelemetry":
                raise ImportError("optional tracing unavailable")
            return importer(name, *args, **kwargs)

        monkeypatch.setattr(builtins, "__import__", without_otel)
    harness.container._client_context = replace(harness.container._client_context, telemetry_handlers=handlers)
    pager = harness.container.read_feed_ranges()
    expected = harness.collect(pager)
    assert harness.replay(pager) == expected
    assert len(harness.calls) == len(seen) == 1 and seen[0].outcome == "success"
    assert not attempt_spans(recording)
    assert telemetry._OPERATION.get() is None


@pytest.mark.parametrize("enabled_at_fetch", [False, True])
def test_feed_range_discovery_uses_recording_settings_at_consumption(range_discovery, recording, enabled_at_fetch):
    harness = range_discovery
    settings.tracing_enabled = not enabled_at_fetch
    pager = harness.container.read_feed_ranges()
    assert not harness.calls
    settings.tracing_enabled = enabled_at_fetch
    assert len(harness.collect(pager)) == 2
    assert harness.calls[0][0] is enabled_at_fetch
    assert len(discovery_spans(recording)) == int(enabled_at_fetch)
    assert telemetry._OPERATION.get() is None


@pytest.mark.parametrize("item_runtime", ["sync"], indirect=True)
def test_feed_range_discovery_can_move_to_another_thread(range_discovery, recording):
    harness = range_discovery
    with trace.get_tracer("customer").start_as_current_span("producer"):
        pager = harness.container.read_feed_ranges()

    def consume():
        with trace.get_tracer("customer").start_as_current_span("worker") as parent:
            values = harness.collect(pager)
            assert telemetry._OPERATION.get() is None
            return values, parent.get_span_context().span_id

    with ThreadPoolExecutor(max_workers=1) as executor:
        values, parent_id = executor.submit(consume).result(timeout=5)
    assert len(values) == 2 and len(harness.calls) == 1
    assert discovery_spans(recording)[0].parent.span_id == parent_id
    assert harness.states[0].closed and telemetry._OPERATION.get() is None


@pytest.mark.parametrize("item_runtime", ["async"], indirect=True)
def test_feed_range_discovery_async_cancellation_allows_explicit_retry(range_discovery, recording):
    harness = range_discovery
    seen = []
    harness.container._client_context = replace(
        harness.container._client_context,
        telemetry_handlers=(telemetry.CompletionHandler(seen.append),),
    )

    async def run():
        harness.gate = asyncio.Event()
        pager = harness.container.read_feed_ranges()

        async def fetch():
            try:
                return await pager.by_page().__anext__()
            except asyncio.CancelledError as error:
                # Check the SDK boundary before Python 3.10 replaces the task's exception.
                assert str(error) == "stop discovery"
                raise

        with trace.get_tracer("customer").start_as_current_span("first_consumer") as first_parent:
            first = asyncio.create_task(fetch())
            await harness.gate.wait()
            # The rejected competing fetch must not join the in-flight operation.
            with pytest.raises(RuntimeError, match="concurrent"):
                await pager.by_page().__anext__()
            first.cancel("stop discovery")
            with pytest.raises(asyncio.CancelledError):
                await first
            assert first.cancelled()
        assert len(harness.calls) == len(seen) == 1 and seen[0].outcome == "cancelled"
        assert pager.get_response_headers() == {}
        assert telemetry._OPERATION.get() is None
        harness.gate = None
        with trace.get_tracer("customer").start_as_current_span("retry_consumer") as second_parent:
            assert len([value async for value in pager]) == 2
        spans = discovery_spans(recording)
        assert len(spans) == 2
        assert spans[0].parent.span_id == first_parent.get_span_context().span_id
        assert spans[1].parent.span_id == second_parent.get_span_context().span_id

    asyncio.run(run())
    assert len(harness.calls) == len(seen) == 2 and seen[1].outcome == "success"
    assert harness.states[0] is not harness.states[1] and all(s.closed for s in harness.states)


@pytest.fixture(name="range_subset")
def range_subset_harness(item_runtime, monkeypatch):
    harness = item_runtime
    harness.parent_range = {
        "Range": {
            "min": "",
            "max": "FF",
            "isMinInclusive": True,
            "isMaxInclusive": False,
        }
    }
    harness.child_range = {"Range": {**harness.parent_range["Range"], "min": "20", "max": "40"}}
    harness.connection = SimpleNamespace(_adapter=harness.backend, last_response_headers={"owned": "unchanged"})
    harness.container._response_state = harness.connection
    harness.result_body = {"IsSubset": True}
    harness.gate = None
    harness.states = []
    harness.forbidden = Mock(side_effect=AssertionError("Subset comparison accessed container metadata"))
    for name in ("read", "_get_properties", "feed_range_from_partition_key"):
        monkeypatch.setattr(harness.container, name, harness.forbidden)
    asynchronous = isinstance(harness.backend, binding_adapter.AsyncBindingAdapter)
    module = binding_adapter if asynchronous else sync_binding_adapter

    def dispatch(handle, prepared, timeout_seconds, include_attempts):
        assert handle == "test-driver"
        assert prepared.op == "is_feed_range_subset" and prepared.container_link == ""
        assert json.loads(prepared.body_bytes) == {
            "parent": harness.parent_range,
            "child": harness.child_range,
        }
        harness.calls.append((include_attempts, timeout_seconds))
        harness.prepared_requests.append(prepared)
        harness.states.append(telemetry._OPERATION.get())

    def complete(include_attempts):
        if harness.error is not None:
            raise harness.error
        response = (200, 0, {}, json.dumps(harness.result_body).encode(), None)
        response, payload = harness.transform((response, None))
        return (response, payload) if include_attempts else response

    def native(handle, prepared, *, timeout_seconds=None, include_attempts=False):
        dispatch(handle, prepared, timeout_seconds, include_attempts)
        return complete(include_attempts)

    async def native_async(handle, prepared, *, timeout_seconds=None, include_attempts=False):
        dispatch(handle, prepared, timeout_seconds, include_attempts)
        if harness.gate is not None:
            harness.gate.set()
            await asyncio.Future()
        await asyncio.sleep(0)
        return complete(include_attempts)

    monkeypatch.setattr(
        module._rust_module,
        "is_feed_range_subset_async" if asynchronous else "is_feed_range_subset",
        native_async if asynchronous else native,
        raising=False,
    )
    harness.compare = lambda: harness.invoke(
        harness.container.is_feed_range_subset,
        harness.parent_range,
        harness.child_range,
    )
    return harness


@pytest.mark.parametrize(
    "mode",
    [
        "enabled",
        "disabled",
        "handler-only",
        "sampled-out",
        "sampled-out-no-handlers",
        "disabled-no-handlers",
    ],
)
@pytest.mark.parametrize("result", [False, True])
def test_range_subset_records_operation_without_request_spans(range_subset, recording, mode, result):
    harness = range_subset
    harness.result_body = {"IsSubset": result}
    original = deepcopy((harness.parent_range, harness.child_range))
    headers = harness.connection.last_response_headers
    seen = []
    has_handlers = not mode.endswith("no-handlers")
    collect = mode in ("enabled", "handler-only", "sampled-out")
    harness.container._client_context = replace(
        harness.container._client_context,
        telemetry_handlers=(
            (telemetry.CompletionHandler(seen.append, collect_attempts=collect),) if has_handlers else ()
        ),
    )
    if mode in ("disabled", "disabled-no-handlers", "handler-only"):
        settings.tracing_enabled = False
    if mode.startswith("sampled-out"):
        recording.provider.sampler = ALWAYS_OFF
    with trace.get_tracer("customer").start_as_current_span("check_coverage") as outer:
        assert harness.compare() is result
        assert trace.get_current_span() is outer
    assert harness.calls == [(collect, None)]
    harness.backend._ensure_driver_handle.assert_called_once()
    harness.forbidden.assert_not_called()
    assert (harness.parent_range, harness.child_range) == original
    assert harness.connection.last_response_headers is headers and headers == {"owned": "unchanged"}
    assert len(seen) == int(has_handlers)
    if seen:
        assert seen[0].operation == "is_feed_range_subset" and seen[0].outcome == "success"
        assert seen[0].execution_duration_ns >= 0 and seen[0].diagnostics is None
    public = [s for s in recording.exporter.get_finished_spans() if s.name.startswith("ContainerProxy.")]
    assert len(public) == int(mode == "enabled")
    if public:
        span = public[0]
        assert span.name == "ContainerProxy.is_feed_range_subset" and span.kind is trace.SpanKind.INTERNAL
        assert span.parent.span_id == outer.get_span_context().span_id
        assert span.status.status_code is trace.StatusCode.UNSET and not span.events
        assert "azure.cosmosdb.operation.request_count" not in span.attributes
        assert "azure.cosmosdb.operation.retained_request_count" not in span.attributes
    assert not attempt_spans(recording)
    assert telemetry._OPERATION.get() is None


@pytest.mark.parametrize("side", ["parent_range", "child_range"])
@pytest.mark.parametrize("invalid", ["inverted", "nonhex", "missing", "flag", "extra", "type"])
def test_range_subset_rejects_unsupported_input_before_binding(range_subset, recording, side, invalid):
    harness = range_subset
    value = deepcopy(harness.child_range)
    if invalid == "inverted":
        value["Range"].update(min="40", max="20")
    elif invalid == "nonhex":
        value["Range"]["min"] = "GG"
    elif invalid == "missing":
        del value["Range"]["max"]
    elif invalid == "flag":
        value["Range"]["isMinInclusive"] = 1
    elif invalid == "extra":
        value["extra"] = "private-input"
    else:
        value = None
    setattr(harness, side, value)
    before = deepcopy(
        (
            harness.parent_range,
            harness.child_range,
            harness.connection.last_response_headers,
        )
    )
    seen = []
    harness.container._client_context = replace(
        harness.container._client_context,
        telemetry_handlers=(telemetry.CompletionHandler(seen.append),),
    )
    reason = {
        "inverted": "must not have reversed bounds",
        "nonhex": "must have hexadecimal string bounds of even length",
        "missing": "must contain range bounds and inclusion flags",
        "flag": "must have Boolean inclusion flags",
        "type": "must be a feed-range dictionary returned by the SDK",
    }.get(invalid, "must be an SDK-returned feed-range dictionary with only a 'Range' field")
    name = side.replace("_range", "_feed_range")
    # A flag that is not a Boolean, or a value that is not a dictionary, is the
    # wrong type and raises TypeError. The other bad values raise ValueError.
    error = TypeError if invalid in ("flag", "type") else ValueError
    with pytest.raises(error, match=re.escape(f"{name} {reason}")):
        harness.compare()
    assert not harness.calls
    harness.backend._ensure_driver_handle.assert_not_called()
    harness.forbidden.assert_not_called()
    assert (
        harness.parent_range,
        harness.child_range,
        harness.connection.last_response_headers,
    ) == before
    assert len(seen) == 1 and seen[0].outcome == "error" and seen[0].diagnostics is None
    (span,) = [s for s in recording.exporter.get_finished_spans() if s.name == "ContainerProxy.is_feed_range_subset"]
    assert span.status.status_code is trace.StatusCode.ERROR
    assert "private-input" not in repr((span.attributes, span.events, span.status.description))
    assert not attempt_spans(recording)
    assert telemetry._OPERATION.get() is None


@pytest.mark.parametrize(
    "failure",
    [
        "driver",
        "timeout",
        "transport",
        "validation",
        "parse",
        "response",
        "diagnostics",
    ],
)
def test_range_subset_error_completion_does_not_replay(range_subset, recording, failure):
    harness = range_subset
    seen = []
    harness.container._client_context = replace(
        harness.container._client_context,
        telemetry_handlers=(telemetry.CompletionHandler(seen.append),),
    )
    expected = ValueError
    if failure in ("driver", "validation"):
        harness.error = ValueError("controlled failure")
        if failure == "driver":
            harness.backend._ensure_driver_handle.side_effect = harness.error
    elif failure == "timeout":
        harness.error = TimeoutError("controlled timeout")
        expected = TimeoutError
    elif failure == "transport":
        harness.error = FakeTransportError("controlled failure")
        expected = ServiceResponseError
    elif failure == "parse":
        harness.result_body = {"IsSubset": 1}
    elif failure == "response":
        harness.transform = lambda pair: (None, pair[1])
        expected = BindingProtocolError
    else:
        harness.transform = lambda pair: (pair[0], {"schema_version": 99})
        expected = None
    headers = harness.connection.last_response_headers
    if expected is None:
        assert harness.compare() is True
    else:
        with pytest.raises(expected) as caught:
            harness.compare()
        if failure in ("driver", "timeout", "validation"):
            assert caught.value is harness.error
        elif failure == "transport":
            assert caught.value.__cause__ is harness.error
    assert len(harness.calls) == int(failure != "driver")
    assert harness.connection.last_response_headers is headers
    assert len(seen) == 1 and seen[0].outcome == ("error" if expected else "success")
    assert seen[0].diagnostics is None
    (span,) = [s for s in recording.exporter.get_finished_spans() if s.name == "ContainerProxy.is_feed_range_subset"]
    assert (span.status.status_code == trace.StatusCode.ERROR) == (expected is not None)
    assert "azure.cosmosdb.operation.request_count" not in span.attributes
    assert "azure.cosmosdb.operation.retained_request_count" not in span.attributes
    assert not attempt_spans(recording)
    assert telemetry._OPERATION.get() is None


@pytest.mark.parametrize("failure", ["handler", "emitter", "unavailable"])
@pytest.mark.parametrize("raises", [False, True])
def test_range_subset_reporting_preserves_original_outcome(range_subset, monkeypatch, failure, raises):
    harness = range_subset
    seen = []
    handlers = (telemetry.CompletionHandler(seen.append, collect_attempts=True),)
    if failure == "handler":
        handlers = (telemetry.CompletionHandler(Mock(side_effect=ValueError("reporter"))),) + handlers
    elif failure == "emitter":
        monkeypatch.setattr(telemetry, "emit_attempts", Mock(side_effect=ValueError("reporter")))
    else:
        importer = builtins.__import__

        def without_otel(name, *args, **kwargs):
            if name == "opentelemetry":
                raise ImportError("optional tracing unavailable")
            return importer(name, *args, **kwargs)

        monkeypatch.setattr(builtins, "__import__", without_otel)
    harness.container._client_context = replace(harness.container._client_context, telemetry_handlers=handlers)
    if raises:
        harness.error = ValueError("original")
        with pytest.raises(ValueError) as caught:
            harness.compare()
        assert caught.value is harness.error
    else:
        assert harness.compare() is True
    assert len(harness.calls) == len(seen) == 1
    assert seen[0].outcome == ("error" if raises else "success")
    assert telemetry._OPERATION.get() is None


def test_range_subset_completion_includes_result_parsing(range_subset, monkeypatch):
    from azure.cosmos._helpers import _feed_range_operations

    harness = range_subset
    seen = []
    harness.container._client_context = replace(
        harness.container._client_context,
        telemetry_handlers=(telemetry.CompletionHandler(seen.append),),
    )
    original = _feed_range_operations.parse_is_feed_range_subset_payload
    error = ValueError("result parsing")

    def parse(response):
        assert original(response) is True
        assert telemetry._OPERATION.get() is not None and not seen
        assert not telemetry._OPERATION.get().closed
        raise error

    monkeypatch.setattr(_feed_range_operations, "parse_is_feed_range_subset_payload", parse)
    with pytest.raises(ValueError) as caught:
        harness.compare()
    assert caught.value is error
    assert len(seen) == len(harness.calls) == 1 and seen[0].outcome == "error"


@pytest.mark.parametrize("disabled", [False, True])
def test_range_subset_masks_and_restores_outer_operation(range_subset, disabled):
    harness = range_subset
    with telemetry._operation_scope(harness.container, "create_item", {}, "create_item"):
        outer = telemetry._OPERATION.get()
        assert outer is not None
        settings.tracing_enabled = not disabled
        assert harness.compare() is True
        assert telemetry._OPERATION.get() is outer
        assert outer.collector.contributions == 0 and not outer.closed
        if disabled:
            assert harness.states == [None]
        else:
            assert harness.states[0] is not outer and harness.states[0].closed
            assert harness.states[0].collector.contributions == 1
        outer.finish()
    assert telemetry._OPERATION.get() is None


def test_range_subset_disabled_needs_no_optional_imports(range_subset, monkeypatch):
    import inspect

    harness = range_subset
    method = harness.container.is_feed_range_subset
    assert inspect.signature(method) == inspect.signature(method.__wrapped__).replace(
        parameters=list(inspect.signature(method.__wrapped__).parameters.values())[1:]
    )
    assert inspect.iscoroutinefunction(method) == isinstance(harness.backend, binding_adapter.AsyncBindingAdapter)
    settings.tracing_enabled = False
    importer = builtins.__import__

    def without_otel(name, *args, **kwargs):
        if name.startswith("opentelemetry"):
            raise AssertionError("Disabled subset operation imported optional tracing")
        return importer(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", without_otel)
    assert harness.compare() is True
    assert harness.calls == [(False, None)] and harness.states == [None]


@pytest.mark.parametrize("item_runtime", ["async"], indirect=True)
def test_range_subset_async_cancellation(range_subset):
    harness = range_subset
    seen = []
    harness.container._client_context = replace(
        harness.container._client_context,
        telemetry_handlers=(telemetry.CompletionHandler(seen.append),),
    )

    async def run():
        harness.gate = asyncio.Event()

        async def compare():
            try:
                return await harness.container.is_feed_range_subset(harness.parent_range, harness.child_range)
            except asyncio.CancelledError as error:
                assert str(error) == "subset cancellation"
                raise

        task = asyncio.create_task(compare())
        await harness.gate.wait()
        task.cancel("subset cancellation")
        with pytest.raises(asyncio.CancelledError):
            await task
        assert task.cancelled()
        assert telemetry._OPERATION.get() is None

    asyncio.run(run())
    assert len(harness.calls) == len(seen) == 1
    assert seen[0].outcome == "cancelled" and seen[0].diagnostics is None


@pytest.fixture(name="partition_key_range")
def partition_key_range_harness(item_runtime, monkeypatch):
    harness = item_runtime
    metadata = harness.container._client_context.container_metadata
    metadata.set_properties = Mock(wraps=metadata.set_properties)
    harness.connection = SimpleNamespace(
        _adapter=harness.backend,
        default_headers={},
        last_response_headers={},
        ReadContainer=Mock(side_effect=AssertionError("Unexpected connection read")),
    )
    harness.container._response_state = harness.connection
    harness.properties = deepcopy(CONTAINER_PROPERTIES)
    harness.range_body = {
        "Range": {
            "min": "ab",
            "max": "ab",
            "isMinInclusive": True,
            "isMaxInclusive": True,
        }
    }
    harness.expected_range = {"Range": {**harness.range_body["Range"], "min": "AB", "max": "AB"}}
    harness.range_payload = None
    harness.failure_stage = "feed_range_from_partition_key"
    harness.status = 200
    harness.gate = None
    harness.states = []
    asynchronous = isinstance(harness.backend, binding_adapter.AsyncBindingAdapter)
    module = binding_adapter if asynchronous else sync_binding_adapter
    suffix = "_async" if asynchronous else ""

    def dispatch(handle, prepared, timeout_seconds, include_attempts):
        assert handle == "test-driver"
        harness.calls.append((prepared.op, include_attempts, timeout_seconds))
        harness.prepared_requests.append(prepared)
        harness.states.append(telemetry._OPERATION.get())

    def complete(prepared, include_attempts):
        metadata = prepared.op == "read_container"
        _, payload = contribution_response(5)
        if not metadata:
            payload = deepcopy(harness.range_payload)
        if prepared.op == harness.failure_stage and harness.error is not None:
            if include_attempts and payload is not None:
                harness.error._cosmos_attempt_payload = payload
            raise harness.error
        body = harness.properties if metadata else harness.range_body
        status = harness.status if prepared.op == harness.failure_stage else 200
        response = (status, 0, {"etag": "range-etag"}, json.dumps(body).encode(), None)
        response, payload = harness.transform((response, payload))
        return (response, payload) if include_attempts else response

    def native(handle, prepared, *, timeout_seconds=None, include_attempts=False):
        dispatch(handle, prepared, timeout_seconds, include_attempts)
        return complete(prepared, include_attempts)

    async def native_async(handle, prepared, *, timeout_seconds=None, include_attempts=False):
        dispatch(handle, prepared, timeout_seconds, include_attempts)
        if harness.gate is not None and prepared.op == harness.failure_stage:
            harness.gate.set()
            await asyncio.Future()
        await asyncio.sleep(0)
        return complete(prepared, include_attempts)

    for operation in ("read_container", "feed_range_from_partition_key"):
        monkeypatch.setattr(
            module._rust_module,
            operation + suffix,
            native_async if asynchronous else native,
            raising=False,
        )
    harness.calculate = lambda key: harness.invoke(harness.container.feed_range_from_partition_key, key)
    return harness


@pytest.mark.parametrize("mode", ["enabled", "disabled", "sampled-out", "handler-only", "no-handlers"])
@pytest.mark.parametrize(
    "key_shape",
    ["scalar", "prefix", "null", "undefined-cold", "undefined-cached", "system"],
)
def test_partition_key_range_owns_executed_steps(partition_key_range, recording, mode, key_shape):
    from azure.cosmos.partition_key import NonePartitionKeyValue

    harness = partition_key_range
    key = {"scalar": "customer-17", "prefix": ["customer-17"], "null": None}.get(key_shape, NonePartitionKeyValue)
    original = deepcopy(key)
    if key_shape == "system":
        harness.properties["partitionKey"]["systemKey"] = True
    if key_shape == "undefined-cached":
        harness.container._client_context.container_metadata.properties[harness.container.container_link] = harness.properties
    seen = []
    harness.container._client_context = replace(
        harness.container._client_context,
        telemetry_handlers=(
            ()
            if mode == "no-handlers"
            else (telemetry.CompletionHandler(seen.append, collect_attempts=mode != "disabled"),)
        ),
    )
    if mode in ("disabled", "handler-only"):
        settings.tracing_enabled = False
    if mode == "sampled-out":
        recording.provider.sampler = ALWAYS_OFF
    with trace.get_tracer("customer").start_as_current_span("choose_range") as parent:
        assert harness.calculate(key) == harness.expected_range
        assert trace.get_current_span() is parent
    assert key == original
    metadata = key_shape in ("undefined-cold", "system")
    assert [call[0] for call in harness.calls] == (
        ["read_container", "feed_range_from_partition_key"] if metadata else ["feed_range_from_partition_key"]
    )
    assert all(call[1] == (mode != "disabled") for call in harness.calls)
    assert all(call[2] is None for call in harness.calls)
    assert harness.container._client_context.response_state.last_response_headers["etag"] == "range-etag"
    assert all(state is harness.states[0] and state.closed for state in harness.states)
    assert len(seen) == int(mode != "no-handlers")
    if seen:
        completion = seen[0]
        assert completion.operation == "feed_range_from_partition_key" and completion.outcome == "success"
        if metadata and mode != "disabled":
            assert completion.diagnostics is not None and not completion.diagnostics.complete
            assert len(completion.diagnostics.attempts) == 2
        else:
            assert completion.diagnostics is None
    spans = [span for span in recording.exporter.get_finished_spans() if span.name.startswith("ContainerProxy.")]
    assert len(spans) == int(mode in ("enabled", "no-handlers"))
    if spans:
        span = spans[0]
        assert span.name == "ContainerProxy.feed_range_from_partition_key"
        assert span.parent.span_id == parent.get_span_context().span_id
        assert span.status.status_code is trace.StatusCode.UNSET
        assert "azure.cosmosdb.operation.request_count" not in span.attributes
        assert "azure.cosmosdb.operation.retained_request_count" not in span.attributes
        assert "customer-17" not in repr((span.attributes, span.events))
        assert all(child.parent.span_id == span.context.span_id for child in attempt_spans(recording))
    assert len(attempt_spans(recording)) == (2 if metadata and spans else 0)
    harness.connection.ReadContainer.assert_not_called()
    assert telemetry._OPERATION.get() is None


@pytest.mark.parametrize("metadata", [False, True])
@pytest.mark.parametrize("failure", ["service", "transport", "timeout", "validation", "malformed", "payload"])
def test_partition_key_range_failure_keeps_prior_diagnostics(partition_key_range, recording, metadata, failure):
    from azure.cosmos.partition_key import NonePartitionKeyValue

    harness = partition_key_range
    _, payload = contribution_response(5)
    payload["complete"] = False
    payload["incomplete_reasons"] = ["metadata_diagnostics_unavailable"]
    harness.range_payload = payload
    seen = []
    harness.container._client_context = replace(
        harness.container._client_context,
        telemetry_handlers=(telemetry.CompletionHandler(seen.append),),
    )
    expected = None
    if failure == "service":
        harness.status = 404
        expected = CosmosResourceNotFoundError
    elif failure in ("transport", "timeout", "validation"):
        error_type = {
            "transport": FakeTransportError,
            "timeout": TimeoutError,
            "validation": ValueError,
        }[failure]
        harness.error = error_type("controlled calculation failure")
        expected = ServiceResponseError if failure == "transport" else error_type
    elif failure == "malformed":
        harness.range_body = {"Range": {"min": "ab"}}
        expected = ValueError
    else:
        harness.range_payload = {"schema_version": 99}
    key = NonePartitionKeyValue if metadata else "customer-17"
    if expected is None:
        assert harness.calculate(key) == harness.expected_range
    else:
        with pytest.raises(expected) as caught:
            harness.calculate(key)
        if failure in ("timeout", "validation"):
            assert caught.value is harness.error
        elif failure == "transport":
            assert caught.value.__cause__ is harness.error
    assert len(harness.calls) == 1 + metadata
    assert len(seen) == 1 and seen[0].outcome == ("success" if expected is None else "error")
    (span,) = [
        s for s in recording.exporter.get_finished_spans() if s.name == "ContainerProxy.feed_range_from_partition_key"
    ]
    assert (span.status.status_code is trace.StatusCode.ERROR) == (expected is not None)
    assert "azure.cosmosdb.operation.request_count" not in span.attributes
    assert "azure.cosmosdb.operation.retained_request_count" not in span.attributes
    # A validation ValueError carries its attempt diagnostics; only malformed telemetry is rejected.
    expected_attempts = 2 * (metadata + (failure != "payload"))
    assert len(attempt_spans(recording)) == expected_attempts
    assert telemetry._OPERATION.get() is None


@pytest.mark.parametrize("failure", ["metadata", "preparation", "driver", "parse"])
def test_partition_key_range_stops_at_failure(partition_key_range, monkeypatch, failure):
    from azure.cosmos.partition_key import NonePartitionKeyValue
    from azure.cosmos import _feed_range_requests

    harness = partition_key_range
    seen = []
    harness.container._client_context = replace(
        harness.container._client_context,
        telemetry_handlers=(telemetry.CompletionHandler(seen.append),),
    )
    error = ValueError("controlled failure")
    key = "customer-17"
    if failure == "metadata":
        key = NonePartitionKeyValue
        harness.failure_stage = "read_container"
        harness.error = error
    elif failure == "preparation":
        key = object()
        error = None
    elif failure == "driver":
        harness.backend._ensure_driver_handle.side_effect = error
    else:

        def parse(_):
            assert telemetry._OPERATION.get() is not None and not seen
            raise error

        monkeypatch.setattr(
            _feed_range_requests,
            "parse_partition_key_range_payload",
            parse,
        )
        from azure.cosmos._helpers import _feed_range_operations

        monkeypatch.setattr(_feed_range_operations, "parse_partition_key_range_payload", parse)
    with pytest.raises((TypeError, ValueError)) as caught:
        harness.calculate(key)
    if error is not None:
        assert caught.value is error
    assert len(harness.calls) == int(failure in ("metadata", "parse"))
    assert len(seen) == 1 and seen[0].outcome == "error"
    assert telemetry._OPERATION.get() is None


@pytest.mark.parametrize("failure", ["handler", "emitter", "unavailable"])
@pytest.mark.parametrize("raises", [False, True])
def test_partition_key_range_reporting_does_not_replay(partition_key_range, monkeypatch, failure, raises):
    harness = partition_key_range
    seen = []
    handlers = (telemetry.CompletionHandler(seen.append, collect_attempts=True),)
    if failure == "handler":
        handlers = (telemetry.CompletionHandler(Mock(side_effect=ValueError("reporter"))),) + handlers
    elif failure == "emitter":
        monkeypatch.setattr(telemetry, "emit_attempts", Mock(side_effect=ValueError("reporter")))
    else:
        importer = builtins.__import__

        def without_otel(name, *args, **kwargs):
            if name == "opentelemetry":
                raise ImportError("optional tracing unavailable")
            return importer(name, *args, **kwargs)

        monkeypatch.setattr(builtins, "__import__", without_otel)
    harness.container._client_context = replace(harness.container._client_context, telemetry_handlers=handlers)
    if raises:
        harness.error = ValueError("original calculation failure")
        with pytest.raises(ValueError) as caught:
            harness.calculate("customer-17")
        assert caught.value is harness.error
    else:
        assert harness.calculate("customer-17") == harness.expected_range
    assert len(harness.calls) == 1 and len(seen) == 1
    assert seen[0].outcome == ("error" if raises else "success")
    assert telemetry._OPERATION.get() is None


@pytest.mark.parametrize("enabled", [False, True])
def test_partition_key_range_preserves_read_override_and_signature(partition_key_range, monkeypatch, enabled):
    import inspect
    from azure.cosmos.partition_key import NonePartitionKeyValue

    harness = partition_key_range
    method = harness.container.feed_range_from_partition_key
    assert inspect.signature(method) == inspect.signature(method.__wrapped__).replace(
        parameters=list(inspect.signature(method.__wrapped__).parameters.values())[1:]
    )
    asynchronous = isinstance(harness.backend, binding_adapter.AsyncBindingAdapter)
    assert inspect.iscoroutinefunction(method) is asynchronous
    settings.tracing_enabled = enabled
    original = harness.container.read
    override = AsyncMock(wraps=original) if asynchronous else Mock(wraps=original)
    monkeypatch.setattr(harness.container, "read", override)
    assert harness.calculate(NonePartitionKeyValue) == harness.expected_range
    override.assert_called_once_with()
    assert [call[0] for call in harness.calls] == [
        "read_container",
        "feed_range_from_partition_key",
    ]
    assert telemetry._OPERATION.get() is None


@pytest.mark.parametrize("item_runtime", ["async"], indirect=True)
def test_partition_key_range_cancellation_preserves_completed_metadata(
    partition_key_range,
):
    from azure.cosmos.partition_key import NonePartitionKeyValue

    harness = partition_key_range
    seen = []
    harness.container._client_context = replace(
        harness.container._client_context,
        telemetry_handlers=(telemetry.CompletionHandler(seen.append),),
    )

    async def run():
        harness.gate = asyncio.Event()

        async def calculate():
            try:
                return await harness.container.feed_range_from_partition_key(NonePartitionKeyValue)
            except asyncio.CancelledError as error:
                assert str(error) == "range cancellation"
                raise

        task = asyncio.create_task(calculate())
        await harness.gate.wait()
        task.cancel("range cancellation")
        with pytest.raises(asyncio.CancelledError):
            await task
        assert task.cancelled()
        assert telemetry._OPERATION.get() is None

    asyncio.run(run())
    assert len(harness.calls) == 2 and len(seen) == 1
    assert seen[0].outcome == "cancelled"
    assert seen[0].diagnostics is not None and not seen[0].diagnostics.complete
    assert len(seen[0].diagnostics.attempts) == 2


@pytest.fixture(name="local_token")
def local_token_harness(item_runtime, monkeypatch):
    from azure.cosmos import container as sync_module
    from azure.cosmos.aio import _container as async_module
    from azure.cosmos._change_feed.feed_range_internal import FeedRangeInternalEpk
    from azure.cosmos._routing.routing_range import Range

    harness = item_runtime
    harness.module = async_module if isinstance(harness.backend, binding_adapter.AsyncBindingAdapter) else sync_module
    harness.target = FeedRangeInternalEpk(Range("AA", "DD", True, False)).to_dict()
    harness.pairs = [
        (deepcopy(harness.target), "0:1#54#3=50"),
        (deepcopy(harness.target), "0:1#51#3=52"),
    ]
    harness.connection = SimpleNamespace(last_response_headers={"untouched": "response"}, session=Mock())
    harness.container._response_state = harness.connection
    harness.forbidden = Mock(side_effect=AssertionError("Local calculation accessed backend or metadata"))
    for owner, name in (
        (harness.backend, "_ensure_driver_handle"),
        (harness.backend, "run_operation"),
        (harness.container, "read"),
        (harness.container, "_get_properties"),
    ):
        monkeypatch.setattr(owner, name, harness.forbidden)
    harness.combine = lambda: harness.invoke(harness.container.get_latest_session_token, harness.pairs, harness.target)
    return harness


@pytest.mark.parametrize("mode", ["enabled", "disabled", "sampled-out", "handler-only", "no-handlers"])
@pytest.mark.parametrize(
    "outcome",
    ["vector", "simple", "compound", "malformed", "no-overlap", "type", "regions"],
)
def test_latest_session_token_records_only_local_execution(  # pylint: disable=too-many-statements
    local_token, recording, monkeypatch, mode, outcome
):
    harness = local_token
    expected = "0:1#54#3=52"
    if outcome == "simple":
        harness.pairs = [(harness.target, "0:54"), (harness.target, "0:60")]
        expected = "0:60"
    elif outcome == "compound":
        harness.pairs = [
            (harness.target, "0:1#54#3=50,1:40"),
            (harness.target, "0:1#51#3=52,1:30"),
        ]
        expected += ",1:40"
    elif outcome == "malformed":
        harness.pairs[0] = (harness.target, "private-token-invalid")
    elif outcome == "no-overlap":
        harness.pairs = []
    elif outcome == "type":
        harness.pairs[0] = (harness.target, 17)
    elif outcome == "regions":
        harness.pairs = [
            (harness.target, "0:1#54#3=50"),
            (harness.target, "0:1#51#4=52"),
        ]
    before = deepcopy((harness.pairs, harness.target, harness.connection.last_response_headers))
    seen = []
    harness.container._client_context = replace(
        harness.container._client_context,
        telemetry_handlers=(
            () if mode == "no-handlers" else (telemetry.CompletionHandler(seen.append, collect_attempts=True),)
        ),
    )
    if mode in ("disabled", "handler-only"):
        settings.tracing_enabled = False
    elif mode == "sampled-out":
        recording.provider.sampler = ALWAYS_OFF
    original = harness.module.get_latest_session_token
    states = []

    def merge(pairs, target):
        state = telemetry._OPERATION.get()
        assert state and not state.closed and state.binding_operation == ()
        assert state.collector.contribution_limit == 0 and state.begin_contribution() is None
        for operation in ("get_latest_session_token", "read_container", "create_item"):
            assert telemetry.get_operation(harness.backend, operation) is None
        states.append(state)
        return original(pairs, target)

    monkeypatch.setattr(harness.module, "get_latest_session_token", merge)
    failed = outcome in ("malformed", "no-overlap", "type", "regions")
    with trace.get_tracer("customer").start_as_current_span("combine_observations") as parent:
        if failed:
            exception = {"type": TypeError, "regions": CosmosHttpResponseError}.get(outcome, ValueError)
            with pytest.raises(exception):
                harness.combine()
        else:
            assert harness.combine() == expected
        assert trace.get_current_span() is parent
    assert len(states) == 1 and states[0].closed
    if mode == "no-handlers":
        assert not seen
    else:
        assert len(seen) == 1 and seen[0].operation == "get_latest_session_token"
        assert seen[0].outcome == ("error" if failed else "success")
        assert seen[0].execution_duration_ns >= 0 and seen[0].diagnostics is None
    assert (
        harness.pairs,
        harness.target,
        harness.connection.last_response_headers,
    ) == before
    harness.connection.session.assert_not_called()
    harness.forbidden.assert_not_called()
    assert not harness.calls and not attempt_spans(recording)
    spans = [span for span in recording.exporter.get_finished_spans() if span.name.startswith("ContainerProxy.")]
    assert len(spans) == int(mode in ("enabled", "no-handlers"))
    if spans:
        span = spans[0]
        assert span.name == "ContainerProxy.get_latest_session_token" and span.kind == trace.SpanKind.INTERNAL
        assert span.parent.span_id == parent.get_span_context().span_id
        assert span.context.trace_id == parent.get_span_context().trace_id
        assert (span.status.status_code == trace.StatusCode.ERROR) is failed
        if failed:
            assert span.attributes["error.type"] == {
                "type": "TypeError",
                "regions": "azure.cosmos.exceptions.CosmosHttpResponseError",
            }.get(outcome, "ValueError")
        assert not any(key.startswith("azure.cosmosdb.") for key in span.attributes)
        exported = repr((span.attributes, span.events, span.status.description))
        for value in (
            "private-token-invalid",
            "1#54#3=50",
            "1#51#4=52",
            "1#51#3=52",
            expected,
        ):
            assert value not in exported
    assert telemetry._OPERATION.get() is None


@pytest.mark.parametrize("failure", ["handler", "emitter", "unavailable"])
@pytest.mark.parametrize("raises", [False, True])
def test_latest_session_token_reporting_preserves_original(local_token, recording, monkeypatch, failure, raises):
    harness = local_token
    seen = []
    handlers = (telemetry.CompletionHandler(seen.append, collect_attempts=True),)
    if failure == "handler":
        handlers = (telemetry.CompletionHandler(Mock(side_effect=RuntimeError("reporter"))),) + handlers
    elif failure == "emitter":
        monkeypatch.setattr(telemetry, "emit_attempts", Mock(side_effect=RuntimeError("reporter")))
    else:
        importer = builtins.__import__

        def without_otel(name, *args, **kwargs):
            if name == "opentelemetry":
                raise ImportError("optional tracing absent")
            return importer(name, *args, **kwargs)

        monkeypatch.setattr(builtins, "__import__", without_otel)
    harness.container._client_context = replace(harness.container._client_context, telemetry_handlers=handlers)
    cause = ValueError("private-cause")
    original = CosmosHttpResponseError(status_code=500, message="private-token")
    original.__cause__ = cause
    original.__context__ = cause
    helper = Mock(side_effect=original) if raises else Mock(wraps=harness.module.get_latest_session_token)
    monkeypatch.setattr(harness.module, "get_latest_session_token", helper)
    if raises:
        with pytest.raises(CosmosHttpResponseError) as caught:
            harness.combine()
        assert caught.value is original and caught.value.__cause__ is cause and caught.value.__context__ is cause
        assert "private-token" in str(caught.value)
    else:
        assert harness.combine() == "0:1#54#3=52"
    helper.assert_called_once()
    assert len(seen) == 1 and seen[0].outcome == ("error" if raises else "success")
    assert seen[0].diagnostics is None
    for span in recording.exporter.get_finished_spans():
        exported = repr((span.attributes, span.events, span.status.description))
        assert "private-token" not in exported and "private-cause" not in exported
    harness.forbidden.assert_not_called()
    assert telemetry._OPERATION.get() is None


@pytest.mark.parametrize("enabled", [False, True])
def test_latest_session_token_masks_and_restores_outer_operation(local_token, monkeypatch, enabled):
    harness = local_token
    settings.tracing_enabled = enabled
    seen = []
    harness.container._client_context = replace(
        harness.container._client_context,
        telemetry_handlers=(telemetry.CompletionHandler(seen.append, collect_attempts=True),),
    )
    helper = harness.module.get_latest_session_token
    states = []

    def merge(pairs, target):
        states.append(telemetry._OPERATION.get())
        assert telemetry.get_operation(harness.backend, "create_item") is None
        return helper(pairs, target)

    monkeypatch.setattr(harness.module, "get_latest_session_token", merge)

    async def run():
        with telemetry._operation_scope(harness.container, "create_item", {}, "create_item"):
            outer = telemetry._OPERATION.get()
            assert outer
            value = harness.container.get_latest_session_token(harness.pairs, harness.target)
            if isinstance(harness.backend, binding_adapter.AsyncBindingAdapter):
                value = await value
            assert value == "0:1#54#3=52"
            assert states[0] is not outer and states[0].closed
            assert telemetry._OPERATION.get() is outer and not outer.closed
            assert outer.collector.contributions == 0
            outer.finish()

    asyncio.run(run())
    assert [completion.operation for completion in seen] == [
        "get_latest_session_token",
        "create_item",
    ]
    assert all(completion.diagnostics is None for completion in seen)


def test_latest_session_token_signature_and_coroutine_are_preserved(local_token):
    import inspect

    method = local_token.container.get_latest_session_token
    assert list(inspect.signature(method).parameters) == [
        "feed_ranges_to_session_tokens",
        "target_feed_range",
    ]
    assert inspect.iscoroutinefunction(method) is isinstance(local_token.backend, binding_adapter.AsyncBindingAdapter)


def test_latest_session_token_disabled_needs_no_tracing_dependency(local_token, recording, monkeypatch):
    harness = local_token
    settings.tracing_enabled = False
    importer = builtins.__import__

    def forbid_otel(name, *args, **kwargs):
        if name.startswith("opentelemetry"):
            raise AssertionError("Disabled local calculation imported tracing")
        return importer(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", forbid_otel)
    assert harness.combine() == "0:1#54#3=52"
    assert not recording.exporter.get_finished_spans()
    harness.forbidden.assert_not_called()
    assert telemetry._OPERATION.get() is None


@pytest.mark.parametrize("item_runtime", ["async"], indirect=True)
def test_async_latest_session_token_cancellation_preserves_identity(local_token, monkeypatch):
    harness = local_token
    seen = []
    harness.container._client_context = replace(
        harness.container._client_context,
        telemetry_handlers=(telemetry.CompletionHandler(seen.append),),
    )
    original = asyncio.CancelledError()
    helper = Mock(side_effect=original)
    monkeypatch.setattr(harness.module, "get_latest_session_token", helper)
    with pytest.raises(asyncio.CancelledError) as caught:
        harness.combine()
    assert caught.value is original
    assert len(seen) == 1 and seen[0].outcome == "cancelled" and seen[0].diagnostics is None
    helper.assert_called_once()
    assert telemetry._OPERATION.get() is None


@pytest.fixture(name="delete")
def delete_harness(item_runtime):
    item_runtime.response_status = 204
    item_runtime.delete = lambda **kwargs: item_runtime.invoke(
        item_runtime.container.delete_item,
        ORDER["id"],
        partition_key=ORDER["customerId"],
        **kwargs,
    )
    return item_runtime


@pytest.fixture(name="container_read")
def container_read_harness(item_runtime):
    metadata = item_runtime.container._client_context.container_metadata
    metadata.set_properties = Mock(wraps=metadata.set_properties)
    item_runtime.response_status = 200
    item_runtime.connection = SimpleNamespace(
        _adapter=item_runtime.backend,
        ReadContainer=Mock(side_effect=AssertionError("Unexpected connection container read")),
        last_response_headers={},
    )
    item_runtime.container._response_state = item_runtime.connection
    item_runtime.read_properties = lambda **kwargs: item_runtime.invoke(item_runtime.container.read, **kwargs)
    return item_runtime


@pytest.fixture(name="container_delete")
def container_delete_harness(item_runtime):
    item_runtime.response_status = 204
    item_runtime.connection = SimpleNamespace(
        _adapter=item_runtime.backend,
        DeleteContainer=Mock(side_effect=AssertionError("Unexpected connection container delete")),
        ReadContainer=Mock(side_effect=AssertionError("Unexpected Python metadata read")),
        last_response_headers={},
    )
    proxy = (
        DatabaseProxy if isinstance(item_runtime.backend, binding_adapter.AsyncBindingAdapter) else SyncDatabaseProxy
    )
    item_runtime.database = proxy(
        item_runtime.connection,
        "sales",
        _client_context=item_runtime.container._client_context,
    )
    item_runtime.delete_container = lambda **kwargs: item_runtime.invoke(
        item_runtime.database.delete_container, "orders", **kwargs
    )
    return item_runtime


@pytest.fixture(name="database_read")
def database_read_harness(item_runtime):
    item_runtime.response_status = 200
    item_runtime.connection = SimpleNamespace(
        _adapter=item_runtime.backend,
        ReadDatabase=Mock(side_effect=AssertionError("Unexpected connection database read")),
        last_response_headers={},
    )
    proxy = (
        DatabaseProxy if isinstance(item_runtime.backend, binding_adapter.AsyncBindingAdapter) else SyncDatabaseProxy
    )
    item_runtime.database = proxy(
        item_runtime.connection,
        "sales",
        {"id": "prior-cache"},
        _client_context=item_runtime.container._client_context,
    )
    item_runtime.read_properties = lambda **kwargs: item_runtime.invoke(item_runtime.database.read, **kwargs)
    return item_runtime


@pytest.fixture(name="metadata_read", params=["container_read", "database_read"])
def metadata_read_harness(request, item_runtime):  # pylint: disable=unused-argument
    harness = request.getfixturevalue(request.param)
    harness.read_proxy = harness.container if request.param == "container_read" else harness.database
    harness.expected_properties = CONTAINER_PROPERTIES if request.param == "container_read" else DATABASE_PROPERTIES
    return harness


@pytest.fixture(name="database_throughput")
def database_throughput_harness(database_read, monkeypatch):  # pylint: disable=too-many-statements
    harness = database_read
    harness.operations = []
    harness.prepared_requests = []
    harness.properties = {**DATABASE_PROPERTIES, "_self": "dbs/database-rid/"}
    harness.database._properties = None
    harness.connection.default_headers = {}
    harness.connection.QueryOffers = Mock(side_effect=AssertionError("Unexpected connection offer read"))
    harness.offers = [{"id": "offer", "content": {"offerThroughput": 400}}]
    harness.statuses = {"read_database": 200, "get_throughput": 200}
    harness.errors = {}
    harness.returned_errors = {}
    harness.gate_operation = None
    harness.native_deadline = False
    harness.drained = []
    asynchronous = isinstance(harness.backend, binding_adapter.AsyncBindingAdapter)
    module = binding_adapter if asynchronous else sync_binding_adapter
    suffix = "_async" if asynchronous else ""

    def dispatch(handle, prepared, timeout_seconds, include_attempts):
        assert handle == "test-driver"
        harness.calls.append((include_attempts, timeout_seconds, dict(prepared.headers)))
        harness.operations.append(prepared.op)
        harness.prepared_requests.append(prepared)

    def complete(prepared, include_attempts):
        if prepared.op in harness.errors:
            raise harness.errors[prepared.op]
        status = harness.statuses[prepared.op]
        _, payload = contribution_response(5)
        payload["attempts"][-1]["driver_status_code"] = status
        body = harness.properties if prepared.op == "read_database" else {"Offers": harness.offers}
        if prepared.op == "replace_throughput":
            body = json.loads(prepared.body_bytes)
        response = (
            status,
            0,
            {"x-ms-request-charge": "2.5", "etag": "offer-etag"},
            json.dumps(body if status == 200 else {"message": "denied"}).encode(),
            "diagnostic-text",
        )
        response, payload = harness.transform((response, payload))
        if include_attempts and isinstance(payload, dict) and payload.get("schema_version") == 2:
            harness.payloads.append(payload)
        if prepared.op in harness.returned_errors:
            error = harness.returned_errors[prepared.op]
            if include_attempts:
                error._cosmos_attempt_payload = payload
            raise error
        return (response, payload) if include_attempts else response

    def native(handle, prepared, *, timeout_seconds=None, include_attempts=False):
        dispatch(handle, prepared, timeout_seconds, include_attempts)
        return complete(prepared, include_attempts)

    async def native_async(handle, prepared, *, timeout_seconds=None, include_attempts=False):
        dispatch(handle, prepared, timeout_seconds, include_attempts)
        if prepared.op == harness.gate_operation:
            harness.gate.set()
            try:
                if harness.native_deadline:
                    await asyncio.wait_for(asyncio.Future(), timeout=timeout_seconds)
                else:
                    await asyncio.Future()
            finally:
                harness.drained.append(prepared.op)
        await asyncio.sleep(0)
        return complete(prepared, include_attempts)

    for operation in ("read_database", "get_throughput", "replace_throughput"):
        monkeypatch.setattr(
            module._rust_module,
            operation + suffix,
            native_async if asynchronous else native,
            raising=False,
        )
    harness.get_throughput = lambda **kwargs: harness.invoke(harness.database.get_throughput, **kwargs)
    return harness


@pytest.fixture(name="database_throughput_replace")
def database_throughput_replace_harness(database_throughput):
    harness = database_throughput
    harness.offers[0]["_self"] = "offers/offer/"
    harness.offers[0]["offerVersion"] = "V2"
    harness.statuses["replace_throughput"] = 200
    harness.connection.ReplaceOffer = Mock(side_effect=AssertionError("Unexpected connection replacement"))
    harness.replace_throughput = lambda throughput=800, **kwargs: harness.invoke(
        harness.database.replace_throughput, throughput, **kwargs
    )
    return harness


@pytest.mark.parametrize("cached", [False, True])
@pytest.mark.parametrize(
    "outcome",
    [
        "manual",
        "manual-object",
        "autoscale",
        "no-offer",
        "hook-error",
        "metadata-error",
        "lookup-error",
        "write-error",
    ],
)
@pytest.mark.parametrize(
    "mode",
    [
        "enabled",
        "disabled",
        "global-disabled",
        "sampled-out",
        "merged",
        "handler-only",
        "attributes",
        "enable-call",
    ],
)
def test_database_throughput_replace_owns_all_executed_steps_rust(  # pylint: disable=too-many-statements,too-many-branches
    database_throughput_replace, recording, monkeypatch, cached, outcome, mode
):
    from azure.cosmos import ThroughputProperties

    # Telemetry ownership must not depend on clock resolution or deadline rounding.
    monkeypatch.setattr(_operation_deadline, "time", SimpleNamespace(monotonic=lambda: 100.0))
    monkeypatch.setattr("azure.cosmos._backend._binding_adapter_shared.time", _operation_deadline.time)
    monkeypatch.setattr("azure.cosmos._helpers._database_throughput.time", _operation_deadline.time)

    harness = database_throughput_replace
    if cached:
        harness.database._properties = deepcopy(harness.properties)
    throughput = 800
    if outcome == "manual-object":
        throughput = ThroughputProperties(offer_throughput=800)
    elif outcome == "autoscale":
        harness.offers[0]["content"] = {"offerAutopilotSettings": {"maxThroughput": 5000}}
        throughput = ThroughputProperties(auto_scale_max_throughput=6000)
    elif outcome == "no-offer":
        harness.offers = []
    elif outcome.endswith("-error") and outcome != "hook-error":
        operation = {
            "metadata-error": "read_database",
            "lookup-error": "get_throughput",
            "write-error": "replace_throughput",
        }[outcome]
        harness.statuses[operation] = 403
    before = deepcopy(harness.offers)
    seen, hooks = [], []
    harness.database._client_context = replace(
        harness.database._client_context,
        telemetry_handlers=(telemetry.CompletionHandler(seen.append, collect_attempts=mode == "handler-only"),),
    )
    kwargs = {"timeout": 10}
    if mode in ("global-disabled", "handler-only", "enable-call"):
        settings.tracing_enabled = False
    elif mode == "disabled":
        kwargs["tracing_options"] = {"enabled": False}
    elif mode == "sampled-out":
        recording.provider.sampler = ALWAYS_OFF
    elif mode == "merged":
        kwargs["merge_span"] = True
    if mode == "enable-call":
        kwargs["tracing_options"] = {"enabled": True}
    elif mode == "attributes":
        kwargs["tracing_options"] = {"attributes": {"test.context": "replacement"}}
        kwargs["tracing_attributes"] = {"test.kwargs": "replacement"}
    collect = mode in ("enabled", "handler-only", "attributes", "enable-call")
    expected_ops = ([] if cached else ["read_database"]) + [
        "get_throughput",
        "replace_throughput",
    ]
    failed = outcome in ("no-offer", "hook-error", "lookup-error", "write-error") or (
        outcome == "metadata-error" and not cached
    )
    if outcome == "metadata-error" and not cached:
        expected_ops = ["read_database"]
    elif outcome in ("no-offer", "lookup-error"):
        expected_ops = expected_ops[:-1]
    original = TimeoutError("customer hook failure")

    def hook(headers, body):
        state = telemetry._OPERATION.get()
        assert state and not state.closed and state.operation == "replace_throughput"
        assert state.collector.received == len(expected_ops) * int(collect)
        assert not seen and not attempt_spans(recording)
        hooks.append(deepcopy(body))
        headers.clear()
        body.clear()
        if outcome == "hook-error":
            raise original

    with trace.get_tracer("customer").start_as_current_span("set_capacity") as parent:
        if failed:
            expected_error = TimeoutError if outcome == "hook-error" else CosmosHttpResponseError
            with pytest.raises(expected_error) as caught:
                harness.replace_throughput(throughput, response_hook=hook, **kwargs)
            if outcome == "hook-error":
                assert caught.value is original
            else:
                assert caught.value.status_code == (404 if outcome == "no-offer" else 403)
        else:
            result = harness.replace_throughput(throughput, response_hook=hook, **kwargs)
            if outcome == "autoscale":
                assert result.auto_scale_max_throughput == 6000
            else:
                assert result.offer_throughput == 800
            assert result.get_response_headers()["etag"] == "offer-etag"
            assert result.get_response_headers()["x-ms-cosmos-sdk-diagnostics"] == "diagnostic-text"
        assert trace.get_current_span() is parent
    assert harness.operations == expected_ops and harness.offers == before
    assert len(seen) == 1 and seen[0].outcome == ("error" if failed else "success")
    assert seen[0].operation == "replace_throughput"
    assert len(hooks) == int(not failed or outcome == "hook-error")
    assert all(call[0] is collect and 0 < call[1] <= 10 for call in harness.calls)
    assert all(not any("tracing" in key or "test." in key for key in p.headers) for p in harness.prepared_requests)
    if expected_ops[-1] == "replace_throughput":
        prepared = harness.prepared_requests[-1]
        assert prepared.item_id == "offer"
        content = json.loads(prepared.body_bytes)["content"]
        if outcome == "autoscale":
            assert content["offerAutopilotSettings"]["maxThroughput"] == 6000
        else:
            assert content["offerThroughput"] == 800
    if collect:
        assert seen[0].diagnostics.complete and seen[0].diagnostics.request_count == 5 * len(expected_ops)
    else:
        assert seen[0].diagnostics is None
    if mode in ("enabled", "attributes", "enable-call"):
        operation = assert_composed_attempts(
            harness,
            recording,
            parent,
            failed=failed,
            owner="DatabaseProxy",
            operation_name="replace_throughput",
        )
        if mode == "attributes":
            assert operation.attributes["test.context"] == operation.attributes["test.kwargs"] == "replacement"
    else:
        assert not attempt_spans(recording)
    harness.connection.ReadDatabase.assert_not_called()
    harness.connection.QueryOffers.assert_not_called()
    harness.connection.ReplaceOffer.assert_not_called()
    assert telemetry._OPERATION.get() is None and telemetry._DELEGATED_CALL.get() is None


@pytest.mark.parametrize("stage", ["read_database", "get_throughput", "replace_throughput"])
@pytest.mark.parametrize("returned", [False, True])
@pytest.mark.parametrize("failure", ["timeout", "transport"])
def test_database_throughput_replace_keeps_error_and_prior_attempts_rust(
    database_throughput_replace, recording, stage, returned, failure
):
    harness = database_throughput_replace
    original = TimeoutError("binding timeout") if failure == "timeout" else FakeTransportError("driver failure")
    (harness.returned_errors if returned else harness.errors)[stage] = original
    hook = Mock()
    with trace.get_tracer("customer").start_as_current_span("set_capacity") as parent:
        with pytest.raises(CosmosClientTimeoutError if failure == "timeout" else ServiceResponseError) as caught:
            harness.replace_throughput(timeout=10, response_hook=hook)
        assert caught.value.__cause__ is original
    assert (
        harness.operations
        == ["read_database", "get_throughput", "replace_throughput"][
            : ["read_database", "get_throughput", "replace_throughput"].index(stage) + 1
        ]
    )
    hook.assert_not_called()
    assert_composed_attempts(
        harness,
        recording,
        parent,
        failed=True,
        complete=returned,
        owner="DatabaseProxy",
        operation_name="replace_throughput",
    )
    harness.connection.ReplaceOffer.assert_not_called()


@pytest.mark.parametrize(
    "failure",
    ["partial", "missing", "invalid", "emitter", "handler", "body", "write-body"],
)
@pytest.mark.parametrize("hook_error", [False, True])
def test_database_throughput_replace_reporting_never_replays_rust(
    database_throughput_replace, recording, monkeypatch, failure, hook_error
):
    harness = database_throughput_replace
    seen = []
    handlers = (telemetry.CompletionHandler(seen.append),)
    if failure == "partial":
        harness.transform = lambda result: (
            result[0],
            {
                **result[1],
                "complete": False,
                "incomplete_reasons": ["metadata_diagnostics_unavailable"],
            },
        )
    elif failure == "missing":
        harness.transform = lambda result: (result[0], None)
    elif failure == "invalid":
        harness.transform = lambda result: (result[0], {"schema_version": 999})
    elif failure == "emitter":
        monkeypatch.setattr(telemetry, "emit_attempts", Mock(side_effect=RuntimeError("reporter")))
    elif failure == "handler":
        handlers = (telemetry.CompletionHandler(Mock(side_effect=RuntimeError("reporter"))),) + handlers
    elif failure == "body":
        harness.offers = "invalid"
    elif failure == "write-body":

        def malformed_write(result):
            response, payload = result
            if harness.operations[-1] == "replace_throughput":
                response = (*response[:3], b"not-json", response[4])
            return response, payload

        harness.transform = malformed_write
    harness.database._client_context = replace(harness.database._client_context, telemetry_handlers=handlers)
    original = ValueError("customer callback error")
    hook = Mock(side_effect=original if hook_error else None)
    with trace.get_tracer("customer").start_as_current_span("set_capacity") as parent:
        if hook_error or failure in ("body", "write-body"):
            with pytest.raises(ValueError) as caught:
                harness.replace_throughput(response_hook=hook)
            if failure not in ("body", "write-body"):
                assert caught.value is original
        else:
            assert harness.replace_throughput(response_hook=hook).offer_throughput == 800
    assert len(harness.calls) == (2 if failure == "body" else 3)
    assert len(seen) == 1 and seen[0].outcome == (
        "error" if hook_error or failure in ("body", "write-body") else "success"
    )
    assert hook.call_count == int(failure not in ("body", "write-body"))
    if failure == "partial":
        assert not seen[0].diagnostics.complete
        assert_composed_attempts(
            harness,
            recording,
            parent,
            failed=hook_error,
            complete=False,
            owner="DatabaseProxy",
            operation_name="replace_throughput",
        )
    elif failure in ("missing", "invalid"):
        assert seen[0].diagnostics is None and not attempt_spans(recording)
    elif failure == "write-body":
        assert_composed_attempts(
            harness,
            recording,
            parent,
            failed=True,
            owner="DatabaseProxy",
            operation_name="replace_throughput",
        )
    harness.connection.ReplaceOffer.assert_not_called()


@pytest.mark.parametrize("item_runtime", ["async"], indirect=True)
@pytest.mark.parametrize("stage", ["read_database", "get_throughput", "replace_throughput"])
@pytest.mark.parametrize("cancel", [False, True])
def test_async_database_throughput_replace_drains_interrupted_step_rust(
    database_throughput_replace, recording, stage, cancel
):
    harness = database_throughput_replace
    seen = []
    harness.database._client_context = replace(
        harness.database._client_context,
        telemetry_handlers=(telemetry.CompletionHandler(seen.append),),
    )
    hook = Mock()

    async def run():
        harness.gate = asyncio.Event()
        harness.gate_operation = stage
        with trace.get_tracer("customer").start_as_current_span("set_capacity") as parent:
            task = asyncio.create_task(harness.database.replace_throughput(800, timeout=1, response_hook=hook))
            await asyncio.wait_for(harness.gate.wait(), timeout=5)
            if cancel:
                task.cancel()
            with pytest.raises(asyncio.CancelledError if cancel else CosmosClientTimeoutError):
                await asyncio.wait_for(task, timeout=5)
        return parent

    parent = asyncio.run(run())
    assert harness.drained == [stage] and len(seen) == 1
    assert seen[0].outcome == ("cancelled" if cancel else "error")
    hook.assert_not_called()
    assert_composed_attempts(
        harness,
        recording,
        parent,
        failed=not cancel or settings.tracing_implementation() is not None,
        complete=False,
        owner="DatabaseProxy",
        operation_name="replace_throughput",
    )
    assert telemetry._OPERATION.get() is None and telemetry._DELEGATED_CALL.get() is None


@pytest.mark.parametrize("expire_stage", [None, 0, 1, 2, 3])
def test_database_throughput_replace_preserves_shared_budget_rust(
    database_throughput_replace, recording, monkeypatch, expire_stage
):
    from azure.cosmos._backend import _binding_adapter_shared
    from azure.cosmos._helpers import _database_throughput

    harness = database_throughput_replace
    clock = [100.0]
    clock_module = SimpleNamespace(monotonic=lambda: clock[0])
    for module in (_binding_adapter_shared, _operation_deadline, _database_throughput):
        monkeypatch.setattr(module, "time", clock_module)
    asynchronous = isinstance(harness.backend, binding_adapter.AsyncBindingAdapter)
    module = binding_adapter if asynchronous else sync_binding_adapter
    suffix = "_async" if asynchronous else ""
    native = getattr(module._rust_module, "get_throughput" + suffix)

    def setup(*, deadline=None):
        assert deadline == (None if asynchronous else 105.0)
        clock[0] += 10 if len(harness.calls) == expire_stage else 1
        return "test-driver"

    def dispatch(handle, prepared, **kwargs):
        result = native(handle, prepared, **kwargs)
        clock[0] += 6 if expire_stage == 3 and prepared.op == "replace_throughput" else 0.25
        return result

    async def dispatch_async(handle, prepared, **kwargs):
        result = await native(handle, prepared, **kwargs)
        clock[0] += 6 if expire_stage == 3 and prepared.op == "replace_throughput" else 0.25
        return result

    monkeypatch.setattr(
        harness.backend,
        "_ensure_driver_handle",
        AsyncMock(side_effect=setup) if asynchronous else setup,
    )
    for operation in ("read_database", "get_throughput", "replace_throughput"):
        monkeypatch.setattr(
            module._rust_module,
            operation + suffix,
            dispatch_async if asynchronous else dispatch,
        )
    hook = Mock()
    with trace.get_tracer("customer").start_as_current_span("set_capacity") as parent:
        if expire_stage is None:
            assert harness.replace_throughput(timeout=5, response_hook=hook).offer_throughput == 800
        else:
            with pytest.raises(CosmosClientTimeoutError):
                harness.replace_throughput(timeout=5, response_hook=hook)
    assert [call[1] for call in harness.calls] == [4.0, 2.75, 1.5][:expire_stage]
    assert hook.call_count == int(expire_stage is None)
    assert_composed_attempts(
        harness,
        recording,
        parent,
        failed=expire_stage is not None,
        complete=expire_stage in (None, 3),
        owner="DatabaseProxy",
        operation_name="replace_throughput",
    )


@pytest.mark.parametrize("cached", [False, True])
@pytest.mark.parametrize("with_timeout", [False, True])
def test_database_throughput_replace_keeps_overrides_rust(
    database_throughput_replace, recording, monkeypatch, cached, with_timeout
):
    harness = database_throughput_replace
    if cached:
        harness.database._properties = harness.properties
    mock = AsyncMock if isinstance(harness.backend, binding_adapter.AsyncBindingAdapter) else Mock
    get_properties = mock(wraps=harness.database._get_properties)
    read = mock(wraps=harness.database.read)
    monkeypatch.setattr(harness.database, "_get_properties", get_properties)
    monkeypatch.setattr(harness.database, "read", read)
    assert harness.replace_throughput(**({"timeout": 10} if with_timeout else {})).offer_throughput == 800
    assert get_properties.call_count == 1 and read.call_count == int(not cached and not with_timeout)
    if with_timeout:
        assert get_properties.call_args.kwargs["deadline"] is not None
    else:
        assert not get_properties.call_args.kwargs
    public = [s for s in recording.exporter.get_finished_spans() if s.name.startswith("DatabaseProxy.")]
    assert len(public) == 1 and public[0].name == "DatabaseProxy.replace_throughput"


@pytest.mark.parametrize("cached", [False, True])
def test_database_throughput_replace_disabled_masks_internal_read_rust(database_throughput_replace, recording, cached):
    harness = database_throughput_replace
    if cached:
        harness.database._properties = harness.properties
    assert harness.replace_throughput(tracing_options={"enabled": False}).offer_throughput == 800
    assert not recording.exporter.get_finished_spans() and not any(call[0] for call in harness.calls)


@pytest.mark.parametrize(
    "throughput,kwargs",
    [
        ("bad", {}),
        (800, {"timeout": 0.5}),
        (800, {"response_hook": 17}),
        (800, {"unsupported": True}),
    ],
)
def test_database_throughput_replace_preflight_precedes_metadata_rust(database_throughput_replace, throughput, kwargs):
    with pytest.raises((TypeError, ValueError)):
        database_throughput_replace.replace_throughput(throughput, **kwargs)
    assert not database_throughput_replace.calls


@pytest.mark.parametrize("cached", [False, True])
def test_database_throughput_replace_sequence_is_bounded_and_owned_rust(database_throughput_replace, cached):
    harness = database_throughput_replace
    alternatives = telemetry.BindingAlternatives(
        (
            ("read_database", "get_throughput", "replace_throughput"),
            ("get_throughput", "replace_throughput"),
        )
    )
    harness.database._client_context = replace(
        harness.database._client_context,
        telemetry_handlers=(telemetry.CompletionHandler(Mock(), collect_attempts=True),),
    )
    path = alternatives.paths[int(cached)]

    async def run():
        with telemetry._operation_scope(harness.database, "replace_throughput", {}, alternatives):
            state = telemetry._OPERATION.get()
            for expected in path:

                async def inherited(operation):
                    assert telemetry.get_operation(harness.backend, operation) is None

                await asyncio.create_task(inherited(expected))
                with ThreadPoolExecutor(max_workers=1) as pool:
                    assert (
                        pool.submit(
                            copy_context().run,
                            telemetry.get_operation,
                            harness.backend,
                            expected,
                        ).result()
                        is None
                    )
                assert telemetry.get_operation(object(), expected) is None
                assert telemetry.get_operation(harness.backend, "delete_database") is None
                assert telemetry.get_operation(harness.backend, expected) is state
                state.begin_contribution().response(contribution_response(5))
            assert state.collector.contributions == state.collector.contribution_limit == len(path)
            assert telemetry.get_operation(harness.backend, "replace_throughput") is None
            state.finish()

    asyncio.run(run())


@pytest.fixture(name="container_throughput", params=["get_throughput", "replace_throughput"])
def container_throughput_harness(item_runtime, monkeypatch, request):  # pylint: disable=too-many-statements
    harness = item_runtime
    harness.operation = request.param
    harness.replacement = 800
    harness.expected_throughput = 800 if harness.operation == "replace_throughput" else 400
    harness.operations = []
    harness.prepared_requests = []
    harness.old_properties = {
        **CONTAINER_PROPERTIES,
        "_rid": "old",
        "_self": "dbs/db/colls/old/",
    }
    harness.new_properties = {
        **harness.old_properties,
        "_rid": "new",
        "_self": "dbs/db/colls/new/",
    }
    harness.offer_body = {
        "Offers": [
            {
                "id": "offer",
                "_self": "offers/offer/",
                "offerVersion": "V2",
                "content": {"offerThroughput": 400},
            }
        ]
    }
    harness.plan = []
    harness.errors = {}
    harness.returned_errors = {}
    harness.gate_stage = None
    harness.native_deadline = False
    harness.drained = []
    metadata = harness.container._client_context.container_metadata
    metadata.set_properties = Mock(wraps=metadata.set_properties)
    harness.connection = SimpleNamespace(
        _adapter=harness.backend,
        default_headers={},
        last_response_headers={},
        ReadContainer=Mock(side_effect=AssertionError("Unexpected connection container read")),
        QueryOffers=Mock(side_effect=AssertionError("Unexpected connection offer query")),
        ReplaceOffer=Mock(side_effect=AssertionError("Unexpected connection offer replacement")),
    )
    harness.container._response_state = harness.connection
    asynchronous = isinstance(harness.backend, binding_adapter.AsyncBindingAdapter)
    module = binding_adapter if asynchronous else sync_binding_adapter
    suffix = "_async" if asynchronous else ""

    def dispatch(handle, prepared, timeout_seconds, include_attempts):
        assert handle == "test-driver"
        index = len(harness.calls)
        assert index < len(harness.plan), "Unexpected additional request"
        assert prepared.op == harness.plan[index][0]
        harness.calls.append((include_attempts, timeout_seconds, dict(prepared.headers)))
        harness.operations.append(prepared.op)
        harness.prepared_requests.append(prepared)
        return index

    def complete(index, include_attempts):
        if index in harness.errors:
            raise harness.errors[index]
        _, status, substatus, body = harness.plan[index]
        if harness.plan[index][0] == "replace_throughput" and status == 200:
            body = json.loads(harness.prepared_requests[index].body_bytes)
        _, payload = contribution_response(5)
        payload["attempts"][-1]["driver_status_code"] = status
        response = (
            status,
            substatus,
            {
                "etag": "offer-etag",
                "x-ms-request-charge": "2.5",
                "x-ms-substatus": str(substatus),
            },
            json.dumps(body).encode(),
            "diagnostic-text",
        )
        response, payload = harness.transform((response, payload))
        if include_attempts and isinstance(payload, dict) and payload.get("schema_version") == 2:
            harness.payloads.append(payload)
        if index in harness.returned_errors:
            error = harness.returned_errors[index]
            if include_attempts:
                error._cosmos_attempt_payload = payload
            raise error
        return (response, payload) if include_attempts else response

    def native(handle, prepared, *, timeout_seconds=None, include_attempts=False):
        index = dispatch(handle, prepared, timeout_seconds, include_attempts)
        return complete(index, include_attempts)

    async def native_async(handle, prepared, *, timeout_seconds=None, include_attempts=False):
        index = dispatch(handle, prepared, timeout_seconds, include_attempts)
        if index == harness.gate_stage:
            harness.gate.set()
            try:
                if harness.native_deadline:
                    await asyncio.wait_for(asyncio.Future(), timeout=timeout_seconds)
                else:
                    await asyncio.Future()
            finally:
                harness.drained.append(index)
        await asyncio.sleep(0)
        return complete(index, include_attempts)

    for operation in ("read_container", "get_throughput", "replace_throughput"):
        monkeypatch.setattr(
            module._rust_module,
            operation + suffix,
            native_async if asynchronous else native,
            raising=False,
        )
    harness.run_throughput = lambda **kwargs: harness.invoke(
        getattr(harness.container, harness.operation),
        *((harness.replacement,) if harness.operation == "replace_throughput" else ()),
        **kwargs,
    )
    return harness


def configure_container_throughput(harness, cached=False, flow="success"):
    configure_container_offer_lookup(harness, cached, flow)
    if harness.operation == "replace_throughput" and flow in (
        "success",
        "autoscale",
        "hook-error",
        "recreated",
        "rid-recreated",
    ):
        if flow == "autoscale":
            from azure.cosmos import ThroughputProperties

            harness.replacement = ThroughputProperties(auto_scale_max_throughput=6000)
        harness.plan.append(("replace_throughput", 200, 0, None))


def configure_container_offer_lookup(harness, cached, flow):
    if cached:
        harness.container._client_context.container_metadata.properties[harness.container.container_link] = deepcopy(
            harness.old_properties
        )
    else:
        harness.plan.append(("read_container", 200, 0, harness.old_properties))
    if flow in ("success", "autoscale", "hook-error", "forbidden", "malformed"):
        body = harness.offer_body
        if flow == "autoscale":
            body = deepcopy(body)
            body["Offers"][0]["content"] = {"offerAutopilotSettings": {"maxThroughput": 5000}}
        elif flow == "malformed":
            body = {"Offers": "invalid"}
        harness.plan.append(("get_throughput", 403 if flow == "forbidden" else 200, 0, body))
        return
    status, substatus = 200, 0
    if flow.startswith("rid-"):
        from azure.cosmos.http_constants import SubStatusCodes

        status = 400
        substatus = SubStatusCodes.COLLECTION_RID_MISMATCH
    harness.plan.append(("get_throughput", status, substatus, {"Offers": []}))
    changed = flow in ("recreated", "rid-recreated", "retry-forbidden", "retry-empty")
    harness.plan.append(
        (
            "read_container",
            404 if flow == "refresh-missing" else 200,
            0,
            harness.new_properties if changed else harness.old_properties,
        )
    )
    if changed:
        harness.plan.append(
            (
                "get_throughput",
                403 if flow == "retry-forbidden" else 200,
                0,
                {"Offers": []} if flow == "retry-empty" else harness.offer_body,
            )
        )


@pytest.mark.parametrize("cached", [False, True])
@pytest.mark.parametrize(
    "flow",
    [
        "success",
        "autoscale",
        "hook-error",
        "forbidden",
        "malformed",
        "recreated",
        "rid-recreated",
        "unchanged-empty",
        "rid-unchanged",
        "refresh-missing",
        "retry-forbidden",
        "retry-empty",
    ],
)
@pytest.mark.parametrize(
    "mode",
    [
        "enabled",
        "disabled",
        "global-disabled",
        "sampled-out",
        "merged",
        "handler-only",
        "attributes",
        "enable-call",
    ],
)
def test_container_throughput_owns_lookup_and_recovery_rust(  # pylint: disable=too-many-statements,too-many-branches
    container_throughput, recording, cached, flow, mode
):
    harness = container_throughput
    configure_container_throughput(harness, cached, flow)
    seen, hooks = [], []
    harness.container._client_context = replace(
        harness.container._client_context,
        telemetry_handlers=(telemetry.CompletionHandler(seen.append, collect_attempts=mode == "handler-only"),),
    )
    kwargs = {"timeout": 10}
    if mode in ("global-disabled", "handler-only", "enable-call"):
        settings.tracing_enabled = False
    elif mode == "disabled":
        kwargs["tracing_options"] = {"enabled": False}
    elif mode == "sampled-out":
        recording.provider.sampler = ALWAYS_OFF
    elif mode == "merged":
        kwargs["merge_span"] = True
    if mode == "enable-call":
        kwargs["tracing_options"] = {"enabled": True}
    elif mode == "attributes":
        kwargs["tracing_options"] = {"attributes": {"test.context": "container-throughput"}}
        kwargs["tracing_attributes"] = {"test.kwargs": "container-throughput"}
    collect = mode in ("enabled", "handler-only", "attributes", "enable-call")
    original = CosmosResourceNotFoundError(status_code=404, sub_status=10004, message="hook error")

    def hook(headers, body):
        state = telemetry._OPERATION.get()
        assert state and not state.closed and state.operation == harness.operation
        assert state.collector.received == len(harness.plan) * int(collect)
        assert not seen and not attempt_spans(recording)
        hooks.append(deepcopy(body))
        headers.clear()
        body.clear()
        if flow == "hook-error":
            raise original

    failed = flow not in ("success", "autoscale", "recreated", "rid-recreated")
    with trace.get_tracer("customer").start_as_current_span("read_budget") as parent:
        if failed:
            with pytest.raises(ValueError if flow == "malformed" else CosmosHttpResponseError) as caught:
                harness.run_throughput(response_hook=hook, **kwargs)
            if flow == "hook-error":
                assert caught.value is original
            elif flow in ("unchanged-empty", "retry-empty"):
                assert caught.value.status_code == 404 and caught.value.sub_status == 10004
        else:
            result = harness.run_throughput(response_hook=hook, **kwargs)
            if flow == "autoscale":
                assert result.auto_scale_max_throughput == (6000 if harness.operation == "replace_throughput" else 5000)
            else:
                assert result.offer_throughput == harness.expected_throughput
            assert result.get_response_headers()["etag"] == "offer-etag"
            assert result.get_response_headers()["x-ms-cosmos-sdk-diagnostics"] == "diagnostic-text"
        assert trace.get_current_span() is parent
    assert harness.operations == [step[0] for step in harness.plan]
    assert all(call[0] is collect for call in harness.calls)
    queries = [p for p in harness.prepared_requests if p.op == "get_throughput"]
    assert all(p.settings.timeout_seconds == 10 for p in queries)
    assert [json.loads(p.body_bytes)["parameters"][0]["value"] for p in queries] == [
        harness.old_properties["_self"],
        harness.new_properties["_self"],
    ][: len(queries)]
    assert [wire_headers(p)["x-ms-cosmos-intended-collection-rid"] for p in queries] == ["old", "new"][: len(queries)]
    assert len(hooks) == int(not failed or flow == "hook-error")
    assert len(seen) == 1 and seen[0].operation == harness.operation
    assert seen[0].outcome == ("error" if failed else "success")
    if collect:
        assert seen[0].diagnostics.complete and seen[0].diagnostics.request_count == 5 * len(harness.plan)
    else:
        assert seen[0].diagnostics is None
    if mode in ("enabled", "attributes", "enable-call"):
        operation = assert_composed_attempts(
            harness,
            recording,
            parent,
            failed=failed,
            owner="ContainerProxy",
            operation_name=harness.operation,
        )
        if mode == "attributes":
            assert operation.attributes["test.context"] == operation.attributes["test.kwargs"] == "container-throughput"
    else:
        assert not attempt_spans(recording)
    harness.connection.ReadContainer.assert_not_called()
    harness.connection.QueryOffers.assert_not_called()
    harness.connection.ReplaceOffer.assert_not_called()
    assert harness.offer_body["Offers"][0]["content"] == {"offerThroughput": 400}
    writes = [p for p in harness.prepared_requests if p.op == "replace_throughput"]
    assert len(writes) == int(harness.operation == "replace_throughput" and (not failed or flow == "hook-error"))
    if writes:
        assert writes[0].item_id == "offer"
        content = json.loads(writes[0].body_bytes)["content"]
        assert content == (
            {"offerAutopilotSettings": {"maxThroughput": 6000}} if flow == "autoscale" else {"offerThroughput": 800}
        )
    assert telemetry._OPERATION.get() is None and telemetry._DELEGATED_CALL.get() is None


CONTAINER_THROUGHPUT_STAGES = [
    (operation, stage)
    for operation, stage_count in (("get_throughput", 4), ("replace_throughput", 5))
    for stage in range(stage_count)
]


@pytest.mark.parametrize("container_throughput,stage", CONTAINER_THROUGHPUT_STAGES, indirect=["container_throughput"])
@pytest.mark.parametrize("returned", [False, True])
@pytest.mark.parametrize("failure", ["timeout", "transport"])
def test_container_throughput_failure_preserves_prior_attempts_rust(
    container_throughput, recording, stage, returned, failure
):
    harness = container_throughput
    configure_container_throughput(harness, flow="recreated")
    error = TimeoutError("binding deadline") if failure == "timeout" else FakeTransportError("driver error")
    (harness.returned_errors if returned else harness.errors)[stage] = error
    expected = ServiceResponseError if failure == "transport" else CosmosClientTimeoutError
    hook = Mock()
    with trace.get_tracer("customer").start_as_current_span("read_budget") as parent:
        with pytest.raises(expected) as caught:
            harness.run_throughput(timeout=10, response_hook=hook)
        assert caught.value.__cause__ is error
    assert len(harness.calls) == stage + 1
    assert_composed_attempts(
        harness,
        recording,
        parent,
        failed=True,
        complete=returned,
        owner="ContainerProxy",
        operation_name=harness.operation,
    )
    hook.assert_not_called()


@pytest.mark.parametrize("failure", ["partial", "missing", "invalid", "emitter", "handler", "cache"])
def test_container_throughput_reporting_does_not_replay_rust(container_throughput, recording, monkeypatch, failure):
    harness = container_throughput
    configure_container_throughput(harness, flow="recreated")
    seen = []
    handlers = (telemetry.CompletionHandler(seen.append),)
    if failure == "partial":
        harness.transform = lambda result: (
            result[0],
            {
                **result[1],
                "complete": False,
                "incomplete_reasons": ["metadata_diagnostics_unavailable"],
            },
        )
    elif failure == "missing":
        harness.transform = lambda result: (result[0], None)
    elif failure == "invalid":
        harness.transform = lambda result: (result[0], {"schema_version": 999})
    elif failure == "emitter":
        monkeypatch.setattr(telemetry, "emit_attempts", Mock(side_effect=RuntimeError("reporter")))
    elif failure == "handler":
        handlers = (telemetry.CompletionHandler(Mock(side_effect=RuntimeError("reporter"))),) + handlers
    original = ValueError("cache failure")
    if failure == "cache":
        harness.container._client_context.container_metadata.set_properties.side_effect = original
    harness.container._client_context = replace(harness.container._client_context, telemetry_handlers=handlers)
    with trace.get_tracer("customer").start_as_current_span("read_budget") as parent:
        if failure == "cache":
            with pytest.raises(ValueError) as caught:
                harness.run_throughput()
            assert caught.value is original
        else:
            assert harness.run_throughput().offer_throughput == harness.expected_throughput
    assert len(harness.calls) == (1 if failure == "cache" else len(harness.plan))
    assert len(seen) == 1 and seen[0].outcome == ("error" if failure == "cache" else "success")
    if failure == "partial":
        assert not seen[0].diagnostics.complete
        assert_composed_attempts(
            harness,
            recording,
            parent,
            complete=False,
            owner="ContainerProxy",
            operation_name=harness.operation,
        )
    elif failure in ("missing", "invalid"):
        assert seen[0].diagnostics is None and not attempt_spans(recording)


@pytest.mark.parametrize("item_runtime", ["async"], indirect=True)
@pytest.mark.parametrize("container_throughput,stage", CONTAINER_THROUGHPUT_STAGES, indirect=["container_throughput"])
@pytest.mark.parametrize("cancel", [False, True])
def test_async_container_throughput_drains_interruption_rust(container_throughput, recording, stage, cancel):
    harness = container_throughput
    configure_container_throughput(harness, flow="recreated")
    seen = []
    harness.container._client_context = replace(
        harness.container._client_context,
        defaults=replace(harness.container._client_context.defaults, operation_timeout_seconds=1),
        telemetry_handlers=(telemetry.CompletionHandler(seen.append),),
    )

    async def run():
        harness.gate = asyncio.Event()
        harness.gate_stage = stage
        harness.native_deadline = not cancel
        with trace.get_tracer("customer").start_as_current_span("read_budget") as parent:
            task = asyncio.create_task(
                getattr(harness.container, harness.operation)(
                    *((harness.replacement,) if harness.operation == "replace_throughput" else ()),
                    timeout=1,
                )
            )
            await asyncio.wait_for(harness.gate.wait(), timeout=5)
            if cancel:
                task.cancel()
            with pytest.raises(asyncio.CancelledError if cancel else CosmosClientTimeoutError):
                await asyncio.wait_for(task, timeout=5)
        return parent

    parent = asyncio.run(run())
    assert harness.drained == [stage] and len(harness.calls) == stage + 1
    assert len(seen) == 1 and seen[0].outcome == ("cancelled" if cancel else "error")
    assert_composed_attempts(
        harness,
        recording,
        parent,
        failed=not cancel or settings.tracing_implementation() is not None,
        complete=False,
        owner="ContainerProxy",
        operation_name=harness.operation,
    )


@pytest.mark.parametrize("cached", [False, True])
def test_container_throughput_disabled_masks_internal_reads_rust(container_throughput, recording, cached):
    harness = container_throughput
    configure_container_throughput(harness, cached, "recreated")
    assert harness.run_throughput(tracing_options={"enabled": False}).offer_throughput == harness.expected_throughput
    assert not recording.exporter.get_finished_spans() and not any(call[0] for call in harness.calls)


@pytest.mark.parametrize("kwargs", [{"unsupported": True}, {"timeout": 0.5}, {"response_hook": 17}])
def test_container_throughput_preflight_precedes_lookup_rust(container_throughput, kwargs):
    with pytest.raises(ValueError if "timeout" in kwargs else TypeError):
        container_throughput.run_throughput(**kwargs)
    assert not container_throughput.calls


@pytest.mark.parametrize(
    "container_throughput,expire_stage",
    CONTAINER_THROUGHPUT_STAGES
    + [
        (operation, stage) for operation in ("get_throughput", "replace_throughput") for stage in (None, "after-result")
    ],
    indirect=["container_throughput"],
)
def test_container_throughput_preserves_shared_budget_rust(container_throughput, recording, monkeypatch, expire_stage):
    from azure.cosmos._backend import _binding_adapter_shared
    from azure.cosmos._helpers import _container_throughput

    harness = container_throughput
    configure_container_throughput(harness, flow="recreated")
    harness.container._client_context = replace(
        harness.container._client_context,
        defaults=replace(harness.container._client_context.defaults, operation_timeout_seconds=7),
    )
    clock = [100.0]
    clock_module = SimpleNamespace(monotonic=lambda: clock[0])
    monkeypatch.setattr(_binding_adapter_shared, "time", clock_module)
    monkeypatch.setattr(_operation_deadline, "time", clock_module)
    monkeypatch.setattr(_container_throughput, "time", clock_module)
    asynchronous = isinstance(harness.backend, binding_adapter.AsyncBindingAdapter)
    module = binding_adapter if asynchronous else sync_binding_adapter
    suffix = "_async" if asynchronous else ""
    native = getattr(module._rust_module, "read_container" + suffix)

    def setup(*, deadline=None):
        assert deadline == (None if asynchronous else 110.0)
        clock[0] += 20 if len(harness.calls) == expire_stage else 1
        return "test-driver"

    def dispatch(handle, prepared, **kwargs):
        result = native(handle, prepared, **kwargs)
        clock[0] += 20 if expire_stage == "after-result" and len(harness.calls) == len(harness.plan) else 0.25
        return result

    async def dispatch_async(handle, prepared, **kwargs):
        result = await native(handle, prepared, **kwargs)
        clock[0] += 20 if expire_stage == "after-result" and len(harness.calls) == len(harness.plan) else 0.25
        return result

    monkeypatch.setattr(
        harness.backend,
        "_ensure_driver_handle",
        AsyncMock(side_effect=setup) if asynchronous else setup,
    )
    for operation in ("read_container", "get_throughput", "replace_throughput"):
        monkeypatch.setattr(
            module._rust_module,
            operation + suffix,
            dispatch_async if asynchronous else dispatch,
        )
    hook = Mock()
    with trace.get_tracer("customer").start_as_current_span("read_budget") as parent:
        if expire_stage is None:
            assert (
                harness.run_throughput(timeout=10, response_hook=hook).offer_throughput == harness.expected_throughput
            )
        else:
            with pytest.raises(CosmosClientTimeoutError):
                harness.run_throughput(timeout=10, response_hook=hook)
    count = expire_stage if isinstance(expire_stage, int) else len(harness.plan)
    assert [call[1] for call in harness.calls] == [9.0, 7.75, 6.5, 5.25, 4.0][:count]
    assert hook.call_count == int(expire_stage is None)
    assert_composed_attempts(
        harness,
        recording,
        parent,
        failed=expire_stage is not None,
        complete=expire_stage in (None, "after-result"),
        owner="ContainerProxy",
        operation_name=harness.operation,
    )


@pytest.mark.parametrize("cached", [False, True])
@pytest.mark.parametrize("with_timeout", [False, True])
def test_container_throughput_preserves_public_overrides_rust(
    container_throughput, recording, monkeypatch, cached, with_timeout
):
    harness = container_throughput
    configure_container_throughput(harness, cached, "recreated")
    asynchronous = isinstance(harness.backend, binding_adapter.AsyncBindingAdapter)
    mock = AsyncMock if asynchronous else Mock
    lookup = mock(wraps=harness.container._get_properties)
    read = mock(wraps=harness.container.read)
    monkeypatch.setattr(harness.container, "_get_properties", lookup)
    monkeypatch.setattr(harness.container, "read", read)
    assert (
        harness.run_throughput(**({"timeout": 10} if with_timeout else {})).offer_throughput
        == harness.expected_throughput
    )
    if with_timeout:
        assert lookup.call_count == 1
        deadline = lookup.call_args.kwargs["deadline"]
        assert deadline is not None
        assert all(call.kwargs["_item_operation_deadline"] == deadline for call in read.call_args_list)
    else:
        lookup.assert_called_once_with()
    assert read.call_count == (1 if cached else 2)
    public = [s for s in recording.exporter.get_finished_spans() if s.name.startswith("ContainerProxy.")]
    assert len(public) == 1 and public[0].name == "ContainerProxy." + harness.operation


@pytest.mark.parametrize("cached", [False, True])
@pytest.mark.parametrize("recovered", [False, True])
def test_container_throughput_sequence_rejects_unrelated_execution_rust(container_throughput, cached, recovered):
    harness = container_throughput
    paths = (
        ("read_container", "get_throughput", "read_container", "get_throughput"),
        ("get_throughput", "read_container", "get_throughput"),
    )
    if harness.operation == "replace_throughput":
        paths = (
            ("read_container", "get_throughput", "replace_throughput"),
            (
                "read_container",
                "get_throughput",
                "read_container",
                "get_throughput",
                "replace_throughput",
            ),
            ("get_throughput", "replace_throughput"),
            (
                "get_throughput",
                "read_container",
                "get_throughput",
                "replace_throughput",
            ),
        )
    alternatives = telemetry.BindingAlternatives(paths)
    path = paths[2 * int(cached) + int(recovered)] if harness.operation == "replace_throughput" else paths[int(cached)]
    harness.container._client_context = replace(
        harness.container._client_context,
        telemetry_handlers=(telemetry.CompletionHandler(Mock(), collect_attempts=True),),
    )

    async def run():
        with telemetry._operation_scope(harness.container, harness.operation, {}, alternatives):
            state = telemetry._OPERATION.get()
            for expected in path:

                async def inherited(operation):
                    assert telemetry.get_operation(harness.backend, operation) is None

                await asyncio.create_task(inherited(expected))
                with ThreadPoolExecutor(max_workers=1) as pool:
                    assert (
                        pool.submit(
                            copy_context().run,
                            telemetry.get_operation,
                            harness.backend,
                            expected,
                        ).result()
                        is None
                    )
                assert telemetry.get_operation(object(), expected) is None
                previous = state.binding_operation
                assert telemetry.get_operation(harness.backend, "delete_container") is None
                assert state.binding_operation == previous
                assert telemetry.get_operation(harness.backend, expected) is state
                state.begin_contribution().response(contribution_response(5))
            assert state.collector.contributions == state.collector.contribution_limit == len(path)
            for operation in ("read_container", "get_throughput", "replace_throughput"):
                assert telemetry.get_operation(harness.backend, operation) is None
            state.finish()

    asyncio.run(run())


@pytest.mark.parametrize("container_throughput", ["replace_throughput"], indirect=True)
@pytest.mark.parametrize("cached", [False, True])
@pytest.mark.parametrize("recovered", [False, True])
@pytest.mark.parametrize("failure", ["forbidden", "rid-mismatch", "body", "deserialize"])
def test_container_throughput_write_failure_never_replays_rust(
    container_throughput, recording, monkeypatch, cached, recovered, failure
):
    from azure.cosmos._helpers import _throughput_replace
    from azure.cosmos.http_constants import SubStatusCodes

    harness = container_throughput
    configure_container_throughput(harness, cached, "recreated" if recovered else "success")
    original = ValueError("returned settings")
    if failure in ("forbidden", "rid-mismatch"):
        harness.plan[-1] = (
            "replace_throughput",
            403 if failure == "forbidden" else 400,
            0 if failure == "forbidden" else SubStatusCodes.COLLECTION_RID_MISMATCH,
            {"message": "write rejected"},
        )
    elif failure == "body":

        def malformed(result):
            response, payload = result
            if harness.operations[-1] == "replace_throughput":
                response = (*response[:3], b"not-json", response[4])
            return response, payload

        harness.transform = malformed
    else:
        monkeypatch.setattr(_throughput_replace, "_deserialize_throughput", Mock(side_effect=original))
    seen = []
    harness.container._client_context = replace(
        harness.container._client_context,
        telemetry_handlers=(telemetry.CompletionHandler(seen.append),),
    )
    hook = Mock()
    with trace.get_tracer("customer").start_as_current_span("set_capacity") as parent:
        with pytest.raises(
            CosmosHttpResponseError if failure in ("forbidden", "rid-mismatch") else ValueError
        ) as caught:
            harness.run_throughput(timeout=10, response_hook=hook)
        if failure == "deserialize":
            assert caught.value is original
    assert harness.operations == [step[0] for step in harness.plan]
    assert harness.operations.count("replace_throughput") == 1
    assert len(seen) == 1 and seen[0].outcome == "error"
    hook.assert_not_called()
    harness.connection.ReplaceOffer.assert_not_called()
    assert_composed_attempts(
        harness,
        recording,
        parent,
        failed=True,
        owner="ContainerProxy",
        operation_name=harness.operation,
    )


@pytest.mark.parametrize("container_throughput", ["replace_throughput"], indirect=True)
@pytest.mark.parametrize("invalid", ["bad", None, "mixed-settings"])
def test_container_throughput_replacement_validation_precedes_requests_rust(container_throughput, invalid):
    from azure.cosmos import ThroughputProperties

    harness = container_throughput
    harness.replacement = (
        ThroughputProperties(offer_throughput=800, auto_scale_max_throughput=6000)
        if invalid == "mixed-settings"
        else invalid
    )
    with pytest.raises((TypeError, ValueError, KeyError)):
        harness.run_throughput()
    assert not harness.calls


@pytest.mark.parametrize("path", [("a",), ("a", "b", "c"), ("a", "b", "d"), ("a", "a", "c")])
def test_binding_alternatives_shared_prefix_is_bounded_and_not_speculative_rust(item_runtime, path):
    harness = item_runtime
    paths = (("a",), ("a", "b", "c"), ("a", "b", "d"), ("a", "a", "c"))
    alternatives = telemetry.BindingAlternatives(paths)
    harness.container._client_context = replace(
        harness.container._client_context,
        telemetry_handlers=(telemetry.CompletionHandler(Mock(), collect_attempts=True),),
    )
    with telemetry._operation_scope(harness.container, "replace_throughput", {}, alternatives):
        state = telemetry._OPERATION.get()
        for index, operation in enumerate(path):
            previous = state.binding_operation
            assert telemetry.get_operation(harness.backend, "unrelated") is None
            assert state.binding_operation == previous
            assert state.collector.contributions == index
            assert telemetry.get_operation(harness.backend, operation) is state
            assert state.collector.contributions == index
            contribution = state.begin_contribution()
            response = contribution_response(5)
            contribution.response(response)
            contribution.response(response)
            assert state.collector.contributions == index + 1
        assert state.collector.contributions <= state.collector.contribution_limit == 3
        if len(path) == 3:
            for operation in ("a", "b", "c", "d"):
                assert telemetry.get_operation(harness.backend, operation) is None
        _, diagnostics = state.collector.close()
        assert not diagnostics.complete and diagnostics.request_count == 5 * len(path)
        assert diagnostics.incomplete_reasons == ("unexpected_internal_call",)
        assert telemetry.get_operation(harness.backend, "a") is None


@pytest.mark.parametrize("cached", [False, True])
@pytest.mark.parametrize("outcome", ["manual", "autoscale", "no-offer", "forbidden", "hook-error"])
@pytest.mark.parametrize(
    "mode",
    [
        "enabled",
        "disabled",
        "global-disabled",
        "sampled-out",
        "merged",
        "handler-only",
        "attributes",
        "enable-call",
    ],
)
def test_database_throughput_owns_only_executed_steps_rust(  # pylint: disable=too-many-branches,too-many-statements
    database_throughput, recording, cached, outcome, mode
):
    harness = database_throughput
    if cached:
        harness.database._properties = deepcopy(harness.properties)
    if outcome == "autoscale":
        harness.offers[0]["content"] = {"offerAutopilotSettings": {"maxThroughput": 4000}}
    elif outcome == "no-offer":
        harness.offers = []
    elif outcome == "forbidden":
        harness.statuses["get_throughput"] = 403
    seen, hooks = [], []
    harness.database._client_context = replace(
        harness.database._client_context,
        telemetry_handlers=(telemetry.CompletionHandler(seen.append, collect_attempts=mode == "handler-only"),),
    )
    kwargs = {"timeout": 10}
    if mode in ("global-disabled", "handler-only", "enable-call"):
        settings.tracing_enabled = False
    elif mode == "disabled":
        kwargs["tracing_options"] = {"enabled": False}
    elif mode == "sampled-out":
        recording.provider.sampler = ALWAYS_OFF
    elif mode == "merged":
        kwargs["merge_span"] = True
    if mode == "enable-call":
        kwargs["tracing_options"] = {"enabled": True}
    elif mode == "attributes":
        kwargs["tracing_options"] = {"attributes": {"test.context": "database-throughput"}}
        kwargs["tracing_attributes"] = {"test.kwargs": "database-throughput"}
    collect = mode in ("enabled", "handler-only", "attributes", "enable-call")
    original = ValueError("customer hook error")

    def hook(headers, body):
        state = telemetry._OPERATION.get()
        assert state and not state.closed and state.operation == "get_throughput"
        assert state.collector.received == (1 if cached else 2) * int(collect)
        assert not seen and not attempt_spans(recording)
        hooks.append(deepcopy(body))
        headers.clear()
        body[0]["content"].clear()
        if outcome == "hook-error":
            raise original

    with trace.get_tracer("customer").start_as_current_span("read_budget") as parent:
        if outcome == "no-offer":
            with pytest.raises(CosmosResourceNotFoundError):
                harness.get_throughput(response_hook=hook, **kwargs)
        elif outcome == "forbidden":
            with pytest.raises(CosmosHttpResponseError) as caught:
                harness.get_throughput(response_hook=hook, **kwargs)
            assert caught.value.status_code == 403
        elif outcome == "hook-error":
            with pytest.raises(ValueError) as caught:
                harness.get_throughput(response_hook=hook, **kwargs)
            assert caught.value is original
        else:
            result = harness.get_throughput(response_hook=hook, **kwargs)
            if outcome == "manual":
                assert result.offer_throughput == 400
            else:
                assert result.auto_scale_max_throughput == 4000
            assert result.get_response_headers()["etag"] == "offer-etag"
            assert result.get_response_headers()["x-ms-cosmos-sdk-diagnostics"] == "diagnostic-text"
        assert trace.get_current_span() is parent
    assert harness.operations == (["get_throughput"] if cached else ["read_database", "get_throughput"])
    assert all(call[0] is collect for call in harness.calls)
    assert 0 < harness.calls[-1][1] <= 10
    prepared = harness.prepared_requests[-1]
    assert prepared.settings.timeout_seconds == 10
    assert json.loads(prepared.body_bytes)["parameters"][0]["value"] == harness.properties["_self"]
    assert not any("tracing" in key or "test." in key for key in prepared.headers)
    assert harness.database._properties == harness.properties
    assert len(hooks) == int(outcome not in ("no-offer", "forbidden"))
    assert len(seen) == 1 and seen[0].operation == "get_throughput"
    failed = outcome in ("no-offer", "forbidden", "hook-error")
    assert seen[0].outcome == ("error" if failed else "success")
    if collect:
        assert seen[0].diagnostics.complete
        assert seen[0].diagnostics.request_count == 5 * len(harness.calls)
    else:
        assert seen[0].diagnostics is None
    if mode in ("enabled", "attributes", "enable-call"):
        operation = assert_composed_attempts(
            harness,
            recording,
            parent,
            failed=failed,
            owner="DatabaseProxy",
            operation_name="get_throughput",
        )
        if mode == "attributes":
            assert operation.attributes["test.context"] == operation.attributes["test.kwargs"] == "database-throughput"
    else:
        assert not attempt_spans(recording)
    harness.connection.ReadDatabase.assert_not_called()
    harness.connection.QueryOffers.assert_not_called()
    assert telemetry._OPERATION.get() is None and telemetry._DELEGATED_CALL.get() is None


@pytest.mark.parametrize("stage", ["read_database", "get_throughput"])
@pytest.mark.parametrize("failure", ["binding-timeout", "returned-timeout", "transport", "forbidden"])
def test_database_throughput_failure_preserves_cause_and_prior_attempts_rust(
    database_throughput, recording, stage, failure
):
    harness = database_throughput
    original = None
    if failure == "forbidden":
        harness.statuses[stage] = 403
        expected = CosmosHttpResponseError
    else:
        original = FakeTransportError("driver error") if failure == "transport" else TimeoutError("deadline")
        expected = ServiceResponseError if failure == "transport" else CosmosClientTimeoutError
        target = harness.errors if failure == "binding-timeout" else harness.returned_errors
        target[stage] = original
    hook = Mock()
    with trace.get_tracer("customer").start_as_current_span("read_budget") as parent:
        with pytest.raises(expected) as caught:
            harness.get_throughput(timeout=10, response_hook=hook)
        if original is not None:
            assert caught.value.__cause__ is original
    assert harness.operations == (
        ["read_database"] if stage == "read_database" else ["read_database", "get_throughput"]
    )
    assert_composed_attempts(
        harness,
        recording,
        parent,
        failed=True,
        complete=failure != "binding-timeout",
        owner="DatabaseProxy",
        operation_name="get_throughput",
    )
    assert (harness.database._properties is None) is (stage == "read_database")
    hook.assert_not_called()
    harness.connection.QueryOffers.assert_not_called()


@pytest.mark.parametrize("failure", ["partial", "missing", "invalid", "emitter", "handler", "malformed-body"])
def test_database_throughput_reporting_never_replays_rust(database_throughput, recording, monkeypatch, failure):
    harness = database_throughput
    seen = []
    handlers = (telemetry.CompletionHandler(seen.append),)
    if failure == "partial":
        harness.transform = lambda result: (
            result[0],
            {
                **result[1],
                "complete": False,
                "incomplete_reasons": ["metadata_diagnostics_unavailable"],
            },
        )
    elif failure == "missing":
        harness.transform = lambda result: (result[0], None)
    elif failure == "invalid":
        harness.transform = lambda result: (result[0], {"schema_version": 999})
    elif failure == "emitter":
        monkeypatch.setattr(telemetry, "emit_attempts", Mock(side_effect=RuntimeError("reporter")))
    elif failure == "handler":
        handlers = (telemetry.CompletionHandler(Mock(side_effect=RuntimeError("reporter"))),) + handlers
    elif failure == "malformed-body":
        harness.offers = "not an offer list"
    harness.database._client_context = replace(harness.database._client_context, telemetry_handlers=handlers)
    with trace.get_tracer("customer").start_as_current_span("read_budget") as parent:
        if failure == "malformed-body":
            with pytest.raises(ValueError):
                harness.get_throughput()
        else:
            assert harness.get_throughput().offer_throughput == 400
    assert len(harness.calls) == 2 and len(seen) == 1
    assert seen[0].outcome == ("error" if failure == "malformed-body" else "success")
    if failure == "partial":
        assert not seen[0].diagnostics.complete
        assert_composed_attempts(
            harness,
            recording,
            parent,
            complete=False,
            owner="DatabaseProxy",
            operation_name="get_throughput",
        )
    elif failure in ("missing", "invalid"):
        assert seen[0].diagnostics is None
        assert not attempt_spans(recording)
    harness.connection.ReadDatabase.assert_not_called()
    harness.connection.QueryOffers.assert_not_called()


@pytest.mark.parametrize("kwargs", [{"unsupported": True}, {"timeout": 0.5}, {"response_hook": 17}])
def test_database_throughput_preflight_precedes_metadata_rust(database_throughput, kwargs):
    harness = database_throughput
    with pytest.raises((TypeError, ValueError)):
        harness.get_throughput(**kwargs)
    assert not harness.calls
    assert harness.database._properties is None


@pytest.mark.parametrize("cached", [False, True])
def test_database_throughput_disabled_without_handlers_has_no_nested_recording_rust(
    database_throughput, recording, cached
):
    harness = database_throughput
    if cached:
        harness.database._properties = harness.properties
    assert harness.get_throughput(tracing_options={"enabled": False}).offer_throughput == 400
    assert not recording.exporter.get_finished_spans()
    assert not any(call[0] for call in harness.calls)
    assert telemetry._OPERATION.get() is None


@pytest.mark.parametrize("cached", [False, True])
def test_database_throughput_retains_property_override_rust(database_throughput, recording, monkeypatch, cached):
    harness = database_throughput
    if cached:
        harness.database._properties = harness.properties
    method = harness.database._get_properties
    asynchronous = isinstance(harness.backend, binding_adapter.AsyncBindingAdapter)
    override = AsyncMock(wraps=method) if asynchronous else Mock(wraps=method)
    monkeypatch.setattr(harness.database, "_get_properties", override)
    assert harness.get_throughput().offer_throughput == 400
    override.assert_called_once_with()
    assert len([s for s in recording.exporter.get_finished_spans() if s.name.startswith("DatabaseProxy.")]) == 1


@pytest.mark.parametrize("item_runtime", ["async"], indirect=True)
@pytest.mark.parametrize("stage", ["read_database", "get_throughput"])
@pytest.mark.parametrize("cancel", [False, True])
def test_async_database_throughput_drains_interrupted_step_rust(database_throughput, recording, stage, cancel):
    harness = database_throughput
    seen = []
    harness.database._client_context = replace(
        harness.database._client_context,
        defaults=replace(harness.database._client_context.defaults, operation_timeout_seconds=1),
        telemetry_handlers=(telemetry.CompletionHandler(seen.append),),
    )
    hook = Mock()

    async def run():
        harness.gate = asyncio.Event()
        harness.gate_operation = stage
        harness.native_deadline = not cancel
        with trace.get_tracer("customer").start_as_current_span("read_budget") as parent:
            task = asyncio.create_task(harness.database.get_throughput(timeout=1, response_hook=hook))
            await asyncio.wait_for(harness.gate.wait(), timeout=5)
            if cancel:
                task.cancel()
            with pytest.raises(asyncio.CancelledError if cancel else CosmosClientTimeoutError):
                await asyncio.wait_for(task, timeout=5)
        return parent

    parent = asyncio.run(run())
    assert harness.drained == [stage]
    assert len(seen) == 1 and seen[0].outcome == ("cancelled" if cancel else "error")
    assert_composed_attempts(
        harness,
        recording,
        parent,
        failed=not cancel or settings.tracing_implementation() is not None,
        complete=False,
        owner="DatabaseProxy",
        operation_name="get_throughput",
    )
    hook.assert_not_called()
    assert telemetry._OPERATION.get() is None and telemetry._DELEGATED_CALL.get() is None


@pytest.mark.parametrize("path", [("read_database", "get_throughput"), ("get_throughput",)])
def test_database_throughput_alternatives_are_bounded_and_owned_rust(database_throughput, path):
    harness = database_throughput
    harness.database._client_context = replace(
        harness.database._client_context,
        telemetry_handlers=(telemetry.CompletionHandler(Mock(), collect_attempts=True),),
    )
    alternatives = telemetry.BindingAlternatives((("read_database", "get_throughput"), ("get_throughput",)))

    async def run():
        with telemetry._operation_scope(harness.database, "get_throughput", {}, alternatives):
            state = telemetry._OPERATION.get()
            for expected in path:

                async def inherited(operation):
                    assert telemetry.get_operation(harness.backend, operation) is None

                await asyncio.create_task(inherited(expected))
                with ThreadPoolExecutor(max_workers=1) as pool:
                    assert (
                        pool.submit(
                            copy_context().run,
                            telemetry.get_operation,
                            harness.backend,
                            expected,
                        ).result()
                        is None
                    )
                assert telemetry.get_operation(object(), expected) is None
                assert telemetry.get_operation(harness.backend, "replace_throughput") is None
                assert telemetry.get_operation(harness.backend, expected) is state
                state.begin_contribution().response(contribution_response(5))
            assert state.collector.contributions == len(path)
            assert state.collector.contribution_limit == len(path)
            for operation in ("read_database", "get_throughput"):
                assert telemetry.get_operation(harness.backend, operation) is None
            state.finish()

    asyncio.run(run())


@pytest.mark.parametrize("expire_stage", [None, 0, 1])
def test_database_throughput_shares_metadata_and_offer_budget_rust(database_throughput, monkeypatch, expire_stage):
    from azure.cosmos._backend import _binding_adapter_shared
    from azure.cosmos._helpers import _database_throughput

    harness = database_throughput
    harness.database._client_context = replace(
        harness.database._client_context,
        defaults=replace(harness.database._client_context.defaults, operation_timeout_seconds=7),
    )
    clock = [100.0]
    clock_module = SimpleNamespace(monotonic=lambda: clock[0])
    monkeypatch.setattr(_binding_adapter_shared, "time", clock_module)
    monkeypatch.setattr(_operation_deadline, "time", clock_module)
    monkeypatch.setattr(_database_throughput, "time", clock_module)
    asynchronous = isinstance(harness.backend, binding_adapter.AsyncBindingAdapter)
    module = binding_adapter if asynchronous else sync_binding_adapter
    suffix = "_async" if asynchronous else ""
    native = getattr(module._rust_module, "read_database" + suffix)

    def setup(*, deadline=None):
        assert deadline == (None if asynchronous else 105.0)
        clock[0] += 10 if len(harness.calls) == expire_stage else 1
        return "test-driver"

    def dispatch(handle, prepared, **kwargs):
        result = native(handle, prepared, **kwargs)
        clock[0] += 1
        return result

    async def dispatch_async(handle, prepared, **kwargs):
        result = await native(handle, prepared, **kwargs)
        clock[0] += 1
        return result

    monkeypatch.setattr(
        harness.backend,
        "_ensure_driver_handle",
        AsyncMock(side_effect=setup) if asynchronous else setup,
    )
    for operation in ("read_database", "get_throughput"):
        monkeypatch.setattr(
            module._rust_module,
            operation + suffix,
            dispatch_async if asynchronous else dispatch,
        )
    if expire_stage is None:
        assert harness.get_throughput(timeout=5).offer_throughput == 400
    else:
        with pytest.raises(CosmosClientTimeoutError):
            harness.get_throughput(timeout=5)
    assert [call[1] for call in harness.calls] == [4.0, 2.0][:expire_stage]
    assert [request.settings.timeout_seconds for request in harness.prepared_requests] == [None, 5][:expire_stage]
    assert telemetry._OPERATION.get() is None


def test_database_throughput_repeated_calls_select_actual_cache_path_rust(database_throughput, recording):
    harness = database_throughput
    assert harness.get_throughput().offer_throughput == 400
    assert harness.get_throughput().offer_throughput == 400
    assert harness.operations == ["read_database", "get_throughput", "get_throughput"]
    operations = [s for s in recording.exporter.get_finished_spans() if s.name == "DatabaseProxy.get_throughput"]
    assert [s.attributes["azure.cosmosdb.operation.request_count"] for s in operations] == [10, 5]
    assert operations[0].context.span_id != operations[1].context.span_id


@pytest.mark.parametrize("cached", [False, True])
def test_database_throughput_attempts_fit_unchanged_clock_rust(
    database_throughput, recording, monkeypatch, cached
):
    harness = database_throughput
    if cached:
        harness.database._properties = deepcopy(harness.properties)
    stamp = time.time_ns()
    monkeypatch.setattr(time, "time_ns", lambda: stamp)
    monkeypatch.setattr("opentelemetry.sdk.trace.time_ns", lambda: stamp)
    with trace.get_tracer("customer").start_as_current_span("read_budget") as parent:
        assert harness.get_throughput().offer_throughput == 400
    operation = assert_composed_attempts(
        harness, recording, parent, owner="DatabaseProxy", operation_name="get_throughput"
    )
    assert operation.start_time == operation.end_time == stamp


@pytest.mark.parametrize("value", [None, 0, 1, "false"])
def test_invalid_completeness_rejects_payload_rust(value, caplog):
    collector = telemetry._DiagnosticCollector()
    response, payload = contribution_response(5)
    payload["complete"] = value
    collector.reserve().response((response, payload))
    assert collector.close()[1] is None
    assert "could not read the request diagnostics" in caplog.text


@pytest.mark.parametrize("partial_first", [False, True])
def test_completeness_stays_partial_after_aggregation_rust(partial_first):
    collector = telemetry._DiagnosticCollector(contribution_limit=2)
    for partial in (partial_first, not partial_first):
        response, payload = contribution_response(5)
        payload["complete"] = not partial
        payload["incomplete_reasons"] = ["metadata_diagnostics_unavailable"] if partial else []
        collector.reserve().response((response, payload))
    _, diagnostics = collector.close()
    assert diagnostics.request_count == 10 and len(diagnostics.attempts) == 4
    assert not diagnostics.complete


def test_rejected_duplicate_cannot_invalidate_an_accepted_contribution_rust(caplog):
    collector = telemetry._DiagnosticCollector()
    contribution = collector.reserve()
    response = contribution_response(2)
    contribution.response(response)
    contribution.response((response[0], {"schema_version": 99}))
    _, diagnostics = collector.close()
    assert diagnostics.complete and diagnostics.incomplete_reasons == ()
    assert diagnostics.request_count == 2
    assert "duplicate, late" in caplog.text


@pytest.mark.parametrize("missing", ["complete", "incomplete_reasons"])
def test_diagnostic_coverage_must_be_explicit_rust(missing, caplog):
    collector = telemetry._DiagnosticCollector()
    response, payload = contribution_response(2)
    payload.pop(missing)
    collector.reserve().response((response, payload))
    assert collector.close()[1] is None
    assert "could not read the request diagnostics" in caplog.text


@pytest.mark.parametrize(
    "complete,reasons",
    [
        (True, ["metadata_diagnostics_unavailable"]),
        (False, []),
        (False, None),
        (False, "metadata"),
        (False, [""]),
        (False, [42]),
    ],
)
def test_diagnostic_coverage_rejects_inconsistent_reasons_rust(complete, reasons, caplog):
    collector = telemetry._DiagnosticCollector()
    response, payload = contribution_response(2)
    payload.update(complete=complete, incomplete_reasons=reasons)
    collector.reserve().response((response, payload))
    assert collector.close()[1] is None
    assert "could not read the request diagnostics" in caplog.text


@pytest.mark.parametrize(
    "expected",
    [
        "read_item",
        ("read_item",),
        telemetry.BindingAlternatives((("read_item",), ("read_item", "read_container"))),
    ],
)
@pytest.mark.parametrize("unexpected_first", [False, True])
def test_unmatched_owned_work_invalidates_coverage_without_consuming_steps_rust(expected, unexpected_first, caplog):
    backend = object()
    seen = []
    state = telemetry._Operation(
        "read_item",
        backend,
        telemetry._current_task(),
        telemetry.get_ident(),
        expected,
        handlers=(telemetry.CompletionHandler(seen.append, collect_attempts=True),),
    )
    token = telemetry._OPERATION.set(state)
    try:
        if unexpected_first:
            assert telemetry.get_operation(backend, "unexpected") is None
        assert telemetry.get_operation(backend, "read_item") is state
        state.begin_contribution().response(contribution_response(2))
        if not unexpected_first:
            assert telemetry.get_operation(backend, "unexpected") is None
        assert state.collector.contributions == 1
        state.finish()
    finally:
        telemetry._OPERATION.reset(token)
    assert seen[0].diagnostics.request_count == 2
    assert not seen[0].diagnostics.complete
    assert seen[0].diagnostics.incomplete_reasons == ("unexpected_internal_call",)
    assert any(
        record.levelno == logging.WARNING
        and record.getMessage() == (
            "The SDK could not match the diagnostics to the expected operation. "
            "Totals for this operation are not recorded."
        )
        for record in caplog.records
    )


@pytest.mark.parametrize(
    "reason",
    [
        "metadata_diagnostics_unavailable",
        "feed_preparation_diagnostics_unavailable",
    ],
)
def test_expected_partial_coverage_emits_state_not_warning_rust(recording, caplog, reason):
    response, payload = contribution_response(5)
    payload.update(complete=False, incomplete_reasons=[reason])
    collector = telemetry._DiagnosticCollector()
    collector.reserve().response((response, payload))
    _, diagnostics = collector.close()
    with trace.get_tracer("test").start_as_current_span("partial") as parent:
        telemetry.emit_attempts(parent, diagnostics)
    span = next(s for s in recording.exporter.get_finished_spans() if s.name == "partial")
    assert span.attributes["azure.cosmosdb.operation.diagnostics_complete"] is False
    assert span.attributes["azure.cosmosdb.operation.diagnostics_incomplete_reasons"] == (reason,)
    assert "azure.cosmosdb.operation.request_count" not in span.attributes
    assert len(attempt_spans(recording)) == 2
    assert not [r for r in caplog.records if r.name == telemetry.__name__ and r.levelno >= logging.WARNING]


def test_operation_span_uses_rust_sdk_attribute_names_rust(recording):
    response, payload = contribution_response(2)
    first, second = payload["attempts"]
    first.update(driver_status_code=503, sub_status_code=21008, failed=True, request_charge=0.5)
    second.update(execution_context="hedging", region="East US", request_charge=2.0, operation_name="ReadItem")
    payload.update(
        status_code=200,
        request_charge=2.5,
        contacted_regions=["West US 2", "East US"],
        machine_id="vm-1",
        hedging_started=True,
        hedge_region="East US",
        hedge_terminal_state="hedged_success",
        requested_regions=["West US 2", "East US"],
        requested_regions_total=3,
        responded_regions=["East US"],
        responded_regions_total=1,
    )
    collector = telemetry._DiagnosticCollector()
    collector.reserve().response((response, payload))
    _, diagnostics = collector.close()
    with trace.get_tracer("test").start_as_current_span("operation") as parent:
        telemetry.emit_attempts(
            parent, diagnostics, {"bank.call": "42"}, operation="read_item", namespace="bank", collection="orders"
        )
    operation = next(s for s in recording.exporter.get_finished_spans() if s.name == "operation")
    assert {k: v for k, v in operation.attributes.items() if not k.startswith("azure.cosmosdb.operation.")} == {
        "db.system.name": "azure.cosmosdb",
        "db.operation.name": "read_item",
        "db.namespace": "bank",
        "db.collection.name": "orders",
        "db.response.status_code": "200",
        "server.address": "alpha-bank-westus2.documents.azure.com",
        "azure.cosmosdb.machine_id": "vm-1",
    }
    assert operation.attributes["azure.cosmosdb.operation.request_charge"] == 2.5
    assert operation.attributes["azure.cosmosdb.operation.contacted_regions"] == ("West US 2", "East US")
    assert operation.attributes["azure.cosmosdb.operation.hedging_started"] is True
    assert operation.attributes["azure.cosmosdb.operation.hedge_region"] == "East US"
    assert operation.attributes["azure.cosmosdb.operation.hedge_terminal_state"] == "hedged_success"
    assert operation.attributes["azure.cosmosdb.operation.requested_regions"] == ("West US 2", "East US")
    assert operation.attributes["azure.cosmosdb.operation.requested_regions_total"] == 3
    assert operation.attributes["azure.cosmosdb.operation.responded_regions"] == ("East US",)
    assert "azure.cosmosdb.operation.responded_regions_total" not in operation.attributes
    assert operation.status.status_code is trace.StatusCode.UNSET
    attempts = sorted(attempt_spans(recording), key=lambda span: span.start_time)
    for span, row in zip(attempts, (first, second)):
        assert dict(span.attributes) == {"bank.call": "42", **expected_attempt_attributes(row, "read_item")}
    assert attempts[0].attributes["error.type"] == "503"
    assert attempts[0].status.status_code is trace.StatusCode.ERROR
    assert attempts[1].attributes["azure.cosmosdb.request.hedge"] is True
    assert attempts[1].attributes["db.operation.name"] == "ReadItem"
    assert attempts[1].status.status_code is trace.StatusCode.UNSET


def test_operation_span_is_labelled_without_diagnostics_rust(recording):
    with trace.get_tracer("test").start_as_current_span("operation") as parent:
        telemetry.emit_attempts(parent, None, operation="read_database", namespace="bank")
    (operation,) = recording.exporter.get_finished_spans()
    assert dict(operation.attributes) == {
        "db.system.name": "azure.cosmosdb",
        "db.operation.name": "read_database",
        "db.namespace": "bank",
    }


def test_composite_summaries_sum_charge_and_keep_final_status_rust():
    first = telemetry._Summary(
        status_code=410,
        sub_status_code=1002,
        request_charge=1.5,
        contacted_regions=("West US 2",),
        machine_id="vm-1",
        hedging_started=True,
        hedge_region="East US",
        hedge_terminal_state="hedged_success",
        requested_regions=("West US 2", "East US"),
        requested_regions_total=2,
    )
    later = telemetry._Summary(
        status_code=200,
        request_charge=2.0,
        contacted_regions=("East US", "West US 2"),
        machine_id="vm-2",
        requested_regions=("North Europe",),
        requested_regions_total=1,
    )
    assert first.merge(later) == telemetry._Summary(
        status_code=200,
        request_charge=3.5,
        contacted_regions=("West US 2", "East US"),
        machine_id="vm-1",
        hedging_started=True,
        hedge_region="East US",
        hedge_terminal_state="hedged_success",
        requested_regions=("West US 2", "East US", "North Europe"),
        requested_regions_total=3,
    )


@pytest.mark.parametrize(
    "owner, operation, args, kwargs, expected",
    [
        (SimpleNamespace(container_link="dbs/bank/colls/orders"), "read_item", (), {}, ("bank", "orders")),
        (SimpleNamespace(database_link="/dbs/bank"), "read", (), {}, ("bank", None)),
        (SimpleNamespace(proxy=SimpleNamespace(container_link="dbs/bank/colls/orders")), "query_items", (), {},
         ("bank", "orders")),
        (SimpleNamespace(), "create_database", ("bank",), {}, ("bank", None)),
        (SimpleNamespace(), "delete_database", (), {"database": {"id": "bank"}}, ("bank", None)),
        (SimpleNamespace(database_link="dbs/bank"), "create_container", (), {"id": "orders"}, ("bank", "orders")),
        (SimpleNamespace(database_link="dbs/bank"), "delete_container", (SimpleNamespace(id="orders"),), {},
         ("bank", "orders")),
        (SimpleNamespace(container_link="PRIVATE"), "read_item", (), {}, (None, None)),
        (object(), "create_database", (), {}, (None, None)),
    ],
)
def test_resource_names_come_from_the_owner_or_target_argument_rust(owner, operation, args, kwargs, expected):
    assert telemetry._resource_names(owner, operation, args, kwargs) == expected


def test_recording_snapshot_copies_labels_not_logger_or_parent_rust():
    class Logger:
        def __deepcopy__(self, memo):
            raise AssertionError("Logger identity must be retained")

    logger = Logger()
    kwargs = {
        "logger": logger,
        "logging_enable": True,
        "timeout": 10,
        "tracing_options": {
            "enabled": False,
            "attributes": {"bank.labels": ["orders"]},
        },
    }
    snapshot = telemetry.RecordingOptions.take(kwargs)
    assert kwargs == {"timeout": 10}
    assert snapshot.kwargs["logger"] is logger
    assert snapshot.kwargs["tracing_options"]["enabled"] is False
    with pytest.raises(TypeError):
        snapshot.kwargs["logger"] = None


def test_completion_handler_start_failure_does_not_mask_operation_rust(caplog):
    seen = []
    failed = Mock()

    def fail_start():
        raise RuntimeError("PRIVATE handler failure")

    state = telemetry._Operation(
        "read_item",
        object(),
        telemetry._current_task(),
        telemetry.get_ident(),
        "read_item",
        handlers=(
            telemetry.CompletionHandler(failed, start=fail_start),
            telemetry.CompletionHandler(seen.append, collect_attempts=True),
        ),
    )
    state.start()
    state.begin_contribution().response(contribution_response(2))
    state.finish()
    failed.assert_not_called()
    assert seen[0].outcome == "success" and seen[0].diagnostics.complete
    assert "could not start" in caplog.text
    assert "PRIVATE" not in caplog.text


@pytest.mark.parametrize("paths", [(), ((),), (("get_throughput",), ("get_throughput",))])
def test_binding_alternatives_reject_duplicate_or_empty_paths_rust(paths):
    with pytest.raises(ValueError):
        telemetry.BindingAlternatives(paths)


@pytest.fixture(name="database_create")
def database_create_harness(item_runtime):
    item_runtime.response_status = 201
    item_runtime.connection = SimpleNamespace(
        _adapter=item_runtime.backend,
        CreateDatabase=Mock(side_effect=AssertionError("Unexpected connection database creation")),
        ReadDatabase=Mock(side_effect=AssertionError("Unexpected database existence read")),
        last_response_headers={},
    )
    client_type = (
        AsyncCosmosClient if isinstance(item_runtime.backend, binding_adapter.AsyncBindingAdapter) else SyncCosmosClient
    )
    client = object.__new__(client_type)
    client._adapter = item_runtime.backend
    client._client_context = item_runtime.container._client_context
    client._inference_client = None
    client._response_state = item_runtime.connection
    item_runtime.client = client
    item_runtime.create_database = lambda **kwargs: item_runtime.invoke(client.create_database, "sales", **kwargs)
    return item_runtime


@pytest.fixture(name="database_get_or_create")
def database_get_or_create_harness(database_create, monkeypatch):
    harness = database_create
    harness.statuses = [404, 409, 200]
    asynchronous = isinstance(harness.backend, binding_adapter.AsyncBindingAdapter)
    module = binding_adapter if asynchronous else sync_binding_adapter
    suffix = "_async" if asynchronous else ""
    native = getattr(module._rust_module, "read_database" + suffix)

    def select_status(prepared):
        index = len(harness.calls)
        assert index < len(harness.statuses), "Unexpected additional database request"
        assert prepared.op == ("read_database", "create_database", "read_database")[index]
        status = harness.statuses[index]
        if isinstance(status, BaseException):
            harness.error = status
        else:
            harness.response_status = status

    def binding(handle, prepared, **kwargs):
        select_status(prepared)
        return native(handle, prepared, **kwargs)

    async def binding_async(handle, prepared, **kwargs):
        select_status(prepared)
        return await native(handle, prepared, **kwargs)

    for operation in ("read_database", "create_database"):
        monkeypatch.setattr(
            module._rust_module,
            operation + suffix,
            binding_async if asynchronous else binding,
        )
    harness.get_or_create = lambda **kwargs: harness.invoke(
        harness.client.create_database_if_not_exists, "sales", **kwargs
    )
    return harness


@pytest.fixture(name="upsert")
def upsert_harness(item_runtime):
    item_runtime.response_status = 201
    item_runtime.upsert = lambda **kwargs: item_runtime.invoke(
        item_runtime.container.upsert_item, deepcopy(ORDER), **kwargs
    )
    return item_runtime


@pytest.fixture(name="database_delete")
def database_delete_harness(database_create):
    harness = database_create
    harness.response_status = 204
    harness.connection.DeleteDatabase = Mock(side_effect=AssertionError("Unexpected connection database deletion"))
    harness.delete_database = lambda **kwargs: harness.invoke(harness.client.delete_database, "sales", **kwargs)
    return harness


@pytest.fixture(name="container_create")
def container_create_harness(item_runtime):
    metadata = item_runtime.container._client_context.container_metadata
    metadata.set_properties = Mock(wraps=metadata.set_properties)
    item_runtime.response_status = 201
    item_runtime.connection = SimpleNamespace(
        _adapter=item_runtime.backend,
        CreateContainer=Mock(side_effect=AssertionError("Unexpected connection container create")),
        ReadContainer=Mock(side_effect=AssertionError("Unexpected Python metadata read")),
        last_response_headers={},
    )
    proxy = (
        DatabaseProxy if isinstance(item_runtime.backend, binding_adapter.AsyncBindingAdapter) else SyncDatabaseProxy
    )
    item_runtime.database = proxy(
        item_runtime.connection,
        "sales",
        _client_context=item_runtime.container._client_context,
    )
    item_runtime.create_container = lambda **kwargs: item_runtime.invoke(
        item_runtime.database.create_container,
        "orders",
        PartitionKey(path="/customerId"),
        **kwargs,
    )
    return item_runtime


@pytest.fixture(name="container_get_or_create")
def container_get_or_create_harness(container_create, monkeypatch):
    harness = container_create
    harness.statuses = [404, 201]
    asynchronous = isinstance(harness.backend, binding_adapter.AsyncBindingAdapter)
    module = binding_adapter if asynchronous else sync_binding_adapter
    suffix = "_async" if asynchronous else ""
    native = getattr(module._rust_module, "read_container" + suffix)

    def select_status(prepared):
        index = len(harness.calls)
        assert index < len(harness.statuses), "Unexpected extra container request"
        assert prepared.op == ("read_container", "create_container", "read_container")[index]
        status = harness.statuses[index]
        if isinstance(status, BaseException):
            harness.error = status
        else:
            harness.response_status = status

    def binding(handle, prepared, **kwargs):
        select_status(prepared)
        return native(handle, prepared, **kwargs)

    async def binding_async(handle, prepared, **kwargs):
        select_status(prepared)
        return await native(handle, prepared, **kwargs)

    for operation in ("read_container", "create_container"):
        monkeypatch.setattr(
            module._rust_module,
            operation + suffix,
            binding_async if asynchronous else binding,
        )
    harness.get_or_create = lambda **kwargs: harness.invoke(
        harness.database.create_container_if_not_exists,
        "orders",
        PartitionKey(path="/customerId"),
        **kwargs,
    )
    return harness


@pytest.fixture(name="replacement")
def replacement_harness(item_runtime):
    item_runtime.response_status = 200

    def call(*, item=ORDER["id"], body=None, **kwargs):
        return item_runtime.invoke(
            item_runtime.container.replace_item,
            item,
            deepcopy(ORDER) if body is None else body,
            **kwargs,
        )

    item_runtime.replacement = call
    return item_runtime


@pytest.fixture(name="container_replace")
def container_replace_harness(container_create):
    harness = container_create
    harness.response_status = 200
    harness.connection.ReplaceContainer = Mock(side_effect=AssertionError("Unexpected connection container replace"))
    harness.replace_container = lambda **kwargs: harness.invoke(
        harness.database.replace_container,
        "orders",
        PartitionKey(path="/customerId"),
        **kwargs,
    )
    return harness


@pytest.fixture(name="container_write", params=["container_create", "container_replace"])
def container_write_harness(request, item_runtime):  # pylint: disable=unused-argument
    harness = request.getfixturevalue(request.param)
    harness.operation = "create_container" if request.param == "container_create" else "replace_container"
    harness.write_container = getattr(harness, harness.operation)
    harness.connection_write = getattr(
        harness.connection,
        ("CreateContainer" if request.param == "container_create" else "ReplaceContainer"),
    )
    return harness


@pytest.fixture(name="patch")
def patch_harness(item_runtime):
    item_runtime.response_status = 200
    item_runtime.patch_timeout = 10

    def call(*, item=ORDER["id"], operations=None, **kwargs):
        if item_runtime.patch_timeout is not None:
            kwargs.setdefault("timeout", item_runtime.patch_timeout)
        return item_runtime.invoke(
            item_runtime.container.patch_item,
            item,
            ORDER["customerId"],
            ([{"op": "set", "path": "/total", "value": 200}] if operations is None else operations),
            **kwargs,
        )

    item_runtime.patch = call
    return item_runtime


@pytest.fixture(name="point_write", params=["delete", "upsert", "replacement", "patch"])
def point_write_harness(request, item_runtime):  # pylint: disable=unused-argument
    harness = request.getfixturevalue(request.param)
    harness.write = getattr(harness, request.param)
    harness.operation = "replace_item" if request.param == "replacement" else f"{request.param}_item"
    harness.expected_result = None if request.param == "delete" else ORDER
    harness.service_error_status = 404 if request.param == "delete" else 412
    harness.service_error_type = (
        CosmosResourceNotFoundError if request.param == "delete" else CosmosAccessConditionFailedError
    )
    return harness


def assert_item_attempts(harness, recording, parent, status, name, owner="ContainerProxy"):
    attempts = attempt_spans(recording)
    operations = [span for span in recording.exporter.get_finished_spans() if span.name == f"{owner}.{name}"]
    assert len(operations) == 1
    operation = operations[0]
    assert operation.parent.span_id == parent.get_span_context().span_id
    assert operation.status.status_code is (trace.StatusCode.UNSET if status < 400 else trace.StatusCode.ERROR)
    # error.type is the raised exception's class; the status stays in db.response.status_code.
    if status >= 400:
        assert operation.attributes["error.type"] not in (str(status), "_OTHER")
    else:
        assert "error.type" not in operation.attributes
    assert operation.attributes["db.response.status_code"] == str(status)
    assert operation.attributes["db.namespace"] == "sales"
    expected_collection = "orders" if owner == "ContainerProxy" or "container" in name else None
    assert operation.attributes.get("db.collection.name") == expected_collection
    payload = harness.payloads[0]
    assert operation.attributes["azure.cosmosdb.operation.request_count"] == payload["request_count"]
    assert operation.attributes["azure.cosmosdb.operation.retained_request_count"] == len(attempts)
    assert len(attempts) == payload["retained_request_count"]
    for span, row in zip(attempts, payload["attempts"]):
        assert span.parent.span_id == operation.context.span_id
        assert span.context.trace_id == operation.context.trace_id
        assert operation.start_time <= span.start_time == row["start_ns"]
        assert span.end_time == row["end_ns"] <= operation.end_time


@pytest.mark.parametrize("status", [201, 409, 408])
@pytest.mark.parametrize("return_properties", [False, True])
@pytest.mark.parametrize(
    "mode",
    [
        "enabled",
        "disabled",
        "global-disabled",
        "sampled-out",
        "merged",
        "handler-only",
        "attributes",
        "enable-call",
    ],
)
def test_container_create_owns_returned_proxy_and_properties_rust(  # pylint: disable=too-many-statements
    container_create, recording, status, return_properties, mode
):
    harness = container_create
    harness.response_status = status
    seen, hooks, received = [], [], []
    harness.database._client_context = replace(
        harness.database._client_context,
        telemetry_handlers=(telemetry.CompletionHandler(seen.append, collect_attempts=mode == "handler-only"),),
    )
    kwargs = {"timeout": 10, "return_properties": return_properties}
    if mode in ("global-disabled", "handler-only", "enable-call"):
        settings.tracing_enabled = False
    elif mode == "disabled":
        kwargs["tracing_options"] = {"enabled": False}
    elif mode == "sampled-out":
        recording.provider.sampler = ALWAYS_OFF
    elif mode == "merged":
        kwargs["merge_span"] = True
    if mode == "enable-call":
        kwargs["tracing_options"] = {"enabled": True}
    elif mode == "attributes":
        kwargs["tracing_attributes"] = {"test.context": "create-config"}
    collect = mode in ("enabled", "handler-only", "attributes", "enable-call")

    def hook(headers, body):
        state = telemetry._OPERATION.get()
        assert state is not None and not state.closed
        assert state.adapter is harness.database._client_context.adapter is harness.connection._adapter
        assert state.binding_operation == "create_container" and state.collector.received == int(collect)
        assert not seen and not attempt_spans(recording)
        assert body["partitionKey"]["paths"] == ["/customerId"]
        received.append(deepcopy(body))
        hooks.append(body)
        headers.clear()
        # The hook gets its own copy, so this edit must not reach the returned properties.
        body["defaultTtl"] = 42

    def cache(link, properties):
        assert link == "dbs/sales/colls/orders"
        assert properties["partitionKey"]["paths"] == ["/customerId"]
        assert not telemetry._OPERATION.get().closed and not seen
        assert len(hooks) == 1

    harness.container._client_context.container_metadata.set_properties.side_effect = cache
    with trace.get_tracer("customer").start_as_current_span("create_disposable") as parent:
        if status == 201:
            result = harness.create_container(response_hook=hook, **kwargs)
            container = result[0] if return_properties else result
            assert isinstance(container, (ContainerProxy, SyncContainerProxy))
            assert container.id == "orders" and container._client_context is harness.database._client_context
            if return_properties:
                # The returned properties are exactly what the service backend sent; the hook edited only its copy.
                assert result[1] == received[0] and result[1] is not hooks[0]
                assert hooks[0]["defaultTtl"] == 42
            harness.container._client_context.container_metadata.set_properties.assert_called_once()
        else:
            with pytest.raises(CosmosResourceExistsError if status == 409 else ServiceResponseError) as caught:
                harness.create_container(response_hook=hook, **kwargs)
            if status == 408:
                assert caught.value.__cause__ is harness.driver_error
            assert not hooks
            harness.container._client_context.container_metadata.set_properties.assert_not_called()
        assert trace.get_current_span() is parent
    assert len(harness.calls) == 1 and harness.calls[0][0] is collect
    prepared = harness.prepared_requests[0]
    assert prepared.op == "create_container" and prepared.item_id == "sales"
    assert prepared.container_link == "" and prepared.settings.timeout_seconds == 10
    assert json.loads(prepared.body_bytes)["partitionKey"]["paths"] == ["/customerId"]
    assert not any("tracing" in key or "test." in key for key in prepared.headers)
    harness.connection.CreateContainer.assert_not_called()
    harness.connection.ReadContainer.assert_not_called()
    assert len(seen) == 1 and seen[0].operation == "create_container"
    assert seen[0].outcome == ("success" if status == 201 else "error")
    assert (seen[0].diagnostics is not None) is collect
    if status != 408:
        assert harness.database._client_context.response_state.last_response_headers["x-ms-cosmos-sdk-diagnostics"] == "diagnostic-text"
    if mode in ("enabled", "attributes", "enable-call"):
        assert_item_attempts(
            harness,
            recording,
            parent,
            status,
            "create_container",
            owner="DatabaseProxy",
        )
        if mode == "attributes":
            operation = next(
                span
                for span in recording.exporter.get_finished_spans()
                if span.name == "DatabaseProxy.create_container"
            )
            assert operation.attributes["test.context"] == "create-config"
    else:
        assert not attempt_spans(recording)
    assert telemetry._OPERATION.get() is None


@pytest.mark.parametrize("status", [200, 404, 412, 408])
@pytest.mark.parametrize("return_properties", [False, True])
@pytest.mark.parametrize(
    "mode",
    [
        "enabled",
        "disabled",
        "global-disabled",
        "sampled-out",
        "merged",
        "handler-only",
        "attributes",
        "enable-call",
    ],
)
def test_container_replace_owns_hook_snapshots_and_proxy_completion_rust(  # pylint: disable=too-many-statements
    container_replace, recording, status, return_properties, mode
):
    harness = container_replace
    harness.response_status = status
    seen, hooks = [], []
    harness.database._client_context = replace(
        harness.database._client_context,
        telemetry_handlers=(telemetry.CompletionHandler(seen.append, collect_attempts=mode == "handler-only"),),
    )
    kwargs = {"timeout": 10, "return_properties": return_properties, "default_ttl": 600}
    if mode in ("global-disabled", "handler-only", "enable-call"):
        settings.tracing_enabled = False
    elif mode == "disabled":
        kwargs["tracing_options"] = {"enabled": False}
    elif mode == "sampled-out":
        recording.provider.sampler = ALWAYS_OFF
    elif mode == "merged":
        kwargs["merge_span"] = True
    if mode == "enable-call":
        kwargs["tracing_options"] = {"enabled": True}
    elif mode == "attributes":
        kwargs["tracing_attributes"] = {"test.context": "replace-config"}
    collect = mode in ("enabled", "handler-only", "attributes", "enable-call")

    def hook(headers, body):
        state = telemetry._OPERATION.get()
        assert state is not None and not state.closed
        assert state.adapter is harness.database._client_context.adapter is harness.connection._adapter
        assert state.binding_operation == "replace_container" and state.collector.received == int(collect)
        assert not seen and not attempt_spans(recording)
        assert body["defaultTtl"] == 600 and body["partitionKey"]["paths"] == ["/customerId"]
        hooks.append(body)
        headers.clear()
        body["partitionKey"]["paths"].append("/hook-only")
        body["indexingPolicy"]["includedPaths"][0]["path"] = "/hook-only/*"
        body["defaultTtl"] = 42

    def cache(link, properties):
        assert link == "dbs/sales/colls/orders"
        assert properties["partitionKey"]["paths"] == ["/customerId"]
        assert not telemetry._OPERATION.get().closed and not seen
        assert len(hooks) == 1

    harness.container._client_context.container_metadata.set_properties.side_effect = cache
    with trace.get_tracer("customer").start_as_current_span("replace_disposable") as parent:
        if status == 200:
            result = harness.replace_container(response_hook=hook, **kwargs)
            container = result[0] if return_properties else result
            assert isinstance(container, (ContainerProxy, SyncContainerProxy))
            assert container.id == "orders" and container._client_context is harness.database._client_context
            if return_properties:
                assert result[1] is not hooks[0] and result[1]["defaultTtl"] == 600
                assert result[1]["partitionKey"]["paths"] == ["/customerId"]
                assert result[1]["indexingPolicy"]["includedPaths"] == [{"path": "/*"}]
                assert result[1].get_response_headers()["x-ms-request-charge"] == "5.0"
            harness.container._client_context.container_metadata.set_properties.assert_called_once()
        else:
            error_type = {
                404: CosmosResourceNotFoundError,
                412: CosmosAccessConditionFailedError,
                408: ServiceResponseError,
            }[status]
            with pytest.raises(error_type) as caught:
                harness.replace_container(response_hook=hook, **kwargs)
            if status == 408:
                assert caught.value.__cause__ is harness.driver_error
            else:
                assert caught.value.status_code == status
            assert not hooks
            harness.container._client_context.container_metadata.set_properties.assert_not_called()
        assert trace.get_current_span() is parent
    assert len(harness.calls) == 1 and harness.calls[0][0] is collect
    prepared = harness.prepared_requests[0]
    assert prepared.op == "replace_container" and prepared.container_link == "dbs/sales/colls/orders"
    assert prepared.settings.timeout_seconds == 10
    assert 0 < harness.calls[0][1] <= 10
    assert json.loads(prepared.body_bytes)["defaultTtl"] == 600
    assert not any("tracing" in key or "test." in key for key in prepared.headers)
    harness.connection.ReplaceContainer.assert_not_called()
    harness.connection.ReadContainer.assert_not_called()
    assert len(seen) == 1 and seen[0].operation == "replace_container"
    assert seen[0].outcome == ("success" if status == 200 else "error")
    assert (seen[0].diagnostics is not None) is collect
    if status != 408:
        assert harness.database._client_context.response_state.last_response_headers["x-ms-cosmos-sdk-diagnostics"] == "diagnostic-text"
    if mode in ("enabled", "attributes", "enable-call"):
        assert_item_attempts(
            harness,
            recording,
            parent,
            status,
            "replace_container",
            owner="DatabaseProxy",
        )
        if mode == "attributes":
            operation = next(
                span
                for span in recording.exporter.get_finished_spans()
                if span.name == "DatabaseProxy.replace_container"
            )
            assert operation.attributes["test.context"] == "replace-config"
    else:
        assert not attempt_spans(recording)
    assert telemetry._OPERATION.get() is None


def test_container_replace_metadata_is_not_an_extra_contribution_rust(container_replace, recording, monkeypatch):
    harness = container_replace
    is_async = isinstance(harness.backend, binding_adapter.AsyncBindingAdapter)
    module = binding_adapter if is_async else sync_binding_adapter
    binding_name = "replace_container_async" if is_async else "replace_container"
    metadata_name = "get_container_metadata_async" if is_async else "get_container_metadata"
    original = getattr(module._rust_module, binding_name)
    metadata = (AsyncMock if is_async else Mock)(return_value=("container-rid", ("/customerId",), "Hash", False))
    monkeypatch.setattr(module._rust_module, metadata_name, metadata, raising=False)

    async def replace_async(*args, **kwargs):
        await harness.backend.get_container_metadata(harness.container.container_link)
        return await original(*args, **kwargs)

    def replace_sync(*args, **kwargs):
        harness.backend.get_container_metadata(harness.container.container_link)
        return original(*args, **kwargs)

    monkeypatch.setattr(module._rust_module, binding_name, replace_async if is_async else replace_sync)
    with trace.get_tracer("customer").start_as_current_span("replace_disposable") as parent:
        assert harness.replace_container().id == "orders"
    metadata.assert_called_once_with("test-driver", harness.container.container_link)
    assert len(harness.calls) == 1
    assert_item_attempts(harness, recording, parent, 200, "replace_container", owner="DatabaseProxy")


@pytest.mark.parametrize("mode", ["enabled", "disabled", "global-disabled"])
@pytest.mark.parametrize("failure", ["none", "diagnostics", "emitter", "handler"])
@pytest.mark.parametrize("outcome", ["success", "hook-error", "cache-error", "timeout"])
def test_container_write_preserves_errors_when_reporting_fails_rust(
    container_write, recording, monkeypatch, mode, failure, outcome
):
    harness = container_write
    original = ValueError("public completion failure")
    hook = Mock(side_effect=original if outcome == "hook-error" else None)
    if outcome == "cache-error":
        harness.container._client_context.container_metadata.set_properties.side_effect = original
    kwargs = {"tracing_options": {"enabled": False}} if mode == "disabled" else {}
    if mode == "global-disabled":
        settings.tracing_enabled = False
    if outcome == "timeout":
        harness.response_status = 408
        harness.driver_error_type = TimeoutError
    seen = []
    handlers = (telemetry.CompletionHandler(seen.append),)
    if failure == "diagnostics":
        harness.transform = lambda result: (result[0], {"schema_version": 999})
    elif failure == "emitter":
        monkeypatch.setattr(
            telemetry,
            "emit_attempts",
            Mock(side_effect=RuntimeError("emitter failure")),
        )
    elif failure == "handler":
        handlers = (telemetry.CompletionHandler(Mock(side_effect=RuntimeError("handler failure"))),) + handlers
    harness.database._client_context = replace(harness.database._client_context, telemetry_handlers=handlers)
    if outcome == "success":
        assert harness.write_container(response_hook=hook, **kwargs).id == "orders"
    else:
        with pytest.raises(TimeoutError if outcome == "timeout" else ValueError) as caught:
            harness.write_container(response_hook=hook, **kwargs)
        assert caught.value is (harness.driver_error if outcome == "timeout" else original)
    assert hook.call_count == (0 if outcome == "timeout" else 1)
    assert len(harness.calls) == len(seen) == 1
    assert seen[0].outcome == ("success" if outcome == "success" else "error")
    harness.connection_write.assert_not_called()
    if mode != "enabled":
        assert not attempt_spans(recording)
    elif failure in ("none", "handler"):
        assert len(attempt_spans(recording)) == harness.payloads[0]["retained_request_count"]
        operation = next(
            span
            for span in recording.exporter.get_finished_spans()
            if span.name == f"DatabaseProxy.{harness.operation}"
        )
        assert operation.status.status_code is (
            trace.StatusCode.UNSET if outcome == "success" else trace.StatusCode.ERROR
        )
    assert telemetry._OPERATION.get() is None


@pytest.mark.parametrize("operation", ["create_container", "replace_container"])
def test_async_container_write_cancellation_closes_database_operation_rust(create, recording, operation):
    harness = create
    connection = SimpleNamespace(
        _adapter=harness.backend,
        CreateContainer=Mock(side_effect=AssertionError("Unexpected connection create")),
        ReplaceContainer=Mock(side_effect=AssertionError("Unexpected connection replacement")),
    )
    database = DatabaseProxy(connection, "sales", _client_context=harness.container._client_context)
    seen = []
    database._client_context = replace(
        database._client_context,
        telemetry_handlers=(telemetry.CompletionHandler(seen.append),),
    )
    hook = Mock()

    async def run():
        harness.gate = asyncio.Event()
        with trace.get_tracer("customer").start_as_current_span("create_disposable"):
            pending = asyncio.create_task(
                getattr(database, operation)(
                    "orders",
                    PartitionKey(path="/customerId"),
                    response_hook=hook,
                    timeout=10,
                )
            )
            await harness.gate.wait()
            pending.cancel()
            with pytest.raises(asyncio.CancelledError):
                await pending

    asyncio.run(run())
    assert len(harness.calls) == len(seen) == 1
    assert seen[0].operation == operation and seen[0].outcome == "cancelled"
    assert seen[0].diagnostics is None
    hook.assert_not_called()
    connection.CreateContainer.assert_not_called()
    connection.ReplaceContainer.assert_not_called()
    assert not database._client_context.container_metadata.properties
    assert not attempt_spans(recording)
    assert telemetry._OPERATION.get() is None


@pytest.mark.parametrize("status", [204, 404, 412, 408])
@pytest.mark.parametrize(
    "mode",
    [
        "enabled",
        "disabled",
        "global-disabled",
        "sampled-out",
        "merged",
        "handler-only",
        "attributes",
        "enable-call",
    ],
)
def test_container_delete_owns_database_context_until_completion_rust(  # pylint: disable=too-many-statements
    container_delete, recording, status, mode
):
    harness = container_delete
    harness.response_status = status
    seen, hooks = [], []
    harness.database._client_context = replace(
        harness.database._client_context,
        telemetry_handlers=(telemetry.CompletionHandler(seen.append, collect_attempts=mode == "handler-only"),),
    )
    kwargs = {"timeout": 10}
    if mode in ("global-disabled", "handler-only", "enable-call"):
        settings.tracing_enabled = False
    elif mode == "disabled":
        kwargs["tracing_options"] = {"enabled": False}
    elif mode == "sampled-out":
        recording.provider.sampler = ALWAYS_OFF
    elif mode == "merged":
        kwargs["merge_span"] = True
    if mode == "enable-call":
        kwargs["tracing_options"] = {"enabled": True}
    elif mode == "attributes":
        kwargs["tracing_options"] = {"attributes": {"test.context": "delete-config"}}
        kwargs["tracing_attributes"] = {"test.kwargs": "delete-config"}
    collect = mode in ("enabled", "handler-only", "attributes", "enable-call")

    def hook(headers, body):
        state = telemetry._OPERATION.get()
        assert state is not None and not state.closed
        assert state.adapter is harness.database._client_context.adapter is harness.connection._adapter
        assert state.binding_operation == "delete_container"
        assert state.collector.received == int(collect)
        assert not seen and not attempt_spans(recording)
        assert body is None
        hooks.append(dict(headers))
        headers.clear()

    with trace.get_tracer("customer").start_as_current_span("delete_disposable") as parent:
        if status == 204:
            assert harness.delete_container(response_hook=hook, **kwargs) is None
            assert len(hooks) == 1
        else:
            error_type = {
                404: CosmosResourceNotFoundError,
                412: CosmosAccessConditionFailedError,
                408: ServiceResponseError,
            }[status]
            with pytest.raises(error_type) as caught:
                harness.delete_container(response_hook=hook, **kwargs)
            if status == 408:
                assert caught.value.__cause__ is harness.driver_error
            else:
                assert caught.value.status_code == status
            assert not hooks
        assert trace.get_current_span() is parent
    assert len(harness.calls) == 1 and harness.calls[0][0] is collect
    prepared = harness.prepared_requests[0]
    assert prepared.op == "delete_container" and prepared.settings.timeout_seconds == 10
    assert not any("test." in key or "tracing" in key for key in prepared.headers)
    harness.connection.DeleteContainer.assert_not_called()
    harness.connection.ReadContainer.assert_not_called()
    assert len(seen) == 1 and seen[0].operation == "delete_container"
    assert seen[0].outcome == ("success" if status == 204 else "error")
    assert (seen[0].diagnostics is not None) is collect
    if status != 408:
        assert harness.database._client_context.response_state.last_response_headers["x-ms-cosmos-sdk-diagnostics"] == "diagnostic-text"
    if mode in ("enabled", "attributes", "enable-call"):
        assert_item_attempts(
            harness,
            recording,
            parent,
            status,
            "delete_container",
            owner="DatabaseProxy",
        )
        if mode == "attributes":
            operation = next(
                span
                for span in recording.exporter.get_finished_spans()
                if span.name == "DatabaseProxy.delete_container"
            )
            assert operation.attributes["test.context"] == operation.attributes["test.kwargs"] == "delete-config"
    else:
        assert not attempt_spans(recording)
    assert telemetry._OPERATION.get() is None


@pytest.mark.parametrize("mode", ["enabled", "disabled", "global-disabled"])
@pytest.mark.parametrize("failure", ["none", "diagnostics", "emitter", "handler"])
@pytest.mark.parametrize("outcome", ["success", "hook-error", "timeout"])
def test_container_delete_preserves_errors_when_reporting_fails_rust(
    container_delete, recording, monkeypatch, mode, failure, outcome
):
    harness = container_delete
    hook_error = ValueError("customer hook failure")
    hook = Mock(side_effect=hook_error if outcome == "hook-error" else None)
    kwargs = {"tracing_options": {"enabled": False}} if mode == "disabled" else {}
    if mode == "global-disabled":
        settings.tracing_enabled = False
    if outcome == "timeout":
        harness.response_status = 408
        harness.driver_error_type = TimeoutError
    seen = []
    handlers = (telemetry.CompletionHandler(seen.append),)
    if failure == "diagnostics":
        harness.transform = lambda result: (result[0], {"schema_version": 999})
    elif failure == "emitter":
        monkeypatch.setattr(
            telemetry,
            "emit_attempts",
            Mock(side_effect=RuntimeError("emitter failure")),
        )
    elif failure == "handler":
        handlers = (telemetry.CompletionHandler(Mock(side_effect=RuntimeError("handler failure"))),) + handlers
    harness.database._client_context = replace(harness.database._client_context, telemetry_handlers=handlers)
    if outcome == "success":
        assert harness.delete_container(response_hook=hook, **kwargs) is None
    else:
        with pytest.raises(TimeoutError if outcome == "timeout" else ValueError) as caught:
            harness.delete_container(response_hook=hook, **kwargs)
        assert caught.value is (harness.driver_error if outcome == "timeout" else hook_error)
    assert hook.call_count == (0 if outcome == "timeout" else 1)
    if hook.called:
        assert hook.call_args.args[1] is None
    assert len(harness.calls) == len(seen) == 1
    assert seen[0].outcome == ("success" if outcome == "success" else "error")
    harness.connection.DeleteContainer.assert_not_called()
    if mode != "enabled":
        assert not attempt_spans(recording)
    elif failure in ("none", "handler"):
        assert len(attempt_spans(recording)) == harness.payloads[0]["retained_request_count"]
        operation = next(
            span for span in recording.exporter.get_finished_spans() if span.name == "DatabaseProxy.delete_container"
        )
        assert operation.status.status_code is (
            trace.StatusCode.UNSET if outcome == "success" else trace.StatusCode.ERROR
        )
    assert telemetry._OPERATION.get() is None


def test_container_delete_internal_metadata_is_not_a_second_contribution_rust(container_delete, recording, monkeypatch):
    harness = container_delete
    is_async = isinstance(harness.backend, binding_adapter.AsyncBindingAdapter)
    module = binding_adapter if is_async else sync_binding_adapter
    binding_name = "delete_container_async" if is_async else "delete_container"
    metadata_name = "get_container_metadata_async" if is_async else "get_container_metadata"
    original = getattr(module._rust_module, binding_name)
    metadata = (AsyncMock if is_async else Mock)(return_value=("container-rid", ("/customerId",), "Hash", False))
    monkeypatch.setattr(module._rust_module, metadata_name, metadata, raising=False)

    async def delete_async(*args, **kwargs):
        await harness.backend.get_container_metadata(harness.container.container_link)
        return await original(*args, **kwargs)

    def delete_sync(*args, **kwargs):
        harness.backend.get_container_metadata(harness.container.container_link)
        return original(*args, **kwargs)

    monkeypatch.setattr(module._rust_module, binding_name, delete_async if is_async else delete_sync)
    with trace.get_tracer("customer").start_as_current_span("delete_disposable") as parent:
        assert harness.delete_container() is None
    metadata.assert_called_once_with("test-driver", harness.container.container_link)
    assert len(harness.calls) == 1
    assert_item_attempts(harness, recording, parent, 204, "delete_container", owner="DatabaseProxy")


def test_async_container_delete_cancellation_closes_database_operation_rust(create, recording):
    harness = create
    harness.connection = SimpleNamespace(
        _adapter=harness.backend,
        DeleteContainer=Mock(side_effect=AssertionError("Unexpected connection delete")),
    )
    harness.database = DatabaseProxy(harness.connection, "sales", _client_context=harness.container._client_context)
    seen = []
    harness.database._client_context = replace(
        harness.database._client_context,
        telemetry_handlers=(telemetry.CompletionHandler(seen.append),),
    )
    hook = Mock()

    async def run():
        harness.gate = asyncio.Event()
        with trace.get_tracer("customer").start_as_current_span("delete_disposable"):
            pending = asyncio.create_task(harness.database.delete_container("orders", response_hook=hook, timeout=10))
            await harness.gate.wait()
            pending.cancel()
            with pytest.raises(asyncio.CancelledError):
                await pending

    asyncio.run(run())
    assert len(harness.calls) == len(seen) == 1
    assert seen[0].operation == "delete_container" and seen[0].outcome == "cancelled"
    assert seen[0].diagnostics is None
    hook.assert_not_called()
    harness.connection.DeleteContainer.assert_not_called()
    assert not attempt_spans(recording)
    assert telemetry._OPERATION.get() is None


@pytest.mark.parametrize("status", [200, 304, 404, 412, 408])
@pytest.mark.parametrize(
    "mode",
    [
        "enabled",
        "disabled",
        "global-disabled",
        "sampled-out",
        "merged",
        "handler-only",
        "attributes",
        "enable-call",
    ],
)
def test_container_read_owns_diagnostics_through_hook_and_cache_rust(  # pylint: disable=too-many-statements
    container_read, recording, status, mode
):
    harness = container_read
    harness.response_status = status
    seen, hooks = [], []
    harness.container._client_context = replace(
        harness.container._client_context,
        telemetry_handlers=(telemetry.CompletionHandler(seen.append, collect_attempts=mode == "handler-only"),),
    )
    kwargs = {}
    if mode in ("global-disabled", "handler-only", "enable-call"):
        settings.tracing_enabled = False
    elif mode == "disabled":
        kwargs["tracing_options"] = {"enabled": False}
    elif mode == "sampled-out":
        recording.provider.sampler = ALWAYS_OFF
    elif mode == "merged":
        kwargs["merge_span"] = True
    if mode == "enable-call":
        kwargs["tracing_options"] = {"enabled": True}
    elif mode == "attributes":
        kwargs["tracing_options"] = {"attributes": {"test.context": "read-config"}}
        kwargs["tracing_attributes"] = {"test.kwargs": "read-config"}
    collect = mode in ("enabled", "handler-only", "attributes", "enable-call")

    def check_open_state():
        state = telemetry._OPERATION.get()
        assert state is not None and not state.closed
        assert state.binding_operation == "read_container"
        assert state.collector.received == int(collect)
        assert not seen and not attempt_spans(recording)

    def hook(headers, body):
        check_open_state()
        hooks.append(deepcopy(body))
        headers.clear()
        if body:
            body["partitionKey"]["paths"][0] = "/hook-only"
            body["indexingPolicy"].clear()

    harness.container._client_context.container_metadata.set_properties.side_effect = lambda *_: check_open_state()
    with trace.get_tracer("customer").start_as_current_span("inspect_orders") as parent:
        if status < 400:
            result = harness.read_properties(response_hook=hook, **kwargs)
            assert result == (CONTAINER_PROPERTIES if status == 200 else {})
            assert hooks == ([result] if status == 200 else [None])
            assert result.get_response_headers()["x-ms-cosmos-sdk-diagnostics"] == "diagnostic-text"
            if status == 200:
                cached = harness.container._client_context.container_metadata.set_properties.call_args.args[1]
                assert cached["partitionKey"] == CONTAINER_PROPERTIES["partitionKey"]
            else:
                harness.container._client_context.container_metadata.set_properties.assert_not_called()
        else:
            error_type = {
                404: CosmosResourceNotFoundError,
                412: CosmosAccessConditionFailedError,
                408: ServiceResponseError,
            }[status]
            with pytest.raises(error_type) as caught:
                harness.read_properties(response_hook=hook, **kwargs)
            if status == 408:
                assert caught.value.__cause__ is harness.driver_error
            else:
                assert caught.value.status_code == status
            assert not hooks
            harness.container._client_context.container_metadata.set_properties.assert_not_called()
        assert trace.get_current_span() is parent

    assert len(harness.calls) == 1
    assert harness.calls[0][0] is collect
    assert harness.prepared_requests[0].op == "read_container"
    harness.connection.ReadContainer.assert_not_called()
    assert len(seen) == 1 and seen[0].operation == "read"
    assert seen[0].outcome == ("success" if status < 400 else "error")
    assert (seen[0].diagnostics is not None) is collect
    if mode in ("enabled", "attributes", "enable-call"):
        assert_item_attempts(harness, recording, parent, status, "read")
        if mode == "attributes":
            operation = next(
                span for span in recording.exporter.get_finished_spans() if span.name == "ContainerProxy.read"
            )
            assert operation.attributes["test.context"] == operation.attributes["test.kwargs"] == "read-config"
            assert not any("test." in key or "tracing" in key for key in harness.prepared_requests[0].headers)
    else:
        assert not attempt_spans(recording)
    assert telemetry._OPERATION.get() is None


@pytest.mark.parametrize("failure", ["diagnostics", "emitter", "handler"])
@pytest.mark.parametrize("outcome", ["success", "hook-error", "timeout"])
def test_metadata_read_reporting_failures_preserve_execution_rust(metadata_read, monkeypatch, failure, outcome):
    harness = metadata_read
    previous = getattr(harness.read_proxy, "_properties", None)
    hook_error = ValueError("customer hook failure")
    hook = Mock(side_effect=hook_error if outcome == "hook-error" else None)
    if outcome == "timeout":
        harness.response_status = 408
        harness.driver_error_type = TimeoutError
    seen = []
    handlers = (telemetry.CompletionHandler(seen.append),)
    if failure == "diagnostics":
        harness.transform = lambda result: (result[0], {"schema_version": 999})
    elif failure == "emitter":
        monkeypatch.setattr(
            telemetry,
            "emit_attempts",
            Mock(side_effect=RuntimeError("emitter failure")),
        )
    else:
        handlers = (telemetry.CompletionHandler(Mock(side_effect=RuntimeError("handler failure"))),) + handlers
    harness.read_proxy._client_context = replace(harness.read_proxy._client_context, telemetry_handlers=handlers)
    if outcome == "success":
        assert harness.read_properties(response_hook=hook) == harness.expected_properties
    else:
        with pytest.raises(TimeoutError if outcome == "timeout" else ValueError) as caught:
            harness.read_properties(response_hook=hook)
        assert caught.value is (harness.driver_error if outcome == "timeout" else hook_error)
        if harness.read_proxy is harness.container:
            harness.container._client_context.container_metadata.set_properties.assert_not_called()
        else:
            assert harness.read_proxy._properties is previous
    assert hook.call_count == (0 if outcome == "timeout" else 1)
    assert len(harness.calls) == len(seen) == 1
    assert seen[0].outcome == ("success" if outcome == "success" else "error")
    assert telemetry._OPERATION.get() is None


def test_internal_metadata_does_not_contribute_to_public_container_read_rust(container_read, recording, monkeypatch):
    harness = container_read
    is_async = isinstance(harness.backend, binding_adapter.AsyncBindingAdapter)
    module = binding_adapter if is_async else sync_binding_adapter
    binding_name = "read_container_async" if is_async else "read_container"
    metadata_name = "get_container_metadata_async" if is_async else "get_container_metadata"
    original = getattr(module._rust_module, binding_name)
    metadata = (AsyncMock if is_async else Mock)(return_value=("container-rid", ("/customerId",), "Hash", False))
    monkeypatch.setattr(module._rust_module, metadata_name, metadata, raising=False)

    async def read_async(*args, **kwargs):
        await harness.backend.get_container_metadata(harness.container.container_link)
        return await original(*args, **kwargs)

    def read_sync(*args, **kwargs):
        harness.backend.get_container_metadata(harness.container.container_link)
        return original(*args, **kwargs)

    monkeypatch.setattr(module._rust_module, binding_name, read_async if is_async else read_sync)
    with trace.get_tracer("customer").start_as_current_span("inspect_orders") as parent:
        assert harness.read_properties() == CONTAINER_PROPERTIES
    metadata.assert_called_once_with("test-driver", harness.container.container_link)
    assert len(harness.calls) == 1
    assert_item_attempts(harness, recording, parent, 200, "read")
    assert (
        len([span for span in recording.exporter.get_finished_spans() if span.name.startswith("ContainerProxy.")]) == 1
    )


@pytest.mark.parametrize("owner", ["container", "database"])
def test_async_metadata_read_cancellation_completes_without_diagnostics_rust(create, recording, owner):
    create.response_status = 200
    create.container._response_state = SimpleNamespace(
        _adapter=create.backend,
        ReadContainer=Mock(side_effect=AssertionError("Unexpected connection read")),
        ReadDatabase=Mock(side_effect=AssertionError("Unexpected connection database read")),
    )
    proxy = create.container
    if owner == "database":
        proxy = DatabaseProxy(
            create.container._response_state,
            "sales",
            _client_context=create.container._client_context,
        )
    seen = []
    proxy._client_context = replace(
        proxy._client_context,
        telemetry_handlers=(telemetry.CompletionHandler(seen.append),),
    )
    hook = Mock()

    async def run():
        create.gate = asyncio.Event()
        with trace.get_tracer("customer").start_as_current_span("inspect_orders"):
            pending = asyncio.create_task(proxy.read(response_hook=hook, timeout=10))
            await create.gate.wait()
            pending.cancel()
            with pytest.raises(asyncio.CancelledError):
                await pending

    asyncio.run(run())
    assert len(create.calls) == len(seen) == 1
    assert seen[0].operation == "read" and seen[0].outcome == "cancelled"
    assert seen[0].diagnostics is None
    hook.assert_not_called()
    assert not create.container._client_context.container_metadata.properties
    create.container._response_state.ReadDatabase.assert_not_called()
    if owner == "database":
        assert proxy._properties is None
    assert not attempt_spans(recording)
    assert telemetry._OPERATION.get() is None


@pytest.mark.parametrize("status", [200, 304, 404, 408])
@pytest.mark.parametrize(
    "mode",
    [
        "enabled",
        "disabled",
        "global-disabled",
        "sampled-out",
        "merged",
        "handler-only",
        "attributes",
        "enable-call",
    ],
)
def test_database_read_owns_diagnostics_through_hook_and_properties_rust(  # pylint: disable=too-many-statements
    database_read, recording, status, mode
):
    harness = database_read
    harness.response_status = status
    previous = harness.database._properties
    seen, hooks, completed_properties = [], [], []

    def complete(completion):
        assert (harness.database._properties is previous) is (status >= 400)
        completed_properties.append(harness.database._properties)
        seen.append(completion)

    harness.database._client_context = replace(
        harness.database._client_context,
        telemetry_handlers=(telemetry.CompletionHandler(complete, collect_attempts=mode == "handler-only"),),
    )
    kwargs = {"timeout": 10}
    if mode in ("global-disabled", "handler-only", "enable-call"):
        settings.tracing_enabled = False
    elif mode == "disabled":
        kwargs["tracing_options"] = {"enabled": False}
    elif mode == "sampled-out":
        recording.provider.sampler = ALWAYS_OFF
    elif mode == "merged":
        kwargs["merge_span"] = True
    if mode == "enable-call":
        kwargs["tracing_options"] = {"enabled": True}
    elif mode == "attributes":
        kwargs["tracing_options"] = {"attributes": {"test.context": "database-read"}}
        kwargs["tracing_attributes"] = {"test.kwargs": "database-read"}
    collect = mode in ("enabled", "handler-only", "attributes", "enable-call")

    def hook(headers, body):
        state = telemetry._OPERATION.get()
        assert state is not None and not state.closed
        assert state.adapter is harness.backend and state.binding_operation == "read_database"
        assert state.collector.received == int(collect)
        assert not seen and not attempt_spans(recording)
        assert harness.database._properties is previous
        hooks.append({"body": body})
        headers.clear()
        if body is not None:
            body["id"] = "hook-only"
            body["nested"]["value"] = 71

    with trace.get_tracer("customer").start_as_current_span("inspect_sales") as parent:
        if status < 400:
            result = harness.read_properties(response_hook=hook, **kwargs)
            assert result is harness.database._properties is completed_properties[0]
            if status == 304:
                assert result == {} and hooks[0]["body"] is None
            else:
                assert result["id"] == "sales" and hooks[0]["body"]["id"] == "hook-only"
                assert result["nested"] is hooks[0]["body"]["nested"]
                assert result["nested"]["value"] == 71
            assert result.get_response_headers()["x-ms-cosmos-sdk-diagnostics"] == "diagnostic-text"
        else:
            with pytest.raises(CosmosResourceNotFoundError if status == 404 else ServiceResponseError) as caught:
                harness.read_properties(response_hook=hook, **kwargs)
            assert harness.database._properties is previous
            if status == 408:
                assert caught.value.__cause__ is harness.driver_error
            else:
                assert caught.value.status_code == 404
            assert not hooks
        assert trace.get_current_span() is parent
    assert len(harness.calls) == len(seen) == 1
    assert harness.calls[0][0] is collect
    # Deadline addition/subtraction can round the remaining budget slightly upward.
    assert 0 < harness.calls[0][1] <= 10 + 1e-9
    prepared = harness.prepared_requests[0]
    assert prepared.op == "read_database" and prepared.item_id == "sales"
    assert prepared.container_link == "" and prepared.body_bytes == b""
    assert prepared.settings.timeout_seconds == 10
    assert seen[0].operation == "read" and seen[0].outcome == ("success" if status < 400 else "error")
    assert (seen[0].diagnostics is not None) is collect
    harness.connection.ReadDatabase.assert_not_called()
    if mode in ("enabled", "attributes", "enable-call"):
        assert_item_attempts(harness, recording, parent, status, "read", owner="DatabaseProxy")
        if mode == "attributes":
            operation = next(s for s in recording.exporter.get_finished_spans() if s.name == "DatabaseProxy.read")
            assert operation.attributes["test.context"] == operation.attributes["test.kwargs"] == "database-read"
            assert not any("test." in key or "tracing" in key for key in prepared.headers)
    else:
        assert not attempt_spans(recording)
    assert telemetry._OPERATION.get() is None


@pytest.mark.parametrize("returned_diagnostics", [False, True])
def test_database_read_timeout_keeps_cause_and_only_available_diagnostics_rust(
    database_read, recording, returned_diagnostics
):
    harness = database_read
    previous = harness.database._properties
    if returned_diagnostics:
        harness.response_status = 408
        harness.driver_error_type = TimeoutError
    else:
        harness.error = TimeoutError("binding deadline elapsed before a result")
    seen = []
    harness.database._client_context = replace(
        harness.database._client_context,
        telemetry_handlers=(telemetry.CompletionHandler(seen.append),),
    )
    hook = Mock()
    with pytest.raises(CosmosClientTimeoutError) as caught:
        harness.read_properties(timeout=10, response_hook=hook)
    assert caught.value.__cause__ is (harness.driver_error if returned_diagnostics else harness.error)
    assert harness.database._properties is previous
    assert len(harness.calls) == len(seen) == 1
    assert seen[0].outcome == "error"
    assert (seen[0].diagnostics is not None) is returned_diagnostics
    assert bool(attempt_spans(recording)) is returned_diagnostics
    hook.assert_not_called()
    harness.connection.ReadDatabase.assert_not_called()
    assert telemetry._OPERATION.get() is None


@pytest.mark.parametrize("status", [201, 409, 408])
@pytest.mark.parametrize("return_properties", [False, True])
@pytest.mark.parametrize(
    "mode",
    [
        "enabled",
        "disabled",
        "global-disabled",
        "sampled-out",
        "merged",
        "handler-only",
        "attributes",
        "enable-call",
    ],
)
def test_database_create_owns_diagnostics_through_hook_and_proxy_rust(  # pylint: disable=too-many-statements
    database_create, recording, status, return_properties, mode
):
    harness = database_create
    harness.response_status = status
    seen, hooks = [], []
    harness.client._client_context = replace(
        harness.client._client_context,
        telemetry_handlers=(telemetry.CompletionHandler(seen.append, collect_attempts=mode == "handler-only"),),
    )
    kwargs = {"timeout": 10, "return_properties": return_properties}
    if mode in ("global-disabled", "handler-only", "enable-call"):
        settings.tracing_enabled = False
    elif mode == "disabled":
        kwargs["tracing_options"] = {"enabled": False}
    elif mode == "sampled-out":
        recording.provider.sampler = ALWAYS_OFF
    elif mode == "merged":
        kwargs["merge_span"] = True
    if mode == "enable-call":
        kwargs["tracing_options"] = {"enabled": True}
    elif mode == "attributes":
        kwargs["tracing_options"] = {"attributes": {"test.context": "database-create"}}
        kwargs["tracing_attributes"] = {"test.kwargs": "database-create"}
    collect = mode in ("enabled", "handler-only", "attributes", "enable-call")

    def hook(headers, body):
        state = telemetry._OPERATION.get()
        assert state is not None and not state.closed
        assert state.adapter is harness.backend and state.binding_operation == "create_database"
        assert state.collector.received == int(collect)
        assert not seen and not attempt_spans(recording)
        hooks.append(deepcopy(body))
        headers.clear()
        body["id"] = "hook-only"
        body["nested"]["value"] = 71

    with trace.get_tracer("customer").start_as_current_span("create_database") as parent:
        if status == 201:
            result = harness.create_database(response_hook=hook, **kwargs)
            proxy = result[0] if return_properties else result
            assert proxy.id == "sales" and proxy._properties == DATABASE_PROPERTIES
            assert proxy._client_context is harness.client._client_context
            assert proxy._properties.get_response_headers()["x-ms-cosmos-sdk-diagnostics"] == "diagnostic-text"
            if return_properties:
                assert result[1] is proxy._properties
            assert hooks == [DATABASE_PROPERTIES]
        else:
            with pytest.raises(CosmosResourceExistsError if status == 409 else ServiceResponseError) as caught:
                harness.create_database(response_hook=hook, **kwargs)
            if status == 409:
                assert caught.value.status_code == 409
            else:
                assert caught.value.__cause__ is harness.driver_error
            assert not hooks
        assert trace.get_current_span() is parent
    assert len(harness.calls) == len(seen) == 1
    assert harness.calls[0][0] is collect and 0 < harness.calls[0][1] <= 10
    prepared = harness.prepared_requests[0]
    assert prepared.op == "create_database" and prepared.container_link == ""
    assert prepared.item_id == "sales" and json.loads(prepared.body_bytes) == {"id": "sales"}
    assert prepared.settings.timeout_seconds == 10
    assert seen[0].operation == "create_database" and seen[0].outcome == ("success" if status == 201 else "error")
    assert (seen[0].diagnostics is not None) is collect
    harness.connection.CreateDatabase.assert_not_called()
    harness.connection.ReadDatabase.assert_not_called()
    if mode in ("enabled", "attributes", "enable-call"):
        assert_item_attempts(harness, recording, parent, status, "create_database", owner="CosmosClient")
        if mode == "attributes":
            operation = next(
                s for s in recording.exporter.get_finished_spans() if s.name == "CosmosClient.create_database"
            )
            assert operation.attributes["test.context"] == operation.attributes["test.kwargs"] == "database-create"
            assert not any("test." in key or "tracing" in key for key in prepared.headers)
    else:
        assert not attempt_spans(recording)
    assert telemetry._OPERATION.get() is None


@pytest.mark.parametrize("failure", ["none", "diagnostics", "emitter", "handler"])
@pytest.mark.parametrize(
    "outcome",
    ["success", "hook-error", "proxy-error", "returned-timeout", "binding-timeout"],
)
def test_database_create_reporting_preserves_public_outcome_rust(
    database_create, recording, monkeypatch, failure, outcome
):
    harness = database_create
    original_error = ValueError("customer hook or proxy construction failure")
    hook = Mock(side_effect=original_error if outcome == "hook-error" else None)
    if outcome == "proxy-error":
        monkeypatch.setattr(
            sys.modules[type(harness.client).__module__],
            "DatabaseProxy",
            Mock(side_effect=original_error),
        )
    elif outcome == "returned-timeout":
        harness.response_status = 408
        harness.driver_error_type = TimeoutError
    elif outcome == "binding-timeout":
        harness.error = TimeoutError("binding deadline before a returned result")
    seen = []
    handlers = (telemetry.CompletionHandler(seen.append),)
    if failure == "diagnostics":
        harness.transform = lambda result: (result[0], {"schema_version": 999})
    elif failure == "emitter":
        monkeypatch.setattr(
            telemetry,
            "emit_attempts",
            Mock(side_effect=RuntimeError("emitter failure")),
        )
    elif failure == "handler":
        handlers = (telemetry.CompletionHandler(Mock(side_effect=RuntimeError("handler failure"))),) + handlers
    harness.client._client_context = replace(harness.client._client_context, telemetry_handlers=handlers)
    if outcome == "success":
        assert harness.create_database(timeout=10, response_hook=hook).id == "sales"
    elif outcome.endswith("timeout"):
        with pytest.raises(CosmosClientTimeoutError) as caught:
            harness.create_database(timeout=10, response_hook=hook)
        assert caught.value.__cause__ is (harness.driver_error if outcome == "returned-timeout" else harness.error)
    else:
        with pytest.raises(ValueError) as caught:
            harness.create_database(timeout=10, response_hook=hook)
        assert caught.value is original_error
    assert len(harness.calls) == len(seen) == 1
    assert seen[0].outcome == ("success" if outcome == "success" else "error")
    assert hook.call_count == (0 if outcome.endswith("timeout") else 1)
    if failure == "none":
        attempts = attempt_spans(recording)
        assert bool(attempts) is (outcome != "binding-timeout")
        if outcome in ("hook-error", "proxy-error"):
            assert attempts[-1].attributes["db.response.status_code"] == "201"
            (operation,) = [s for s in recording.exporter.get_finished_spans() if s.name.endswith(".create_database")]
            assert operation.attributes["error.type"] == "ValueError"
        elif outcome == "returned-timeout":
            (operation,) = [s for s in recording.exporter.get_finished_spans() if s.name.endswith(".create_database")]
            assert operation.attributes["error.type"] == "azure.cosmos.exceptions.CosmosClientTimeoutError"
            assert operation.attributes["db.response.status_code"] == "408"
    harness.connection.CreateDatabase.assert_not_called()
    harness.connection.ReadDatabase.assert_not_called()
    assert telemetry._OPERATION.get() is None


def assert_composed_attempts(
    harness,
    recording,
    parent,
    failed=False,
    complete=True,
    owner="CosmosClient",
    operation_name="create_database_if_not_exists",
):
    operations = [span for span in recording.exporter.get_finished_spans() if span.name.startswith(owner + ".")]
    assert len(operations) == 1
    operation = operations[0]
    assert operation.name == owner + "." + operation_name
    assert operation.parent.span_id == parent.context.span_id
    assert operation.status.status_code is (trace.StatusCode.ERROR if failed else trace.StatusCode.UNSET)
    if complete:
        assert operation.attributes["azure.cosmosdb.operation.request_count"] == sum(p["request_count"] for p in harness.payloads)
        assert operation.attributes["azure.cosmosdb.operation.retained_request_count"] == sum(
            p["retained_request_count"] for p in harness.payloads
        )
    else:
        assert "azure.cosmosdb.operation.request_count" not in operation.attributes
        assert "azure.cosmosdb.operation.retained_request_count" not in operation.attributes
    rows = [row for payload in harness.payloads for row in payload["attempts"] if row["end_ns"] is not None]
    attempts = attempt_spans(recording)
    assert len(attempts) == len(rows)
    for span, row in zip(attempts, rows):
        assert span.parent.span_id == operation.context.span_id
        assert span.context.trace_id == operation.context.trace_id and span.kind is trace.SpanKind.CLIENT
        assert operation.start_time <= span.start_time == row["start_ns"]
        assert span.end_time == row["end_ns"] <= operation.end_time
        assert span.attributes["db.response.status_code"] == str(row["driver_status_code"])
        assert span.attributes["azure.cosmosdb.request.execution_context"] == row["execution_context"]
    return operation


@pytest.mark.parametrize("statuses", [[200], [404, 201], [404, 409, 200], [403], [404, 403], [404, 409, 404]])
@pytest.mark.parametrize("return_properties", [False, True])
@pytest.mark.parametrize(
    "mode",
    [
        "enabled",
        "disabled",
        "global-disabled",
        "sampled-out",
        "merged",
        "handler-only",
        "attributes",
        "enable-call",
    ],
)
def test_database_get_or_create_collects_each_executed_step_once_rust(  # pylint: disable=too-many-statements
    database_get_or_create, recording, statuses, return_properties, mode
):
    harness = database_get_or_create
    harness.statuses = statuses
    seen, hooks = [], []
    harness.client._client_context = replace(
        harness.client._client_context,
        telemetry_handlers=(telemetry.CompletionHandler(seen.append, collect_attempts=mode == "handler-only"),),
    )
    kwargs = {"timeout": 10, "return_properties": return_properties}
    if mode in ("global-disabled", "handler-only", "enable-call"):
        settings.tracing_enabled = False
    elif mode == "disabled":
        kwargs["tracing_options"] = {"enabled": False}
    elif mode == "sampled-out":
        recording.provider.sampler = ALWAYS_OFF
    elif mode == "merged":
        kwargs["merge_span"] = True
    if mode == "enable-call":
        kwargs["tracing_options"] = {"enabled": True}
    elif mode == "attributes":
        kwargs["tracing_options"] = {"attributes": {"test.context": "database-get-or-create"}}
        kwargs["tracing_attributes"] = {"test.kwargs": "database-get-or-create"}
    collect = mode in ("enabled", "handler-only", "attributes", "enable-call")

    def hook(headers, body):
        state = telemetry._OPERATION.get()
        assert state is not None and not state.closed
        assert state.adapter is harness.backend and state.operation == "create_database_if_not_exists"
        assert state.collector.received == (len(statuses) if collect else 0)
        assert not seen and not attempt_spans(recording)
        hooks.append(deepcopy(body))
        headers.clear()
        body["id"] = "hook-only"
        body["nested"]["value"] = 71

    failed = statuses[-1] >= 400
    with trace.get_tracer("customer").start_as_current_span("ensure_database") as parent:
        if failed:
            with pytest.raises(CosmosHttpResponseError) as caught:
                harness.get_or_create(response_hook=hook, **kwargs)
            assert caught.value.status_code == statuses[-1]
            assert not hooks
        else:
            result = harness.get_or_create(response_hook=hook, **kwargs)
            proxy = result[0] if return_properties else result
            assert proxy.id == "sales" and proxy._properties == DATABASE_PROPERTIES
            assert proxy._client_context is harness.client._client_context
            assert proxy._properties.get_response_headers()["x-ms-cosmos-sdk-diagnostics"] == "diagnostic-text"
            if return_properties:
                assert result[1] is proxy._properties
            assert hooks == [DATABASE_PROPERTIES]
        assert trace.get_current_span() is parent
        if parent.is_recording():
            assert not any(key.startswith("azure.cosmosdb.") for key in parent.attributes)
    assert len(harness.calls) == len(statuses) and len(seen) == 1
    assert all(call[0] is collect and 0 < call[1] <= 10 for call in harness.calls)
    budgets = [call[1] for call in harness.calls]
    assert budgets == sorted(budgets, reverse=True)
    for prepared in harness.prepared_requests:
        assert prepared.item_id == "sales" and prepared.container_link == ""
        assert prepared.settings.timeout_seconds == 10
        assert not any("test." in key or "tracing" in key for key in prepared.headers)
    assert seen[0].operation == "create_database_if_not_exists"
    assert seen[0].outcome == ("error" if failed else "success")
    if collect:
        assert seen[0].diagnostics.complete
        assert seen[0].diagnostics.request_count == sum(p["request_count"] for p in harness.payloads)
    else:
        assert seen[0].diagnostics is None
    harness.connection.CreateDatabase.assert_not_called()
    harness.connection.ReadDatabase.assert_not_called()
    if mode in ("enabled", "attributes", "enable-call"):
        operation = assert_composed_attempts(harness, recording, parent, failed)
        if mode == "attributes":
            assert (
                operation.attributes["test.context"] == operation.attributes["test.kwargs"] == "database-get-or-create"
            )
    else:
        assert not attempt_spans(recording)
    assert telemetry._OPERATION.get() is None


@pytest.mark.parametrize("stage", [0, 1, 2])
@pytest.mark.parametrize("failure", ["returned-timeout", "binding-timeout", "transport"])
def test_database_get_or_create_failure_keeps_earlier_diagnostics_rust(
    database_get_or_create, recording, stage, failure
):
    harness = database_get_or_create
    harness.statuses = [404, 409, 200][:stage] + [408]
    if failure == "binding-timeout":
        original = TimeoutError("interrupted before diagnostics returned")
        harness.statuses[-1] = original
    else:
        harness.driver_error_type = TimeoutError if failure == "returned-timeout" else FakeTransportError
    seen = []
    harness.client._client_context = replace(
        harness.client._client_context,
        telemetry_handlers=(telemetry.CompletionHandler(seen.append),),
    )
    hook = Mock()
    with trace.get_tracer("customer").start_as_current_span("ensure_database") as parent:
        with pytest.raises(ServiceResponseError if failure == "transport" else CosmosClientTimeoutError) as caught:
            harness.get_or_create(timeout=10, response_hook=hook)
    assert caught.value.__cause__ is (original if failure == "binding-timeout" else harness.driver_error)
    assert len(harness.calls) == stage + 1 and len(seen) == 1
    assert seen[0].outcome == "error"
    if failure == "binding-timeout" and stage == 0:
        assert seen[0].diagnostics is None
    else:
        assert seen[0].diagnostics.complete is (failure != "binding-timeout")
    assert_composed_attempts(harness, recording, parent, failed=True, complete=failure != "binding-timeout")
    hook.assert_not_called()
    harness.connection.CreateDatabase.assert_not_called()
    harness.connection.ReadDatabase.assert_not_called()
    assert telemetry._OPERATION.get() is None


@pytest.mark.parametrize("statuses", [[200], [404, 201], [404, 409, 200]])
@pytest.mark.parametrize("outcome", ["success", "hook-error", "proxy-error"])
@pytest.mark.parametrize("failure", ["none", "diagnostics", "emitter", "handler"])
def test_database_get_or_create_reporting_never_replays_work_rust(
    database_get_or_create, recording, monkeypatch, statuses, outcome, failure
):
    harness = database_get_or_create
    harness.statuses = statuses
    original = CosmosResourceExistsError(status_code=409, message="customer hook or proxy failure")
    hook = Mock(side_effect=original if outcome == "hook-error" else None)
    if outcome == "proxy-error":
        monkeypatch.setattr(
            sys.modules[type(harness.client).__module__],
            "DatabaseProxy",
            Mock(side_effect=original),
        )
    seen = []
    handlers = (telemetry.CompletionHandler(seen.append),)
    if failure == "diagnostics":
        harness.transform = lambda result: ((result[0], {"schema_version": 999}) if len(harness.calls) == 1 else result)
    elif failure == "emitter":
        monkeypatch.setattr(
            telemetry,
            "emit_attempts",
            Mock(side_effect=RuntimeError("emitter failure")),
        )
    elif failure == "handler":
        handlers = (telemetry.CompletionHandler(Mock(side_effect=RuntimeError("handler failure"))),) + handlers
    harness.client._client_context = replace(harness.client._client_context, telemetry_handlers=handlers)
    with trace.get_tracer("customer").start_as_current_span("ensure_database") as parent:
        if outcome == "success":
            assert harness.get_or_create(timeout=10, response_hook=hook).id == "sales"
        else:
            with pytest.raises(CosmosResourceExistsError) as caught:
                harness.get_or_create(timeout=10, response_hook=hook)
            assert caught.value is original
    assert len(harness.calls) == len(statuses) and len(seen) == hook.call_count == 1
    assert seen[0].outcome == ("success" if outcome == "success" else "error")
    if failure == "none":
        assert_composed_attempts(harness, recording, parent, failed=outcome != "success")
    elif failure == "diagnostics":
        valid = harness.payloads[1:]
        if valid:
            assert seen[0].diagnostics.request_count == sum(p["request_count"] for p in valid)
            assert not seen[0].diagnostics.complete
        else:
            assert seen[0].diagnostics is None
        assert len(attempt_spans(recording)) == sum(p["retained_request_count"] for p in valid)
        operation = next(s for s in recording.exporter.get_finished_spans() if s.name.startswith("CosmosClient."))
        assert "azure.cosmosdb.operation.request_count" not in operation.attributes
    harness.connection.CreateDatabase.assert_not_called()
    harness.connection.ReadDatabase.assert_not_called()
    assert telemetry._OPERATION.get() is None


@pytest.mark.parametrize("expire_after", [None, 1, 2, 3])
def test_database_get_or_create_telemetry_preserves_one_budget_rust(
    database_get_or_create, recording, monkeypatch, expire_after
):
    harness = database_get_or_create
    clock = [100.0]
    clock_module = SimpleNamespace(monotonic=lambda: clock[0])
    monkeypatch.setattr(_request_database, "time", clock_module)
    monkeypatch.setattr(_operation_deadline, "time", clock_module)
    asynchronous = isinstance(harness.backend, binding_adapter.AsyncBindingAdapter)
    module = binding_adapter if asynchronous else sync_binding_adapter
    suffix = "_async" if asynchronous else ""
    native = getattr(module._rust_module, "read_database" + suffix)

    def setup(*, deadline=None):
        assert deadline == (None if asynchronous else 105.0)
        if not harness.calls:
            clock[0] += 1
        return "test-driver"

    def advance():
        clock[0] = 105.0 if len(harness.calls) == expire_after else clock[0] + 1

    def binding(handle, prepared, **kwargs):
        result = native(handle, prepared, **kwargs)
        advance()
        return result

    async def binding_async(handle, prepared, **kwargs):
        result = await native(handle, prepared, **kwargs)
        advance()
        return result

    monkeypatch.setattr(
        harness.backend,
        "_ensure_driver_handle",
        AsyncMock(side_effect=setup) if asynchronous else setup,
    )
    for operation in ("read_database", "create_database"):
        monkeypatch.setattr(
            module._rust_module,
            operation + suffix,
            binding_async if asynchronous else binding,
        )
    hook = Mock()
    with trace.get_tracer("customer").start_as_current_span("ensure_database") as parent:
        if expire_after is None:
            assert harness.get_or_create(timeout=5, response_hook=hook).id == "sales"
            hook.assert_called_once()
        else:
            with pytest.raises(CosmosClientTimeoutError):
                harness.get_or_create(timeout=5, response_hook=hook)
            hook.assert_not_called()
    assert [call[1] for call in harness.calls] == [4.0, 3.0, 2.0][:expire_after]
    assert all(call[0] for call in harness.calls)
    assert_composed_attempts(harness, recording, parent, failed=expire_after is not None)
    harness.connection.CreateDatabase.assert_not_called()
    harness.connection.ReadDatabase.assert_not_called()
    assert telemetry._OPERATION.get() is None


@pytest.mark.parametrize("item_runtime", ["async"], indirect=True)
@pytest.mark.parametrize("stage", [0, 1, 2])
@pytest.mark.parametrize("cancel,deadline", [(True, False), (True, True), (False, True)])
def test_async_database_get_or_create_drains_interrupted_step_rust(
    database_get_or_create, recording, monkeypatch, stage, cancel, deadline
):
    harness = database_get_or_create
    seen, drained = [], []
    harness.client._client_context = replace(
        harness.client._client_context,
        telemetry_handlers=(telemetry.CompletionHandler(seen.append),),
    )
    native = getattr(binding_adapter._rust_module, "read_database_async")
    hook = Mock()

    async def run():
        gate = asyncio.Event()

        async def blocked(handle, prepared, **kwargs):
            if len(harness.calls) == stage:
                harness.gate = gate
                try:
                    return await native(handle, prepared, **kwargs)
                finally:
                    await asyncio.sleep(0)
                    drained.append(True)
            return await native(handle, prepared, **kwargs)

        monkeypatch.setattr(binding_adapter._rust_module, "read_database_async", blocked)
        monkeypatch.setattr(binding_adapter._rust_module, "create_database_async", blocked)
        with trace.get_tracer("customer").start_as_current_span("ensure_database") as parent:
            kwargs = {"timeout": 10 if cancel else 1} if deadline else {}
            pending = asyncio.create_task(
                harness.client.create_database_if_not_exists("sales", response_hook=hook, **kwargs)
            )
            await asyncio.wait_for(gate.wait(), timeout=5)
            if cancel:
                pending.cancel()
            with pytest.raises(asyncio.CancelledError if cancel else CosmosClientTimeoutError):
                await pending
            assert drained == [True] and telemetry._OPERATION.get() is None
        return parent

    parent = asyncio.run(run())
    assert len(harness.calls) == stage + 1 and len(seen) == 1
    assert all(call[0] for call in harness.calls)
    assert seen[0].outcome == ("cancelled" if cancel else "error")
    if stage:
        assert not seen[0].diagnostics.complete
    else:
        assert seen[0].diagnostics is None
    # Preserve Azure Core's existing cancellation status: plugin ERROR, native UNSET.
    failed = not cancel or settings.tracing_implementation() is not None
    assert_composed_attempts(harness, recording, parent, failed=failed, complete=False)
    hook.assert_not_called()
    harness.connection.CreateDatabase.assert_not_called()
    harness.connection.ReadDatabase.assert_not_called()


def test_composed_binding_sequence_is_bounded_and_owned_rust(database_get_or_create):
    harness = database_get_or_create
    sequence = ("read_database", "create_database", "read_database")
    harness.client._client_context = replace(
        harness.client._client_context,
        telemetry_handlers=(telemetry.CompletionHandler(Mock(), collect_attempts=True),),
    )
    with telemetry._operation_scope(harness.client, "create_database_if_not_exists", {}, sequence):
        state = telemetry._OPERATION.get()
        assert state.collector.contribution_limit == 3
        for expected in sequence:
            assert telemetry.get_operation(object(), expected) is None
            assert telemetry.get_operation(harness.backend, "delete_database") is None
            wrong = "create_database" if expected == "read_database" else "read_database"
            assert telemetry.get_operation(harness.backend, wrong) is None
            with ThreadPoolExecutor(max_workers=1) as pool:
                assert (
                    pool.submit(
                        copy_context().run,
                        telemetry.get_operation,
                        harness.backend,
                        expected,
                    ).result()
                    is None
                )
            assert telemetry.get_operation(harness.backend, expected) is state
            state.begin_contribution().response(contribution_response(5))
        assert telemetry.get_operation(harness.backend, "read_database") is None
        assert telemetry.get_operation(harness.backend, "create_database") is None
        state.finish()
        assert state.closed
    assert telemetry._OPERATION.get() is None


def test_composed_sequence_rejects_inherited_tasks_and_masks_nested_calls_rust(
    database_get_or_create,
):
    harness = database_get_or_create
    sequence = ("read_database", "create_database", "read_database")
    harness.client._client_context = replace(
        harness.client._client_context,
        telemetry_handlers=(telemetry.CompletionHandler(Mock(), collect_attempts=True),),
    )

    async def run():
        with telemetry._operation_scope(harness.client, "create_database_if_not_exists", {}, sequence):
            state = telemetry._OPERATION.get()

            async def inherited():
                assert telemetry.get_operation(harness.backend, "read_database") is None

            await asyncio.create_task(inherited())
            assert telemetry.get_operation(harness.backend, "read_database") is state
            with telemetry._operation_scope(harness.client, "read", {}, "read_database"):
                nested = telemetry._OPERATION.get()
                assert nested is not state
                nested.begin_contribution().response(contribution_response(1))
                nested.finish()
            assert telemetry.get_operation(harness.backend, "read_database") is state
            assert state.collector.contributions == 0
            state.finish()

    asyncio.run(run())
    assert telemetry._OPERATION.get() is None


def test_composed_collector_rejects_excess_and_duplicate_results_rust(caplog):
    collector = telemetry._DiagnosticCollector(contribution_limit=3)
    payload = contribution_response(5)
    for _ in range(3):
        contribution = collector.reserve()
        contribution.response(payload)
        contribution.response(payload)
    assert collector.reserve() is None
    first, diagnostics = collector.close()
    assert first and diagnostics.request_count == 15 and len(diagnostics.attempts) == 6
    assert not diagnostics.complete
    assert diagnostics.incomplete_reasons == ("excess_contribution",)
    assert "duplicate, late" in caplog.text and "Additional diagnostics were ignored" in caplog.text


@pytest.mark.parametrize(
    "statuses", [[200], [304], [404, 201], [403], [412], [404, 409, 200], [404, 409, 404], [404, 403]]
)
@pytest.mark.parametrize("return_properties", [False, True])
@pytest.mark.parametrize(
    "mode",
    [
        "enabled",
        "disabled",
        "global-disabled",
        "sampled-out",
        "merged",
        "handler-only",
        "attributes",
        "enable-call",
    ],
)
def test_container_get_or_create_owns_read_and_delegated_creation_rust(  # pylint: disable=too-many-statements
    container_get_or_create, recording, statuses, return_properties, mode
):
    harness = container_get_or_create
    harness.statuses = statuses
    seen, hooks = [], []
    harness.database._client_context = replace(
        harness.database._client_context,
        telemetry_handlers=(telemetry.CompletionHandler(seen.append, collect_attempts=mode == "handler-only"),),
    )
    kwargs = {"timeout": 10, "return_properties": return_properties}
    if mode in ("global-disabled", "handler-only", "enable-call"):
        settings.tracing_enabled = False
    elif mode == "disabled":
        kwargs["tracing_options"] = {"enabled": False}
    elif mode == "sampled-out":
        recording.provider.sampler = ALWAYS_OFF
    elif mode == "merged":
        kwargs["merge_span"] = True
    if mode == "enable-call":
        kwargs["tracing_options"] = {"enabled": True}
    elif mode == "attributes":
        kwargs["tracing_options"] = {"attributes": {"test.context": "container-get-or-create"}}
        kwargs["tracing_attributes"] = {"test.kwargs": "container-get-or-create"}
    collect = mode in ("enabled", "handler-only", "attributes", "enable-call")
    expected = {} if statuses[-1] == 304 else deepcopy(CONTAINER_PROPERTIES)
    if statuses[-1] == 201:
        expected["partitionKey"]["version"] = 2

    def hook(headers, body):
        state = telemetry._OPERATION.get()
        assert state and not state.closed and state.operation == "create_container_if_not_exists"
        assert state.adapter is harness.backend
        assert state.collector.received == (len(statuses) if collect else 0)
        assert not seen and not attempt_spans(recording)
        assert body == expected
        hooks.append(body)
        headers.clear()
        if body:
            body["indexingPolicy"]["indexingMode"] = "none"

    failed = statuses[-1] >= 400
    with trace.get_tracer("customer").start_as_current_span("ensure_container") as parent:
        if failed:
            with pytest.raises(CosmosHttpResponseError) as caught:
                harness.get_or_create(response_hook=hook, **kwargs)
            assert caught.value.status_code == statuses[-1]
            assert not hooks
            harness.container._client_context.container_metadata.set_properties.assert_not_called()
        else:
            result = harness.get_or_create(response_hook=hook, **kwargs)
            proxy = result[0] if return_properties else result
            assert proxy.id == "orders" and proxy._client_context is harness.database._client_context
            assert len(hooks) == 1
            if return_properties:
                # The returned properties are exactly what the service backend sent; the hook edited only its copy.
                assert result[1] == expected and result[1] is not hooks[0]
                assert result[1].get_response_headers()["x-ms-cosmos-sdk-diagnostics"] == "diagnostic-text"
                if expected:
                    assert hooks[0]["indexingPolicy"]["indexingMode"] == "none"
            harness.container._client_context.container_metadata.set_properties.assert_called_once()
        assert trace.get_current_span() is parent
    assert len(harness.calls) == len(statuses) and len(seen) == 1
    assert all(call[0] is collect and 0 < call[1] <= 10 for call in harness.calls)
    assert seen[0].operation == "create_container_if_not_exists"
    assert seen[0].outcome == ("error" if failed else "success")
    assert (seen[0].diagnostics is not None) is collect
    if collect:
        assert seen[0].diagnostics.complete
        assert seen[0].diagnostics.request_count == sum(p["request_count"] for p in harness.payloads)
    if mode in ("enabled", "attributes", "enable-call"):
        operation = assert_composed_attempts(
            harness,
            recording,
            parent,
            failed=failed,
            owner="DatabaseProxy",
            operation_name="create_container_if_not_exists",
        )
        if mode == "attributes":
            assert (
                operation.attributes["test.context"] == operation.attributes["test.kwargs"] == "container-get-or-create"
            )
    else:
        assert not attempt_spans(recording)
    for prepared in harness.prepared_requests:
        assert not any("test." in key or "tracing" in key for key in prepared.headers)
    harness.connection.ReadContainer.assert_not_called()
    harness.connection.CreateContainer.assert_not_called()
    assert telemetry._OPERATION.get() is None and telemetry._DELEGATED_CALL.get() is None


@pytest.mark.parametrize("statuses", [[200], [404, 201]])
@pytest.mark.parametrize("outcome", ["success", "hook-error", "cache-error", "proxy-error"])
@pytest.mark.parametrize("failure", ["none", "diagnostics", "emitter", "handler"])
def test_container_get_or_create_reporting_preserves_completion_rust(
    container_get_or_create, recording, monkeypatch, statuses, outcome, failure
):
    harness = container_get_or_create
    harness.statuses = statuses
    original = CosmosResourceNotFoundError(status_code=404, message="customer completion failure")
    hook = Mock(side_effect=original if outcome == "hook-error" else None)
    if outcome == "cache-error":
        harness.container._client_context.container_metadata.set_properties.side_effect = original
    elif outcome == "proxy-error":
        module = sys.modules[type(harness.database).__module__]
        proxy_type = module.ContainerProxy
        initialize = proxy_type.__init__
        calls = []

        def proxy(instance, *args, **kwargs):
            calls.append(True)
            if len(statuses) == 1 or len(calls) == 2:
                raise original
            initialize(instance, *args, **kwargs)

        monkeypatch.setattr(proxy_type, "__init__", proxy)
    seen = []
    handlers = (telemetry.CompletionHandler(seen.append),)
    if failure == "diagnostics":
        harness.transform = lambda result: ((result[0], {"schema_version": 999}) if len(harness.calls) == 1 else result)
    elif failure == "emitter":
        monkeypatch.setattr(
            telemetry,
            "emit_attempts",
            Mock(side_effect=RuntimeError("emitter failure")),
        )
    elif failure == "handler":
        handlers = (telemetry.CompletionHandler(Mock(side_effect=RuntimeError("handler failure"))),) + handlers
    harness.database._client_context = replace(harness.database._client_context, telemetry_handlers=handlers)
    with trace.get_tracer("customer").start_as_current_span("ensure_container") as parent:
        if outcome == "success":
            assert harness.get_or_create(timeout=10, response_hook=hook).id == "orders"
        else:
            with pytest.raises(CosmosResourceNotFoundError) as caught:
                harness.get_or_create(timeout=10, response_hook=hook)
            assert caught.value is original
    before_read = outcome == "proxy-error" and len(statuses) == 1
    assert len(harness.calls) == (0 if before_read else len(statuses))
    assert len(seen) == 1 and seen[0].outcome == ("success" if outcome == "success" else "error")
    assert hook.call_count == (0 if before_read else 1)
    if failure == "none":
        assert_composed_attempts(
            harness,
            recording,
            parent,
            failed=outcome != "success",
            complete=not before_read,
            owner="DatabaseProxy",
            operation_name="create_container_if_not_exists",
        )
    elif failure == "diagnostics" and not before_read:
        valid = harness.payloads[1:]
        assert len(attempt_spans(recording)) == sum(p["retained_request_count"] for p in valid)
        if valid:
            assert not seen[0].diagnostics.complete
        else:
            assert seen[0].diagnostics is None
    harness.connection.ReadContainer.assert_not_called()
    harness.connection.CreateContainer.assert_not_called()
    assert telemetry._OPERATION.get() is None and telemetry._DELEGATED_CALL.get() is None


@pytest.mark.parametrize("stage", [0, 1])
@pytest.mark.parametrize("failure", ["returned-timeout", "binding-timeout", "transport"])
def test_container_get_or_create_failure_retains_available_diagnostics_rust(
    container_get_or_create, recording, stage, failure
):
    harness = container_get_or_create
    harness.statuses = [404][:stage] + [408]
    if failure == "binding-timeout":
        original = TimeoutError("binding interrupted before a result")
        harness.statuses[-1] = original
    else:
        harness.driver_error_type = TimeoutError if failure == "returned-timeout" else FakeTransportError
    seen = []
    harness.database._client_context = replace(
        harness.database._client_context,
        telemetry_handlers=(telemetry.CompletionHandler(seen.append),),
    )
    hook = Mock()
    with trace.get_tracer("customer").start_as_current_span("ensure_container") as parent:
        with pytest.raises(ServiceResponseError if failure == "transport" else CosmosClientTimeoutError) as caught:
            harness.get_or_create(timeout=10, response_hook=hook)
    assert caught.value.__cause__ is (original if failure == "binding-timeout" else harness.driver_error)
    assert len(harness.calls) == stage + 1 and len(seen) == 1
    assert seen[0].outcome == "error"
    assert_composed_attempts(
        harness,
        recording,
        parent,
        failed=True,
        complete=failure != "binding-timeout",
        owner="DatabaseProxy",
        operation_name="create_container_if_not_exists",
    )
    hook.assert_not_called()
    harness.container._client_context.container_metadata.set_properties.assert_not_called()
    harness.connection.ReadContainer.assert_not_called()
    harness.connection.CreateContainer.assert_not_called()
    assert telemetry._OPERATION.get() is None and telemetry._DELEGATED_CALL.get() is None


@pytest.mark.parametrize("expire_stage", [None, 0, 1])
def test_container_get_or_create_shares_one_budget_rust(
    container_get_or_create, recording, monkeypatch, expire_stage
):
    from azure.cosmos._backend import _binding_adapter_shared
    from azure.cosmos._helpers import _request_container

    harness = container_get_or_create
    clock = [100.0]
    clock_module = SimpleNamespace(monotonic=lambda: clock[0])
    monkeypatch.setattr(_binding_adapter_shared, "time", clock_module)
    monkeypatch.setattr(_operation_deadline, "time", clock_module)
    monkeypatch.setattr(_request_container, "time", clock_module)
    asynchronous = isinstance(harness.backend, binding_adapter.AsyncBindingAdapter)
    module = binding_adapter if asynchronous else sync_binding_adapter
    suffix = "_async" if asynchronous else ""
    native = getattr(module._rust_module, "read_container" + suffix)

    def setup(*, deadline=None):
        # The read and the create share the one deadline taken when the call starts.
        assert deadline == (None if asynchronous else 105.0)
        clock[0] += 6 if len(harness.calls) == expire_stage else 1
        return "test-driver"

    def binding(handle, prepared, **kwargs):
        result = native(handle, prepared, **kwargs)
        clock[0] += 1
        return result

    async def binding_async(handle, prepared, **kwargs):
        result = await native(handle, prepared, **kwargs)
        clock[0] += 1
        return result

    monkeypatch.setattr(
        harness.backend,
        "_ensure_driver_handle",
        AsyncMock(side_effect=setup) if asynchronous else setup,
    )
    for operation in ("read_container", "create_container"):
        monkeypatch.setattr(
            module._rust_module,
            operation + suffix,
            binding_async if asynchronous else binding,
        )
    hook = Mock()
    with trace.get_tracer("customer").start_as_current_span("ensure_container") as parent:
        if expire_stage is None:
            assert harness.get_or_create(timeout=5, response_hook=hook).id == "orders"
            hook.assert_called_once()
        else:
            with pytest.raises(CosmosClientTimeoutError):
                harness.get_or_create(timeout=5, response_hook=hook)
            hook.assert_not_called()
    # Each setup and each binding call takes 1 of the shared 5 seconds: the read gets 4, the create the 2 left.
    assert [call[1] for call in harness.calls] == [4.0, 2.0][:expire_stage]
    assert all(call[0] for call in harness.calls)
    assert_composed_attempts(
        harness,
        recording,
        parent,
        failed=expire_stage is not None,
        complete=expire_stage is None,
        owner="DatabaseProxy",
        operation_name="create_container_if_not_exists",
    )
    harness.connection.ReadContainer.assert_not_called()
    harness.connection.CreateContainer.assert_not_called()
    assert telemetry._OPERATION.get() is None and telemetry._DELEGATED_CALL.get() is None


def test_container_get_or_create_keeps_public_create_override_rust(container_get_or_create, monkeypatch):
    harness = container_get_or_create
    create = harness.database.create_container
    seen = []

    def override(*args, **kwargs):
        seen.append(kwargs["id"])
        return create(*args, **kwargs)

    monkeypatch.setattr(harness.database, "create_container", override)
    assert harness.get_or_create().id == "orders"
    assert seen == ["orders"] and len(harness.calls) == 2
    assert all(call[0] for call in harness.calls)
    assert telemetry._DELEGATED_CALL.get() is None


@pytest.mark.parametrize("item_runtime", ["async"], indirect=True)
@pytest.mark.parametrize("stage", [0, 1])
def test_async_container_get_or_create_cancellation_closes_outer_operation_rust(
    container_get_or_create, recording, monkeypatch, stage
):
    harness = container_get_or_create
    seen, drained = [], []
    harness.database._client_context = replace(
        harness.database._client_context,
        telemetry_handlers=(telemetry.CompletionHandler(seen.append),),
    )
    native = getattr(binding_adapter._rust_module, "read_container_async")
    hook = Mock()

    async def run():
        gate = asyncio.Event()

        async def blocked(handle, prepared, **kwargs):
            if len(harness.calls) == stage:
                harness.gate = gate
                try:
                    return await native(handle, prepared, **kwargs)
                finally:
                    drained.append(True)
            return await native(handle, prepared, **kwargs)

        monkeypatch.setattr(binding_adapter._rust_module, "read_container_async", blocked)
        monkeypatch.setattr(binding_adapter._rust_module, "create_container_async", blocked)
        with trace.get_tracer("customer").start_as_current_span("ensure_container") as parent:
            pending = asyncio.create_task(
                harness.database.create_container_if_not_exists(
                    "orders",
                    PartitionKey(path="/customerId"),
                    timeout=10,
                    response_hook=hook,
                )
            )
            await asyncio.wait_for(gate.wait(), timeout=5)
            pending.cancel()
            with pytest.raises(asyncio.CancelledError):
                await pending
        assert drained == [True]
        return parent

    parent = asyncio.run(run())
    assert len(harness.calls) == stage + 1 and len(seen) == 1 and seen[0].outcome == "cancelled"
    if stage:
        assert not seen[0].diagnostics.complete
    else:
        assert seen[0].diagnostics is None
    assert_composed_attempts(
        harness,
        recording,
        parent,
        failed=settings.tracing_implementation() is not None,
        complete=False,
        owner="DatabaseProxy",
        operation_name="create_container_if_not_exists",
    )
    hook.assert_not_called()
    harness.container._client_context.container_metadata.set_properties.assert_not_called()
    assert telemetry._OPERATION.get() is None and telemetry._DELEGATED_CALL.get() is None


def test_delegation_is_scoped_to_one_owner_method_thread_and_task_rust(
    container_get_or_create,
):
    harness = container_get_or_create
    sequence = ("read_container", "create_container")
    owner = harness.database

    async def run():
        with telemetry._operation_scope(owner, "create_container_if_not_exists", {}, sequence):
            state = telemetry._OPERATION.get()
            with telemetry.delegate_operation(owner, "create_container"):
                assert not telemetry._consume_delegated_call(object(), "create_container")
                assert not telemetry._consume_delegated_call(owner, "read")
                with ThreadPoolExecutor(max_workers=1) as pool:
                    assert not pool.submit(
                        copy_context().run,
                        telemetry._consume_delegated_call,
                        owner,
                        "create_container",
                    ).result()

                async def child():
                    assert not telemetry._consume_delegated_call(owner, "create_container")

                await asyncio.create_task(child())
                with telemetry._operation_scope(owner, "create_container", {}, "create_container"):
                    assert not telemetry._consume_delegated_call(owner, "create_container")
                assert telemetry._consume_delegated_call(owner, "create_container")
                assert not telemetry._consume_delegated_call(owner, "create_container")
            assert telemetry._DELEGATED_CALL.get() is None
            with telemetry.delegate_operation(owner, "create_container"):
                state.finish()
                assert not telemetry._consume_delegated_call(owner, "create_container")

    asyncio.run(run())
    assert telemetry._OPERATION.get() is None and telemetry._DELEGATED_CALL.get() is None


@pytest.mark.parametrize("operation", ["create_database", "delete_database"])
def test_async_database_mutation_cancellation_closes_operation_rust(create, recording, operation):
    client = object.__new__(AsyncCosmosClient)
    client._adapter = create.backend
    seen = []
    client._client_context = replace(
        create.container._client_context,
        telemetry_handlers=(telemetry.CompletionHandler(seen.append),),
    )
    client._response_state = SimpleNamespace(
        CreateDatabase=Mock(side_effect=AssertionError("Unexpected connection create")),
        DeleteDatabase=Mock(side_effect=AssertionError("Unexpected connection delete")),
        last_response_headers={},
    )
    hook = Mock()

    async def run():
        create.gate = asyncio.Event()
        with trace.get_tracer("customer").start_as_current_span("create_database"):
            pending = asyncio.create_task(getattr(client, operation)("sales", timeout=10, response_hook=hook))
            await create.gate.wait()
            pending.cancel()
            with pytest.raises(asyncio.CancelledError):
                await pending

    asyncio.run(run())
    assert len(create.calls) == len(seen) == 1
    assert seen[0].operation == operation and seen[0].outcome == "cancelled"
    assert seen[0].diagnostics is None
    hook.assert_not_called()
    client._response_state.CreateDatabase.assert_not_called()
    client._response_state.DeleteDatabase.assert_not_called()
    assert not attempt_spans(recording)
    assert telemetry._OPERATION.get() is None


@pytest.mark.parametrize("status", [204, 404, 412, 408])
@pytest.mark.parametrize(
    "mode",
    [
        "enabled",
        "disabled",
        "global-disabled",
        "sampled-out",
        "merged",
        "handler-only",
        "attributes",
        "enable-call",
    ],
)
def test_database_delete_owns_diagnostics_through_headers_only_hook_rust(  # pylint: disable=too-many-statements
    database_delete, recording, status, mode
):
    harness = database_delete
    harness.response_status = status
    seen, hooks = [], []
    harness.client._client_context = replace(
        harness.client._client_context,
        telemetry_handlers=(telemetry.CompletionHandler(seen.append, collect_attempts=mode == "handler-only"),),
    )
    kwargs = {"timeout": 10}
    if mode in ("global-disabled", "handler-only", "enable-call"):
        settings.tracing_enabled = False
    elif mode == "disabled":
        kwargs["tracing_options"] = {"enabled": False}
    elif mode == "sampled-out":
        recording.provider.sampler = ALWAYS_OFF
    elif mode == "merged":
        kwargs["merge_span"] = True
    if mode == "enable-call":
        kwargs["tracing_options"] = {"enabled": True}
    elif mode == "attributes":
        kwargs["tracing_options"] = {"attributes": {"test.context": "database-delete"}}
        kwargs["tracing_attributes"] = {"test.kwargs": "database-delete"}
    collect = mode in ("enabled", "handler-only", "attributes", "enable-call")

    def hook(headers):
        state = telemetry._OPERATION.get()
        assert state is not None and not state.closed
        assert state.adapter is harness.backend and state.binding_operation == "delete_database"
        assert state.collector.received == int(collect)
        assert not seen and not attempt_spans(recording)
        assert headers["X-MS-COSMOS-SDK-DIAGNOSTICS"] == "diagnostic-text"
        assert headers is not harness.connection.last_response_headers
        hooks.append(dict(headers))
        headers.clear()

    with trace.get_tracer("customer").start_as_current_span("delete_database") as parent:
        if status == 204:
            assert harness.delete_database(response_hook=hook, **kwargs) is None
            assert len(hooks) == 1
        else:
            error_type = {
                404: CosmosResourceNotFoundError,
                412: CosmosAccessConditionFailedError,
                408: ServiceResponseError,
            }[status]
            with pytest.raises(error_type) as caught:
                harness.delete_database(response_hook=hook, **kwargs)
            if status == 408:
                assert caught.value.__cause__ is harness.driver_error
            else:
                assert caught.value.status_code == status
            assert not hooks
        assert trace.get_current_span() is parent
    assert len(harness.calls) == len(seen) == 1
    assert harness.calls[0][0] is collect and 0 < harness.calls[0][1] <= 10
    prepared = harness.prepared_requests[0]
    assert prepared.op == "delete_database" and prepared.container_link == ""
    assert prepared.item_id == "sales" and prepared.body_bytes == b""
    assert prepared.settings.timeout_seconds == 10
    assert seen[0].operation == "delete_database" and seen[0].outcome == ("success" if status == 204 else "error")
    assert (seen[0].diagnostics is not None) is collect
    if status != 408:
        assert harness.client._client_context.response_state.last_response_headers["x-ms-cosmos-sdk-diagnostics"] == "diagnostic-text"
    harness.connection.DeleteDatabase.assert_not_called()
    harness.connection.ReadDatabase.assert_not_called()
    if mode in ("enabled", "attributes", "enable-call"):
        assert_item_attempts(harness, recording, parent, status, "delete_database", owner="CosmosClient")
        if mode == "attributes":
            operation = next(
                s for s in recording.exporter.get_finished_spans() if s.name == "CosmosClient.delete_database"
            )
            assert operation.attributes["test.context"] == operation.attributes["test.kwargs"] == "database-delete"
            assert not any("test." in key or "tracing" in key for key in prepared.headers)
    else:
        assert not attempt_spans(recording)
    assert telemetry._OPERATION.get() is None


@pytest.mark.parametrize("failure", ["none", "diagnostics", "emitter", "handler"])
@pytest.mark.parametrize("outcome", ["success", "hook-error", "returned-timeout", "binding-timeout"])
def test_database_delete_reporting_preserves_public_outcome_rust(
    database_delete, recording, monkeypatch, failure, outcome
):
    harness = database_delete
    original_error = ValueError("customer deletion hook failure")
    hook = Mock(side_effect=original_error if outcome == "hook-error" else None)
    if outcome == "returned-timeout":
        harness.response_status = 408
        harness.driver_error_type = TimeoutError
    elif outcome == "binding-timeout":
        harness.error = TimeoutError("binding deadline before a returned result")
    seen = []
    handlers = (telemetry.CompletionHandler(seen.append),)
    if failure == "diagnostics":
        harness.transform = lambda result: (result[0], {"schema_version": 999})
    elif failure == "emitter":
        monkeypatch.setattr(
            telemetry,
            "emit_attempts",
            Mock(side_effect=RuntimeError("emitter failure")),
        )
    elif failure == "handler":
        handlers = (telemetry.CompletionHandler(Mock(side_effect=RuntimeError("handler failure"))),) + handlers
    harness.client._client_context = replace(harness.client._client_context, telemetry_handlers=handlers)
    if outcome == "success":
        assert harness.delete_database(timeout=10, response_hook=hook) is None
    elif outcome.endswith("timeout"):
        with pytest.raises(CosmosClientTimeoutError) as caught:
            harness.delete_database(timeout=10, response_hook=hook)
        assert caught.value.__cause__ is (harness.driver_error if outcome == "returned-timeout" else harness.error)
    else:
        with pytest.raises(ValueError) as caught:
            harness.delete_database(timeout=10, response_hook=hook)
        assert caught.value is original_error
    assert len(harness.calls) == len(seen) == 1
    assert seen[0].outcome == ("success" if outcome == "success" else "error")
    assert hook.call_count == (0 if outcome.endswith("timeout") else 1)
    if failure == "none":
        attempts = attempt_spans(recording)
        assert bool(attempts) is (outcome != "binding-timeout")
        if outcome == "hook-error":
            assert attempts[-1].attributes["db.response.status_code"] == "204"
    harness.connection.DeleteDatabase.assert_not_called()
    harness.connection.ReadDatabase.assert_not_called()
    assert telemetry._OPERATION.get() is None


@pytest.mark.parametrize("status", [204, 404, 408])
@pytest.mark.parametrize("mode", ["enabled", "disabled", "global-disabled", "sampled-out", "merged"])
def test_delete_preserves_outcome_and_records_only_its_owned_attempts_rust(delete, recording, status, mode):
    delete.response_status = status
    hooks = []
    kwargs = {}
    if mode == "global-disabled":
        settings.tracing_enabled = False
    elif mode == "disabled":
        kwargs["tracing_options"] = {"enabled": False}
    elif mode == "sampled-out":
        recording.provider.sampler = ALWAYS_OFF
    elif mode == "merged":
        kwargs["merge_span"] = True

    def response_hook(headers, item):
        hooks.append((dict(headers), item))
        if mode == "enabled":
            state = telemetry._OPERATION.get()
            assert state is not None and not state.closed
            assert state.collector.received == 1
            assert not attempt_spans(recording)
        headers["x-ms-request-charge"] = "changed"

    with trace.get_tracer("customer").start_as_current_span("delete_order") as parent:
        if status == 204:
            assert delete.delete(response_hook=response_hook, **kwargs) is None
            assert len(hooks) == 1
            assert hooks[0][1] is None
        else:
            with pytest.raises(CosmosResourceNotFoundError if status == 404 else ServiceResponseError) as caught:
                delete.delete(response_hook=response_hook, **kwargs)
            assert not hooks
            if status == 404:
                assert caught.value.status_code == 404
                assert caught.value.headers["x-ms-cosmos-sdk-diagnostics"] == "diagnostic-text"
            else:
                assert caught.value.__cause__ is delete.driver_error
        assert trace.get_current_span() is parent
        if parent.is_recording():
            assert not any(key.startswith("azure.cosmosdb.") for key in parent.attributes)

    assert len(delete.calls) == 1
    assert delete.calls[0][0] is (mode == "enabled")
    assert delete.calls[0][1] is None
    if status != 408:
        headers = delete.container._client_context.response_state.last_response_headers
        assert headers["x-ms-request-charge"] == "5.0"
        assert headers["x-ms-cosmos-sdk-diagnostics"] == "diagnostic-text"
    if mode == "enabled":
        assert_item_attempts(delete, recording, parent, status, "delete_item")
    else:
        assert not attempt_spans(recording)
    assert telemetry._OPERATION.get() is None


@pytest.mark.parametrize("outcome", ["success", "service-error", "response-hook", "driver-timeout"])
@pytest.mark.parametrize("failure", ["diagnostics", "emitter", "handler"])
def test_point_write_telemetry_failures_cannot_replace_public_execution_rust(
    point_write, monkeypatch, capfd, outcome, failure
):
    seen = []
    hook_error = ValueError("customer response hook failure")
    hook = Mock(side_effect=hook_error if outcome == "response-hook" else None)
    if outcome == "service-error":
        point_write.response_status = point_write.service_error_status
    elif outcome == "driver-timeout":
        point_write.response_status = 408
        point_write.driver_error_type = TimeoutError
    handlers = (telemetry.CompletionHandler(seen.append),)
    if failure == "diagnostics":
        point_write.transform = lambda result: (result[0], {"schema_version": 999})
    elif failure == "emitter":
        monkeypatch.setattr(
            telemetry,
            "emit_attempts",
            Mock(side_effect=RuntimeError("PRIVATE emitter failure")),
        )
    else:
        handlers = (telemetry.CompletionHandler(Mock(side_effect=RuntimeError("PRIVATE handler failure"))),) + handlers
    point_write.container._client_context = replace(point_write.container._client_context, telemetry_handlers=handlers)
    logger = telemetry._LOGGER
    monkeypatch.setattr(logger, "level", logging.WARNING)
    handler = FailingTelemetryLogHandler()
    before = telemetry._REPORTING_FAILURES
    logger.addHandler(handler)
    try:
        if outcome == "success":
            assert point_write.write(response_hook=hook) == point_write.expected_result
        else:
            error_type = {
                "service-error": point_write.service_error_type,
                "response-hook": ValueError,
                "driver-timeout": (CosmosClientTimeoutError if point_write.operation == "patch_item" else TimeoutError),
            }[outcome]
            with pytest.raises(error_type) as caught:
                point_write.write(response_hook=hook)
            if outcome == "response-hook":
                assert caught.value is hook_error
            elif outcome == "driver-timeout":
                original = caught.value.__cause__ if point_write.operation == "patch_item" else caught.value
                assert original is point_write.driver_error
        assert hook.call_count == (0 if outcome in ("service-error", "driver-timeout") else 1)
        if point_write.operation == "delete_item" and hook.call_count:
            assert hook.call_args.args[1] is None
        assert len(point_write.calls) == len(seen) == 1
        assert seen[0].operation == point_write.operation
        assert seen[0].outcome == ("success" if outcome == "success" else "error")
        assert telemetry._REPORTING_FAILURES > before
        assert telemetry._OPERATION.get() is None
        assert "PRIVATE" not in capfd.readouterr().err
    finally:
        logger.removeHandler(handler)


@pytest.mark.parametrize("collect", [False, True])
def test_point_write_completion_handler_does_not_require_tracing_rust(point_write, collect):
    settings.tracing_enabled = False
    seen = []
    point_write.container._client_context = replace(
        point_write.container._client_context,
        telemetry_handlers=(telemetry.CompletionHandler(seen.append, collect_attempts=collect),),
    )
    assert point_write.write() == point_write.expected_result
    assert point_write.calls[0][0] is collect
    assert len(seen) == 1
    assert seen[0].operation == point_write.operation
    assert seen[0].outcome == "success"
    assert (seen[0].diagnostics is not None) is collect


def test_point_write_without_tracing_does_not_import_opentelemetry_rust(point_write, monkeypatch):
    settings.tracing_enabled = False
    original_import = builtins.__import__

    def guarded_import(name, *args, **kwargs):
        if name.startswith("opentelemetry"):
            raise AssertionError("Disabled operation imported optional telemetry")
        return original_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", guarded_import)
    assert point_write.write() == point_write.expected_result
    assert point_write.calls[0][0] is False


@pytest.mark.parametrize(
    "operation,timeout",
    [
        ("delete_item", None),
        ("upsert_item", None),
        ("replace_item", None),
        ("patch_item", None),
        ("patch_item", 10),
    ],
)
def test_point_write_cancellation_completes_once_without_inventing_attempts_rust(create, recording, operation, timeout):
    seen = []
    hook = Mock()
    create.container._client_context = replace(
        create.container._client_context,
        telemetry_handlers=(telemetry.CompletionHandler(seen.append),),
    )

    async def run():
        create.gate = asyncio.Event()
        if operation == "delete_item":
            pending = create.container.delete_item(ORDER["id"], partition_key=ORDER["customerId"], response_hook=hook)
        elif operation == "replace_item":
            pending = create.container.replace_item(ORDER["id"], ORDER, response_hook=hook)
        elif operation == "patch_item":
            kwargs = {} if timeout is None else {"timeout": timeout}
            pending = create.container.patch_item(
                ORDER["id"],
                ORDER["customerId"],
                [{"op": "incr", "path": "/total", "value": 1}],
                response_hook=hook,
                **kwargs,
            )
        else:
            pending = create.container.upsert_item(ORDER, response_hook=hook)
        task = asyncio.create_task(pending)
        await create.gate.wait()
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    asyncio.run(run())
    hook.assert_not_called()
    assert len(create.calls) == len(seen) == 1
    assert seen[0].operation == operation
    assert seen[0].outcome == "cancelled"
    assert seen[0].diagnostics is None
    assert not attempt_spans(recording)
    assert telemetry._OPERATION.get() is None


@pytest.mark.parametrize("operation", ["delete_item", "upsert_item", "replace_item", "patch_item"])
def test_overlapping_point_writes_keep_their_own_attempts_rust(create, recording, operation):
    create.response_status = {
        "delete_item": 204,
        "upsert_item": 201,
        "replace_item": 200,
        "patch_item": 200,
    }[operation]

    async def write(item_id):
        with trace.get_tracer("customer").start_as_current_span(item_id):
            if operation == "delete_item":
                assert await create.container.delete_item(item_id, partition_key=ORDER["customerId"]) is None
            else:
                order = dict(ORDER, id=item_id)
                if operation == "replace_item":
                    assert await create.container.replace_item(item_id, order) == order
                elif operation == "patch_item":
                    assert (
                        await create.container.patch_item(
                            item_id,
                            ORDER["customerId"],
                            [{"op": "incr", "path": "/total", "value": 1}],
                            timeout=10,
                        )
                        == ORDER
                    )
                else:
                    assert await create.container.upsert_item(order) == order

    async def run():
        await asyncio.gather(write("order-A"), write("order-B"))

    asyncio.run(run())
    operations = [
        span for span in recording.exporter.get_finished_spans() if span.name == f"ContainerProxy.{operation}"
    ]
    assert len(operations) == len(create.calls) == 2
    assert len({span.context.trace_id for span in operations}) == 2
    for operation_span in operations:
        children = [span for span in attempt_spans(recording) if span.parent.span_id == operation_span.context.span_id]
        assert len(children) == 2
        assert all(span.context.trace_id == operation_span.context.trace_id for span in children)
    assert telemetry._OPERATION.get() is None


@pytest.mark.parametrize(
    "method,status",
    [
        ("upsert", 201),
        ("upsert", 200),
        ("upsert", 412),
        ("upsert", 408),
        ("replacement", 200),
        ("replacement", 404),
        ("replacement", 412),
        ("replacement", 408),
        ("patch", 200),
        ("patch", 404),
        ("patch", 412),
        ("patch", 408),
    ],
)
@pytest.mark.parametrize("mode", ["enabled", "disabled", "global-disabled", "sampled-out", "merged"])
def test_body_write_preserves_result_and_error_outcomes_rust(
    item_runtime, request, recording, method, status, mode
):  # pylint: disable=unused-argument
    harness = request.getfixturevalue(method)
    harness.response_status = status
    operation = "replace_item" if method == "replacement" else f"{method}_item"
    call = getattr(harness, method)
    hooks = []
    if mode == "global-disabled":
        settings.tracing_enabled = False
    elif mode == "sampled-out":
        recording.provider.sampler = ALWAYS_OFF
    kwargs = {"tracing_options": {"enabled": False}} if mode == "disabled" else {}
    if mode == "merged":
        kwargs["merge_span"] = True

    def response_hook(headers, item):
        hooks.append((dict(headers), dict(item)))
        if mode == "enabled":
            assert telemetry._OPERATION.get().collector.received == 1
            assert not attempt_spans(recording)
        headers["x-ms-request-charge"] = "changed"
        item["id"] = "hook-only"

    with trace.get_tracer("customer").start_as_current_span("save_order") as parent:
        if status < 400:
            result = call(response_hook=response_hook, **kwargs)
            assert result == ORDER
            assert len(hooks) == 1 and hooks[0][1] == ORDER
            assert result.get_response_headers()["x-ms-request-charge"] == "5.0"
        else:
            exception = {
                404: CosmosResourceNotFoundError,
                412: CosmosAccessConditionFailedError,
                408: ServiceResponseError,
            }
            with pytest.raises(exception[status]) as caught:
                call(response_hook=response_hook, **kwargs)
            assert not hooks
            if status in (404, 412):
                assert caught.value.status_code == status
                assert caught.value.headers["x-ms-cosmos-sdk-diagnostics"] == "diagnostic-text"
            else:
                assert caught.value.__cause__ is harness.driver_error
        assert trace.get_current_span() is parent
        if parent.is_recording():
            assert not any(key.startswith("azure.cosmosdb.") for key in parent.attributes)
    assert len(harness.calls) == 1
    assert harness.calls[0][0] is (mode == "enabled")
    if method == "patch" and harness.patch_timeout is not None:
        assert 0 < harness.calls[0][1] <= harness.patch_timeout
    else:
        assert harness.calls[0][1] is None
    if mode == "enabled":
        assert_item_attempts(harness, recording, parent, status, operation)
    else:
        assert not attempt_spans(recording)
    assert telemetry._OPERATION.get() is None


@pytest.mark.parametrize(
    "method,status",
    [("upsert", 201), ("upsert", 200), ("replacement", 200), ("patch", 200)],
)
@pytest.mark.parametrize("enabled", [False, True])
def test_body_write_empty_response_keeps_headers_and_completion_rust(
    item_runtime, request, recording, method, status, enabled
):  # pylint: disable=unused-argument
    harness = request.getfixturevalue(method)
    harness.response_status = status
    harness.omit_body = True
    hook = Mock()
    result = getattr(harness, method)(no_response=True, response_hook=hook, tracing_options={"enabled": enabled})
    assert result == {}
    hook.assert_called_once()
    assert hook.call_args.args[1] == {}
    assert result.get_response_headers()["x-ms-cosmos-sdk-diagnostics"] == "diagnostic-text"
    assert harness.calls[0][0] is enabled
    assert bool(attempt_spans(recording)) is enabled
    assert telemetry._OPERATION.get() is None


def test_upsert_invalid_body_finishes_without_binding_execution_rust(upsert, recording):
    seen = []
    upsert.container._client_context = replace(
        upsert.container._client_context,
        telemetry_handlers=(telemetry.CompletionHandler(seen.append),),
    )
    with pytest.raises(ValueError):
        upsert.invoke(upsert.container.upsert_item, {"id": "bad/id", "customerId": "customer-17"})
    assert not upsert.calls
    assert len(seen) == 1 and seen[0].outcome == "error"
    assert seen[0].diagnostics is None
    assert not attempt_spans(recording)
    assert telemetry._OPERATION.get() is None


@pytest.mark.parametrize("mapping", [False, True])
def test_replace_telemetry_preserves_target_and_body_rust(replacement, mapping):
    target = {"id": "order-17", "_self": "dbs/sales/colls/orders/docs/order-17/"} if mapping else "order-17"
    body = dict(ORDER, id="different-body-id")
    original_target, original_body = deepcopy(target), deepcopy(body)
    assert replacement.replacement(item=target, body=body) == body
    prepared = replacement.prepared_requests[0]
    assert prepared.op == "replace_item"
    assert prepared.item_id == (None if mapping else "order-17")
    assert prepared.item_self_link == (target["_self"] if mapping else None)
    assert json.loads(prepared.body_bytes)["id"] == "different-body-id"
    assert target == original_target and body == original_body
    assert replacement.calls[0][0] is True


@pytest.mark.parametrize("defect", ["body-id", "target-link", "missing-target-link"])
def test_replace_invalid_input_completes_before_binding_rust(replacement, defect):
    seen = []
    replacement.container._client_context = replace(
        replacement.container._client_context,
        telemetry_handlers=(telemetry.CompletionHandler(seen.append),),
    )
    kwargs = {
        "body-id": {"body": dict(ORDER, id="bad/id")},
        "target-link": {"item": {"id": ORDER["id"], "_self": None}},
        "missing-target-link": {"item": {"id": ORDER["id"]}},
    }[defect]
    with pytest.raises((ValueError, TypeError, KeyError)):
        replacement.replacement(**kwargs)
    assert not replacement.calls
    assert len(seen) == 1 and seen[0].outcome == "error"
    assert seen[0].diagnostics is None
    assert telemetry._OPERATION.get() is None


@pytest.mark.parametrize(
    "stage",
    ["within-budget", "acquisition-expired", "binding-timeout", "response-expired"],
)
@pytest.mark.parametrize("method", ["replacement", "patch"])
def test_point_write_telemetry_preserves_deadline_and_hook_boundary_rust(
    item_runtime, request, recording, monkeypatch, stage, method
):  # pylint: disable=unused-argument
    harness = request.getfixturevalue(method)
    clock = SimpleNamespace(now=100.0)
    clock.monotonic = lambda: clock.now
    monkeypatch.setattr(_item_prep, "time", clock)
    monkeypatch.setattr(_operation_deadline, "time", clock)

    def initialize(*, deadline=None):
        asynchronous = isinstance(harness.backend, binding_adapter.AsyncBindingAdapter)
        assert deadline == (None if asynchronous else 105.0)
        clock.now += 6 if stage == "acquisition-expired" else 2
        return "test-driver"

    initializer = AsyncMock if isinstance(harness.backend, binding_adapter.AsyncBindingAdapter) else Mock
    monkeypatch.setattr(harness.backend, "_ensure_driver_handle", initializer(side_effect=initialize))
    if stage == "binding-timeout":
        harness.error = TimeoutError("binding deadline")
    elif stage == "response-expired":

        def expire(result):
            clock.now = 106
            return result

        harness.transform = expire
    hook = Mock()
    seen = []
    harness.container._client_context = replace(
        harness.container._client_context,
        telemetry_handlers=(telemetry.CompletionHandler(seen.append),),
    )
    if stage == "within-budget":
        assert getattr(harness, method)(timeout=5, response_hook=hook) == ORDER
        hook.assert_called_once()
    else:
        with pytest.raises(CosmosClientTimeoutError):
            getattr(harness, method)(timeout=5, response_hook=hook)
        hook.assert_not_called()
    assert len(seen) == 1 and seen[0].outcome == ("success" if stage == "within-budget" else "error")
    if stage == "acquisition-expired":
        assert not harness.calls
    else:
        assert len(harness.calls) == 1 and harness.calls[0][1] == 3
    assert bool(attempt_spans(recording)) is (stage in ("within-budget", "response-expired"))
    assert telemetry._OPERATION.get() is None


@pytest.mark.parametrize("mapping", [False, True])
def test_patch_telemetry_preserves_target_guard_filter_and_snapshot_rust(patch, monkeypatch, mapping):
    target = {"_self": "dbs/sales/colls/orders/docs/order-17/"} if mapping else ORDER["id"]
    operations = [{"op": "increment", "path": "/total", "value": 1}]
    options = {"filterPredicate": "FROM c WHERE c.total = 200"}
    original_target = deepcopy(target)

    def initialize(*, deadline=None):
        assert (deadline is None) is isinstance(patch.backend, binding_adapter.AsyncBindingAdapter)
        operations[0]["value"] = 999
        options["filterPredicate"] = "FROM c WHERE c.total = 999"
        return "test-driver"

    initializer = AsyncMock if isinstance(patch.backend, binding_adapter.AsyncBindingAdapter) else Mock
    monkeypatch.setattr(patch.backend, "_ensure_driver_handle", initializer(side_effect=initialize))
    assert patch.patch(item=target, operations=operations, request_options=options, if_match='"v1"') == ORDER
    prepared = patch.prepared_requests[0]
    assert prepared.item_id == (None if mapping else ORDER["id"])
    assert prepared.item_self_link == (target["_self"] if mapping else None)
    assert json.loads(prepared.body_bytes) == {
        "operations": [{"op": "incr", "path": "/total", "value": 1}],
        "condition": "FROM c WHERE c.total = 200",
    }
    assert wire_headers(prepared)["if-match"] == '"v1"'
    assert target == original_target
    assert patch.calls[0][0] is True


@pytest.mark.parametrize(
    "kwargs,error",
    [
        ({"operations": []}, ValueError),
        ({"operations": [1]}, TypeError),
        ({"item": {"id": "order-17"}}, KeyError),
        ({"item": {"_self": None}}, TypeError),
        ({"if_none_match": "*"}, TypeError),
        ({"filter_predicate": 7}, TypeError),
    ],
)
def test_patch_invalid_input_completes_without_binding_rust(patch, kwargs, error):
    seen = []
    patch.container._client_context = replace(
        patch.container._client_context,
        telemetry_handlers=(telemetry.CompletionHandler(seen.append),),
    )
    with pytest.raises(error):
        patch.patch(**kwargs)
    assert not patch.calls
    assert len(seen) == 1 and seen[0].outcome == "error"
    assert seen[0].diagnostics is None
    assert telemetry._OPERATION.get() is None


def test_patch_without_deadline_records_the_same_operation_rust(patch, recording):
    patch.patch_timeout = None
    with trace.get_tracer("customer").start_as_current_span("change_order") as parent:
        assert patch.patch() == ORDER
    assert patch.calls[0][0] is True and patch.calls[0][1] is None
    assert_item_attempts(patch, recording, parent, 200, "patch_item")


@pytest.mark.parametrize("eager", [False, True] if hasattr(asyncio, "eager_task_factory") else [False])
def test_patch_deadline_authorizes_only_its_worker_rust(create, monkeypatch, eager):
    states = []

    async def unowned():
        assert telemetry.get_operation(create.backend, "patch_item") is None
        return await _operation_deadline.run_with_deadline(lookup, time.monotonic() + 10)

    async def lookup():
        return telemetry.get_operation(create.backend, "patch_item")

    async def initialize():
        state = telemetry.get_operation(create.backend, "patch_item")
        assert state is not None
        assert state.task is not asyncio.current_task()
        assert telemetry.get_operation(object(), "patch_item") is None
        assert telemetry.get_operation(create.backend, "read_item") is None
        assert await asyncio.create_task(unowned()) is None
        assert await _operation_deadline.run_with_deadline(lookup, time.monotonic() + 10) is state
        assert telemetry.get_operation(create.backend, "patch_item") is state
        states.append(state)
        return "test-driver"

    monkeypatch.setattr(create.backend, "_ensure_driver_handle", initialize)
    create.response_status = 200

    async def run():
        loop = asyncio.get_running_loop()
        previous = loop.get_task_factory()
        if eager:
            loop.set_task_factory(asyncio.eager_task_factory)
        try:
            assert (
                await create.container.patch_item(
                    ORDER["id"],
                    ORDER["customerId"],
                    [{"op": "set", "path": "/total", "value": 200}],
                    timeout=10,
                )
                == ORDER
            )
        finally:
            loop.set_task_factory(previous)

    asyncio.run(run())
    assert len(states) == 1 and states[0].closed
    assert not states[0].delegated_tasks
    assert create.calls[0][0] is True


@pytest.mark.parametrize("outcome", ["success", "error", "timeout", "cancelled"])
def test_deadline_worker_releases_authorization_before_public_completion_rust(create, monkeypatch, outcome):
    # Exercise the actual wait/drain path without spending a full operation timeout.
    monkeypatch.setattr(
        _operation_deadline,
        "remaining_timeout",
        lambda _: 0.02 if outcome == "timeout" else 10,
    )
    failure = TimeoutError("customer response hook")

    @telemetry.trace_operation_async(binding_operation="patch_item")
    async def public(owner):  # pylint: disable=unused-argument
        state = telemetry.get_operation(create.backend, "patch_item")
        stopped = []

        async def worker():
            assert telemetry.get_operation(create.backend, "patch_item") is state
            try:
                if outcome == "error":
                    raise failure
                if outcome == "cancelled":
                    asyncio.current_task().cancel()
                if outcome in ("timeout", "cancelled"):
                    await asyncio.Future()
                return ORDER
            finally:
                stopped.append(True)

        try:
            result = await _operation_deadline.run_with_deadline(worker, 1)
            assert outcome == "success" and result == ORDER
        except TimeoutError as error:
            assert outcome == "error" and error is failure
        except CosmosClientTimeoutError:
            assert outcome == "timeout"
        except asyncio.CancelledError:
            assert outcome == "cancelled"
        assert stopped == [True]
        assert not state.closed and not state.delegated_tasks
        assert telemetry.get_operation(create.backend, "patch_item") is state

    asyncio.run(public(create.container))
    assert telemetry._OPERATION.get() is None


def test_worker_authorization_is_single_use_and_does_not_restore_masked_state_rust(
    create,
):
    @telemetry.trace_operation_async(binding_operation="patch_item")
    async def public(owner):  # pylint: disable=unused-argument
        state = telemetry.get_operation(create.backend, "patch_item")

        async def lookup():
            return telemetry.get_operation(create.backend, "patch_item")

        bound = telemetry.bind_operation_task(lookup)
        assert await asyncio.create_task(bound()) is state
        assert not state.delegated_tasks
        assert await asyncio.create_task(bound()) is None
        masked = telemetry.bind_operation_task(lookup)
        token = telemetry._OPERATION.set(None)
        try:
            assert await asyncio.create_task(masked()) is None
        finally:
            telemetry._OPERATION.reset(token)
        assert not state.delegated_tasks
        assert telemetry.get_operation(create.backend, "patch_item") is state

    asyncio.run(public(create.container))


@pytest.fixture(
    name="timeout_item",
    params=[
        "create_item",
        "read_item",
        "upsert_item",
        "replace_item",
        "delete_item",
        "patch_item",
    ],
)
def timeout_item_harness(request, item_runtime):
    item_runtime.operation = request.param
    item_runtime.response_status = 408
    item_runtime.driver_error_type = TimeoutError
    arguments = {
        "create_item": (deepcopy(ORDER),),
        "read_item": (ORDER["id"], ORDER["customerId"]),
        "upsert_item": (deepcopy(ORDER),),
        "replace_item": (ORDER["id"], deepcopy(ORDER)),
        "delete_item": (ORDER["id"], ORDER["customerId"]),
        "patch_item": (
            ORDER["id"],
            ORDER["customerId"],
            [{"op": "set", "path": "/total", "value": 200}],
        ),
    }[request.param]
    item_runtime.call = lambda **kwargs: item_runtime.invoke(
        getattr(item_runtime.container, request.param), *arguments, **kwargs
    )
    return item_runtime


@pytest.mark.parametrize("budget", [False, True])
@pytest.mark.parametrize("mode", ["enabled", "disabled", "global-disabled", "sampled-out", "handler-only"])
def test_driver_returned_timeout_keeps_diagnostics_and_original_exception_rust(timeout_item, recording, budget, mode):
    seen = []
    hook = Mock()
    timeout_item.container._client_context = replace(
        timeout_item.container._client_context,
        telemetry_handlers=(telemetry.CompletionHandler(seen.append, collect_attempts=mode == "handler-only"),),
    )
    if mode in ("global-disabled", "handler-only"):
        settings.tracing_enabled = False
    elif mode == "sampled-out":
        recording.provider.sampler = ALWAYS_OFF
    kwargs = {"timeout": 10} if budget else {}
    if mode == "disabled":
        kwargs["tracing_options"] = {"enabled": False}
    has_deadline = budget
    error_type = CosmosClientTimeoutError if has_deadline else TimeoutError
    with trace.get_tracer("customer").start_as_current_span("change_order") as parent:
        with pytest.raises(error_type) as caught:
            timeout_item.call(response_hook=hook, **kwargs)
        original = caught.value.__cause__ if has_deadline else caught.value
        assert original is timeout_item.driver_error
        if parent.is_recording():
            assert not any(key.startswith("azure.cosmosdb.") for key in parent.attributes)
    hook.assert_not_called()
    assert len(timeout_item.calls) == len(seen) == 1
    assert seen[0].operation == timeout_item.operation and seen[0].outcome == "error"
    collect = mode in ("enabled", "handler-only")
    assert timeout_item.calls[0][0] is collect
    assert (timeout_item.calls[0][1] is not None) is has_deadline
    assert (seen[0].diagnostics is not None) is collect
    if collect:
        assert seen[0].diagnostics.complete
        assert seen[0].diagnostics.request_count == timeout_item.payloads[0]["request_count"]
    if mode == "enabled":
        assert_item_attempts(timeout_item, recording, parent, 408, timeout_item.operation)
    else:
        assert not attempt_spans(recording)
    assert telemetry._OPERATION.get() is None


@pytest.mark.parametrize("enabled", [False, True])
def test_timeout_diagnostic_lookup_failure_never_replaces_timeout_rust(timeout_item, recording, caplog, enabled):
    accesses = []

    class UnreadableTimeout(TimeoutError):
        @property
        def _cosmos_attempt_payload(self):
            accesses.append(True)
            raise RuntimeError("PRIVATE diagnostic lookup failed")

    original = UnreadableTimeout("driver deadline")
    timeout_item.error = original
    with caplog.at_level(logging.WARNING), pytest.raises(TimeoutError) as caught:
        timeout_item.call(tracing_options={"enabled": enabled})
    assert caught.value is original
    assert accesses == ([True] if enabled else [])
    assert len(timeout_item.calls) == 1
    assert not attempt_spans(recording)
    assert ("could not read error diagnostics" in caplog.text) is enabled
    assert "PRIVATE" not in caplog.text
