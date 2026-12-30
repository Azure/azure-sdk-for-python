# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Offline tests for execute_item_batch: what is sent, what is returned, and which errors are raised."""

import asyncio
from collections import UserDict
from concurrent.futures import Future
from copy import deepcopy
import json
from types import MappingProxyType, SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest
from azure.core import MatchConditions
from azure.core.exceptions import DecodeError, ServiceResponseError

from azure.cosmos._backend.item_client import ItemOperationClient
from azure.cosmos._cosmos_responses import CosmosList
from azure.cosmos.aio._container import ContainerProxy as AsyncContainerProxy
from azure.cosmos.container import ContainerProxy
from azure.cosmos.exceptions import (
    CosmosBatchOperationError, CosmosClientTimeoutError, CosmosHttpResponseError, CosmosResourceNotFoundError,
)

ITEM = {"id": "order-日本", "text": "ไทย 🎉"}
ARGS = {
    "create": (ITEM,), "upsert": (ITEM,), "replace": (ITEM["id"], ITEM),
    "read": (ITEM["id"],), "delete": (ITEM["id"],),
}
HEADERS = {"x-ms-request-charge": "2.0", "x-ms-session-token": "0:1"}


class _DriverResponseError(Exception):
    pass


def _reply(results, status=200):
    body = results if isinstance(results, bytes) else json.dumps(results).encode("utf-8")
    return status, 0, HEADERS.copy(), body, None


class _Batch:
    def __init__(self, asynchronous):
        client = ItemOperationClient({"timeout": 15})
        self.connection = SimpleNamespace(
            connection_policy=SimpleNamespace(ResponsePayloadOnWriteDisabled=None),
            item_client=client, default_headers={
                "x-ms-cosmos-priority-level": "High", "x-ms-cosmos-throughput-bucket": 7,
            }, _container_properties_cache={}, _enable_compact_utf8_item_writes=False,
            UseMultipleWriteLocations=False, _routing_map_provider=None,
        )
        proxy = AsyncContainerProxy if asynchronous else ContainerProxy
        self.container = proxy(self.connection, "dbs/db", "orders")
        self.asynchronous = asynchronous
        self.send = AsyncMock() if asynchronous else Mock()
        self.send.return_value = _reply([{"statusCode": 201, "resourceBody": ITEM}])
        entry = "execute_item_batch_async" if asynchronous else "execute_item_batch"
        module = SimpleNamespace(**{entry: self.send}, _DriverTransportError=ConnectionError,
                                 _DriverResponseError=_DriverResponseError)
        handle = Future()
        handle.set_result("handle")
        self.acquire = client._acquire = Mock(return_value=(module, handle))

    def call(self, operations=None, partition_key="private-bank", **kwargs):
        if operations is None:
            operations = [("create", (ITEM,))]
        result = self.container.execute_item_batch(operations, partition_key, **kwargs)
        return asyncio.run(result) if self.asynchronous else result

    @property
    def prepared(self):
        self.send.assert_called_once()
        return self.send.call_args.args[1]


@pytest.fixture(params=[False, True], ids=["sync", "async"])
def batch(request):
    return _Batch(request.param)


def test_batch_result_and_request_settings(batch):
    """A successful batch returns its results and sends the caller's settings."""
    result = batch.call(session_token="0:1", session_capturing_disabled=True, excluded_locations=["westus"])
    assert isinstance(result, CosmosList)
    assert result == [{"statusCode": 201, "resourceBody": ITEM}]
    assert result.get_response_headers() == batch.connection.last_response_headers == HEADERS
    assert batch.prepared.op == "execute_item_batch"
    assert batch.prepared.container_link == "dbs/db/colls/orders"
    assert batch.prepared.partition_key.values == ("private-bank",)
    assert batch.prepared.settings.session_token == "0:1"
    assert batch.prepared.settings.session_capturing_disabled is True
    assert batch.prepared.settings.excluded_locations == ("westus",)
    assert 0 < batch.send.call_args.kwargs["timeout_seconds"] <= 15


