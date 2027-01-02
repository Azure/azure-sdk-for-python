# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.

import asyncio
from collections import UserList
from concurrent.futures import ThreadPoolExecutor
import json
import pickle
from dataclasses import FrozenInstanceError
import logging
import sys
import warnings
from tempfile import TemporaryFile
from threading import Barrier
from unittest.mock import AsyncMock, Mock

import pytest
from azure.core.exceptions import ServiceRequestError

from _failover_test_gateway import failover_gateway
from _item_feed_fixture import scripted_feed
from _resource_fixture import CONTAINER, DATABASE, OFFER, ResourceCase
from azure.cosmos import ConnectionPoolOptions, CosmosClient, CosmosRuntime, _rust, exceptions
from azure.cosmos import _diagnostic_logging as diagnostics
from azure.cosmos.aio import CosmosClient as AsyncClient
from azure.cosmos.documents import ConnectionPolicy
from azure.cosmos.partition_key import NonePartitionKeyValue


_ACTIVITY = "11111111-1111-1111-1111-111111111111"
_HEADERS = {"x-ms-activity-id": _ACTIVITY, "x-ms-session-token": "private-token"}
_ERROR = (404, 0, _HEADERS, b'{"message":"private-message"}', (2, "private-driver-text"))
_SUCCESS = (200, 0, _HEADERS, b'{"id":"private-item","diagnostics":"customer-value"}', (2, None))


@pytest.mark.asyncio
@pytest.mark.parametrize("aio", [False, True])
@pytest.mark.parametrize("factory", [False, True])
async def test_explicit_configuration_is_separate_from_request_overrides(aio, factory):
    runtime = CosmosRuntime.create(connection_pool=ConnectionPoolOptions(connection_timeout=2, proxy_allowed=False))
    locations = ["West US", "East US"]
    strategy = {"threshold_ms": 500}
    options = dict(runtime=runtime, timeout=10, retry_throttle_total=0, preferred_locations=locations,
                   no_response_on_write=False, headers={"x-app": "private-header"}, availability_strategy=strategy)
    client_type = AsyncClient if aio else CosmosClient
    client = (client_type.from_connection_string("AccountEndpoint=https://localhost:8081/;AccountKey=a2V5;", **options)
              if factory else client_type("https://localhost:8081", "a2V5", **options))
    try:
        backend = client.client_connection.item_client
        backend._send_raw = Mock(return_value=_SUCCESS)
        backend._send_raw_async = AsyncMock(return_value=_SUCCESS)
        container = client.get_database_client("db").get_container_client("orders")
        excluded = ["West US"]
        result = container.read_item("private-item", "private-key", timeout=3, excluded_locations=excluded,
                                     availability_strategy=False, priority="Low", initial_headers={"x-app": "private"})
        if aio:
            result = await result
        excluded.clear()
        locations.reverse()
        strategy["threshold_ms"] = 100
        text = str(result.diagnostics)
        assert "private" not in text and "a2V5" not in text and "localhost" not in text
        report = json.loads(text)
        assert report["runtime_settings"] == {"connection_timeout": 2, "proxy_allowed": False}
        assert report["client_settings"] == {
            "preferred_locations": ["West US", "East US"], "timeout": 10, "retry_throttle_total": 0,
            "no_response_on_write": False, "availability_strategy": {"threshold_ms": 500},
        }
        assert report["request_overrides"] == {
            "excluded_locations": ["West US"], "timeout": 3, "availability_strategy": False, "priority": "Low",
        }
        second = container.read_item("id", "pk", excluded_locations=[])
        if aio:
            second = await second
        assert json.loads(str(second.diagnostics))["request_overrides"] == {"excluded_locations": []}
        third = container.read_item("id", "pk", excluded_locations=None)
        if aio:
            third = await third
        assert json.loads(str(third.diagnostics))["request_overrides"] == {"excluded_locations": None}
        assert text == str(result.diagnostics)
    finally:
        if aio:
            await client.close()
        else:
            client.close()


def test_no_settings_sections_for_defaults():
    with CosmosClient.from_connection_string("AccountEndpoint=https://localhost:8081/;AccountKey=a2V5;") as client:
        client.client_connection.item_client._send_raw = Mock(return_value=_SUCCESS)
        result = client.get_database_client("db").get_container_client("orders").read_item("1", "a")
    report = json.loads(str(result.diagnostics))
    assert not {"client_settings", "runtime_settings", "request_overrides"}.intersection(report)


@pytest.mark.parametrize("factory", [False, True])
def test_explicit_none_clears_policy_regions_but_omission_inherits(factory):
    policy = ConnectionPolicy()
    policy.PreferredLocations = ["East US"]
    policy.ExcludedLocations = ["West US"]
    for options in ({}, {"preferred_locations": None, "excluded_locations": None}):
        client = (CosmosClient.from_connection_string("AccountEndpoint=https://localhost:8081/;AccountKey=a2V5;",
                                                       connection_policy=policy, **options)
                  if factory else CosmosClient("https://localhost:8081", "a2V5", connection_policy=policy, **options))
        with client:
            client.client_connection.item_client._send_raw = Mock(return_value=_SUCCESS)
            result = client.get_database_client("db").get_container_client("orders").read_item("1", "a")
            settings = json.loads(str(result.diagnostics))["client_settings"]
            assert settings.pop("connection_policy") == {"PreferredLocations": ["East US"],
                                                         "ExcludedLocations": ["West US"]}
            assert settings == options


def test_saved_report_keeps_immutable_client_settings_and_prepared_regions():
    preferred = UserList(["East US"])
    excluded = UserList(["West US"])
    with CosmosClient("https://localhost:8081", "a2V5", preferred_locations=preferred,
                      availability_strategy={"threshold_ms": 400}) as client:
        connection = client.client_connection
        connection.item_client._send_raw = Mock(return_value=_SUCCESS)
        container = client.get_database_client("db").get_container_client("orders")
        result = container.read_item("1", "a", excluded_locations=excluded)
        prepared = connection.item_client._send_raw.call_args.args[1].settings
        preferred.clear()
        excluded.clear()
        with pytest.raises(TypeError):
            connection.diagnostic_settings["client_settings"] = {"timeout": 500}
        text = str(result.diagnostics)
        report = json.loads(text)
        assert report["request_overrides"]["excluded_locations"] == list(prepared.excluded_locations) == ["West US"]
        assert report["client_settings"]["preferred_locations"] == ["East US"]
        connection.diagnostic_settings.render()["client_settings"]["availability_strategy"]["threshold_ms"] = 999
        assert report["client_settings"]["availability_strategy"] == {"threshold_ms": 400}
        assert str(result.diagnostics) == str(pickle.loads(pickle.dumps(result.diagnostics))) == text


def test_policy_and_call_regions_are_bounded_and_detached_from_inputs():
    policy = ConnectionPolicy()
    policy.PreferredLocations = ["East US"]
    regions = [f"region-{i}" for i in range(17)]
    with CosmosClient("https://localhost:8081", "a2V5", connection_policy=policy) as client:
        client.client_connection.item_client._send_raw = Mock(return_value=_ERROR)
        container = client.get_database_client("db").get_container_client("orders")
        with pytest.raises(exceptions.CosmosResourceNotFoundError) as caught:
            container.read_item("private-id", "private-key", excluded_locations=regions)
    policy.PreferredLocations.clear()
    report = json.loads(str(caught.value.diagnostics))
    assert report["client_settings"] == {"connection_policy": {"PreferredLocations": ["East US"]}}
    assert report["request_overrides"] == {"excluded_locations": regions[:16], "excluded_locations_truncated": True}


@pytest.mark.parametrize("aio", [False, True], ids=["sync", "async"])
@pytest.mark.parametrize("kind", ["database", "container"])
def test_handler_receives_charge_when_get_throughput_returns_none(aio, kind):
    case = ResourceCase(aio)
    seen = []
    case.connection._diagnostic_logging = diagnostics.DiagnosticLogging(None, seen.append)
    case.reply(DATABASE if kind == "database" else CONTAINER, headers={"x-ms-request-charge": "2"})
    case.reply({"Offers": []}, headers={"x-ms-request-charge": "4.5"})
    if kind == "container":
        case.reply(CONTAINER, headers={"x-ms-request-charge": "2"})
    assert case.call(getattr(case, kind).get_throughput()) is None
    details, = seen
    assert details.request_charge == (8.5 if kind == "container" else 6.5)
    assert details.request_charge == json.loads(str(details))["summary"]["ru"]


@pytest.mark.parametrize("headers, expected", [({}, None), ({"x-ms-request-charge": "0"}, 0.0)])
def test_request_charge_distinguishes_missing_from_zero(headers, expected):
    case = ResourceCase(False)
    case.reply(DATABASE, headers=headers)
    assert case.database.read().diagnostics.request_charge == expected


@pytest.mark.asyncio
@pytest.mark.parametrize("aio", [False, True], ids=["sync", "async"])
@pytest.mark.parametrize("operation,first_charge,expected", [
    ("read_item", "1.5", 2.25),
    ("read_item", None, 0.75),
    ("read_items", "1.5", 3.75),
    ("read_items", "0", 2.25),
    ("read_items", None, None),
    ("list_databases", "1.5", 3.75),
])
async def test_retry_charge_is_counted_once_per_response(aio, operation, first_charge, expected):
    calls = []
    reports = []

    def reply(kind, headers):
        calls.append(headers.get("x-ms-continuation"))
        if len(calls) == 1:
            return 429, {"message": "wait"}, {"x-ms-retry-after-ms": "1", "x-ms-request-charge": "0.75"}
        first = len(calls) == 2
        charge = first_charge if first else "1.5"
        response_headers = {} if charge is None else {"x-ms-request-charge": charge}
        if kind == "read":
            return 200, {"id": "item", "pk": "pk"}, response_headers
        if first:
            response_headers["x-ms-continuation"] = "second"
        if kind == "databases":
            rows = [] if first else [{"id": "db"}]
            return 200, {"Databases": rows, "_count": len(rows)}, response_headers
        return 200, {"Documents": [{"id": "a" if first else "b", "pk": "pk"}], "_count": 1}, response_headers

    with failover_gateway(200, regions=("East US",), data_reply=reply) as (options, _, _):
        client = (AsyncClient if aio else CosmosClient)(**options, diagnostics_handler=reports.append)
        try:
            container = client.get_database_client("db").get_container_client("coll")
            if operation == "list_databases":
                result = client.list_databases()
                pages = result.by_page()
                if aio:
                    await anext(pages)
                else:
                    next(pages)
            else:
                read = (container.read_item("item", partition_key="pk") if operation == "read_item"
                        else container.read_items([("a", "pk"), ("b", "pk")]))
                result = await read if aio else read
            assert calls == ([None, None] if operation == "read_item" else [None, None, "second"])
            header = result.get_response_headers().get("x-ms-request-charge")
            expected_header = {"read_item": first_charge, "list_databases": 3.0}.get(operation, expected)
            assert (float(header) if header is not None else None) == (
                float(expected_header) if expected_header is not None else None
            )
            assert result.diagnostics.request_charge == reports[-1].request_charge == expected
            assert json.loads(str(result.diagnostics))["summary"]["ru"] == expected
        finally:
            if aio:
                await client.close()
            else:
                client.close()


