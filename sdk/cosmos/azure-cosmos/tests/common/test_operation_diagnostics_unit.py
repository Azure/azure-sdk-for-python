# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.

import asyncio
from dataclasses import FrozenInstanceError
import logging
from unittest.mock import AsyncMock, Mock

import pytest

from _item_feed_fixture import scripted_feed
from azure.cosmos import CosmosClient, _rust, exceptions
from azure.cosmos import _diagnostic_logging as diagnostics
from azure.cosmos.aio import CosmosClient as AsyncClient


_ACTIVITY = "11111111-1111-1111-1111-111111111111"
_HEADERS = {"x-ms-activity-id": _ACTIVITY, "x-ms-session-token": "private-token"}
_ERROR = (404, 0, _HEADERS, b'{"message":"private-message"}', (2, "private-driver-text"))
_SUCCESS = (200, 0, _HEADERS, b'{"id":"private-item","diagnostics":"customer-value"}', (2, None))


def _snapshot(count=1, *, throttle=None, failover=None):
    snapshot = Mock()
    snapshot.take.return_value = snapshot
    snapshot.facts.return_value = (
        2.5, ["West US", "East US"] if failover is not None else ["West US"], count,
        throttle is not None, failover is not None, throttle, failover,
    )

    def attempt(index, first):
        region = "East US" if index == failover else "West US"
        kind = "region_failover" if index == failover else "initial"
        status = 429 if index == throttle else 200
        return region, kind, status, 0, index, None if index == throttle else 1, 1.0, "gateway", _ACTIVITY

    snapshot.attempt.side_effect = attempt
    return snapshot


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
    assert all(record.status_code == 404 and record.request_count == 2 and record.levelno == logging.INFO
               for record in records)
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
    ctx.delay = 1.5
    ctx.next_page(pages)
    assert pager.diagnostics.duration_ms == 3000 and pager.diagnostics.request_count == 2
    assert first.request_count == 1
    record, = caplog.records
    assert record.operation_type == "query_items" and record.duration == 3000
    assert record.levelno == logging.WARNING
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
    assert record.status_code == 503 and record.levelno == logging.ERROR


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
    monkeypatch.setattr(logger, "log", Mock(side_effect=RuntimeError("handler failed")))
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
        assert len(caplog.records) == 8
        client.client_connection.item_client._send_raw = Mock(return_value=(503, 20310, {}, b"{}", (3, None)))
        with pytest.raises(exceptions.CosmosHttpResponseError):
            container.read_item("item", "key")
        assert caplog.records[-1].levelno == logging.ERROR
        assert caplog.records[-1].suppressed == 4
        now[0] += 1
        client.client_connection.item_client._send_raw = Mock(return_value=_ERROR)
        with pytest.raises(exceptions.CosmosResourceNotFoundError):
            container.read_item("item", "key")
        assert len(caplog.records) == 10
        assert caplog.records[-1].suppressed == 0


def test_fast_failover_preserves_middle_throttle_and_marks_missing_detail(caplog):
    caplog.set_level(logging.WARNING, logger="azure.cosmos")
    with CosmosClient("https://localhost:8081", "a2V5", enable_diagnostics_logging=True) as client:
        container = client.get_database_client("db").get_container_client("orders")
        snapshot = _snapshot(20, throttle=9, failover=10)
        client.client_connection.item_client._send_raw = Mock(
            return_value=(*_SUCCESS[:4], (25, "private-driver-text", snapshot))
        )
        result = container.read_item("private-item", "private-key")
        assert result.diagnostics.request_count == 25
        assert not hasattr(result.diagnostics, "attempts")
    record, = caplog.records
    assert record.levelno == logging.WARNING and record.request_charge == 2.5
    assert record.attempts_omitted == 9 and record.detail_incomplete
    assert snapshot.attempt.call_count == 16
    assert record.throttled and record.failed_over
    assert "status=429 sub_status=0 start_offset_ms=9 duration_ms=unfinished" in record.getMessage()
    assert "kind=region_failover" in record.getMessage()
    assert "West US" in record.getMessage() and "East US" in record.getMessage()
    assert "private-" not in caplog.text