@pytest.mark.parametrize("timeout,expected", [(0, 1), (0.25, 0.25)])
def test_short_timeout_is_kept_and_zero_means_one_second(batch, timeout, expected):
    """A fraction of a second is used as given. Zero means one second."""
    batch.call(timeout=timeout)
    assert batch.prepared.settings.timeout_seconds == expected
    assert 0 < batch.send.call_args.kwargs["timeout_seconds"] <= expected


@pytest.mark.parametrize("no_response", [True, False])
def test_batch_call_overrides_client_content_setting(batch, no_response):
    batch.connection.connection_policy.ResponsePayloadOnWriteDisabled = not no_response
    with pytest.raises(TypeError, match="request_options"):
        batch.call(request_options={"responsePayloadOnWriteDisabled": no_response})
    batch.acquire.assert_not_called()
    batch.call(no_response=no_response)
    assert batch.prepared.settings.no_response is no_response


@pytest.mark.parametrize("client_setting", [None, True, False])
def test_batch_with_a_read_uses_the_client_content_setting(batch, client_setting):
    """A read in the batch does not change the body setting, and a returned read body is kept."""
    batch.connection.connection_policy.ResponsePayloadOnWriteDisabled = client_setting
    rows = [{"statusCode": 201}, {"statusCode": 200, "resourceBody": ITEM}]
    batch.send.return_value = _reply(rows)
    result = batch.call([("create", (ITEM,)), ("read", (ITEM["id"],))])
    assert batch.prepared.settings.no_response is client_setting
    assert result == rows


def test_acknowledged_batch_returns_result_after_the_time_limit(batch, monkeypatch):
    rows = [{"statusCode": 201, "resourceBody": ITEM}]

    def reply_after_deadline(*args, **kwargs):
        monkeypatch.setattr("azure.cosmos._backend.item_client.time", SimpleNamespace(monotonic=lambda: float("inf")))
        return _reply(rows)

    batch.send.side_effect = reply_after_deadline
    result = batch.call(timeout=1)
    assert isinstance(result, CosmosList)
    assert result == rows
    assert result.get_response_headers() == HEADERS
    batch.send.assert_called_once()


def test_failed_batch_reply_after_the_time_limit_raises_the_batch_error(batch, monkeypatch):
    """A failed batch that was answered in time reports its real failure, not a timeout."""
    operations = [
        ("replace", ARGS["replace"], {"if_match_etag": "stale-version"}),
        ("read", ARGS["read"]),
    ]
    rows = [{"statusCode": 412}, {"statusCode": 424}]

    def reply_after_deadline(*args, **kwargs):
        monkeypatch.setattr("azure.cosmos._backend.item_client.time", SimpleNamespace(monotonic=lambda: float("inf")))
        return _reply(rows, 207)

    batch.send.side_effect = reply_after_deadline
    with pytest.raises(CosmosBatchOperationError) as caught:
        batch.call(operations, timeout=1)
    assert caught.value.error_index == 0 and caught.value.status_code == 412
    batch.send.assert_called_once()


@pytest.mark.parametrize("names", [
    (), ("read",), ("delete",), ("read", "delete"), ("create",), ("upsert",), ("replace",),
    ("read", "upsert"),
])
@pytest.mark.parametrize("compact", [False, True])
def test_batch_wire_bytes(batch, names, compact):
    """Each operation type produces the expected request body, with or without compact UTF-8."""
    batch.connection._enable_compact_utf8_item_writes = compact
    batch.send.return_value = _reply([{"statusCode": 200} for _ in names])
    batch.call([(name, ARGS[name]) for name in names])
    expected = []
    for name in names:
        entry = {"operationType": name.title()}
        if name in ("read", "delete", "replace"):
            entry["id"] = ITEM["id"]
        if name in ("create", "upsert", "replace"):
            entry["resourceBody"] = ITEM
        expected.append(entry)
    ensure_ascii = not (compact and any("resourceBody" in entry for entry in expected))
    assert batch.prepared.body_bytes == json.dumps(expected, separators=(",", ":"), ensure_ascii=ensure_ascii).encode()