@pytest.mark.asyncio
@pytest.mark.parametrize("aio", [False, True], ids=["sync", "async"])
@pytest.mark.parametrize("feed", ["query", "LatestVersion", "AllVersionsAndDeletes"])
@pytest.mark.parametrize("charge", ["1.5", "0", None])
async def test_page_header_preserves_driver_charge_while_diagnostics_include_other_requests(aio, feed, charge):
    calls = []
    header = "x-ms-request-charge"

    def reply(operation, _):
        calls.append(operation)
        if len(calls) == 1:
            if feed == "AllVersionsAndDeletes":
                return 304, b"", {"ETag": '"1"', header: "0.75"}
            return 429, {"message": "wait"}, {"x-ms-retry-after-ms": "1", header: "0.75"}
        response = {"ETag": '"2"'}
        if charge is not None:
            response[header] = charge
        return 200, {"Documents": [{"id": "order-42"}], "_count": 1}, response

    with failover_gateway(200, regions=("East US",), data_reply=reply) as (options, _, _):
        client = (AsyncClient if aio else CosmosClient)(**options)
        try:
            container = client.get_database_client("db").get_container_client("coll")
            if feed == "query":
                pager = container.query_items("SELECT * FROM c", partition_key="pk")
            else:
                pager = container.query_items_change_feed(mode=feed)
            pages = pager.by_page()
            if aio:
                await anext(pages)
            else:
                next(pages)
            assert calls == ["query" if feed == "query" else "change_feed"] * 2
            actual = pager.get_response_headers().get(header)
            assert (float(actual) if actual is not None else None) == (float(charge) if charge is not None else None)
            assert pager.diagnostics.request_charge == 0.75 + float(charge or 0)
        finally:
            if aio:
                await client.close()
            else:
                client.close()


@pytest.mark.asyncio
@pytest.mark.parametrize("aio", [False, True], ids=["sync", "async"])
@pytest.mark.parametrize("kind", ["database", "container"])
@pytest.mark.parametrize("replace,final_charge,expected", [
    (False, "1.5", 3.75),
    (False, None, None),
    (True, "1.5", 5.25),
    (True, "0", 3.75),
    (True, None, None),
])
async def test_throughput_counts_charged_retries_only_with_complete_responses(
    monkeypatch, aio, kind, replace, final_charge, expected
):
    monkeypatch.setattr("azure.cosmos._helpers._resource_throughput._POLL_INTERVAL", 0)
    calls = []
    reports = []
    header = "x-ms-request-charge"

    def reply(operation, _):
        calls.append(operation)
        if operation == "offers":
            return 200, {"Offers": [OFFER], "_count": 1}, {header: "1.5"}
        if operation == "replace_offer":
            return 202, b"", {header: "1.5"}
        if calls.count("read_offer") == 1:
            return 429, {"message": "wait"}, {"x-ms-retry-after-ms": "1", header: "0.75"}
        return 200, OFFER, {header: final_charge} if final_charge is not None else {}

    with failover_gateway(200, regions=("East US",), data_reply=reply) as (options, _, _):
        client = (AsyncClient if aio else CosmosClient)(**options, diagnostics_handler=reports.append)
        try:
            database = client.get_database_client("db")
            database._properties = DATABASE
            owner = database
            if kind == "container":
                owner = database.get_container_client("coll")
                client.client_connection._container_properties_cache[owner.container_link] = CONTAINER
            if replace:
                begin = owner.begin_replace_throughput(800)
                poller = await begin if aio else begin
                result = await poller.result() if aio else poller.result()
                assert poller.get_response_headers() == result.get_response_headers()
                assert reports[-1].request_charge == (None if final_charge is None else 0.75 + float(final_charge))
            else:
                read = owner.get_throughput()
                result = await read if aio else read
                assert reports[-1].request_charge == expected
            assert calls == ["offers"] + (["replace_offer"] if replace else []) + ["read_offer", "read_offer"]
            charge = result.get_response_headers().get(header)
            assert (float(charge) if charge is not None else None) == result.diagnostics.request_charge == expected
        finally:
            if aio:
                await client.close()
            else:
                client.close()


def test_throughput_does_not_use_partial_snapshot_charge():
    seen = []
    case = ResourceCase(False)
    case.connection._diagnostic_logging = diagnostics.DiagnosticLogging(None, seen.append)
    case.reply(DATABASE)
    case.reply({"Offers": []}, headers={"x-ms-request-charge": "2.5"})
    case.replies = [(*reply[:4], (1, None, _snapshot())) for reply in case.replies]
    assert case.database.get_throughput() is None
    details, = seen
    assert details.request_charge is None


def test_summary_without_snapshot_is_single_line_json():
    details = diagnostics.CosmosDiagnostics("read_item", float("nan"), None, None, "private-id", None)
    text = str(details)
    assert "\n" not in text and "private-id" not in text
    report = json.loads(text)
    assert report["summary"]["operation_name"] == details.operation_name == "read_item"
    assert report["summary"]["duration_ms"] is None and report["summary"]["status"] is None
    assert report["summary"]["evidence_incomplete"] and not report["attempts"]
    assert "attempts_omitted" not in report["routing"]


def _snapshot(count=1, *, throttle=None, failover=None):
    snapshot = Mock()
    snapshot.take.return_value = snapshot, snapshot, throttle is not None, failover is not None, throttle is not None
    snapshot.regions_truncated = False
    snapshot.last_reply.return_value = None
    snapshot.host_metrics.return_value = None
    snapshot.facts.return_value = (
        2.5, ["West US", "East US"] if failover is not None else ["West US"], count,
        throttle is not None, failover is not None, throttle, failover, 40.0,
    )

    def attempt(index):
        region = "East US" if index == failover else "West US"
        kind = "region_failover" if index == failover else "initial"
        status = 429 if index == throttle else 200
        return region, kind, status, 0, index, None if index == throttle else 1, 1.0, "gateway", _ACTIVITY, "sent", True

    indices = sorted(set([i for i in (throttle, failover) if i is not None] + list(range(min(count, 16)))))
    snapshot.attempts.return_value = [attempt(i) for i in indices[-16:]]
    return snapshot


@pytest.mark.parametrize("asynchronous", [False, True])
@pytest.mark.parametrize("status", [200, 403])
@pytest.mark.parametrize("lookup_charge", [6.0, None])
def test_throughput_diagnostics_use_all_pages_and_keep_final_etag(
    caplog, asynchronous, status, lookup_charge,
):
    case = ResourceCase(asynchronous)
    case.connection._container_properties_cache[case.container.container_link] = CONTAINER
    case.connection._diagnostic_logging = diagnostics.DiagnosticLogging(None, None)
    caplog.set_level(logging.INFO, logger="azure.cosmos.diagnostics")
    snapshot = _snapshot(3, throttle=0 if status == 200 else None)
    snapshot.facts.return_value = (6.0, *snapshot.facts.return_value[1:])
    headers = {"x-ms-request-charge": "3", "etag": "page-3"}
    body = {"Offers": [OFFER]} if status == 200 else {"message": "denied"}
    charge = str(lookup_charge) if lookup_charge is not None else None
    raw = (status, 0, headers, json.dumps(body).encode(), (3, None, snapshot, None, charge))
    current = (200, 0, {"x-ms-request-charge": "1", "etag": "current"}, json.dumps(OFFER).encode(), (1, None))
    case.backend._send_raw = Mock(side_effect=[raw, current])
    case.backend._send_raw_async = AsyncMock(side_effect=[raw, current])
    if status == 200:
        lookup_charge = None if lookup_charge is None else lookup_charge + 1
        result = case.call(case.container.get_throughput())
        reported = result.get_response_headers()
        details = result.diagnostics
    else:
        with pytest.raises(exceptions.CosmosHttpResponseError) as caught:
            case.call(case.container.get_throughput())
        reported = caught.value.headers
        details = caught.value.diagnostics
    assert reported["etag"] == ("current" if status == 200 else "page-3")
    total = reported.get("x-ms-request-charge")
    assert (None if total is None else float(total)) == lookup_charge
    assert headers["x-ms-request-charge"] == "3"
    assert json.loads(str(details))["summary"]["ru"] == lookup_charge
    record, = caplog.records
    if status == 200:
        assert record.levelno == logging.INFO
        assert not hasattr(record, "ru")
    else:
        assert record.levelno == logging.WARNING
        assert record.ru == lookup_charge


@pytest.mark.parametrize("asynchronous", [False, True])
@pytest.mark.parametrize("replace", [False, True])
def test_throughput_combines_header_only_metadata_with_all_offer_pages(asynchronous, replace):
    case = ResourceCase(asynchronous)
    case.reply(CONTAINER, headers={"x-ms-request-charge": "2"})
    case.reply({"Offers": [OFFER]}, headers={"x-ms-request-charge": "3"})
    case.replies[-1] = (*case.replies[-1][:4], (3, None, _snapshot(3), None, "6"))
    if replace:
        case.reply(OFFER, headers={"x-ms-request-charge": "4"})
        poller = case.call(case.container.begin_replace_throughput(800))
        result = case.call(poller.result())
    else:
        case.reply(OFFER, headers={"x-ms-request-charge": "1"})
        result = case.call(case.container.get_throughput())
    assert json.loads(str(result.diagnostics))["summary"]["ru"] == (12 if replace else 9)
    assert result.get_response_headers()["x-ms-request-charge"] == ("12" if replace else "9")


