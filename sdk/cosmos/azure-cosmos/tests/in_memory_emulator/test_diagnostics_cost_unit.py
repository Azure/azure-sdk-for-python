# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Assert diagnostics work and retention, not machine-dependent elapsed times."""

import inspect
import json
import logging
from dataclasses import fields
from unittest.mock import Mock

import pytest

from azure.cosmos import CosmosClient, PartitionKey, _diagnostic_logging as diagnostics, _rust
from azure.cosmos.aio import CosmosClient as AsyncClient
from azure.cosmos.exceptions import CosmosResourceNotFoundError
from _resource_fixture import CONTAINER, DATABASE, OFFER, ResourceCase
from config.clients import create_test_client
from fault_injection._throttle_retry import throttle_rule
from in_memory_emulator._emulator import ENDPOINT, KEY, create_runtime, requires_emulator


def _basic(result):
    assert {field.name for field in fields(result.diagnostics)} == {
        "operation_name", "duration_ms", "status_code", "sub_status_code", "activity_id", "request_count",
        "request_charge",
    }


@pytest.fixture
def ordinary(monkeypatch):
    def unexpected(*args, **kwargs):
        pytest.fail("ordinary success built incident evidence or formatted diagnostics")

    monkeypatch.setattr(diagnostics, "monotonic", lambda: 0.0)
    monkeypatch.setattr(diagnostics, "_Report", unexpected)
    monkeypatch.setattr(diagnostics, "_format_attempt", unexpected)
    monkeypatch.setattr(diagnostics, "_format_report", unexpected)
    monkeypatch.setattr(diagnostics, "_compact_json", unexpected)
    monkeypatch.setattr(diagnostics, "uuid4", unexpected)


async def _call(result):
    return await result if inspect.isawaitable(result) else result


@requires_emulator
@pytest.mark.asyncio
@pytest.mark.parametrize("aio", [False, True], ids=["sync", "async"])
@pytest.mark.parametrize("enabled", [False, True])
async def test_ordinary_calls_defer_report_work(ordinary, aio, enabled):
    before = _rust._debug_diagnostics_json_count()
    seen = []
    client = (AsyncClient if aio else CosmosClient)(
        ENDPOINT, KEY, runtime=create_runtime(), diagnostics_handler=seen.append if enabled else None,
    )
    try:
        db, properties = await _call(client.create_database("db", return_properties=True))
        _basic(properties)
        assert seen == ([properties.diagnostics] if enabled else [])
        _basic(await _call(db.read()))
        key = PartitionKey(path="/pk")
        c, properties = await _call(db.create_container("orders", key, return_properties=True))
        _basic(properties)
        _basic(await _call(c.read()))
        _, properties = await _call(db.replace_container("orders", key, default_ttl=500, return_properties=True))
        _basic(properties)

        item = {"id": "1", "pk": "a", "v": 1}
        _basic(await _call(c.create_item(item)))
        _basic(await _call(c.read_item("1", "a")))
        _basic(await _call(c.upsert_item(item)))
        _basic(await _call(c.replace_item("1", item)))
        _basic(await _call(c.patch_item("1", "a", [{"op": "incr", "path": "/v", "value": 1}])))
        _basic(await _call(c.create_item({"id": "2", "pk": "a"})))
        _basic(await _call(c.create_item({"id": "3", "pk": "b"})))
        _basic(await _call(c.read_items([("1", "a"), ("3", "b")])))
        _basic(await _call(c.execute_item_batch([("read", ("1",)), ("read", ("2",))], partition_key="a")))

        for pager, count in (
            (c.query_items("SELECT * FROM c", partition_key="a", max_item_count=1), 2),
            (c.query_items("SELECT * FROM c", max_item_count=1), 3),
            (c.query_items_change_feed(partition_key="a", start_time="Beginning"), 1),
        ):
            pages = pager.by_page()
            previous = None
            for _ in range(count):
                if aio:
                    assert [row async for row in await pages.__anext__()]
                else:
                    assert list(next(pages))
                _basic(pager)
                assert pager.diagnostics is not previous
                previous = pager.diagnostics
        _basic(await _call(c.delete_item("1", partition_key="a")))
    finally:
        await _call(client.close())
    assert _rust._debug_diagnostics_json_count() == before + 1