@pytest.mark.parametrize("mapping", [UserDict, MappingProxyType])
def test_batch_accepts_mapping_bodies(batch, mapping):
    """Item bodies can be any mapping, and the caller's mapping is not changed."""
    body = mapping(dict(ITEM))
    batch.send.return_value = _reply([{"statusCode": 200}] * 3)
    batch.call([("create", (body,)), ("upsert", (body,)), ("replace", (ITEM["id"], body))])
    assert [entry["resourceBody"] for entry in json.loads(batch.prepared.body_bytes)] == [ITEM] * 3
    assert body == ITEM


def test_batch_per_entry_conditions_are_not_consumed(batch):
    """Per-operation conditions are sent, and the caller's operation list is not changed."""
    condition = {"if_match_etag": "expected-version"}
    operations = [(name, ARGS[name], condition) for name in ("upsert", "replace", "delete")]
    original = deepcopy(operations)
    batch.send.return_value = _reply([{"statusCode": 200} for _ in operations])
    batch.call(iter(operations), partition_key=["bank", "branch"])
    assert batch.prepared.partition_key.values == ("bank", "branch")
    body = json.loads(batch.prepared.body_bytes)
    assert [entry["ifMatch"] for entry in body] == ["expected-version"] * 3
    assert operations == original


@pytest.mark.parametrize("entry,error,match", [
    ((), ValueError, "missing a field"), (("read",), ValueError, "missing a field"),
    ((1, ("a",)), TypeError, "index 1"), (("delete_item", ("a",)), ValueError, "index 1"),
    (("replace", ("a",)), ValueError, "index 1"), (("delete", ("a", "extra")), ValueError, "index 1"),
    (("delete", ("a",), {}, {}), ValueError, "index 1"),
    (("create", ([1, 2],)), TypeError, "index 1"), (("upsert", ("order",)), TypeError, "index 1"),
    (("replace", ("a", '{"id":"a"}')), TypeError, "index 1"),
    (("replace", ("a", None)), TypeError, "replace body at batch index 1 must be a mapping"),
    (("delete", ("a",), {"filter_predicate": "ignored"}), TypeError, "index 1"),
    (("delete", ("a",), {"if_match_etags": "typo"}), TypeError, "index 1"),
])
def test_bad_entry_prevents_entire_batch(batch, entry, error, match):
    """One malformed operation stops the whole batch before anything is sent."""
    with pytest.raises(error, match=match):
        batch.call([("read", ("first",)), entry])
    batch.acquire.assert_not_called()


def test_batch_patch_rejected_before_any_write(batch):
    patch = ("Patch", (ITEM["id"], [{"op": "incr", "path": "/count", "value": 1}]))
    for operations, index in [([("create", (ITEM,)), patch], 1), ([patch] * 4, 0)]:
        with pytest.raises(ValueError) as caught:
            batch.call(operations)
        assert str(caught.value) == f"Patch at batch index {index} is not supported in this preview."
    batch.acquire.assert_not_called()
    batch.send.assert_not_called()


@pytest.mark.parametrize("name", ARGS)
@pytest.mark.parametrize("value", ["*", "etag", None])
def test_batch_never_ignores_if_none_match(batch, name, value):
    """if_none_match_etag is rejected rather than silently dropped."""
    with pytest.raises(TypeError) as caught:
        batch.call([("read", ("first",)), (name, ARGS[name], {"if_none_match_etag": value})])
    message = str(caught.value)
    assert f"not supported on {name} at batch index 1" in message
    if name == "upsert" and value == "*":
        assert 'if_none_match_etag="*"' in message
        assert "use create" in message and "conflict (409)" in message
    else:
        assert message == f"if_none_match_etag is not supported on {name} at batch index 1."
    batch.acquire.assert_not_called()