@pytest.mark.parametrize("asynchronous", [False, True])
def test_throughput_timeout_includes_completed_pages(asynchronous):
    case = ResourceCase(asynchronous)
    case.connection._container_properties_cache[case.container.container_link] = CONTAINER
    binding, _ = case.backend._acquire.return_value
    error = TimeoutError("Offer read timed out")
    error._cosmos_offer_metrics = ("2", 1)
    error._cosmos_request_count = 1
    lookup = binding.get_throughput_async if asynchronous else binding.get_throughput
    lookup.side_effect = error
    with pytest.raises(exceptions.CosmosClientTimeoutError) as caught:
        case.call(case.container.get_throughput(timeout=5))
    assert json.loads(str(caught.value.diagnostics))["summary"]["ru"] == 2


@pytest.mark.parametrize("asynchronous", [False, True])
@pytest.mark.parametrize("enabled", [False, True])
def test_failed_read_uses_client_logging_without_changing_diagnostics(caplog, asynchronous, enabled):
    logger = logging.getLogger("orders.read")
    caplog.set_level(logging.WARNING if enabled else logging.ERROR, logger=logger.name)
    seen = []
    client_type = AsyncClient if asynchronous else CosmosClient
    client = client_type.from_connection_string(
        "AccountEndpoint=https://localhost:8081/;AccountKey=a2V5;", logger=logger, diagnostics_handler=seen.append,
    )
    backend = client.client_connection.item_client
    backend._send_raw = Mock(return_value=_ERROR)
    backend._send_raw_async = AsyncMock(return_value=_ERROR)
    container = client.get_database_client("db").get_container_client("orders")
    try:
        with pytest.raises(exceptions.CosmosResourceNotFoundError) as caught:
            result = container.read_item("private-item", "private-key")
            if asynchronous:
                asyncio.run(result)
        details = caught.value.diagnostics
        assert len(seen) == 1 and seen[0] is details
        assert (details.status_code, details.activity_id, details.request_count) == (404, _ACTIVITY, 2)
        assert dict(caught.value.headers) == _HEADERS
    finally:
        if asynchronous:
            asyncio.run(client.close())
        else:
            client.close()
    records = [record for record in caplog.records if record.name == logger.name]
    assert len(records) == int(enabled)
    assert all(record.status_code == 404 and record.request_count == 2 and record.levelno == logging.WARNING
               for record in records)
    for record in records:
        assert record.activity_id == _ACTIVITY and record.duration_ms >= 0
        assert record.getMessage() == (
            f"Cosmos read_item failed (status=404, activity_id={_ACTIVITY}, duration_ms={record.duration_ms}, requests=2)"
        )
    assert "private-" not in caplog.text


def test_root_warning_receives_summary_and_child_level_only_mutes_summaries(caplog):
    caplog.set_level(logging.WARNING)
    with CosmosClient("https://localhost:8081", "a2V5") as client:
        client.client_connection.item_client._send_raw = Mock(return_value=_ERROR)
        container = client.get_database_client("db").get_container_client("orders")
        with pytest.raises(exceptions.CosmosResourceNotFoundError):
            container.read_item("item", "key")
        caplog.set_level(logging.ERROR, logger="azure.cosmos.diagnostics")
        caplog.set_level(logging.WARNING)
        with pytest.raises(exceptions.CosmosResourceNotFoundError):
            container.read_item("item", "key")
        logging.getLogger("azure.cosmos.container").warning("unrelated")
    assert [record.name for record in caplog.records] == ["azure.cosmos.diagnostics", "azure.cosmos.container"]


def test_no_logging_configuration_does_not_use_last_resort_handler(monkeypatch, capsys):
    for name in ("azure.cosmos.diagnostics", "azure.cosmos", "azure", ""):
        monkeypatch.setattr(logging.getLogger(name), "handlers", [])
    with CosmosClient("https://localhost:8081", "a2V5") as client:
        client.client_connection.item_client._send_raw = Mock(return_value=_ERROR)
        with pytest.raises(exceptions.CosmosResourceNotFoundError):
            client.get_database_client("db").get_container_client("orders").read_item("item", "key")
    assert capsys.readouterr() == ("", "")


@pytest.mark.parametrize("client_type", [CosmosClient, AsyncClient])
@pytest.mark.parametrize("handler", [False, AsyncMock()])
def test_handler_must_be_synchronous(client_type, handler):
    with pytest.raises(TypeError, match="diagnostics_handler must be a synchronous callable"):
        client_type("https://localhost:8081", "a2V5", diagnostics_handler=handler)


def test_handler_can_use_client_without_reentry_or_inflating_duration(monkeypatch):
    seen = []
    clock = Mock(return_value=0.0)
    monkeypatch.setattr(diagnostics, "monotonic", clock)

    def handle(details):
        seen.append(details)
        clock.return_value += 1
        if len(seen) <= 2:
            container.read_item("nested", "key")

    with CosmosClient("https://localhost:8081", "a2V5", diagnostics_handler=handle) as client:
        backend = client.client_connection.item_client
        backend._send_raw = Mock(return_value=_SUCCESS)
        container = client.get_database_client("db").get_container_client("orders")
        results = [container.read_item("item", "key") for _ in range(2)]
    assert backend._send_raw.call_count == 4
    assert seen == [result.diagnostics for result in results]
    assert [details.duration_ms for details in seen] == [0, 0]


def test_logger_can_use_client_without_logging_nested_failures_again():
    records = []

    class Sink(logging.Handler):
        def emit(self, record):
            records.append(record)
            if len(records) < 4:
                with pytest.raises(exceptions.CosmosResourceNotFoundError):
                    container.read_item("nested", "key")

    logger = logging.Logger("custom", logging.WARNING)
    logger.addHandler(Sink())
    with CosmosClient("https://localhost:8081", "a2V5", logger=logger) as client:
        backend = client.client_connection.item_client
        backend._send_raw = Mock(return_value=_ERROR)
        container = client.get_database_client("db").get_container_client("orders")
        for _ in range(2):
            with pytest.raises(exceptions.CosmosResourceNotFoundError):
                container.read_item("outer", "key")
    assert len(records) == 2 and backend._send_raw.call_count == 4


@pytest.mark.asyncio
async def test_handler_scheduled_reads_keep_diagnostics_without_a_feedback_loop():
    seen = []
    tasks = []

    def handle(details):
        seen.append(details)
        if len(tasks) < 4:
            tasks.append(asyncio.create_task(container.read_item("background", "key")))

    async with AsyncClient("https://localhost:8081", "a2V5", diagnostics_handler=handle) as client:
        client.client_connection.item_client._send_raw_async = AsyncMock(return_value=_SUCCESS)
        container = client.get_database_client("db").get_container_client("orders")
        first = await container.read_item("first", "key")
        background = [await task for task in tasks]
        assert len(background) == 1 and background[0].diagnostics.status_code == 200
        assert background[0].diagnostics is not first.diagnostics
        second = await asyncio.create_task(container.read_item("second", "key"))
        await asyncio.gather(*tasks)
    assert len(tasks) == 2 and seen == [first.diagnostics, second.diagnostics]


@pytest.mark.asyncio
async def test_logger_scheduled_failure_does_not_write_to_same_logger_again():
    tasks = []
    seen = []

    class Sink(logging.Handler):
        def emit(self, record):
            if len(tasks) < 4:
                tasks.append(asyncio.create_task(container.read_item("nested", "key")))

    logger = logging.Logger("custom", logging.WARNING)
    logger.addHandler(Sink())
    async with AsyncClient("https://localhost:8081", "a2V5", logger=logger, diagnostics_handler=seen.append) as client:
        client.client_connection.item_client._send_raw_async = AsyncMock(return_value=_ERROR)
        container = client.get_database_client("db").get_container_client("orders")
        with pytest.raises(exceptions.CosmosResourceNotFoundError):
            await container.read_item("outer", "key")
        for task in tasks:
            with pytest.raises(exceptions.CosmosResourceNotFoundError):
                await task
    assert len(tasks) == 1 and [details.status_code for details in seen] == [404, 404]


def test_shared_client_does_not_suppress_concurrent_handlers():
    barrier = Barrier(2, timeout=5)
    seen = []

    def handle(details):
        barrier.wait()
        seen.append(details)

    with CosmosClient("https://localhost:8081", "a2V5", diagnostics_handler=handle) as client:
        client.client_connection.item_client._send_raw = Mock(return_value=_SUCCESS)
        container = client.get_database_client("db").get_container_client("orders")
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(container.read_item, ["a", "b"], ["key", "key"]))
    assert {id(details) for details in seen} == {id(result.diagnostics) for result in results}


def test_handler_failure_preserves_success_and_original_exception():
    handler = Mock(side_effect=RuntimeError("private-customer-data"))
    with CosmosClient("https://localhost:8081", "a2V5", diagnostics_handler=handler) as client:
        backend = client.client_connection.item_client
        backend._send_raw = Mock(side_effect=[_SUCCESS, _ERROR])
        container = client.get_database_client("db").get_container_client("orders")
        with pytest.warns(RuntimeWarning, match="diagnostics_handler") as caught:
            line = sys._getframe().f_lineno + 1
            result = container.read_item("item", "key")
        assert (caught[0].filename, caught[0].lineno) == (__file__, line)
        assert "private" not in str(caught[0].message)
        assert handler.call_args.args[0] is result.diagnostics
        with warnings.catch_warnings():
            warnings.simplefilter("error")
            with pytest.raises(exceptions.CosmosResourceNotFoundError) as failure:
                container.read_item("missing", "key")
        assert handler.call_args.args[0] is failure.value.diagnostics


@pytest.mark.asyncio
@pytest.mark.parametrize("aio", [False, True])
async def test_handler_warning_points_to_page_fetch(aio):
    case = ResourceCase(aio)
    case.connection._diagnostic_logging = diagnostics.DiagnosticLogging(None, Mock(side_effect=RuntimeError()))
    case.reply({"Databases": [DATABASE]})
    pages = case.client.list_databases().by_page()
    with pytest.warns(RuntimeWarning, match="diagnostics_handler") as caught:
        line = sys._getframe().f_lineno + 1
        page = await pages.__anext__() if aio else next(pages)
    assert page is not None
    assert (caught[0].filename, caught[0].lineno) == (__file__, line)


