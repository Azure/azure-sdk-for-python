# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.

import asyncio
from dataclasses import FrozenInstanceError
import logging
from unittest.mock import AsyncMock, Mock

import pytest

from _item_feed_fixture import scripted_feed
from azure.cosmos import CosmosClient, exceptions
from azure.cosmos import _diagnostic_logging as diagnostics
from azure.cosmos.aio import CosmosClient as AsyncClient


_ACTIVITY = "11111111-1111-1111-1111-111111111111"
_HEADERS = {"x-ms-activity-id": _ACTIVITY, "x-ms-session-token": "private-token"}
_ERROR = (404, 0, _HEADERS, b'{"message":"private-message"}', (2, "private-driver-text"))
_SUCCESS = (200, 0, _HEADERS, b'{"id":"private-item","diagnostics":"customer-value"}', (2, None))


@pytest.mark.parametrize("asynchronous", [False, True])
@pytest.mark.parametrize("enabled", [False, True])
def test_failed_read_inherits_or_overrides_logging_without_changing_diagnostics(caplog, asynchronous, enabled):
    logger = logging.getLogger("orders.read")
    caplog.set_level(logging.INFO)
    client_type = AsyncClient if asynchronous else CosmosClient
    client = client_type.from_connection_string(
        "AccountEndpoint=https://localhost:8081/;AccountKey=a2V5;", logger=logger, enable_diagnostics_logging=enabled,
    )
    backend = client.client_connection.item_client
    backend._send_raw = Mock(return_value=_ERROR)
    backend._send_raw_async = AsyncMock(return_value=_ERROR)
    container = client.get_database_client("db").get_container_client("orders")
    try:
        for override in (None, not enabled, None):
            with pytest.raises(exceptions.CosmosResourceNotFoundError) as caught:
                result = container.read_item("private-item", "private-key", enable_diagnostics_logging=override)
                if asynchronous:
                    asyncio.run(result)
            details = caught.value.diagnostics
            assert (details.status_code, details.activity_id, details.request_count) == (404, _ACTIVITY, 2)
            assert dict(caught.value.headers) == _HEADERS
    finally:
        if asynchronous:
            asyncio.run(client.close())
        else:
            client.close()
    records = [record for record in caplog.records if record.name == logger.name]
    assert len(records) == (2 if enabled else 1)
    assert all(record.status_code == 404 and record.request_count == 2 for record in records)
    assert "private-" not in caplog.text


def test_fast_result_keeps_diagnostics_outside_customer_data_and_headers(caplog):
    caplog.set_level(logging.INFO)
    with CosmosClient("https://localhost:8081", "a2V5", enable_diagnostics_logging=True) as client:
        client.client_connection.item_client._send_raw = Mock(return_value=_SUCCESS)
        container = client.get_database_client("db").get_container_client("orders")
        result = container.read_item("private-item", "private-key")
        assert result == {"id": "private-item", "diagnostics": "customer-value"}
        assert dict(result.get_response_headers()) == _HEADERS
        assert result.diagnostics.request_count == 2
        with pytest.raises(FrozenInstanceError):
            result.diagnostics.request_count = 3
        assert not caplog.records


@pytest.mark.parametrize("asynchronous", [False, True])
def test_query_measurement_starts_on_fetch_and_groups_empty_pages(monkeypatch, caplog, asynchronous):
    ctx = scripted_feed("query_items", asynchronous, monkeypatch)
    ctx.connection._diagnostic_logging = diagnostics.DiagnosticLogging(None, False)
    ctx.diagnostics = (1, "private-driver-text")
    monkeypatch.setattr(diagnostics, "monotonic", ctx.clock.monotonic)
    caplog.set_level(logging.INFO, logger="azure.cosmos")
    pager = ctx.proxy.query_items("SELECT * FROM c", enable_diagnostics_logging=True)
    pages = pager.by_page()
    ctx.clock.now += 10
    assert pager.diagnostics is None
    ctx.next_page(pages)
    first = pager.diagnostics
    assert first.duration_ms == 0 and first.request_count == 1
    assert not caplog.records
    ctx.delay = 0.6
    ctx.next_page(pages)
    assert pager.diagnostics.duration_ms == 1200 and pager.diagnostics.request_count == 2
    assert first.request_count == 1
    record, = caplog.records
    assert record.operation_type == "query_items" and record.duration == 1200
    assert "private-" not in record.getMessage()
    last = pager.diagnostics
    ctx.diagnostics = None
    with pytest.raises((StopIteration, StopAsyncIteration)):
        ctx.next_page(pages)
    assert pager.diagnostics is last
    assert len(caplog.records) == 1


