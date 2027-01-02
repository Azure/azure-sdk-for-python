# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.

import asyncio
from concurrent.futures import Future
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest

from _failover_test_gateway import failover_gateway
from azure.core.exceptions import AzureError, ServiceRequestError, ServiceResponseError
from azure.cosmos import CosmosClient
from azure.cosmos.aio import CosmosClient as AsyncCosmosClient
from azure.cosmos._backend import _item_request, item_client
from azure.cosmos._backend.item_client import ItemOperationClient
from azure.cosmos.aio._container import ContainerProxy as AsyncContainerProxy
from azure.cosmos.container import ContainerProxy
from azure.cosmos.exceptions import CosmosClientTimeoutError, CosmosHttpResponseError

pytestmark = pytest.mark.cosmosEmulator


_SUCCESS = (200, 0, {}, b'{"id":"private-item"}', "diagnostics text")


@pytest.fixture(params=[False, True], ids=["sync", "async"])
def read(request, monkeypatch):
    clock = SimpleNamespace(monotonic=lambda: 100.0)
    monkeypatch.setattr(_item_request, "time", clock)
    monkeypatch.setattr(item_client, "time", clock)

    def run(outcome, *, defaults=None, **options):
        client = ItemOperationClient(defaults or {})
        connection = SimpleNamespace(default_headers={}, session=None, _container_properties_cache={},
                                     item_client=client)
        proxy = SimpleNamespace(container_link="dbs/db1/colls/coll1", client_connection=connection)
        future = Future()
        future.set_result(1)
        call = AsyncMock() if request.param else Mock()
        if isinstance(outcome, Exception):
            call.side_effect = outcome
        else:
            call.return_value = outcome
        driver = SimpleNamespace(read_item=call, read_item_async=call, _DriverResponseError=_ResponseError,
                                  _DriverTransportError=ConnectionError)
        client._acquire = lambda *_: (driver, future)
        if request.param:
            result = asyncio.run(AsyncContainerProxy.read_item(proxy, "private-item", "private-key", **options))
        else:
            result = ContainerProxy.read_item(proxy, "private-item", "private-key", **options)
        return result, call.call_args.kwargs

    return run


class _ResponseError(Exception):
    pass


@pytest.mark.parametrize("options,expected", [
    ({}, 10),
    ({"timeout": 4}, 4),
    ({"timeout": 3}, 3),
    ({"timeout": None}, 10),
])
def test_read_time_limit_of_none_uses_client_default(read, options, expected):
    """An explicit None uses the client timeout."""
    before = {key: dict(value) if isinstance(value, dict) else value for key, value in options.items()}
    _, sent = read(_SUCCESS, defaults={"timeout": 10}, **options)
    assert sent["timeout_seconds"] == expected
    assert options == before


def test_timeout_inner_exception(read):
    _, options = read(_SUCCESS, timeout=1)
    assert options["timeout_seconds"] == 1
    timeout_error = TimeoutError("deadline expired")
    timeout_error._cosmos_request_count = 3
    with pytest.raises(CosmosClientTimeoutError) as ordinary:
        read(timeout_error, timeout=1)
    assert ordinary.value.inner_exception is timeout_error
    assert ordinary.value.diagnostics.request_count == 3
    assert ordinary.value.diagnostics.status_code is None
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


@pytest.mark.parametrize("headers", [
    {"initial_headers": {"X-MS-DOCUMENTDB-PRE-TRIGGER-EXCLUDE": "audit"}},
    {"initial_headers": {"x-ms-documentdb-post-trigger-exclude": "audit"}},
])
def test_read_rejects_trigger_exclude_headers(read, headers):
    with pytest.raises(TypeError, match="triggers are excluded"):
        read(_SUCCESS, **headers)


@pytest.mark.parametrize("mark,expected", [
    (True, ServiceRequestError), (False, ServiceResponseError), ("yes", ServiceResponseError),
    (1, ServiceResponseError), (None, ServiceResponseError),
], ids=["true", "false", "truthy-text", "truthy-number", "no-mark"])
def test_only_a_request_known_not_sent_raises_service_request_error(read, mark, expected):
    """A network failure raises ServiceRequestError only when the request is known
    never to have been sent. Otherwise it may have reached the service, so it
    raises ServiceResponseError. The message and cause are kept."""
    failure = ConnectionError("Request failed: connection refused")
    failure._cosmos_request_count = 1
    if mark is not None:
        failure._cosmos_request_not_sent = mark
    with pytest.raises(AzureError) as raised:
        read(failure)
    assert type(raised.value) is expected
    assert str(raised.value) == "Request failed: connection refused"
    assert raised.value.__cause__ is failure
    assert raised.value.diagnostics.request_count == 1
    assert raised.value.diagnostics.activity_id is None


def test_too_large_error_with_only_a_message_list_gets_an_error_code(read):
    body = b'{"Errors":["Request size is too large"]}'
    with pytest.raises(CosmosHttpResponseError) as raised:
        read(_ResponseError((413, 0, {}, body, None)))
    assert raised.value.status_code == 413
    assert raised.value.error.code == "RequestEntityTooLarge"
    assert raised.value.error.message == "Request size is too large"


@pytest.mark.parametrize("asynchronous", [False, True], ids=["sync", "async"])
def test_retried_read_creates_one_tracing_span(asynchronous, monkeypatch, request):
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
    # The read is retried in a second region, but tracing still records one span for the call.
    with failover_gateway(503) as (options, attempts, item):
        result = _read_gateway(asynchronous, options, item, tracing_options={"enabled": True})
        assert result == item
        assert attempts == [("East US", 503), ("West US", 200)]
        assert result.diagnostics.request_count == len(attempts)
        assert result.diagnostics.status_code == 200
    operation, = exporter.get_finished_spans()
    assert operation.name.endswith(".read_item")


def _read_gateway(asynchronous, options, item, **kwargs):
    async def read_async():
        async with AsyncCosmosClient(**options) as client:
            container = client.get_database_client("db").get_container_client("coll")
            return await container.read_item(item["id"], item["pk"], **kwargs)

    if asynchronous:
        return asyncio.run(read_async())
    with CosmosClient(**options) as client:
        container = client.get_database_client("db").get_container_client("coll")
        return container.read_item(item["id"], item["pk"], **kwargs)


@pytest.mark.parametrize("asynchronous", [False, True], ids=["sync", "async"])
@pytest.mark.parametrize("client_strategy,request_strategy", [
    (None, {"threshold_ms": 5000}), ({"threshold_ms": 5000}, None),
    ({"threshold_ms": 5000}, {"threshold_ms": 5000}),
])
def test_fast_read_contacts_only_preferred_region(asynchronous, client_strategy, request_strategy):
    with failover_gateway(200, disable_hedging=False) as (options, attempts, item):
        options["availability_strategy"] = client_strategy
        assert _read_gateway(asynchronous, options, item, availability_strategy=request_strategy) == item
        assert attempts == [("East US", 200)]