@pytest.mark.parametrize("signal", [KeyboardInterrupt, SystemExit, asyncio.CancelledError])
def test_handler_control_flow_is_not_swallowed(signal):
    saved = []

    def handler(details):
        saved.append((details, str(details)))
        raise signal

    with CosmosClient("https://localhost:8081", "a2V5", diagnostics_handler=handler) as client:
        client.client_connection.item_client._send_raw = Mock(return_value=_SUCCESS)
        with pytest.raises(signal):
            client.get_database_client("db").get_container_client("orders").read_item("item", "key")
    (details, original), = saved
    assert json.loads(original)["summary"]["outcome"] == "success"
    assert str(details) == original


@pytest.mark.parametrize("asynchronous", [False, True])
def test_query_handler_skips_local_bad_request(monkeypatch, asynchronous):
    ctx = scripted_feed(asynchronous, monkeypatch)
    seen = []
    ctx.connection._diagnostic_logging = diagnostics.DiagnosticLogging(None, seen.append)
    with pytest.raises(ValueError, match="partition_key"):
        ctx.proxy.query_items("SELECT * FROM c", partition_key=[])
    assert not ctx.calls and not seen

    ctx.status = 400
    with pytest.raises(exceptions.CosmosHttpResponseError) as caught:
        ctx.collect(ctx.proxy.query_items("SELECT * FROM c"))
    assert caught.value.status_code == 400
    assert len(ctx.calls) == 1 and seen == [caught.value.diagnostics]


@pytest.mark.parametrize("asynchronous", [False, True])
def test_query_handler_receives_timeout_before_first_request(monkeypatch, asynchronous):
    ctx = scripted_feed(asynchronous, monkeypatch)
    seen = []
    ctx.connection._diagnostic_logging = diagnostics.DiagnosticLogging(None, seen.append)
    ctx.init_delay = 2
    with pytest.raises(exceptions.CosmosClientTimeoutError) as caught:
        ctx.collect(ctx.proxy.query_items("SELECT * FROM c", timeout=1))
    assert not ctx.calls
    assert seen == [caught.value.diagnostics]


def test_handler_skips_bad_arguments():
    seen = []
    with CosmosClient("https://localhost:8081", "a2V5", diagnostics_handler=seen.append) as client:
        container = client.get_database_client("db").get_container_client("orders")
        backend = client.client_connection.item_client
        backend._send_raw = Mock()
        with pytest.raises(ValueError):
            container.read_item("item", "key", timeout=-1)
        backend._send_raw.assert_not_called()
        assert not seen


def test_fast_result_keeps_diagnostics_outside_customer_data_and_headers(caplog):
    caplog.set_level(logging.INFO)
    with CosmosClient("https://localhost:8081", "a2V5") as client:
        client.client_connection.item_client._send_raw = Mock(return_value=_SUCCESS)
        container = client.get_database_client("db").get_container_client("orders")
        result = container.read_item("private-item", "private-key")
        assert result == {"id": "private-item", "diagnostics": "customer-value"}
        assert dict(result.get_response_headers()) == _HEADERS
        assert result.diagnostics.request_count == 2
        with pytest.raises(FrozenInstanceError):
            result.diagnostics.request_count = 3
        assert not caplog.records


@pytest.mark.asyncio
@pytest.mark.parametrize("client_type", [CosmosClient, AsyncClient])
async def test_elapsed_time_alone_never_triggers_logging(client_type, monkeypatch, caplog):
    client = client_type.from_connection_string(
        "AccountEndpoint=https://localhost:8081/;AccountKey=a2V5;",
    )
    try:
        caplog.set_level(logging.INFO, logger="azure.cosmos")
        for operation in ("read_item", "query_items", "read_items", "execute_item_batch", "create_container",
                          "read_database"):
            times = iter((0.0, 10.0))
            monkeypatch.setattr(diagnostics, "monotonic", lambda: next(times, 10.0))
            with diagnostics.operation_logging(client, operation) as summary:
                diagnostics.record_response(200, 0, _HEADERS, 1, _snapshot())
                summary.finish(None)
        assert not caplog.records
    finally:
        if client_type is AsyncClient:
            await client.close()
        else:
            client.close()


def test_timeout_evidence_does_not_depend_on_elapsed_time(monkeypatch, caplog):
    evidence = []
    for elapsed in (0.9, 1.1):
        with CosmosClient("https://localhost:8081", "a2V5") as client:
            snapshot = _snapshot()
            snapshot.host_metrics.return_value = ([10.0], 2048, 4, False)
            times = iter((0.0, elapsed))
            monkeypatch.setattr(diagnostics, "monotonic", lambda: next(times, 1.1))

            def timeout(*args, **kwargs):
                diagnostics.record_transport_failure(1, snapshot)
                raise TimeoutError()

            client.client_connection.item_client._send_raw = timeout
            with pytest.raises(TimeoutError) as caught:
                client.get_database_client("db").get_container_client("orders").read_item("1", "a")
            record = caplog.records[-1]
            assert record.reason == "timeout" and record.levelno == logging.WARNING
            report = json.loads(str(caught.value.diagnostics))
            assert "sdk_stack" not in report and report["host"]["cpu_percent_oldest_first"] == [10.0]
            snapshot.host_metrics.assert_called_once()
            evidence.append((report["host"]["memory_available_mb"], report["attempts"], report["summary"]["outcome"]))
    assert len(caplog.records) == 2 and evidence[0] == evidence[1]


@pytest.mark.asyncio
@pytest.mark.parametrize("aio", [False, True])
async def test_full_report_is_identical_across_logging_modes(monkeypatch, aio):
    # Replay identical service and driver timings, activity IDs and operation identity.
    monkeypatch.setattr(diagnostics, "time", lambda: 1700000000.0)
    monkeypatch.setattr(diagnostics, "uuid4", lambda: Mock(hex="a" * 32))
    headers = {**_HEADERS, "x-ms-request-charge": "1.0", "x-ms-request-duration-ms": "1.25"}
    raw = (200, 0, headers, b'{"id":"1"}', (2, None, _snapshot(2, throttle=0)))
    reports = {}
    for mode in ("off", "no_handler", "handler"):
        logger = logging.Logger("parity", logging.ERROR if mode == "off" else logging.INFO)
        if mode != "no_handler":
            logger.addHandler(logging.StreamHandler())
        client = (AsyncClient if aio else CosmosClient)(
            "https://localhost:8081", "a2V5", logger=logger,
        )
        try:
            backend = client.client_connection.item_client
            backend._send_raw = Mock(return_value=raw)
            backend._send_raw_async = AsyncMock(return_value=raw)
            clock = iter((0.0, 1.1))
            monkeypatch.setattr(diagnostics, "monotonic", lambda: next(clock, 1.1))
            container = client.get_database_client("db").get_container_client("orders")
            result = container.read_item("1", "a")
            if aio:
                result = await result
            text = str(result.diagnostics)
            reports[mode] = json.loads(text)
            assert text == json.dumps(reports[mode], separators=(",", ":"))
            assert "client_settings" not in reports[mode]
        finally:
            if aio:
                await client.close()
            else:
                client.close()
    parsed = reports["off"]
    assert all(report == parsed for report in reports.values())
    attempt = parsed["attempts"][-1]
    assert parsed["summary"]["ru"] == attempt["ru"] == 1 and attempt["duration_ms"] == 1
    assert parsed["summary"]["duration_ms"] == 1100 and parsed["timing"]["server_duration_ms"] == 1.25


def test_slow_read_keeps_driver_and_attempt_times_separate(monkeypatch, caplog):
    times = iter([0.0, 1.8])
    monkeypatch.setattr(diagnostics, "monotonic", lambda: next(times, 1.8))
    snapshot = _snapshot()
    snapshot.facts.return_value = (*snapshot.facts.return_value[:-1], 40.126789)
    snapshot.host_metrics.return_value = ([12.5, 95.0], 4096, 4, True)
    with CosmosClient("https://localhost:8081", "a2V5") as client:
        client.client_connection.item_client._send_raw = Mock(return_value=(*_SUCCESS[:4], (1, None, snapshot)))
        result = client.get_database_client("db").get_container_client("orders").read_item("item", "key")
    assert not caplog.records
    snapshot.attempts.assert_not_called()
    report = json.loads(str(result.diagnostics))
    assert report["summary"]["duration_ms"] == 1800 and report["timing"]["driver_wall_ms"] == 40.13
    assert report["timing"]["observed_attempt_window_ms"] == 1 and report["summary"]["reason"] == "success"
    assert report["summary"]["final_response_received"] and "evidence_incomplete" not in report["summary"]
    assert "evidence" not in report and "attempts_omitted" not in report["routing"]
    assert report["attempts"][0]["request_sent"] == "sent" and report["attempts"][0]["response_received"] is True
    assert report["attempts"][0]["sub_status"] == 0
    snapshot.host_metrics.assert_called_once()
    assert report["host"]["cpu_percent_oldest_first"] == [12.5, 95.0]
    assert report["host"]["metrics_read_unix_ms"] is not None


def test_success_reuses_recent_host_reading_without_changing_previous_reports(monkeypatch):
    now = 0.0
    monkeypatch.setattr(diagnostics, "monotonic", lambda: now)
    snapshot = _snapshot()
    snapshot.host_metrics.side_effect = [([10.0], 4096, 4, False), ([80.0], 2048, 4, True)]
    with CosmosClient("https://localhost:8081", "a2V5") as client:
        client.client_connection.item_client._send_raw = Mock(return_value=(*_SUCCESS[:4], (1, None, snapshot)))
        container = client.get_database_client("db").get_container_client("orders")
        first = container.read_item("item", "key").diagnostics
        now = 4.9
        second = container.read_item("item", "key").diagnostics
        snapshot.host_metrics.assert_called_once()
        now = 5.0
        third = container.read_item("item", "key").diagnostics
    assert snapshot.host_metrics.call_count == 2
    original = json.loads(str(first))["host"]
    assert original["cpu_percent_oldest_first"] == [10.0]
    assert json.loads(str(second))["host"] == original
    assert json.loads(str(third))["host"]["cpu_percent_oldest_first"] == [80.0]