@pytest.mark.parametrize("name,value,error", [
    ("create", "etag", TypeError), ("read", None, TypeError),
    ("delete", False, TypeError), ("replace", None, TypeError), ("upsert", 0, TypeError),
    ("replace", "", ValueError), ("delete", "  ", ValueError),
])
def test_unusable_if_match_prevents_entire_batch(batch, name, value, error):
    """An if_match_etag that cannot be used stops the whole batch."""
    with pytest.raises(error, match="if_match_etag") as caught:
        batch.call([(name, ARGS[name], {"if_match_etag": value})])
    if name in ("create", "read"):
        assert f"not supported on {name} at batch index 0." in str(caught.value)
    batch.acquire.assert_not_called()


@pytest.mark.parametrize("options,error", [
    ({"etag": "etag"}, TypeError), ({"match_condition": MatchConditions.IfModified}, TypeError),
    ({"match_condition": MatchConditions.IfNotModified}, TypeError),
    ({"retry_write": 0}, TypeError), ({"connection_timeout": 2}, TypeError),
    ({"max_item_count": 1}, TypeError), ({"max_item_count": False}, TypeError),
    ({"request_options": {}, "feed_options": {"populate_query_metrics": False}}, TypeError),
    ({"request_options": {"availabilityStrategy": {"threshold_ms": 10}}}, TypeError),
    ({"response_hook": None}, TypeError),
    ({"populate_query_metrics": None}, TypeError), ({"request_options": {"populateQueryMetrics": True}}, TypeError),
    ({"max_item_count": None}, TypeError), ({"request_options": {"maxItemCount": None}}, TypeError),
    ({"request_options": {}, "feed_options": {"max_item_count": 1}}, TypeError),
    ({"initial_headers": {"x-ms-max-item-count": "2"}}, TypeError),
    ({"request_options": {"initialHeaders": {"x-ms-max-item-count": "2"}}}, TypeError),
    ({"max_integrated_cache_staleness_in_ms": 500}, TypeError),
    ({"request_options": {"maxIntegratedCacheStaleness": 500}}, TypeError),
    ({"request_options": {}, "feed_options": {"maxIntegratedCacheStaleness": 500}}, TypeError),
    ({"initial_headers": {"x-ms-dedicatedgateway-max-age": "500"}}, TypeError),
    ({"availability_strategy": True}, TypeError), ({"request_options": {"availabilityStrategy": {}}}, TypeError),
    ({"feed_options": {"retry_total": 1}}, TypeError), ({"request_options": {"raw_request_hook": None}}, TypeError),
    ({"raw_response_hook": None}, TypeError), ({"post_trigger_include": ["trigger"]}, TypeError),
    ({"pre_trigger_include": None}, TypeError), ({"post_trigger_include": None}, TypeError),
    ({"unrecognized_option": 1}, TypeError), ({"timeout": -1}, ValueError),
])
def test_unsupported_options_do_not_dispatch(batch, options, error):
    """Options that a batch does not support raise an error before anything is sent."""
    with pytest.raises(error):
        batch.call(**options)
    batch.acquire.assert_not_called()


@pytest.mark.parametrize("options,name", [
    ({"max_item_count": 1}, "max_item_count"), ({"retry_write": 0}, "retry_write"),
    ({"populate_query_metrics": False}, "populate_query_metrics"),
    ({"availability_strategy": {"threshold_ms": 10}}, "availability_strategy"),
    ({"match_condition": MatchConditions.IfNotModified},
     "batch-wide match_condition; set a condition on an individual entry"),
    ({"etag": None}, "batch-wide etag; set a condition on an individual entry"),
])
def test_unsupported_option_error_names_the_option(batch, options, name):
    """The error tells the caller which option to remove."""
    with pytest.raises(TypeError, match=name):
        batch.call(**options)


def test_batch_headers_override_client_defaults(batch):
    """Per-call priority and throughput bucket replace the client defaults."""
    headers = {"x-ms-cosmos-priority-level": "Low", "x-ms-cosmos-throughput-bucket": 3}
    batch.call(initial_headers=headers)
    wire = {key.lower(): value for key, value in batch.prepared.headers.items()}
    assert wire["x-ms-cosmos-priority-level"] == "Low"
    assert wire["x-ms-cosmos-throughput-bucket"] == "3"