@requires_emulator
@pytest.mark.asyncio
@pytest.mark.parametrize("aio", [False, True], ids=["sync", "async"])
async def test_creation_diagnostics_belong_to_properties_and_misses_sample_host_once(aio):
    client = (AsyncClient if aio else CosmosClient)(ENDPOINT, KEY, runtime=create_runtime())
    try:
        db, db_props = await _call(client.create_database("db", return_properties=True))
        key = PartitionKey(path="/pk")
        container, props = await _call(db.create_container("orders", key, return_properties=True))
        assert db_props.diagnostics.operation_name == "create_database"
        assert props.diagnostics.operation_name == "create_container"
        existing_db, db_props = await _call(client.create_database_if_not_exists("db", return_properties=True))
        existing, props = await _call(db.create_container_if_not_exists("orders", key, return_properties=True))
        assert db_props.diagnostics.operation_name == "create_database_if_not_exists"
        assert props.diagnostics.operation_name == "create_container_if_not_exists"
        assert all(not hasattr(proxy, "diagnostics") for proxy in (db, container, existing_db, existing))
        before = _rust._debug_diagnostics_json_count()
        for count in range(1, 11):
            with pytest.raises(CosmosResourceNotFoundError) as caught:
                await _call(container.read_item("missing", "a"))
            assert _rust._debug_diagnostics_json_count() == before + count
            assert json.loads(str(caught.value.diagnostics))["summary"]["status"] == 404
            assert _rust._debug_diagnostics_json_count() == before + count
    finally:
        await _call(client.close())


@pytest.mark.parametrize("aio", [False, True], ids=["sync", "async"])
@pytest.mark.parametrize("kind", ["database", "container"])
def test_throughput_keeps_only_the_basic_summary(ordinary, aio, kind):
    # The in-memory account does not provision offers. Script only the binding responses.
    case = ResourceCase(aio)
    owner, props = (case.database, DATABASE) if kind == "database" else (case.container, CONTAINER)
    case.reply(props)
    case.reply({"Offers": [OFFER]})
    _basic(case.call(owner.get_throughput()))
    case.reply({"Offers": [OFFER]})
    case.reply({**OFFER, "content": {"offerThroughput": 1200}})
    poller = case.call(owner.begin_replace_throughput(1200))
    _basic(case.call(poller.result()))
    assert not case.replies


@requires_emulator
@pytest.mark.asyncio
@pytest.mark.parametrize("aio", [False, True], ids=["sync", "async"])
@pytest.mark.parametrize("mode", ["off", "no_handler", "handler", "ordinary"])
async def test_recovery_logging_never_renders_diagnostics(monkeypatch, aio, mode):
    logger = logging.Logger("cost", logging.ERROR if mode == "off" else logging.DEBUG)
    records = []

    class Capture(logging.Handler):
        def emit(self, record):
            records.append(record)

    if mode != "no_handler":
        logger.addHandler(Capture())
    monkeypatch.setenv("COSMOS_ENABLE_FAULT_INJECTION", "1")
    rule = throttle_rule("once", "orders", True)
    rule.update(hit_limit=1, response_headers={"x-ms-retry-after-ms": "10"})
    monkeypatch.setattr(diagnostics, "monotonic", lambda: 0.0)
    client = create_test_client(
        AsyncClient if aio else CosmosClient,
        ENDPOINT, KEY, runtime=create_runtime(), logger=logger,
        fault_rules=[] if mode == "ordinary" else [rule],
    )
    try:
        db = await _call(client.create_database("db"))
        container = await _call(db.create_container("orders", PartitionKey(path="/pk")))
        await _call(container.create_item({"id": "1", "pk": "a"}))
        clock = iter([0.0])
        elapsed = 10.0 if mode == "ordinary" else 0.9
        monkeypatch.setattr(diagnostics, "monotonic", lambda: next(clock, elapsed))
        report = Mock(wraps=diagnostics._format_report)
        attempt = Mock(wraps=diagnostics._format_attempt)
        monkeypatch.setattr(diagnostics, "_format_report", report)
        monkeypatch.setattr(diagnostics, "_format_attempt", attempt)
        before = _rust._debug_diagnostics_json_count()
        result = await _call(container.read_item("1", "a"))
        recovered = mode != "ordinary"
        # Recovery refreshes immediately; the ten-second ordinary read outlives the cached reading.
        assert _rust._debug_diagnostics_json_count() == before + 1
        report.assert_not_called()
        attempt.assert_not_called()
        parsed = json.loads(str(result.diagnostics))
        assert parsed["summary"]["duration_ms"] == elapsed * 1000
        assert parsed["summary"]["reason"] == ("recovered_throttle" if recovered else "success")
        assert parsed["attempts"][0]["request_sent"] == "sent" and parsed["routing"]["regions"] == ["eastus"]
        assert parsed["routing"]["retried"] is recovered
        assert parsed["host"]["metrics_read_unix_ms"] is not None
        assert parsed["host"]["available_processors"] > 0
        assert _rust._debug_diagnostics_json_count() == before + 1
        assert len(records) == int(mode == "handler")
        if records:
            assert records[0].reason == "recovered_throttle" and records[0].levelno == logging.INFO
            assert "succeeded after throttling" in records[0].getMessage()
            assert not hasattr(records[0], "attempts") and "operation_id" not in records[0].getMessage()
    finally:
        await _call(client.close())