def test_host_lookup_failure_does_not_hide_attempts(monkeypatch, caplog):
    monkeypatch.setattr(diagnostics, "monotonic", lambda: 1.0)
    snapshot = _snapshot()
    snapshot.host_metrics.side_effect = RuntimeError("private-host-details")
    with CosmosClient("https://localhost:8081", "a2V5") as client:
        with diagnostics.operation_logging(client, "read_item") as summary:
            diagnostics.record_response(200, 0, {}, 1, snapshot)
            summary.finish(None)
        snapshot.host_metrics.assert_called_once()
        for _ in range(20):
            with pytest.raises(TimeoutError) as caught:
                with diagnostics.operation_logging(client, "read_item"):
                    diagnostics.record_transport_failure(1, snapshot)
                    raise TimeoutError()
            report = json.loads(str(caught.value.diagnostics))
            assert report["timing"]["driver_wall_ms"] == 40
            assert report["attempts"][0]["request_sent"] == "sent"
            assert report["host"]["cpu_percent_oldest_first"] is None and report["host"]["memory_available_mb"] is None
        assert len(caplog.records) == 20
        assert snapshot.host_metrics.call_count == 21
        assert "private-host-details" not in caplog.text


@pytest.mark.parametrize("error", [asyncio.CancelledError, KeyboardInterrupt])
def test_cancellation_is_logged_once_and_propagated(error, caplog):
    caplog.set_level(logging.INFO, logger="azure.cosmos")
    cancelled = error("private-reason")
    with CosmosClient("https://localhost:8081", "a2V5") as client:
        client.client_connection.item_client._send_raw = Mock(side_effect=cancelled)
        with pytest.raises(error) as caught:
            client.get_database_client("db").get_container_client("orders").read_item("item", "key")
    assert caught.value is cancelled
    record, = caplog.records
    report = json.loads(str(cancelled.diagnostics))
    assert record.levelno == logging.INFO and record.reason == "cancelled"
    assert report["summary"]["final_response_received"] is False and record.status_code is None
    assert "private-reason" not in record.getMessage()


@pytest.mark.parametrize("handler_level", [logging.INFO, logging.WARNING, logging.ERROR])
@pytest.mark.parametrize("propagate", [True, False])
def test_log_levels_and_propagation_never_render_reports(monkeypatch, handler_level, propagate):
    monkeypatch.setattr(diagnostics, "monotonic", lambda: 1.0)
    records = []

    class Capture(logging.Handler):
        def emit(self, record):
            records.append(record)

    logger = logging.Logger("orders", logging.DEBUG)
    logger.parent = logging.Logger("parent", logging.INFO)
    logger.propagate = propagate
    logger.parent.addHandler(Capture(handler_level))
    if not propagate:
        logger.addHandler(Capture(logging.ERROR))
    with CosmosClient("https://localhost:8081", "a2V5", logger=logger) as client:
        backend = client.client_connection.item_client
        backend._send_raw = Mock(return_value=_ERROR)
        container = client.get_database_client("db").get_container_client("orders")
        render = Mock(wraps=diagnostics._format_report)
        monkeypatch.setattr(diagnostics, "_format_report", render)
        for _ in range(12):
            with pytest.raises(exceptions.CosmosResourceNotFoundError):
                container.read_item("item", "key")
        visible = propagate and handler_level <= logging.WARNING
        assert len(records) == (12 if visible else 0)
        backend._send_raw = Mock(side_effect=TimeoutError())
        for _ in range(3):
            with pytest.raises(TimeoutError):
                container.read_item("item", "key")
    assert len(records) == (15 if visible else 0)
    assert all(record.levelno == logging.WARNING for record in records)
    if visible:
        assert [record.reason for record in records[-3:]] == ["timeout"] * 3
        assert "timed out" in records[-1].getMessage()
    render.assert_not_called()


@pytest.mark.parametrize("status", [304, 404, 409, 412])
@pytest.mark.parametrize("recovered", [False, True])
def test_all_raised_statuses_sample_host_and_log_warning(status, recovered, caplog):
    snapshot = _snapshot(2, throttle=0) if recovered else _snapshot()
    caplog.set_level(logging.INFO, logger="azure.cosmos")
    with CosmosClient("https://localhost:8081", "a2V5") as client:
        with pytest.raises(exceptions.CosmosHttpResponseError) as caught:
            with diagnostics.operation_logging(client, "read_item"):
                diagnostics.record_response(status, 0, {"x-ms-activity-id": "private-id"}, 2 if recovered else 1, snapshot)
                raise exceptions.CosmosHttpResponseError(status_code=status)
    assert json.loads(str(caught.value.diagnostics))["summary"]["status"] == status
    snapshot.host_metrics.assert_called_once()
    record, = caplog.records
    assert record.levelno == logging.WARNING and record.activity_id is None
    assert "activity_id=unavailable" in record.getMessage() and "private-id" not in caplog.text


def test_timeout_survives_throttling_storm(monkeypatch, caplog):
    monkeypatch.setattr(diagnostics, "monotonic", lambda: 1.0)
    seen = []
    with CosmosClient("https://localhost:8081", "a2V5", diagnostics_handler=seen.append) as client:
        container = client.get_database_client("db").get_container_client("orders")
        backend = client.client_connection.item_client
        backend._send_raw = Mock(return_value=(429, 0, {}, b"{}", (1, None)))
        for _ in range(125):
            with pytest.raises(exceptions.CosmosHttpResponseError):
                container.read_item("1", "a")
        assert len(caplog.records) == 100 and len(seen) == 125
        assert json.loads(str(seen[-1]))["summary"]["status"] == 429
        backend._send_raw = Mock(side_effect=ServiceRequestError("network failure"))
        with pytest.raises(ServiceRequestError):
            container.read_item("1", "a")
        assert caplog.records[-1].suppressed == 25
        with pytest.raises(ServiceRequestError):
            container.read_item("1", "a")
        backend._send_raw = Mock(side_effect=exceptions.CosmosClientTimeoutError())
        with pytest.raises(exceptions.CosmosClientTimeoutError) as caught:
            container.create_item({"id": "private-item"})
    assert len(caplog.records) == 102 and len(seen) == 128
    assert "suppressed=1" in caplog.records[-1].getMessage()
    assert caplog.records[-2].reason == "transport"
    record = caplog.records[-1]
    report = json.loads(str(caught.value.diagnostics))
    assert record.reason == "timeout" and report["summary"]["outcome"] == "unknown" and record.status_code is None
    assert not report["summary"]["final_response_received"] and report["summary"]["evidence_incomplete"]
    assert report["timing"]["driver_wall_ms"] is None and "private-item" not in record.getMessage()


def test_summary_budget_is_per_client_and_resets_after_a_minute(monkeypatch, caplog):
    now = 0.0
    monkeypatch.setattr(diagnostics, "monotonic", lambda: now)
    monkeypatch.setattr(diagnostics, "_SUMMARIES_PER_MINUTE", 1)
    monkeypatch.setattr(diagnostics, "_DISTINCT_FAILURE_RESERVE", 1)
    with CosmosClient("https://localhost:8081", "a2V5") as client:
        with CosmosClient("https://localhost:8081", "a2V5") as other:
            for owner, status in [(client, 429), (client, 503), (client, 404), (other, 404)]:
                with pytest.raises(exceptions.CosmosHttpResponseError):
                    with diagnostics.operation_logging(owner, "read_item"):
                        raise exceptions.CosmosHttpResponseError(status_code=status)
        assert [r.status_code for r in caplog.records] == [429, 503, 404]
        assert not hasattr(caplog.records[-1], "suppressed")
        now += 60
        with pytest.raises(exceptions.CosmosHttpResponseError):
            with diagnostics.operation_logging(client, "read_item"):
                raise exceptions.CosmosHttpResponseError(status_code=429)
        assert caplog.records[-1].suppressed == 1


def test_failure_log_uses_bounded_facts_without_rendering_attempts(caplog):
    snapshot = _snapshot(2, throttle=0, failover=1)
    snapshot.host_metrics.return_value = ([95.0], 4096, 4, True)
    with CosmosClient("https://localhost:8081", "a2V5") as client:
        with pytest.raises(exceptions.CosmosHttpResponseError):
            with diagnostics.operation_logging(client, "read_item"):
                diagnostics.record_response(503, 1002, _HEADERS, 2, snapshot)
                raise exceptions.CosmosHttpResponseError(status_code=503, sub_status=1002, message="private-error")
    record, = caplog.records
    assert record.sub_status == 1002 and record.ru == 2.5 and record.request_count == 2
    assert record.regions == "West US,East US" and record.cpu_overloaded
    assert record.throttled and record.retried and record.failed_over
    assert "private-" not in caplog.text
    snapshot.attempts.assert_not_called()


@pytest.mark.parametrize("error", [RuntimeError("application"), ServiceRequestError("network")])
def test_customer_exception_diagnostics_are_not_replaced(error):
    original = error.diagnostics = object()
    with CosmosClient("https://localhost:8081", "a2V5") as client:
        with pytest.raises(type(error)) as caught:
            with diagnostics.operation_logging(client, "read_item"):
                raise error
    assert caught.value is error and error.diagnostics is original


def test_handler_does_not_receive_diagnostic_evidence():
    records = []

    class Redact(logging.Handler):
        def emit(self, record):
            records.append(record)

    logger = logging.Logger("redacting", logging.DEBUG)
    logger.addHandler(Redact())
    snapshot = _snapshot(2, throttle=0)
    snapshot.host_metrics.return_value = ([65.0], 1024, 4, False)
    with CosmosClient("https://localhost:8081", "a2V5", logger=logger) as client:
        client.client_connection.item_client._send_raw = Mock(return_value=(*_SUCCESS[:4], (2, None, snapshot)))
        result = client.get_database_client("db").get_container_client("orders").read_item("1", "a")
    record, = records
    assert not {"attempts", "regions_contacted", "host_cpu_percent_oldest_first"}.intersection(vars(record))
    snapshot.attempts.assert_not_called()
    report = json.loads(str(result.diagnostics))
    assert report["attempts"][0]["status"] == 429 and report["routing"]["regions"] == ["West US"]
    assert report["host"]["cpu_percent_oldest_first"] == [65.0]