def test_batch_keeps_standard_initial_headers(batch):
    """Standard HTTP headers supplied by the caller are sent unchanged."""
    headers = {"Accept": "custom", "Cache-Control": "no-cache", "User-Agent": "custom-agent", "x-ms-version": "custom"}
    batch.call(initial_headers=headers)
    wire = {key.lower(): value for key, value in batch.prepared.headers.items()}
    assert all(wire[key.lower()] == value for key, value in headers.items())


@pytest.mark.parametrize("asynchronous", [False, True], ids=["sync", "async"])
def test_batch_headers_on_wire(asynchronous):
    from _failover_test_gateway import failover_gateway
    from azure.cosmos import CosmosClient
    from azure.cosmos.aio import CosmosClient as AsyncClient

    received = []
    with failover_gateway(200, write_headers=received) as (options, _, item):
        options["headers"] = {"X-Client": "first", "x-client": "kept", "X-Shared": "default"}
        options["throughput_bucket"] = 7

        def batch(client):
            container = client.get_database_client("db").get_container_client("coll")
            return container.execute_item_batch([("create", (item,))], item["pk"], throughput_bucket=0,
                                                initial_headers={"x-shared": "override", "x-extra": "sent"})

        if asynchronous:
            async def send():
                async with AsyncClient(**options) as client:
                    return await batch(client)

            result = asyncio.run(send())
        else:
            with CosmosClient(**options) as client:
                result = batch(client)
    assert result[0]["statusCode"] == 201
    [headers] = received
    assert headers.get_all("x-client") == ["kept"]
    assert headers.get_all("x-shared") == ["override"]
    assert headers["x-extra"] == "sent"
    assert headers.get_all("x-ms-cosmos-throughput-bucket") == ["0"]


@pytest.mark.parametrize("status", [400, 404, 409, 412])
def test_failed_operation_not_failed_dependency_is_reported(batch, status):
    """The error names the operation that failed, not the ones skipped because of it."""
    results = [{"statusCode": 424}, {"statusCode": status}, {"statusCode": 424}]
    batch.send.return_value = _reply(results, 207)
    with pytest.raises(CosmosBatchOperationError) as caught:
        batch.call([("read", ("a",))] * 3)
    assert caught.value.error_index == 1 and caught.value.status_code == status
    assert caught.value.operation_responses == results
    assert batch.connection.last_response_headers == HEADERS
    batch.send.assert_called_once()


@pytest.mark.parametrize("status", [400, 413, 429, 503])
def test_request_error_preserves_raw_response_and_is_not_replayed(batch, status):
    """A rejected request raises with the service response and is sent only once."""
    body = b'{"Errors":["Request size is too large"]}' if status == 413 else b'{"message":"rejected"}'
    batch.send.return_value = _reply(body, status)
    with pytest.raises(CosmosHttpResponseError) as caught:
        batch.call()
    assert caught.value.status_code == status
    assert caught.value.response.body() == body
    assert caught.value.response.text() == caught.value.http_error_message == body.decode()
    assert caught.value.headers == HEADERS
    if status == 413:
        assert caught.value.error.code == "RequestEntityTooLarge"
        assert caught.value.message.startswith("(RequestEntityTooLarge)")
    assert batch.connection.last_response_headers == HEADERS
    batch.send.assert_called_once()


@pytest.mark.parametrize("count", [0, 1, 3])
def test_batch_result_count_mismatch_preserves_response_without_replay(batch, count):
    reply = _reply([{"statusCode": 201}] * count)
    batch.send.return_value = reply
    operations = [("delete", ("a",)), ("delete", ("b",))]
    with pytest.raises(DecodeError, match=f"expected 2, received {count}") as caught:
        batch.call(iter(operations))
    assert caught.value.response.body() == reply[3]
    assert caught.value.response.headers == batch.connection.last_response_headers == HEADERS
    batch.send.assert_called_once()