@pytest.mark.parametrize("asynchronous", [False, True])
def test_failed_query_page_has_its_own_summary(monkeypatch, caplog, asynchronous):
    ctx = scripted_feed("query_items", asynchronous, monkeypatch)
    ctx.connection._diagnostic_logging = diagnostics.DiagnosticLogging(None, True)
    caplog.set_level(logging.INFO, logger="azure.cosmos")
    pager = ctx.proxy.query_items("SELECT * FROM c")
    pages = pager.by_page()
    ctx.next_page(pages)
    first = pager.diagnostics
    ctx.status = 503
    with pytest.raises(exceptions.CosmosHttpResponseError) as caught:
        ctx.next_page(pages)
    assert caught.value.diagnostics.status_code == 503
    assert pager.diagnostics is first and first.status_code == 200
    record, = caplog.records
    assert record.status_code == 503


def test_batch_reports_failing_operation_not_envelope(caplog):
    caplog.set_level(logging.INFO, logger="azure.cosmos")
    with CosmosClient("https://localhost:8081", "a2V5", enable_diagnostics_logging=True) as client:
        container = client.get_database_client("db").get_container_client("orders")
        backend = client.client_connection.item_client
        backend._send_raw = Mock(return_value=(200, 0, _HEADERS, b'[{"statusCode":409}]', (1, None)))
        with pytest.raises(exceptions.CosmosBatchOperationError) as caught:
            container.execute_item_batch([("create", ({"id": "item", "pk": "key"},))], partition_key="key")
    assert caught.value.diagnostics.status_code == 409
    record, = caplog.records
    assert record.status_code == 409 and record.operation_type == "execute_item_batch"


def test_customer_handler_failure_preserves_original_error(caplog, monkeypatch):
    logger = logging.getLogger("orders.broken")
    caplog.set_level(logging.INFO, logger=logger.name)
    monkeypatch.setattr(logger, "info", Mock(side_effect=RuntimeError("handler failed")))
    with CosmosClient("https://localhost:8081", "a2V5", logger=logger) as client:
        client.client_connection.item_client._send_raw = Mock(return_value=_ERROR)
        container = client.get_database_client("db").get_container_client("orders")
        with pytest.warns(RuntimeWarning, match="diagnostic logger"), pytest.raises(exceptions.CosmosResourceNotFoundError):
            container.read_item("item", "key", enable_diagnostics_logging=True)


def test_limit_does_not_suppress_exceptions_or_their_diagnostics(monkeypatch, caplog):
    now = [10.0]
    monkeypatch.setattr(diagnostics, "monotonic", lambda: now[0])
    caplog.set_level(logging.INFO, logger="azure.cosmos")
    with CosmosClient("https://localhost:8081", "a2V5", enable_diagnostics_logging=True) as client:
        client.client_connection.item_client._send_raw = Mock(return_value=_ERROR)
        container = client.get_database_client("db").get_container_client("orders")
        for _ in range(12):
            with pytest.raises(exceptions.CosmosResourceNotFoundError) as caught:
                container.read_item("item", "key")
            assert caught.value.diagnostics.request_count == 2
        assert len(caplog.records) == 10
        now[0] += 1
        with pytest.raises(exceptions.CosmosResourceNotFoundError):
            container.read_item("item", "key")
        assert len(caplog.records) == 11


@pytest.mark.asyncio
async def test_concurrent_reads_keep_their_own_logging_and_diagnostics(caplog):
    caplog.set_level(logging.INFO, logger="azure.cosmos")
    async with AsyncClient("https://localhost:8081", "a2V5", enable_diagnostics_logging=True) as client:
        async def send(_, prepared, *args):
            await asyncio.sleep(0)
            return 404, 0, {}, b"{}", (int(prepared.item_id), None)

        client.client_connection.item_client._send_raw_async = send
        container = client.get_database_client("db").get_container_client("orders")
        errors = await asyncio.gather(
            container.read_item("1", "key", enable_diagnostics_logging=False),
            container.read_item("2", "key"), return_exceptions=True,
        )
        assert [error.diagnostics.request_count for error in errors] == [1, 2]
    record, = caplog.records
    assert record.request_count == 2