@pytest.mark.asyncio
async def test_cancellation_logged_in_cancelling_task_before_propagation():
    records = []

    class Capture(logging.Handler):
        def emit(self, record):
            records.append((asyncio.current_task(), record.reason))

    logger = logging.Logger("cancel", logging.INFO)
    logger.addHandler(Capture())
    async with AsyncClient("https://localhost:8081", "a2V5", logger=logger) as client:
        cancelled = asyncio.CancelledError()
        with pytest.raises(asyncio.CancelledError) as caught:
            with diagnostics.operation_logging(client, "read_item"):
                raise cancelled
        assert caught.value is cancelled
        assert records == [(asyncio.current_task(), "cancelled")]


def test_timeout_after_throttling_distinguishes_earlier_replies_from_final_attempt():
    snapshot = _snapshot(4, throttle=0)
    snapshot.facts.return_value += ((True, 1, False, None, 4, 3),)
    snapshot.attempts.return_value = [
        ("West US", "initial" if not i else "operation_retry", 429, 0, i, 1, 0, "gateway", _ACTIVITY, "sent", True)
        for i in range(3)
    ] + [("West US", "operation_retry", 408, 0, 3, 1, 0, "gateway", None, "sent", False)]
    with CosmosClient("https://localhost:8081", "a2V5") as client:
        with pytest.raises(TimeoutError) as caught:
            with diagnostics.operation_logging(client, "read_item"):
                diagnostics.record_transport_failure(4, snapshot)
                raise TimeoutError()
    report = json.loads(str(caught.value.diagnostics))
    assert report["summary"]["final_response_received"] is False and report["routing"]["service_replies"] == 3
    assert report["routing"]["throttled"] is True and report["summary"]["outcome"] == "unknown"


def test_timeout_preserves_known_throttle_without_driver_details(caplog):
    from azure.cosmos._backend.item_client import _timeout_error

    error = _timeout_error(TimeoutError(), {"_cosmos_timeout_throttle_status": (429, 0)})
    with CosmosClient("https://localhost:8081", "a2V5") as client:
        with pytest.raises(exceptions.CosmosClientTimeoutError) as caught:
            with diagnostics.operation_logging(client, "query_items"):
                diagnostics.record_response(200, 0, _HEADERS, 1)
                diagnostics.record_transport_failure(3)
                raise error
    record, = caplog.records
    report = str(caught.value.diagnostics)
    parsed = json.loads(report)
    assert record.reason == "timeout" and parsed["summary"]["outcome"] == "unknown"
    assert record.status_code is None and parsed["summary"]["final_response_received"] is False
    assert parsed["summary"]["last_response_activity_id"] is None and parsed["routing"]["retried"] is None
    assert parsed["summary"]["last_response_status"] == 429 and parsed["routing"]["throttled"] is True
    assert _ACTIVITY not in report


@pytest.mark.parametrize("counts", [(1, None), (None, 2), (1, None, 3)])
def test_missing_request_count_never_becomes_an_exact_total(counts, caplog):
    with CosmosClient("https://localhost:8081", "a2V5") as client:
        with pytest.raises(ServiceRequestError) as caught:
            with diagnostics.operation_logging(client, "read_items"):
                for count in counts[:-1]:
                    diagnostics.record_response(200, 0, _HEADERS, count)
                diagnostics.record_transport_failure(counts[-1])
                raise ServiceRequestError("network failure")
    record, = caplog.records
    assert record.request_count is None and "attempts_omitted" not in json.loads(str(caught.value.diagnostics))["routing"]
    assert caught.value.diagnostics.request_count is None
    assert json.loads(str(caught.value.diagnostics))["routing"]["requests"] is None


def test_transport_failure_keeps_previous_response_separate():
    with CosmosClient("https://localhost:8081", "a2V5") as client:
        with pytest.raises(ServiceRequestError) as caught:
            with diagnostics.operation_logging(client, "query_items"):
                diagnostics.record_response(200, 0, _HEADERS, 1)
                diagnostics.record_transport_failure(1)
                raise ServiceRequestError("network failure")
    summary = json.loads(str(caught.value.diagnostics))["summary"]
    assert summary["final_response_received"] is False and summary["last_response_status"] == 200
    assert summary["last_response_activity_id"] == _ACTIVITY and caught.value.diagnostics.activity_id is None


@pytest.mark.asyncio
async def test_cancelled_async_read_reaches_saved_log(monkeypatch):
    logger = logging.Logger("orders", logging.INFO)
    started = asyncio.Event()

    async def wait_for_response(*args, **kwargs):
        started.set()
        await asyncio.Future()

    with TemporaryFile(mode="w+", encoding="utf-8") as output:
        logger.addHandler(logging.StreamHandler(output))
        async with AsyncClient(
            "https://localhost:8081", "a2V5", logger=logger
        ) as client:
            monkeypatch.setattr(client.client_connection.item_client, "_send_raw_async", wait_for_response)
            container = client.get_database_client("db").get_container_client("orders")
            # Python 3.10 can replace CancelledError when it crosses a task boundary.
            async def read():
                with pytest.raises(asyncio.CancelledError) as caught:
                    await container.read_item("private-item", "private-key")
                return caught.value.diagnostics

            task = asyncio.create_task(read())
            await asyncio.wait_for(started.wait(), timeout=5)
            task.cancel()
            details = await task
        output.seek(0)
        line, = output.read().splitlines()
    assert "cancelled" in line and "evidence_incomplete" not in line
    report = json.loads(str(details))
    assert report["summary"]["reason"] == "cancelled" and report["summary"]["outcome"] == "unknown"
    assert report["summary"]["final_response_received"] is False
    assert report["summary"]["evidence_incomplete"] and "private-" not in line


def test_timeout_after_mixed_send_states_does_not_imply_rollback(caplog):
    snapshot = _snapshot(2)
    snapshot.attempts.return_value = [
        ("West US", "initial", 408, 0, 0, 20, 0, "gateway", None, "sent", None),
        ("East US", "operation_retry", 408, 0, 25, 10, 0, "gateway", None, "not_sent", False),
    ]
    with CosmosClient("https://localhost:8081", "a2V5") as client:
        with pytest.raises(exceptions.CosmosClientTimeoutError) as caught:
            with diagnostics.operation_logging(client, "patch_item"):
                diagnostics.record_transport_failure(2, snapshot)
                raise exceptions.CosmosClientTimeoutError()
    record, = caplog.records
    report = json.loads(str(caught.value.diagnostics))
    assert record.reason == "timeout" and "evidence_incomplete" not in report["summary"]
    assert report["summary"]["outcome"] == "unknown"
    assert [row["request_sent"] for row in report["attempts"]] == ["sent", "not_sent"]
    assert report["timing"]["observed_attempt_window_ms"] == 35


def test_unconfigured_logger_does_not_write_to_stderr(capsys):
    logger = logging.Logger("unconfigured")
    with CosmosClient("https://localhost:8081", "a2V5", logger=logger) as client:
        with pytest.raises(TimeoutError):
            with diagnostics.operation_logging(client, "read_item"):
                raise TimeoutError()
    assert not logger.handlers and not capsys.readouterr().err


@pytest.mark.parametrize("asynchronous", [False, True])
def test_query_measurement_starts_on_fetch_and_groups_empty_pages(monkeypatch, caplog, asynchronous):
    ctx = scripted_feed(asynchronous, monkeypatch)
    seen = []
    ctx.connection._diagnostic_logging = diagnostics.DiagnosticLogging(None, seen.append)
    ctx.diagnostics = (1, "private-driver-text")
    monkeypatch.setattr(diagnostics, "monotonic", ctx.clock.monotonic)
    caplog.set_level(logging.INFO, logger="azure.cosmos")
    pager = ctx.proxy.query_items("SELECT * FROM c", max_item_count=5)
    pages = pager.by_page()
    ctx.clock.now += 10
    assert pager.diagnostics is None and not seen
    ctx.next_page(pages)
    first = pager.diagnostics
    assert first.duration_ms == 0 and first.request_count == 1
    assert not caplog.records
    ctx.delay = 1.5
    ctx.next_page(pages)
    assert pager.diagnostics.duration_ms == 3000 and pager.diagnostics.request_count == 2
    assert first.request_count == 1
    text = str(pager.diagnostics)
    report = json.loads(text)
    assert report["summary"]["operation_name"] == "query_items" and report["summary"]["duration_ms"] == 3000
    assert report["request_overrides"] == {"max_item_count": 5}
    assert report["summary"]["reason"] == "success" and report["timing"]["driver_wall_ms"] is None
    assert "private-" not in text
    last = pager.diagnostics
    ctx.diagnostics = None
    with pytest.raises((StopIteration, StopAsyncIteration)):
        ctx.next_page(pages)
    assert pager.diagnostics is last
    assert seen == [first, last]
    assert not caplog.records


@pytest.mark.parametrize("asynchronous", [False, True])
@pytest.mark.parametrize("has_rows", [False, True])
@pytest.mark.parametrize("feed", ["query_items", "list_databases"])
def test_terminal_empty_fetch_keeps_headers_and_diagnostics_together(monkeypatch, asynchronous, has_rows, feed):
    seen = []
    if feed == "list_databases":
        ctx = ResourceCase(asynchronous)
        if has_rows:
            ctx.reply({"Databases": [DATABASE]}, headers={"x-ms-continuation": "next"})
        ctx.reply({"Databases": []}, headers={"x-ms-request-charge": "2", "x-ms-activity-id": _ACTIVITY})
        next_page = ctx.page
        ctx.connection._diagnostic_logging = diagnostics.DiagnosticLogging(None, seen.append)
        pager = ctx.client.list_databases()
    else:
        ctx = scripted_feed(asynchronous, monkeypatch)
        ctx.pages = [[{"id": "a"}], []] if has_rows else [[]]
        ctx.pages.append(None)
        next_page = ctx.next_page
        ctx.connection._diagnostic_logging = diagnostics.DiagnosticLogging(None, seen.append)
        pager = ctx.proxy.query_items("SELECT * FROM c")
    pages = pager.by_page()
    if has_rows:
        assert next_page(pages)
    for _ in range(2):
        with pytest.raises((StopIteration, StopAsyncIteration)):
            next_page(pages)
    assert len(seen) == 1 + int(has_rows)
    assert pager.diagnostics is seen[-1]
    headers = pager.get_response_headers()
    assert pager.diagnostics.activity_id == headers.get("x-ms-activity-id")
    assert float(headers["x-ms-request-charge"]) == 2
    assert json.loads(str(seen[-1]))["summary"]["ru"] == 2