@pytest.mark.parametrize("results", [
    b"", {}, [{}], [{"statusCode": 424}],
    *[[{"statusCode": 201}, {"statusCode": value}] for value in [-1, 0, 199, 600, None, True, "201", 201.5]],
    [{"statusCode": 424}, {"statusCode": 400}, {"statusCode": -1}],
])
def test_invalid_response_is_not_a_batch_outcome(batch, results):
    """A malformed service response raises an error instead of being returned as results."""
    reply = _reply(results)
    batch.send.return_value = reply
    with pytest.raises(DecodeError) as caught:
        batch.call()
    assert caught.value.response.body() == reply[3]
    assert caught.value.response.headers == batch.connection.last_response_headers == HEADERS
    batch.send.assert_called_once()


@pytest.mark.parametrize("index", [0, 1])
@pytest.mark.parametrize("value", [-400, 100, 300, 307, 399, 999, False, "-1", [], {}])
def test_invalid_status_code_names_its_position(batch, index, value):
    """An unreadable status code raises an error that names the operation's position."""
    results = [{"statusCode": 201}, {"statusCode": 201}]
    results[index] = {"statusCode": value}
    batch.send.return_value = _reply(results)
    with pytest.raises(DecodeError, match=f"invalid statusCode at index {index}") as caught:
        batch.call([("read", ("a",))] * 2)
    assert caught.value.response.json() == results
    assert caught.value.response.headers == HEADERS
    batch.send.assert_called_once()


@pytest.mark.parametrize("count", [1, 3])
def test_all_minus_one_is_a_public_bad_request(batch, count):
    """A response where every status is -1 raises a 400 error."""
    batch.send.return_value = _reply([{"statusCode": -1, "requestCharge": 0}] * count)
    with pytest.raises(CosmosHttpResponseError, match="rejected the whole transactional batch") as caught:
        batch.call([("read", ("a",))] * count)
    assert type(caught.value) is CosmosHttpResponseError
    assert caught.value.status_code == 400
    assert caught.value.headers == batch.connection.last_response_headers == HEADERS
    batch.send.assert_called_once()


@pytest.mark.parametrize("failure,expected", [
    (_DriverResponseError(_reply(b'{"message":"not found"}', 404)), CosmosResourceNotFoundError),
    (ConnectionError("failed"), ServiceResponseError),
    (TimeoutError("expired"), CosmosClientTimeoutError),
])
def test_request_failure_preserves_cause_without_replay(batch, failure, expected):
    """Connection, timeout and lookup failures raise SDK errors that keep the original cause."""
    batch.connection.last_response_headers = {"previous": "headers"}
    batch.send.side_effect = failure
    with pytest.raises(expected) as caught:
        batch.call()
    assert caught.value.__cause__ is failure
    assert batch.connection.last_response_headers == {"previous": "headers"}
    batch.send.assert_called_once()


@pytest.fixture
def spans(monkeypatch, request):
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
    return trace, exporter


@pytest.mark.parametrize("failure", [False, True], ids=["success", "failed-entry"])
def test_batch_creates_one_span_under_the_caller(batch, spans, failure):
    """Success and failed entries share the caller's Azure Core tracing context."""
    trace, exporter = spans
    status = 207 if failure else 200
    results = [{"statusCode": 409 if failure else 201}]
    batch.send.return_value = _reply(results, status)
    with trace.get_tracer("test").start_as_current_span("checkout") as parent:
        kwargs = {"tracing_options": {"enabled": True}}
        if failure:
            with pytest.raises(CosmosBatchOperationError):
                batch.call(**kwargs)
        else:
            assert batch.call(**kwargs) == results
        assert trace.get_current_span() is parent
    batch.send.assert_called_once()
    operation, caller = exporter.get_finished_spans()
    assert operation.name == "ContainerProxy.execute_item_batch"
    assert operation.parent == caller.context
    assert operation.status.status_code == (trace.StatusCode.ERROR if failure else trace.StatusCode.UNSET)
    assert not any(key.startswith("azure.cosmosdb.") for key in operation.attributes)
    assert ITEM["id"] not in repr(operation.attributes) and "private-bank" not in repr(operation.attributes)