def test_error_filter_skips_attempt_inspection_for_recovered_reads(caplog):
    logger = logging.getLogger("orders.errors")
    caplog.set_level(logging.ERROR, logger=logger.name)
    snapshot = _snapshot(2, failover=1)
    with CosmosClient("https://localhost:8081", "a2V5", logger=logger, enable_diagnostics_logging=True) as client:
        container = client.get_database_client("db").get_container_client("orders")
        backend = client.client_connection.item_client
        backend._send_raw = Mock(return_value=(*_SUCCESS[:4], (2, None, snapshot)))
        container.read_item("private-item", "private-key")
        snapshot.facts.assert_not_called()
        snapshot.attempt.assert_not_called()
        backend._send_raw = Mock(return_value=(429, 0, _HEADERS, b"{}", (2, None)))
        with pytest.raises(exceptions.CosmosHttpResponseError):
            container.read_item("private-item", "private-key")
    record, = caplog.records
    assert record.status_code == 429 and record.levelno == logging.ERROR


def test_error_filter_keeps_earlier_attempts_when_later_response_fails(caplog):
    logger = logging.getLogger("orders.errors")
    caplog.set_level(logging.ERROR, logger=logger.name)
    first, last = _snapshot(2, throttle=0), _snapshot()
    with CosmosClient("https://localhost:8081", "a2V5", logger=logger, enable_diagnostics_logging=True) as client:
        with pytest.raises(exceptions.CosmosHttpResponseError):
            with diagnostics.operation_logging(client, "read_items", None):
                diagnostics.record_response(200, 0, {}, 2, first)
                first.facts.assert_not_called()
                diagnostics.record_response(503, 0, {}, 1, last)
                raise exceptions.CosmosHttpResponseError(status_code=503, message="unavailable")
    record, = caplog.records
    assert record.status_code == 503 and record.throttled
    assert record.request_count == len(record.attempts) == 3
    assert record.request_charge == 5 and not record.detail_incomplete


@pytest.mark.parametrize("failure", [RuntimeError, _rust._PanicException])
@pytest.mark.parametrize("step", ["take", "facts", "attempt"])
@pytest.mark.parametrize("status", [200, 503])
def test_optional_diagnostics_cannot_replace_outcome(failure, step, status, monkeypatch, caplog):
    times = iter([0.0, 1.0, 1.0])
    monkeypatch.setattr(diagnostics, "monotonic", lambda: next(times, 1.0))
    caplog.set_level(logging.WARNING, logger="azure.cosmos")
    snapshot = _snapshot()
    getattr(snapshot, step).side_effect = failure("private-diagnostic-error")
    with CosmosClient("https://localhost:8081", "a2V5", enable_diagnostics_logging=True) as client:
        client.client_connection.item_client._send_raw = Mock(
            return_value=(status, 0, _HEADERS, b'{"id":"order"}', (1, None, snapshot))
        )
        container = client.get_database_client("db").get_container_client("orders")
        if status == 200:
            assert container.read_item("order", "key")["id"] == "order"
        else:
            with pytest.raises(exceptions.CosmosHttpResponseError) as caught:
                container.read_item("order", "key")
            assert caught.value.status_code == 503
    record, = caplog.records
    assert record.status_code == status and record.detail_incomplete
    assert "private-" not in record.getMessage()


def test_diagnostics_do_not_swallow_cancellation():
    snapshot = _snapshot()
    snapshot.facts.side_effect = asyncio.CancelledError
    with CosmosClient("https://localhost:8081", "a2V5", enable_diagnostics_logging=True) as client:
        client.client_connection.item_client._send_raw = Mock(return_value=(*_SUCCESS[:4], (1, None, snapshot)))
        container = client.get_database_client("db").get_container_client("orders")
        with pytest.raises(asyncio.CancelledError):
            container.read_item("order", "key")


