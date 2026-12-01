# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Tests for diagnostic logging.

After each call, or each page of a paged read, the SDK can write one log record with
the short diagnostic summary that came back with the reply. The same summary is in
the ``x-ms-cosmos-sdk-diagnostics`` response header.

``enable_diagnostics_logging`` writes the record at INFO and ``logging_enable``
writes it at DEBUG; with both on, it is written once at INFO. Each record carries
the operation name, status code, sub-status code and summary as fields, so standard
Python logging filters can use them.

These tests check when a record is written, which logger gets it, and that logging
problems never change the result of a call. They use fakes, so no Cosmos DB account
is needed.
"""

import asyncio
from common.async_test_helpers import run_async
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
import json
import logging
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest

from azure.core.settings import settings
from azure.core.pipeline import PipelineContext, PipelineRequest, PipelineResponse
from azure.core.pipeline.transport import HttpRequest
from azure.cosmos import CosmosClient
from azure.cosmos.aio import CosmosClient as AsyncCosmosClient
from azure.cosmos import _telemetry
from azure.cosmos._backend import binding_adapter as sync_adapter_module
from azure.cosmos.aio._backend import binding_adapter as async_adapter_module
from azure.cosmos._diagnostic_logging import DiagnosticLogging
from azure.cosmos._cosmos_http_logging_policy import CosmosHttpLoggingPolicy
from azure.cosmos.exceptions import CosmosHttpResponseError, CosmosResourceNotFoundError
from common.telemetry_payload import fill_payload_defaults
from read_all_items.test_read_all_items_contract_unit import feed  # pylint: disable=unused-import
from test_cosmos_http_logging_policy import FilterStatusCode

SUMMARY = "activity=example duration=8ms requests=2 charge=1RU"
HEADER = "x-ms-cosmos-sdk-diagnostics"


class Capture(logging.Handler):
    """Logging handler that keeps every record it receives."""
    def __init__(self):
        super().__init__()
        self.records = []

    def emit(self, record):
        self.records.append(record)


def make_logger():
    """Return a new DEBUG-level logger and the handler that captures its records."""
    logger = logging.Logger("alpha-bank", logging.DEBUG)
    capture = Capture()
    logger.addHandler(capture)
    logger.propagate = False
    return logger, capture


@pytest.fixture(params=[False, True], ids=["sync", "async"])
def log_client(request, monkeypatch):
    """A sync or async client with diagnostic logging on and faked service replies.

    Each read returns a fixed diagnostic summary. Tests can change the status code,
    remove the summary, make the call fail, or change the client's logging settings.
    """
    asynchronous = request.param
    logger, capture = make_logger()
    client_type = AsyncCosmosClient if asynchronous else CosmosClient
    client = client_type(
        "https://alpha-bank.invalid",
        "ZmFrZQ==",
        _backend="rust",
        logger=logger,
        enable_diagnostics_logging=True,
    )
    adapter = client._adapter
    module = async_adapter_module if asynchronous else sync_adapter_module
    h = SimpleNamespace(
        client=client,
        adapter=adapter,
        asynchronous=asynchronous,
        logger=logger,
        capture=capture,
        calls=[],
        summary=SUMMARY,
        status=200,
        failure=None,
        tracing_payload=None,
    )
    h.container = client.get_database_client("sales").get_container_client("orders")
    monkeypatch.setattr(
        adapter,
        "_ensure_driver_handle",
        AsyncMock(return_value="handle") if asynchronous else Mock(return_value="handle"),
    )

    def response(handle, prepared, **kwargs):
        assert handle == "handle"
        assert not kwargs.get("include_attempts") or h.tracing_payload is not None
        h.calls.append(prepared)
        if h.failure:
            raise h.failure
        body = (
            {"id": prepared.item_id, "customerId": "customer-17"} if h.status == 200 else {"message": "Order not found"}
        )
        result = h.status, 0, {"x-ms-request-charge": "1"}, json.dumps(body).encode(), h.summary
        return (result, h.tracing_payload) if kwargs.get("include_attempts") else result

    async def response_async(*args, **kwargs):
        await asyncio.sleep(0)
        return response(*args, **kwargs)

    monkeypatch.setattr(module, "_binding_function_for_op", lambda _: response_async if asynchronous else response)
    enabled = settings.tracing_enabled()
    settings.tracing_enabled = False

    def read(item="order-42", **kwargs):
        result = h.container.read_item(item, partition_key="customer-17", **kwargs)
        return asyncio.run(result) if asynchronous else result

    def configure(**kwargs):
        context = replace(client._client_context, diagnostic_logging=DiagnosticLogging(**kwargs))
        client._client_context = h.container._client_context = context

    h.read, h.configure = read, configure
    try:
        yield h
    finally:
        settings.tracing_enabled = enabled
        result = client.close()
        if asynchronous:
            asyncio.run(result)


@pytest.mark.parametrize(
    "diagnostics,debug,expected",
    [(False, False, []), (True, False, [logging.INFO]), (False, True, [logging.DEBUG]), (True, True, [logging.INFO])],
)
def test_logging_switches_and_header_match_rust(log_client, diagnostics, debug, expected):
    """Each pair of logging switches gives the expected record, and the record matches
    the response header.

    With both switches off, nothing is written. ``enable_diagnostics_logging``
    writes at INFO, ``logging_enable`` writes at DEBUG, and both together write one
    record at INFO.

    The record has the same summary as the response header, plus the operation name
    and status codes as fields. One request is sent.
    """
    log_client.configure(
        logger=log_client.logger,
        enable_diagnostics_logging=diagnostics,
        logging_enable=debug,
    )
    result = log_client.read()
    assert result.get_response_headers()[HEADER] == SUMMARY
    assert [record.levelno for record in log_client.capture.records] == expected
    for record in log_client.capture.records:
        assert record.diagnostics == result.get_response_headers()[HEADER]
        assert record.operation_type == "read_item"
        assert record.status_code == 200
        assert record.sub_status_code == 0
        assert record.getMessage() == f"Cosmos read_item response status=200 diagnostics={SUMMARY}"
    assert len(log_client.calls) == 1
    assert _telemetry._OPERATION.get() is None


def test_client_logger_and_per_call_logger_rust(log_client):
    """A logger passed to one call gets that call's record, and the client's logger
    gets the next call's record.
    """
    alternate, capture = make_logger()
    log_client.read(logger=alternate)
    assert not log_client.capture.records
    assert [record.diagnostics for record in capture.records] == [SUMMARY]
    log_client.read()
    assert [record.diagnostics for record in log_client.capture.records] == [SUMMARY]


def test_summary_logging_and_attempt_tracing_coexist_rust(log_client, monkeypatch):
    """Diagnostic logging and OpenTelemetry tracing work together.

    With tracing on, the call still writes one log record with the summary, and it
    also creates a span for the operation and a span for the request.
    """
    sdk = pytest.importorskip("opentelemetry.sdk.trace")
    from opentelemetry import trace
    from opentelemetry.sdk.trace.export import SimpleSpanProcessor
    from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
    from azure.core import instrumentation

    provider = sdk.TracerProvider()
    exporter = InMemorySpanExporter()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    monkeypatch.setattr(trace, "get_tracer_provider", lambda: provider)
    instrumentation._get_tracer_cached.cache_clear()
    implementation = settings.tracing_implementation()
    settings.tracing_enabled, settings.tracing_implementation = True, None
    log_client.tracing_payload = fill_payload_defaults({
        "schema_version": 2,
        "complete": True,
        "incomplete_reasons": [],
        "request_count": 1,
        "retained_request_count": 1,
        "error": None,
        "attempts": [{"start_ns": 1, "end_ns": 2, "driver_status_code": 200, "execution_context": "initial"}],
    })
    try:
        result = log_client.read()
        assert result.get_response_headers()[HEADER] == log_client.capture.records[0].diagnostics == SUMMARY
        assert len(log_client.capture.records) == 1
        assert sorted(span.name for span in exporter.get_finished_spans()) == [
            "ContainerProxy.read_item",
            "cosmosdb.request",
        ]
    finally:
        settings.tracing_implementation = implementation
        instrumentation._get_tracer_cached.cache_clear()
        provider.shutdown()


def test_per_call_debug_setting_does_not_change_client_rust(log_client):
    """``logging_enable`` passed to one call applies only to that call.

    Turning it off for one call does not turn it off for the client, and turning it
    on for one call does not turn it on for later calls.
    """
    log_client.configure(logger=log_client.logger, logging_enable=True)
    log_client.read(logging_enable=False)
    assert not log_client.capture.records
    log_client.read()
    assert [record.levelno for record in log_client.capture.records] == [logging.DEBUG]
    log_client.capture.records.clear()
    log_client.configure(logger=log_client.logger)
    log_client.read(logging_enable=True)
    log_client.read()
    assert [record.levelno for record in log_client.capture.records] == [logging.DEBUG]


def test_default_logger_and_level_filter_rust(log_client, caplog):
    """Without a custom logger, records go to ``azure.cosmos.diagnostics``, and the
    logger's level is respected.

    When the logger is set to INFO, a DEBUG record from ``logging_enable`` is not
    written.
    """
    log_client.configure(enable_diagnostics_logging=True)
    with caplog.at_level(logging.INFO, logger="azure.cosmos.diagnostics"):
        log_client.read()
    assert [r.diagnostics for r in caplog.records if r.name == "azure.cosmos.diagnostics"] == [SUMMARY]
    log_client.configure(logger=log_client.logger, logging_enable=True)
    log_client.logger.setLevel(logging.INFO)
    log_client.read()
    assert not log_client.capture.records


def test_status_filter_keeps_error_summary_rust(log_client):
    # The same filter the HTTP logging tests use.
    """A logging filter that keeps only errors works on these records.

    A successful read is filtered out. A failed read (404) is kept, with its status
    code and the same summary as the error's response header.
    """
    log_client.capture.addFilter(FilterStatusCode())
    log_client.read()
    assert not log_client.capture.records
    log_client.status = 404
    with pytest.raises(CosmosResourceNotFoundError) as error:
        log_client.read()
    assert len(log_client.capture.records) == 1
    record = log_client.capture.records[0]
    assert record.status_code == 404
    assert record.diagnostics == error.value.headers[HEADER] == SUMMARY


def test_summary_and_http_logging_share_status_filter_rust(log_client):
    """The same error filter works for both the HTTP logging policy and the diagnostic
    summary.

    Both keep only the failed call. The HTTP logging policy writes two records for
    it and names the operation ``Read``. The summary logging writes one record and
    names it ``read_item``.
    """
    http_logger, http_capture = make_logger()
    http_capture.addFilter(FilterStatusCode())
    log_client.capture.addFilter(FilterStatusCode())
    policy = CosmosHttpLoggingPolicy(logger=http_logger, enable_diagnostics_logging=True)
    for status in (200, 404):
        request = PipelineRequest(
            HttpRequest(
                "GET",
                "https://alpha-bank.invalid/dbs/sales/colls/orders/docs/order-42",
                headers={"x-ms-thinclient-proxy-operation-type": "Read", "x-ms-thinclient-proxy-resource-type": "docs"},
            ),
            PipelineContext(None),
        )
        response = SimpleNamespace(
            status_code=status,
            headers={},
            text=lambda: '{"message":"Order not found"}',
        )
        policy.on_request(request)
        policy.on_response(request, PipelineResponse(request.http_request, response, request.context))
        log_client.status = status
        if status == 404:
            with pytest.raises(CosmosResourceNotFoundError):
                log_client.read()
        else:
            log_client.read()
    assert [(r.levelno, r.status_code) for r in http_capture.records] == [(logging.INFO, 404)] * 2
    assert [(r.levelno, r.status_code) for r in log_client.capture.records] == [(logging.INFO, 404)]
    assert http_capture.records[0].operation_type == "Read"
    assert log_client.capture.records[0].operation_type == "read_item"


@pytest.mark.parametrize("status", [200, 404])
def test_handler_failure_does_not_change_result_rust(log_client, status, caplog):
    """A log handler that raises does not change the result of the call.

    A successful read still returns the item, and a failed read still raises its own
    error. The SDK writes a warning about the logging failure instead.
    """
    class BrokenHandler(logging.Handler):
        def emit(self, record):
            raise RuntimeError("customer output failed")

    log_client.logger.handlers = [BrokenHandler()]
    log_client.status = status
    with caplog.at_level(logging.WARNING, logger="azure.cosmos._telemetry"):
        if status == 404:
            with pytest.raises(CosmosResourceNotFoundError):
                log_client.read()
        else:
            assert log_client.read()["id"] == "order-42"
    assert "Cosmos diagnostic logging failed; operation result is unchanged" in caplog.text


def test_missing_summary_or_early_failure_writes_no_log_rust(log_client):
    """No record is written when there is no summary to log.

    If the reply has no summary, the call succeeds without the header and without a
    record. If the call fails before any reply, the same error is raised and nothing
    is written.
    """
    log_client.summary = None
    assert HEADER not in log_client.read().get_response_headers()
    assert not log_client.capture.records
    log_client.failure = ValueError("request rejected")
    with pytest.raises(ValueError, match="request rejected"):
        log_client.read()
    assert not log_client.capture.records
    assert _telemetry._OPERATION.get() is None


@pytest.mark.parametrize("stage,status", [("lookup", 404), ("setup", 401)])
def test_raised_response_failure_logs_its_summary_rust(log_client, stage, status):
    # A failed container lookup or client setup is raised, not returned as a reply.
    """A failure that is raised before a normal reply still logs its summary once.

    Two cases are covered: the container is not found (404), and the client cannot
    be set up (401). The error keeps its status code. The container lookup sends one
    request; the failed setup sends none.
    """
    module = async_adapter_module if log_client.asynchronous else sync_adapter_module
    failure = module._DRIVER_RESPONSE_ERROR((status, 0, {}, b'{"message":"failed"}', SUMMARY))
    if stage == "lookup":
        log_client.failure = failure
    else:
        log_client.adapter._ensure_driver_handle.side_effect = module.response_exception_from_binding(failure)
    with pytest.raises(CosmosHttpResponseError) as error:
        log_client.read()
    assert error.value.status_code == status
    assert [(r.operation_type, r.status_code, r.diagnostics) for r in log_client.capture.records] == [
        ("read_item", status, SUMMARY)
    ]
    assert len(log_client.calls) == (1 if stage == "lookup" else 0)
    assert _telemetry._OPERATION.get() is None


def test_read_items_lookup_failure_logs_its_summary_rust(log_client, monkeypatch):
    """When ``read_items`` cannot find the container, the 404 is logged once under the
    name ``read_items``.
    """
    module = async_adapter_module if log_client.asynchronous else sync_adapter_module
    failure = module._DRIVER_RESPONSE_ERROR((404, 0, {}, b'{"message":"missing"}', SUMMARY))

    def lookup(*_args, **_kwargs):
        raise failure

    async def lookup_async(*args, **kwargs):
        lookup(*args, **kwargs)

    name = "get_container_metadata_async" if log_client.asynchronous else "get_container_metadata"
    monkeypatch.setattr(module._rust_module, name, lookup_async if log_client.asynchronous else lookup)
    def read_many():
        result = log_client.container.read_items([("order-42", "customer-17")])
        return asyncio.run(result) if log_client.asynchronous else result

    with pytest.raises(CosmosResourceNotFoundError):
        read_many()
    assert [(r.operation_type, r.status_code, r.diagnostics) for r in log_client.capture.records] == [
        ("read_items", 404, SUMMARY)
    ]
    assert _telemetry._OPERATION.get() is None


@pytest.fixture(name="async_setup")
def async_initialization_harness(monkeypatch):
    # The client below picks its request path itself, so the suite default must not matter.
    """An async client whose setup fails with a 401 that carries a diagnostic summary.

    ``enter`` opens the client with ``async with``, which fails before the body
    runs.
    """
    monkeypatch.setenv("COSMOS_BACKEND", "core-python")
    logger, capture = make_logger()
    client = AsyncCosmosClient(
        "https://alpha-bank.invalid",
        "ZmFrZQ==",
        _backend="rust",
        logger=logger,
        enable_diagnostics_logging=True,
    )
    assert isinstance(client._adapter, async_adapter_module.AsyncBindingAdapter), "The test fakes must be in use"
    failure = async_adapter_module._DRIVER_RESPONSE_ERROR((401, 0, {}, b'{"message":"setup failed"}', SUMMARY))
    open_client = Mock(side_effect=failure)
    monkeypatch.setattr(async_adapter_module._rust_module, "acquire_driver_handle", open_client)

    async def enter():
        async with client:
            pytest.fail("Client entry must fail before entering the body")

    try:
        yield SimpleNamespace(
            client=client, logger=logger, capture=capture, failure=failure, open_client=open_client, enter=enter
        )
    finally:
        asyncio.run(client.close())


@pytest.mark.parametrize(
    "diagnostics,debug,expected",
    [(False, False, []), (True, False, [logging.INFO]), (False, True, [logging.DEBUG]), (True, True, [logging.INFO])],
)
def test_async_entry_failure_logs_summary_rust(async_setup, diagnostics, debug, expected):
    """When an async client fails to open, the failure is logged with its summary.

    The logging switches work the same way as for other calls, and the record's
    operation name is ``initialize``. The caller gets a ``CosmosHttpResponseError``
    with status 401, the original error as its cause, and the summary in its
    headers. Setup is tried once and the client is closed.
    """
    client = async_setup.client
    client._client_context = replace(
        client._client_context,
        diagnostic_logging=DiagnosticLogging(
            logger=async_setup.logger, enable_diagnostics_logging=diagnostics, logging_enable=debug
        ),
    )
    with pytest.raises(CosmosHttpResponseError) as caught:
        asyncio.run(async_setup.enter())
    assert caught.value.status_code == 401
    assert caught.value.__cause__ is async_setup.failure
    assert caught.value.headers[HEADER] == SUMMARY
    assert [record.levelno for record in async_setup.capture.records] == expected
    for record in async_setup.capture.records:
        assert (record.operation_type, record.status_code, record.diagnostics) == ("initialize", 401, SUMMARY)
    async_setup.open_client.assert_called_once()
    assert client._adapter._closing
    assert _telemetry._OPERATION.get() is None


@pytest.mark.parametrize("failure", ["missing_summary", "timeout", "cancelled"])
def test_async_entry_without_summary_writes_no_log_rust(async_setup, monkeypatch, failure):
    """When an async client fails to open without a summary, nothing is logged.

    Three cases are covered: a 401 with no summary, a timeout, and cancellation. A
    timeout or cancellation reaches the caller as the same exception. In each case
    the client is closed.
    """
    if failure == "missing_summary":
        async_setup.open_client.side_effect = async_adapter_module._DRIVER_RESPONSE_ERROR(
            (401, 0, {}, b'{"message":"setup failed"}', None)
        )
        expected = CosmosHttpResponseError
    else:
        error = TimeoutError("setup timed out") if failure == "timeout" else asyncio.CancelledError()
        monkeypatch.setattr(async_setup.client._adapter, "_ensure_driver_handle", AsyncMock(side_effect=error))
        expected = type(error)
    with pytest.raises(expected) as caught:
        run_async(async_setup.enter())
    if failure != "missing_summary":
        assert caught.value is error
    assert not async_setup.capture.records
    assert async_setup.client._adapter._closing
    assert _telemetry._OPERATION.get() is None


def test_async_entry_logging_failure_preserves_setup_error_rust(async_setup, monkeypatch, caplog):
    """A log handler that raises does not change the error from a failed async client
    open.

    The caller still gets the 401 with its cause and summary, the client is closed,
    and the SDK writes a warning about the logging failure.
    """
    monkeypatch.setattr(async_setup.capture, "emit", Mock(side_effect=RuntimeError("customer output failed")))
    with caplog.at_level(logging.WARNING, logger="azure.cosmos._telemetry"):
        with pytest.raises(CosmosHttpResponseError) as caught:
            asyncio.run(async_setup.enter())
    assert caught.value.status_code == 401
    assert caught.value.__cause__ is async_setup.failure
    assert caught.value.headers[HEADER] == SUMMARY
    assert async_setup.client._adapter._closing
    assert "Cosmos diagnostic logging failed; operation result is unchanged" in caplog.text


def test_overlapping_calls_keep_logger_selection_rust(log_client):
    """Calls running at the same time each log to the logger they were given.

    Two reads run at once, on two threads for the sync client or as two tasks for
    the async client, each with its own logger. Each logger gets exactly one record,
    and the client's logger gets none.
    """
    loggers = [make_logger() for _ in range(2)]

    async def run():
        return await asyncio.gather(
            *(
                log_client.container.read_item(
                    f"order-{index}",
                    partition_key="customer-17",
                    logger=logger,
                    timeout=10,
                )
                for index, (logger, _) in enumerate(loggers)
            )
        )

    if log_client.asynchronous:
        results = asyncio.run(run())
    else:
        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [
                pool.submit(log_client.read, f"order-{index}", logger=logger, timeout=10)
                for index, (logger, _) in enumerate(loggers)
            ]
            results = [future.result() for future in futures]
    assert [row["id"] for row in results] == ["order-0", "order-1"]
    assert [len(capture.records) for _, capture in loggers] == [1, 1]
    assert not log_client.capture.records


def test_pages_log_each_summary_when_read_rust(feed):  # pylint: disable=redefined-outer-name
    """A paged read logs each page's summary when the page is read, not when the pager
    is created.

    The read returns four pages, two of them empty, and each page writes one DEBUG
    record.
    """
    logger, capture = make_logger()
    original = feed.compiled_module.fetch_page_with_cursor.side_effect

    def page(*args, **kwargs):
        response = original(*args, **kwargs)
        return (*response[:4], SUMMARY)

    feed.compiled_module.fetch_page_with_cursor.side_effect = page
    feed.compiled_module.fetch_page_with_cursor_async.side_effect = page
    enabled = settings.tracing_enabled()
    settings.tracing_enabled = False
    try:
        pager = feed.proxy.read_all_items(logger=logger, logging_enable=True)
        assert not capture.records
        assert len(feed.collect(pager)) == 2
    finally:
        settings.tracing_enabled = enabled
    assert [r.levelno for r in capture.records] == [logging.DEBUG] * 4
    assert [r.diagnostics for r in capture.records] == [SUMMARY] * 4
    assert _telemetry._OPERATION.get() is None


@pytest.mark.parametrize("operation", ["list_databases", "query_databases", "list_containers", "query_containers"])
def test_metadata_pages_keep_per_call_logging_options_rust(log_client, monkeypatch, operation):
    """Listing and querying databases or containers uses the logger and
    ``logging_enable`` given to that call.

    Nothing is logged until the results are read. Reading the page writes one DEBUG
    record with the operation name and the summary.
    """
    log_client.configure()
    module = async_adapter_module if log_client.asynchronous else sync_adapter_module

    def page(*_args, **kwargs):
        assert not kwargs.get("include_attempts")
        key = "Databases" if operation.endswith("databases") else "DocumentCollections"
        return 200, 0, {}, json.dumps({key: [{"id": "sales"}]}).encode(), SUMMARY

    async def page_async(*args, **kwargs):
        return page(*args, **kwargs)

    monkeypatch.setattr(module, "_binding_function_by_name", lambda _: page_async if log_client.asynchronous else page)
    owner = log_client.client if operation.endswith("databases") else log_client.client.get_database_client("sales")
    method = getattr(owner, operation)
    args = ("SELECT * FROM c",) if operation.startswith("query") else ()
    pager = method(*args, logger=log_client.logger, logging_enable=True)
    assert not log_client.capture.records

    async def collect():
        return [item async for item in pager]

    rows = asyncio.run(collect()) if log_client.asynchronous else list(pager)
    assert [row["id"] for row in rows] == ["sales"]
    assert [(r.levelno, r.operation_type, r.diagnostics) for r in log_client.capture.records] == [
        (logging.DEBUG, operation, SUMMARY)
    ]