@pytest.mark.parametrize("failure", ["invalid-json", "metadata", "transport", "unavailable", "only-424"])
def test_batch_span_marks_errors_before_and_after_the_response(batch, spans, failure):
    """The batch span is marked as failed whenever the call raises."""
    trace, exporter = spans
    if failure == "invalid-json":
        batch.send.return_value = _reply(b"invalid")
        expected = DecodeError
    elif failure == "unavailable":
        batch.send.return_value = _reply(b'{"message":"busy"}', 503)
        expected = CosmosHttpResponseError
    elif failure == "only-424":
        batch.send.return_value = _reply([{"statusCode": 424}], 207)
        expected = DecodeError
    elif failure == "metadata":
        batch.send.side_effect = _DriverResponseError(_reply(b'{"message":"missing"}', 404))
        expected = CosmosResourceNotFoundError
    else:
        batch.send.side_effect = ConnectionError("failed")
        expected = ServiceResponseError
    with pytest.raises(expected) as caught:
        batch.call(tracing_options={"enabled": True})
    if failure in ("metadata", "transport"):
        assert caught.value.__cause__ is batch.send.side_effect
    batch.send.assert_called_once()
    [operation] = exporter.get_finished_spans()
    assert operation.name == "ContainerProxy.execute_item_batch"
    assert operation.status.status_code == trace.StatusCode.ERROR


def test_disabled_tracing_does_not_create_batch_span(batch, spans):
    trace, exporter = spans
    with trace.get_tracer("test").start_as_current_span("checkout"):
        assert batch.call(tracing_options={"enabled": False})[0]["statusCode"] == 201
    assert [span.name for span in exporter.get_finished_spans()] == ["checkout"]


def test_batch_without_time_limit_sends_none_and_keeps_driver_timeout(batch):
    """With no time limit, none is sent, and a timeout from the connection is raised unchanged."""
    batch.connection.item_client._default_timeout = None
    failure = TimeoutError("connection timed out")
    batch.send.side_effect = failure
    with pytest.raises(TimeoutError) as caught:
        batch.call(timeout=None)
    assert caught.value is failure
    assert batch.send.call_args.kwargs["timeout_seconds"] is None


def test_batch_with_tracing_off_does_not_import_opentelemetry(batch, monkeypatch):
    """Turning tracing off keeps the tracing library from loading."""
    import builtins

    real_import = builtins.__import__
    imported = []

    def recording(name, *args, **kwargs):
        if name.startswith("opentelemetry"):
            imported.append(name)
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", recording)
    assert batch.call(tracing_options={"enabled": False})[0]["statusCode"] == 201
    assert imported == []


@pytest.mark.parametrize("timeout", [None, 10])
def test_async_batch_cancellation_drains_request(timeout):
    """Cancelling an async batch waits for the in-flight request to stop."""
    batch = _Batch(True)
    batch.connection.item_client._default_timeout = None

    async def run():
        entered = asyncio.Event()
        drained = asyncio.Event()

        async def send(*args, **kwargs):
            entered.set()
            try:
                await asyncio.Future()
            finally:
                drained.set()

        batch.send.side_effect = send
        task = asyncio.create_task(batch.container.execute_item_batch(
            [("create", (ITEM,))], "bank", timeout=timeout,
        ))
        try:
            await asyncio.wait_for(entered.wait(), 5)
        finally:
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task
        assert drained.is_set()

    asyncio.run(run())
    batch.send.assert_awaited_once()


def test_each_batch_result_keeps_its_own_headers(batch):
    """A second batch does not change the result or headers returned by the first one."""
    inner_headers = {"x-ms-request-charge": "1.0", "x-ms-session-token": "0:2"}
    batch.send.side_effect = [
        _reply([{"statusCode": 201}]),
        (200, 0, inner_headers.copy(), b'[{"statusCode":200}]', None),
    ]
    first = batch.call()
    second = batch.call([("read", ("a",))])
    assert first == [{"statusCode": 201}] and first.get_response_headers() == HEADERS
    assert second == [{"statusCode": 200}] and second.get_response_headers() == inner_headers
    assert batch.connection.last_response_headers == inner_headers
    assert batch.send.call_count == 2