@pytest.mark.parametrize("asynchronous", [False, True])
@pytest.mark.parametrize("driver_details,expected", [
    ((0, None), False), ((1, None), True), ((0, None, None, True), True),
])
def test_zero_charge_query_page_response_evidence(monkeypatch, asynchronous, driver_details, expected):
    ctx = scripted_feed(asynchronous, monkeypatch)
    ctx.pages = [[{"id": "a"}], [{"id": "b"}], None]
    pager = ctx.proxy.query_items("SELECT * FROM c")
    pages = pager.by_page()
    assert ctx.next_page(pages) == [{"id": "a"}]
    ctx.charge = "0"
    ctx.diagnostics = driver_details
    assert ctx.next_page(pages) == [{"id": "b"}]
    assert pager.diagnostics.request_count == driver_details[0]
    summary = json.loads(str(pager.diagnostics))["summary"]
    assert summary["ru"] == 0
    assert summary["final_response_received"] is expected


@pytest.mark.parametrize("asynchronous", [False, True])
def test_empty_second_iteration_does_not_reuse_first_iteration_diagnostics(monkeypatch, asynchronous):
    ctx = scripted_feed(asynchronous, monkeypatch)
    seen = []
    ctx.connection._diagnostic_logging = diagnostics.DiagnosticLogging(None, seen.append)
    pager = ctx.proxy.query_items("SELECT * FROM c")
    ctx.pages = [[{"id": "a"}], None]
    first = pager.by_page()
    assert ctx.next_page(first)
    with pytest.raises((StopIteration, StopAsyncIteration)):
        ctx.next_page(first)
    assert pager.diagnostics is seen[0]
    ctx.pages = [[], [], None]
    with pytest.raises((StopIteration, StopAsyncIteration)):
        ctx.next_page(pager.by_page())
    assert len(seen) == 2 and pager.diagnostics is seen[1]
    assert pager.diagnostics.request_charge == json.loads(str(pager.diagnostics))["summary"]["ru"] == 4
    assert float(pager.get_response_headers()["x-ms-request-charge"]) == 4


@pytest.mark.parametrize("asynchronous", [False, True])
def test_failed_query_page_has_its_own_summary(monkeypatch, caplog, asynchronous):
    ctx = scripted_feed(asynchronous, monkeypatch)
    seen = []
    ctx.connection._diagnostic_logging = diagnostics.DiagnosticLogging(None, seen.append)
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
    assert seen == [first, caught.value.diagnostics]
    record, = caplog.records
    assert record.status_code == 503 and record.levelno == logging.WARNING


def test_batch_reports_failing_operation_not_envelope(caplog):
    caplog.set_level(logging.INFO, logger="azure.cosmos")
    with CosmosClient("https://localhost:8081", "a2V5") as client:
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
        with pytest.warns(RuntimeWarning, match="diagnostic logger") as caught, pytest.raises(
            exceptions.CosmosResourceNotFoundError
        ):
            line = sys._getframe().f_lineno + 1
            container.read_item("item", "key")
        assert (caught[0].filename, caught[0].lineno) == (__file__, line)


def test_logging_does_not_suppress_exceptions_or_their_diagnostics(caplog):
    caplog.set_level(logging.INFO, logger="azure.cosmos")
    with CosmosClient("https://localhost:8081", "a2V5") as client:
        client.client_connection.item_client._send_raw = Mock(return_value=_ERROR)
        container = client.get_database_client("db").get_container_client("orders")
        for _ in range(12):
            with pytest.raises(exceptions.CosmosResourceNotFoundError) as caught:
                container.read_item("item", "key")
            assert caught.value.diagnostics.request_count == 2
        assert len(caplog.records) == 12
        client.client_connection.item_client._send_raw = Mock(return_value=(503, 20310, {}, b"{}", (3, None)))
        with pytest.raises(exceptions.CosmosHttpResponseError):
            container.read_item("item", "key")
        assert caplog.records[-1].levelno == logging.WARNING
        client.client_connection.item_client._send_raw = Mock(return_value=_ERROR)
        with pytest.raises(exceptions.CosmosResourceNotFoundError):
            container.read_item("item", "key")
        assert len(caplog.records) == 14


def test_fast_failover_preserves_middle_throttle_and_marks_missing_detail(caplog):
    caplog.set_level(logging.INFO, logger="azure.cosmos")
    with CosmosClient("https://localhost:8081", "a2V5") as client:
        container = client.get_database_client("db").get_container_client("orders")
        snapshot = _snapshot(20, throttle=9, failover=10)
        client.client_connection.item_client._send_raw = Mock(
            return_value=(*_SUCCESS[:4], (25, "private-driver-text", snapshot))
        )
        result = container.read_item("private-item", "private-key")
        assert result.diagnostics.request_count == 25
        assert not hasattr(result.diagnostics, "attempts")
    record, = caplog.records
    report = json.loads(str(result.diagnostics))
    assert record.levelno == logging.INFO and report["summary"]["ru"] == 2.5
    assert "succeeded after a region switch" in record.getMessage()
    assert record.duration_ms == result.diagnostics.duration_ms and record.activity_id == _ACTIVITY
    assert report["routing"]["attempts_omitted"] == 9 and report["summary"]["evidence_incomplete"]
    assert len(report["attempts"]) == 16
    assert report["routing"]["throttled"] and report["routing"]["failed_over"]
    throttle, = (row for row in report["attempts"] if row["status"] == 429)
    assert throttle["sub_status"] == 0 and throttle["start_offset_ms"] == 9 and throttle["duration_ms"] is None
    assert any(row["kind"] == "region_failover" for row in report["attempts"])
    assert report["routing"]["regions"] == ["West US", "East US"]
    assert "private-" not in caplog.text


def test_warning_filter_preserves_recovered_read_evidence(caplog):
    logger = logging.getLogger("orders.errors")
    caplog.set_level(logging.WARNING, logger=logger.name)
    snapshot = _snapshot(2, failover=1)
    with CosmosClient("https://localhost:8081", "a2V5", logger=logger) as client:
        container = client.get_database_client("db").get_container_client("orders")
        backend = client.client_connection.item_client
        backend._send_raw = Mock(return_value=(*_SUCCESS[:4], (2, None, snapshot)))
        result = container.read_item("private-item", "private-key")
        assert any(row["kind"] == "region_failover" for row in json.loads(str(result.diagnostics))["attempts"])
        assert "private-" not in str(result.diagnostics)
        backend._send_raw = Mock(return_value=(429, 0, _HEADERS, b"{}", (2, None)))
        with pytest.raises(exceptions.CosmosHttpResponseError):
            container.read_item("private-item", "private-key")
    record, = caplog.records
    assert record.status_code == 429 and record.levelno == logging.WARNING


def test_warning_filter_keeps_earlier_attempts_when_later_response_fails(caplog):
    logger = logging.getLogger("orders.errors")
    caplog.set_level(logging.WARNING, logger=logger.name)
    first, last = _snapshot(2, throttle=0), _snapshot(3, throttle=0)
    last.facts.return_value = (5, *last.facts.return_value[1:])
    with CosmosClient("https://localhost:8081", "a2V5", logger=logger) as client:
        with pytest.raises(exceptions.CosmosHttpResponseError) as caught:
            with diagnostics.operation_logging(client, "read_items"):
                diagnostics.record_response(200, 0, {}, 2, first)
                first.facts.assert_not_called()
                diagnostics.record_response(503, 0, {}, 1, last)
                raise exceptions.CosmosHttpResponseError(status_code=503, message="unavailable")
    record, = caplog.records
    last.take.assert_called_once_with(first)
    report = json.loads(str(caught.value.diagnostics))
    assert record.status_code == 503 and report["routing"]["throttled"]
    assert record.request_count == len(report["attempts"]) == 3
    assert caught.value.diagnostics.request_charge == report["summary"]["ru"] == 5
    assert "evidence_incomplete" not in report["summary"]


@pytest.mark.parametrize("failure", [RuntimeError, _rust._PanicException])
@pytest.mark.parametrize("step", ["take", "facts", "attempts"])
@pytest.mark.parametrize("status", [200, 503])
def test_optional_diagnostics_cannot_replace_outcome(failure, step, status, monkeypatch, caplog):
    times = iter([0.0, 1.0, 1.0])
    monkeypatch.setattr(diagnostics, "monotonic", lambda: next(times, 1.0))
    caplog.set_level(logging.WARNING, logger="azure.cosmos")
    snapshot = _snapshot()
    getattr(snapshot, step).side_effect = failure("private-diagnostic-error")
    with CosmosClient("https://localhost:8081", "a2V5") as client:
        client.client_connection.item_client._send_raw = Mock(
            return_value=(status, 0, _HEADERS, b'{"id":"order"}', (1, None, snapshot))
        )
        container = client.get_database_client("db").get_container_client("orders")
        if status == 200:
            result = container.read_item("order", "key")
            assert result["id"] == "order" and not caplog.records
            text = str(result.diagnostics)
            assert json.loads(text)["summary"]["evidence_incomplete"] and "private-" not in text
            return
        else:
            with pytest.raises(exceptions.CosmosHttpResponseError) as caught:
                container.read_item("order", "key")
            assert caught.value.status_code == 503
    record, = caplog.records
    assert record.status_code == status and json.loads(str(caught.value.diagnostics))["summary"]["evidence_incomplete"]
    assert "private-" not in record.getMessage()


def test_diagnostics_do_not_swallow_cancellation():
    snapshot = _snapshot()
    snapshot.take.side_effect = asyncio.CancelledError
    with CosmosClient("https://localhost:8081", "a2V5") as client:
        client.client_connection.item_client._send_raw = Mock(return_value=(*_SUCCESS[:4], (1, None, snapshot)))
        container = client.get_database_client("db").get_container_client("orders")
        with pytest.raises(asyncio.CancelledError):
            container.read_item("order", "key")