@pytest.mark.parametrize("operation", ["read_items", "execute_item_batch", "create_container", "read_database"])
def test_multi_item_and_resource_operations_use_longer_threshold(operation, monkeypatch, caplog):
    caplog.set_level(logging.WARNING, logger="azure.cosmos")
    times = iter([0.0, 1.5, 2.0, 5.0, 5.0])
    monkeypatch.setattr(diagnostics, "monotonic", lambda: next(times, 5.0))
    with CosmosClient("https://localhost:8081", "a2V5", enable_diagnostics_logging=True) as client:
        for _ in range(2):
            with diagnostics.operation_logging(client, operation, None) as summary:
                diagnostics.record_response(200, 0, {}, 1, _snapshot())
                summary.finish(None)
    record, = caplog.records
    assert record.duration == 3000 and record.levelno == logging.WARNING


def test_disabled_logging_drops_native_data_without_reading_it():
    snapshot = _snapshot()
    snapshot.take.return_value = None
    with CosmosClient("https://localhost:8081", "a2V5") as client:
        client.client_connection.item_client._send_raw = Mock(return_value=(*_ERROR[:4], (1, None, snapshot)))
        container = client.get_database_client("db").get_container_client("orders")
        with pytest.raises(exceptions.CosmosResourceNotFoundError) as caught:
            container.read_item("order", "key")
    assert caught.value.diagnostics.request_count == 1
    snapshot.take.assert_called_once_with(False)
    snapshot.facts.assert_not_called()
    snapshot.attempt.assert_not_called()


def test_multi_response_totals_survive_sampling(monkeypatch, caplog):
    caplog.set_level(logging.WARNING, logger="azure.cosmos")
    times = iter([0.0, 3.0, 3.0])
    monkeypatch.setattr(diagnostics, "monotonic", lambda: next(times, 3.0))
    snapshots = [_snapshot(16, throttle=9 if i == 8 else None) for i in range(17)]
    with CosmosClient("https://localhost:8081", "a2V5", enable_diagnostics_logging=True) as client:
        with diagnostics.operation_logging(client, "read_items", None) as summary:
            for snapshot in snapshots:
                diagnostics.record_response(200, 0, {}, 16, snapshot)
            summary.finish(None)
    record, = caplog.records
    assert record.throttled and not record.failed_over and not record.detail_incomplete
    assert record.request_charge == 42.5 and record.request_count == 272
    assert record.attempts_omitted == 256 and "status=429" in record.getMessage()
    assert sum(snapshot.attempt.call_count for snapshot in snapshots) == 16


@pytest.mark.parametrize("asynchronous", [False, True])
def test_close_reports_remaining_suppression_once(monkeypatch, caplog, asynchronous):
    monkeypatch.setattr(diagnostics, "monotonic", lambda: 1.0)
    caplog.set_level(logging.ERROR, logger="azure.cosmos")
    client_type = AsyncClient if asynchronous else CosmosClient
    client = client_type("https://localhost:8081", "a2V5", enable_diagnostics_logging=True)
    backend = client.client_connection.item_client
    raw = (503, 0, {}, b"{}", (1, None))
    backend._send_raw = Mock(return_value=raw)
    backend._send_raw_async = AsyncMock(return_value=raw)
    container = client.get_database_client("db").get_container_client("orders")
    for _ in range(12):
        with pytest.raises(exceptions.CosmosHttpResponseError):
            result = container.read_item("order", "key")
            if asynchronous:
                asyncio.run(result)
    for _ in range(2):
        if asynchronous:
            asyncio.run(client.close())
        else:
            client.close()
    assert len(caplog.records) == 11
    assert caplog.records[-1].suppressed == 2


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