def test_disabled_logging_keeps_recovery_and_host_evidence(caplog):
    caplog.set_level(logging.ERROR, logger="azure.cosmos.diagnostics")
    snapshot = _snapshot(2, throttle=0)
    snapshot.host_metrics.return_value = ([75.0], 4096, 4, False)
    with CosmosClient("https://localhost:8081", "a2V5", timeout=9) as client:
        client.client_connection.item_client._send_raw = Mock(return_value=(*_SUCCESS[:4], (2, None, snapshot)))
        result = client.get_database_client("db").get_container_client("orders").read_item("order", "key")
    report = str(result.diagnostics)
    parsed = json.loads(report)
    assert parsed["summary"]["reason"] == "recovered_throttle" and parsed["attempts"][0]["status"] == 429
    assert parsed["host"]["cpu_percent_oldest_first"] == [75.0] and parsed["timing"]["timeout_seconds"] == 9
    assert "private-" not in report and not caplog.records


@pytest.mark.parametrize("status", [400, 412])
@pytest.mark.parametrize("local", [False, True])
def test_local_status_is_not_a_service_response(status, local):
    with CosmosClient("https://localhost:8081", "a2V5") as client:
        raw = (status, 0, {} if local else _HEADERS, b"{}", (None, None, None, False) if local else None)
        client.client_connection.item_client._send_raw = Mock(return_value=raw)
        with pytest.raises(exceptions.CosmosHttpResponseError) as caught:
            client.get_database_client("db").get_container_client("orders").read_item("order", "key")
    summary = json.loads(str(caught.value.diagnostics))["summary"]
    assert summary["status"] == status and summary["final_response_received"] is (not local)
    assert summary["reason"] == ("client" if local else "service")


@pytest.mark.asyncio
@pytest.mark.parametrize("aio", [False, True])
async def test_partition_delete_reports_operation_timeout_with_cold_and_warm_cache(aio):
    client = (AsyncClient if aio else CosmosClient)("https://localhost:8081", "a2V5", timeout=30)
    try:
        lookup = (200, 0, _HEADERS, json.dumps(CONTAINER).encode(), (1, None))
        deleted = (204, 0, _HEADERS, b"", (1, None))
        send = (AsyncMock if aio else Mock)(side_effect=[lookup, deleted, deleted])
        backend = client.client_connection.item_client
        if aio:
            backend._send_raw_async = send
        else:
            backend._send_raw = send
        container = client.get_database_client("sales").get_container_client("orders")
        for expected_calls in (2, 3):
            result = container.delete_all_items_by_partition_key(NonePartitionKeyValue, timeout=5)
            if aio:
                result = await result
            assert send.call_count == expected_calls
            assert json.loads(str(result.diagnostics))["timing"]["timeout_seconds"] == 5
        assert send.call_args_list[0].args[2] == send.call_args_list[1].args[2]
    finally:
        if aio:
            await client.close()
        else:
            client.close()


@pytest.mark.parametrize("timeout,effective", [(3, 3), (0.5, 0.5)])
def test_disabled_logging_and_missing_driver_details_preserve_service_facts(timeout, effective):
    snapshot = _snapshot()
    snapshot.take.return_value = None
    with CosmosClient("https://localhost:8081", "a2V5") as client:
        headers = {**_HEADERS, "x-ms-request-charge": "2.7", "x-ms-request-duration-ms": "1.25"}
        client.client_connection.item_client._send_raw = Mock(return_value=(404, 0, headers, b"{}", (1, None, snapshot)))
        container = client.get_database_client("db").get_container_client("orders")
        with pytest.raises(exceptions.CosmosResourceNotFoundError) as caught:
            container.read_item("order", "key", timeout=timeout)
    assert caught.value.diagnostics.request_count == 1
    report = json.loads(str(caught.value.diagnostics))
    assert report["timing"]["timeout_seconds"] == effective and report["routing"]["retried"] is None
    assert caught.value.diagnostics.request_charge == report["summary"]["ru"] == 2.7
    assert report["timing"]["server_duration_ms"] == 1.25
    assert report["summary"]["activity_id"] == _ACTIVITY
    assert report["summary"]["start_utc"].endswith("+00:00") and report["summary"]["operation_id"]
    snapshot.take.assert_called_once_with(None)
    snapshot.facts.assert_not_called()
    snapshot.attempts.assert_not_called()


def test_traceback_stays_on_exception_not_in_diagnostics(caplog):
    def private_customer_callback(*args, **kwargs):
        raise exceptions.CosmosClientTimeoutError("private-message")

    with CosmosClient("https://localhost:8081", "a2V5") as client:
        client.client_connection.item_client._send_raw = private_customer_callback
        with pytest.raises(exceptions.CosmosClientTimeoutError) as caught:
            client.get_database_client("db").get_container_client("orders").read_item("private-item", "private-key")
    report = str(caught.value.diagnostics)
    record, = caplog.records
    assert not hasattr(record, "sdk_stack")
    parsed = json.loads(report)
    assert set(parsed) == {"summary", "timing", "routing", "host", "attempts"}
    assert parsed["summary"]["evidence_incomplete"]
    assert parsed["summary"]["status"] is None and parsed["timing"]["driver_wall_ms"] is None
    assert parsed["routing"]["retried"] is None
    assert "private" not in report and __file__ not in report
    assert any(entry.name == "private_customer_callback" for entry in caught.traceback)


@pytest.mark.parametrize("late_throttle", [False, True])
def test_large_read_skips_ordinary_attempt_analysis_until_a_problem(late_throttle, caplog):
    caplog.set_level(logging.INFO, logger="azure.cosmos.diagnostics")
    from azure.cosmos._cosmos_responses import CosmosList

    result = CosmosList([], response_headers={})
    snapshots = [_snapshot(i + 1) for i in range(40)]
    with CosmosClient("https://localhost:8081", "a2V5") as client:
        with diagnostics.operation_logging(client, "read_items") as summary:
            for snapshot in snapshots:
                diagnostics.record_response(200, 0, {"x-ms-request-charge": "1"}, 1, snapshot)
            assert not any(snapshot.facts.called for snapshot in snapshots)
            if late_throttle:
                diagnostics.record_response(200, 0, {"x-ms-request-charge": "2"}, 2, _snapshot(42, throttle=40))
            summary.finish(result)
    assert not any(snapshot.facts.called for snapshot in snapshots)
    report = json.loads(str(result.diagnostics))
    if late_throttle:
        record, = caplog.records
        assert record.reason == "recovered_throttle" and report["summary"]["evidence_incomplete"]
        assert record.request_count == 42 and report["summary"]["ru"] == 42
        assert report["routing"]["dispatches"] is None and report["routing"]["service_replies"] is None
        assert len(report["attempts"]) == 16 and report["routing"]["attempts_omitted"] == 26
        assert any(row["status"] == 429 for row in report["attempts"])
    else:
        assert report["routing"]["requests"] == 40 and report["routing"]["attempts_omitted"] == 24
        assert report["summary"]["evidence_incomplete"]
        assert report["routing"]["throttled"] is False
        assert not caplog.records


@pytest.mark.parametrize("enabled", [False, True])
def test_multi_response_totals_survive_sampling(monkeypatch, caplog, enabled):
    caplog.set_level(logging.INFO if enabled else logging.WARNING, logger="azure.cosmos.diagnostics")
    times = iter([0.0, 3.0, 3.0])
    monkeypatch.setattr(diagnostics, "monotonic", lambda: next(times, 3.0))
    snapshots = [_snapshot(16 * (i + 1), throttle=137 if i >= 8 else None) for i in range(17)]
    last = snapshots[-1]
    last.facts.return_value = (42.5, [f"region-{i}" for i in range(16)], *last.facts.return_value[2:])
    last.regions_truncated = True
    from azure.cosmos._cosmos_responses import CosmosList

    result = CosmosList([], response_headers={})
    with CosmosClient("https://localhost:8081", "a2V5") as client:
        with diagnostics.operation_logging(client, "read_items") as summary:
            for snapshot in snapshots:
                diagnostics.record_response(200, 0, {"x-ms-request-charge": "2.5"}, 16, snapshot)
            summary.finish(result)
    assert not any(snapshot.attempts.called for snapshot in snapshots)
    assert len(caplog.records) == int(enabled)
    report = json.loads(str(result.diagnostics))
    routing = report["routing"]
    assert len(report["attempts"]) == 16 and routing["attempts_omitted"] == 256
    assert routing["regions"] == [f"region-{i}" for i in range(16)] and routing["regions_truncated"]
    assert any(row["status"] == 429 for row in report["attempts"])
    assert routing["throttled"] and not routing["failed_over"]
    assert report["summary"]["ru"] == 42.5 and routing["requests"] == 272
    assert report["timing"]["driver_wall_ms"] is None and report["summary"]["evidence_incomplete"]
    snapshots[-1].host_metrics.assert_called_once()
    assert all(not snapshot.host_metrics.called for snapshot in snapshots[:-1])


@pytest.mark.parametrize("asynchronous", [False, True])
def test_close_does_not_write_additional_logs(monkeypatch, caplog, asynchronous):
    monkeypatch.setattr(diagnostics, "monotonic", lambda: 1.0)
    caplog.set_level(logging.WARNING, logger="azure.cosmos")
    client_type = AsyncClient if asynchronous else CosmosClient
    client = client_type("https://localhost:8081", "a2V5")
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
    assert len(caplog.records) == 12
    assert all(record.status_code == 503 for record in caplog.records)


@pytest.mark.asyncio
async def test_concurrent_reads_keep_their_own_logging_and_diagnostics(caplog):
    caplog.set_level(logging.INFO, logger="azure.cosmos")
    async with AsyncClient("https://localhost:8081", "a2V5") as client:
        async def send(_, prepared, *args):
            await asyncio.sleep(0)
            return 404, 0, {}, b"{}", (int(prepared.item_id), None)

        client.client_connection.item_client._send_raw_async = send
        container = client.get_database_client("db").get_container_client("orders")
        errors = await asyncio.gather(
            container.read_item("1", "key", priority="Low"),
            container.read_item("2", "key"), return_exceptions=True,
        )
        assert [error.diagnostics.request_count for error in errors] == [1, 2]
        reports = [json.loads(str(error.diagnostics)) for error in errors]
        assert reports[0]["request_overrides"] == {"priority": "Low"}
        assert "request_overrides" not in reports[1]
    assert sorted(record.request_count for record in caplog.records) == [1, 2]
