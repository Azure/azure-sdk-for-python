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
from azure.core.exceptions import ServiceResponseError

from azure.cosmos._backend.item_client import ItemOperationClient
from azure.cosmos._cosmos_responses import CosmosList
from azure.cosmos._session import Session
from azure.cosmos.aio._container import ContainerProxy as AsyncContainerProxy
from azure.cosmos.container import ContainerProxy
from azure.cosmos.exceptions import (
    CosmosBatchOperationError, CosmosClientTimeoutError, CosmosHttpResponseError, CosmosResourceNotFoundError,
)
from azure.cosmos.http_constants import HttpHeaders

pytestmark = pytest.mark.cosmosEmulator

ITEM = {"id": "order-日本", "text": "ไทย 🎉"}
PATCH = [{"op": "set", "path": "/text", "value": "ไทย"}]
ARGS = {
    "create": (ITEM,), "upsert": (ITEM,), "replace": (ITEM["id"], ITEM),
    "read": (ITEM["id"],), "delete": (ITEM["id"],), "patch": (ITEM["id"], PATCH),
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
            item_client=client, session=None, _item_session=None, default_headers={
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
        binding = SimpleNamespace(**{entry: self.send}, _DriverTransportError=ConnectionError,
                                  _DriverResponseError=_DriverResponseError)
        handle = Future()
        handle.set_result("handle")
        self.acquire = client._acquire = Mock(return_value=(binding, handle))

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
    hook = Mock()
    result = batch.call(response_hook=hook, session_token="0:1", excluded_locations=["westus"])
    assert isinstance(result, CosmosList)
    assert result == [{"statusCode": 201, "resourceBody": ITEM}]
    assert result.get_response_headers() == batch.connection.last_response_headers == HEADERS
    hook.assert_called_once_with(HEADERS, result)
    assert batch.prepared.op == "execute_item_batch"
    assert batch.prepared.container_link == "dbs/db/colls/orders"
    assert batch.prepared.partition_key.values == ("private-bank",)
    assert batch.prepared.settings.session_token == "0:1"
    assert batch.prepared.settings.excluded_locations == ("westus",)
    assert 0 < batch.send.call_args.kwargs["timeout_seconds"] <= 15


def test_batch_with_explicit_token_updates_shared_session_from_headers(batch, monkeypatch):
    """A caller's session token is sent as given, and the response token is still saved for later calls."""
    session = batch.connection.session = Session("https://unused.invalid")
    link = batch.container.container_link
    cache = batch.connection._container_properties_cache
    cache[link] = {"_rid": "orders-rid"}
    routing = batch.connection._routing_map_provider = SimpleNamespace(_collection_routing_map_by_item={})
    lookup = AsyncMock() if batch.asynchronous else Mock()
    monkeypatch.setattr(session, "get_session_token_async" if batch.asynchronous else "get_session_token", lookup)
    headers = {
        HttpHeaders.SessionToken: "0:1#100#1=20", HttpHeaders.AlternateContentPath: link, "x-ms-owner-id": "orders-rid",
    }
    batch.send.return_value = (200, 0, headers, b'[{"statusCode":204}]', None)
    batch.call([("delete", ("order-1",))], session_token="0:1#90#1=10")
    assert batch.prepared.settings.session_token == "0:1#90#1=10"
    lookup.assert_not_called()
    cached = session.session_container.get_session_token(link, None, cache, routing, "0", {})
    assert cached == headers[HttpHeaders.SessionToken]


@pytest.mark.parametrize("names", [
    (), ("read",), ("delete",), ("read", "delete"), ("create",), ("upsert",), ("replace",),
    ("patch",), ("read", "upsert"),
])
@pytest.mark.parametrize("compact", [False, True])
def test_batch_wire_bytes(batch, names, compact):
    """Each operation type produces the expected request body, with or without compact UTF-8."""
    batch.connection._enable_compact_utf8_item_writes = compact
    batch.call([(name, ARGS[name]) for name in names])
    expected = []
    for name in names:
        entry = {"operationType": name.title()}
        if name in ("read", "delete", "replace", "patch"):
            entry["id"] = ITEM["id"]
        if name in ("create", "upsert", "replace"):
            entry["resourceBody"] = ITEM
        if name == "patch":
            entry["resourceBody"] = {"operations": PATCH}
        expected.append(entry)
    ensure_ascii = not (compact and any("resourceBody" in entry for entry in expected))
    assert batch.prepared.body_bytes == json.dumps(expected, separators=(",", ":"), ensure_ascii=ensure_ascii).encode()


@pytest.mark.parametrize("mapping", [UserDict, MappingProxyType])
def test_batch_accepts_mapping_bodies(batch, mapping):
    """Item bodies can be any mapping, and the caller's mapping is not changed."""
    body = mapping(dict(ITEM))
    batch.call([("create", (body,)), ("upsert", (body,)), ("replace", (ITEM["id"], body))])
    assert [entry["resourceBody"] for entry in json.loads(batch.prepared.body_bytes)] == [ITEM] * 3
    assert body == ITEM


def test_batch_per_entry_conditions_are_not_consumed(batch):
    """Per-operation conditions are sent, and the caller's operation list is not changed."""
    condition = {"if_match_etag": "expected-version"}
    operations = [(name, ARGS[name], condition) for name in ("upsert", "replace", "delete")]
    operations.append(("patch", ARGS["patch"], {**condition, "filter_predicate": "from c where c.count = 0"}))
    original = deepcopy(operations)
    batch.call(iter(operations), partition_key=["bank", "branch"])
    assert batch.prepared.partition_key.values == ("bank", "branch")
    body = json.loads(batch.prepared.body_bytes)
    assert [entry["ifMatch"] for entry in body] == ["expected-version"] * 4
    assert body[-1]["resourceBody"] == {"operations": PATCH, "condition": "from c where c.count = 0"}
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


@pytest.mark.parametrize("name", ARGS)
@pytest.mark.parametrize("value", ["*", None])
def test_batch_never_ignores_if_none_match(batch, name, value):
    """if_none_match_etag is rejected rather than silently dropped."""
    with pytest.raises(TypeError, match="if_none_match_etag"):
        batch.call([(name, ARGS[name], {"if_none_match_etag": value})])
    batch.acquire.assert_not_called()


@pytest.mark.parametrize("name,value,error", [
    ("create", "etag", TypeError), ("read", None, TypeError),
    ("delete", False, TypeError), ("replace", None, TypeError), ("upsert", 0, TypeError),
    ("patch", "", ValueError), ("delete", "  ", ValueError),
])
def test_unusable_if_match_prevents_entire_batch(batch, name, value, error):
    """An if_match_etag that cannot be used stops the whole batch."""
    with pytest.raises(error, match="if_match_etag"):
        batch.call([(name, ARGS[name], {"if_match_etag": value})])
    batch.acquire.assert_not_called()


@pytest.mark.parametrize("options,error", [
    ({"etag": "etag"}, TypeError), ({"match_condition": MatchConditions.IfModified}, TypeError),
    ({"match_condition": MatchConditions.IfNotModified}, TypeError),
    ({"retry_write": 0}, TypeError), ({"connection_timeout": 2}, TypeError),
    ({"max_item_count": 1}, TypeError), ({"max_item_count": False}, TypeError),
    ({"request_options": {}, "feed_options": {"populate_query_metrics": False}}, TypeError),
    ({"request_options": {"availabilityStrategy": {"threshold_ms": 10}}}, TypeError),
    ({"response_hook": object()}, TypeError),
    ({"populate_query_metrics": None}, TypeError), ({"request_options": {"populateQueryMetrics": True}}, TypeError),
    ({"max_item_count": None}, TypeError), ({"request_options": {"maxItemCount": None}}, TypeError),
    ({"request_options": {}, "feed_options": {"max_item_count": 1}}, TypeError),
    ({"initial_headers": {"x-ms-max-item-count": "2"}}, TypeError),
    ({"request_options": {"initialHeaders": {"x-ms-max-item-count": "2"}}}, TypeError),
    ({"max_integrated_cache_staleness_in_ms": 500}, TypeError),
    ({"request_options": {"maxIntegratedCacheStaleness": 500}}, TypeError),
    ({"initial_headers": {"x-ms-dedicatedgateway-max-age": "500"}}, TypeError),
    ({"availability_strategy": True}, TypeError), ({"request_options": {"availabilityStrategy": {}}}, TypeError),
    ({"feed_options": {"retry_total": 1}}, TypeError), ({"request_options": {"raw_request_hook": None}}, TypeError),
    ({"raw_response_hook": None}, TypeError), ({"post_trigger_include": ["trigger"]}, TypeError),
    ({"pre_trigger_include": None}, TypeError), ({"post_trigger_include": None}, TypeError),
    ({"unrecognized_option": 1}, TypeError), ({"timeout": 0}, ValueError),
    ({"response_hook": AsyncMock()}, TypeError),
])
def test_unsupported_options_do_not_dispatch(batch, options, error):
    """Options that a batch does not support raise an error before anything is sent."""
    with pytest.raises(error):
        batch.call(**options)
    batch.acquire.assert_not_called()


@pytest.mark.parametrize("options,name", [
    ({"max_item_count": 1}, "max_item_count"), ({"retry_write": 0}, "retry_write"),
    ({"request_options": {}, "feed_options": {"populate_query_metrics": False}}, "populate_query_metrics"),
    ({"request_options": {"availabilityStrategy": {"threshold_ms": 10}}}, "availability_strategy"),
    ({"match_condition": MatchConditions.IfNotModified}, "match_condition"),
])
def test_unsupported_option_error_names_the_option(batch, options, name):
    """The error tells the caller which option to remove."""
    with pytest.raises(TypeError, match=name):
        batch.call(**options)


@pytest.mark.parametrize("form", ["request_options", "initial_headers"])
def test_batch_headers_override_client_defaults(batch, form):
    """Per-call priority and throughput bucket replace the client defaults."""
    headers = {"x-ms-cosmos-priority-level": "Low", "x-ms-cosmos-throughput-bucket": 3}
    batch.call(**{form: headers})
    wire = {key.lower(): value for key, value in batch.prepared.headers.items()}
    assert wire["x-ms-cosmos-priority-level"] == "Low"
    assert wire["x-ms-cosmos-throughput-bucket"] == "3"


def test_batch_keeps_standard_initial_headers(batch):
    """Standard HTTP headers supplied by the caller are sent unchanged."""
    headers = {"Accept": "custom", "Cache-Control": "no-cache", "User-Agent": "custom-agent", "x-ms-version": "custom"}
    batch.call(initial_headers=headers)
    wire = {key.lower(): value for key, value in batch.prepared.headers.items()}
    assert all(wire[key.lower()] == value for key, value in headers.items())


@pytest.mark.parametrize("status", [400, 404, 409, 412])
def test_failed_operation_not_failed_dependency_is_reported(batch, status):
    """The error names the operation that failed, not the ones skipped because of it."""
    results = [{"statusCode": 424}, {"statusCode": status}, {"statusCode": 424}]
    batch.send.return_value = _reply(results, 207)
    hook = Mock()
    with pytest.raises(CosmosBatchOperationError) as caught:
        batch.call([("read", ("a",))] * 3, response_hook=hook)
    assert caught.value.error_index == 1 and caught.value.status_code == status
    assert caught.value.operation_responses == results
    assert batch.connection.last_response_headers == HEADERS
    hook.assert_not_called()
    batch.send.assert_called_once()


@pytest.mark.parametrize("status", [400, 413, 429, 503])
def test_request_error_preserves_raw_response_and_is_not_replayed(batch, status):
    """A rejected request raises with the service response and is sent only once."""
    body = b'{"Errors":["Request size is too large"]}' if status == 413 else b'{"message":"rejected"}'
    batch.send.return_value = _reply(body, status)
    hook = Mock()
    with pytest.raises(CosmosHttpResponseError) as caught:
        batch.call(response_hook=hook)
    assert caught.value.status_code == status
    assert caught.value.response.body() == body
    assert caught.value.response.text() == caught.value.http_error_message == body.decode()
    assert caught.value.headers == HEADERS
    if status == 413:
        assert caught.value.error.code == "RequestEntityTooLarge"
        assert caught.value.message.startswith("(RequestEntityTooLarge)")
    assert batch.connection.last_response_headers == HEADERS
    hook.assert_not_called()
    batch.send.assert_called_once()


@pytest.mark.parametrize("results", [
    {}, [{}], [{"statusCode": 424}],
    *[[{"statusCode": 201}, {"statusCode": value}] for value in [-1, 0, 199, 600, None, True, "201", 201.5]],
    [{"statusCode": 424}, {"statusCode": 400}, {"statusCode": -1}],
])
def test_invalid_response_is_not_a_batch_outcome(batch, results):
    """A malformed service response raises an error instead of being returned as results."""
    batch.send.return_value = _reply(results)
    hook = Mock()
    with pytest.raises(RuntimeError):
        batch.call(response_hook=hook)
    assert batch.connection.last_response_headers == HEADERS
    hook.assert_not_called()
    batch.send.assert_called_once()


@pytest.mark.parametrize("index", [0, 1])
@pytest.mark.parametrize("value", [-400, 100, 999, False, "-1", [], {}])
def test_invalid_status_code_names_its_position(batch, index, value):
    """An unreadable status code raises an error that names the operation's position."""
    results = [{"statusCode": 201}, {"statusCode": 201}]
    results[index] = {"statusCode": value}
    batch.send.return_value = _reply(results)
    with pytest.raises(RuntimeError, match=f"invalid statusCode at index {index}"):
        batch.call([("read", ("a",))] * 2)
    batch.send.assert_called_once()


@pytest.mark.parametrize("count", [1, 3])
def test_all_minus_one_is_a_public_bad_request(batch, count):
    """A response where every status is -1 raises a 400 error."""
    batch.send.return_value = _reply([{"statusCode": -1, "requestCharge": 0}] * count)
    hook = Mock()
    with pytest.raises(CosmosHttpResponseError, match="rejected the whole transactional batch") as caught:
        batch.call([("read", ("a",))] * count, response_hook=hook)
    assert type(caught.value) is CosmosHttpResponseError
    assert caught.value.status_code == 400
    assert caught.value.headers == batch.connection.last_response_headers == HEADERS
    hook.assert_not_called()
    batch.send.assert_called_once()


@pytest.mark.parametrize("failure,expected", [
    (_DriverResponseError(_reply(b'{"message":"not found"}', 404)), CosmosResourceNotFoundError),
    (ConnectionError("failed"), ServiceResponseError),
    (TimeoutError("expired"), CosmosClientTimeoutError),
])
def test_binding_failure_preserves_cause_without_replay(batch, failure, expected):
    """Connection, timeout and lookup failures raise SDK errors that keep the original cause."""
    hook = Mock()
    batch.connection.last_response_headers = {"previous": "headers"}
    batch.send.side_effect = failure
    with pytest.raises(expected) as caught:
        batch.call(response_hook=hook)
    assert caught.value.__cause__ is failure
    assert batch.connection.last_response_headers == {"previous": "headers"}
    hook.assert_not_called()
    batch.send.assert_called_once()


def test_hook_failure_after_successful_batch_does_not_repeat_the_transaction(batch):
    """An error from the response hook does not send the batch again."""
    results = [{"statusCode": status} for status in (200, 201, 204, 304)]
    batch.send.return_value = _reply(results)
    failure = ValueError("hook failed")
    hook = Mock(side_effect=failure)
    with pytest.raises(ValueError) as caught:
        batch.call([("read", ("a",))] * len(results), response_hook=hook)
    assert caught.value is failure
    hook.assert_called_once_with(HEADERS, results)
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
def test_batch_span_reports_transaction_separately_from_request(batch, spans, failure):
    """Tracing shows the batch and its HTTP request as separate spans."""
    trace, exporter = spans
    status = 207 if failure else 200
    results = [{"statusCode": 409 if failure else 201}]
    payload = {
        "schema_version": 2, "request_count": 2, "retained_request_count": 1, "complete": False,
        "incomplete_reasons": ["metadata_diagnostics_unavailable"], "status_code": status,
        "attempts": [{"start_ns": 10, "end_ns": 20, "failed": False, "driver_status_code": status,
                      "request_charge": 2, "execution_context": "main"}],
    }
    batch.send.return_value = (_reply(results, status), payload)
    hooks = []
    with trace.get_tracer("test").start_as_current_span("checkout") as parent:
        kwargs = {"tracing_options": {"enabled": True},
                  "response_hook": lambda headers, body: hooks.append(trace.get_current_span().get_span_context())}
        if failure:
            with pytest.raises(CosmosBatchOperationError):
                batch.call(**kwargs)
        else:
            assert batch.call(**kwargs) == results
        assert trace.get_current_span() is parent
    batch.send.assert_called_once()
    assert batch.send.call_args.kwargs["include_attempts"] is True
    attempt, operation, caller = exporter.get_finished_spans()
    assert operation.name == "ContainerProxy.execute_item_batch"
    assert attempt.name == "cosmosdb.request" and attempt.parent == operation.context
    assert operation.parent == caller.context
    assert attempt.status.status_code == trace.StatusCode.UNSET
    assert operation.status.status_code == (trace.StatusCode.ERROR if failure else trace.StatusCode.UNSET)
    assert hooks == ([] if failure else [operation.context])
    assert operation.attributes["azure.cosmosdb.operation.diagnostics_complete"] is False
    assert "azure.cosmosdb.operation.request_count" not in operation.attributes
    assert "azure.cosmosdb.operation.retained_request_count" not in operation.attributes
    for span in (operation, attempt):
        assert ITEM["id"] not in repr(span.attributes) and "private-bank" not in repr(span.attributes)


@pytest.mark.parametrize("payload", [{"schema_version": 99}, None], ids=["malformed", "missing"])
def test_bad_diagnostics_do_not_replace_batch_result(batch, spans, payload):
    """Unreadable or missing diagnostics do not hide a successful result."""
    batch.send.return_value = (batch.send.return_value, payload)
    assert batch.call(tracing_options={"enabled": True})[0]["statusCode"] == 201
    batch.send.assert_called_once()
    [operation] = spans[1].get_finished_spans()
    assert "azure.cosmosdb.operation.request_count" not in operation.attributes


@pytest.mark.parametrize("failure", ["invalid-json", "hook", "metadata", "transport", "unavailable", "only-424"])
def test_batch_span_marks_errors_before_and_after_the_response(batch, spans, failure):
    """The batch span is marked as failed whenever the call raises."""
    trace, exporter = spans
    hook = Mock()
    if failure == "invalid-json":
        batch.send.return_value = _reply(b"invalid")
        expected = json.JSONDecodeError
    elif failure == "unavailable":
        batch.send.return_value = _reply(b'{"message":"busy"}', 503)
        expected = CosmosHttpResponseError
    elif failure == "only-424":
        batch.send.return_value = _reply([{"statusCode": 424}], 207)
        expected = RuntimeError
    elif failure == "hook":
        hook.side_effect = ValueError("hook failed")
        expected = ValueError
    elif failure == "metadata":
        batch.send.side_effect = _DriverResponseError(_reply(b'{"message":"missing"}', 404))
        expected = CosmosResourceNotFoundError
    else:
        batch.send.side_effect = ConnectionError("failed")
        expected = ServiceResponseError
    with pytest.raises(expected) as caught:
        batch.call(tracing_options={"enabled": True}, response_hook=hook)
    if failure in ("metadata", "transport"):
        assert caught.value.__cause__ is batch.send.side_effect
    if failure == "hook":
        assert caught.value is hook.side_effect
    else:
        hook.assert_not_called()
    batch.send.assert_called_once()
    [operation] = exporter.get_finished_spans()
    assert operation.name == "ContainerProxy.execute_item_batch"
    assert operation.status.status_code == trace.StatusCode.ERROR


def test_disabled_tracing_does_not_request_batch_attempts(batch, spans):
    """With tracing off, no per-request details are collected."""
    trace, exporter = spans
    with trace.get_tracer("test").start_as_current_span("checkout"):
        assert batch.call(tracing_options={"enabled": False})[0]["statusCode"] == 201
    assert "include_attempts" not in batch.send.call_args.kwargs
    assert [span.name for span in exporter.get_finished_spans()] == ["checkout"]


def test_failed_batch_still_reports_its_requests(batch, spans):
    """When a batch fails, tracing still shows the request that was sent."""
    trace, exporter = spans
    failure = _DriverResponseError(_reply(b'{"message":"busy"}', 503))
    failure._cosmos_attempt_payload = {
        "schema_version": 2, "request_count": 1, "retained_request_count": 1, "complete": True,
        "incomplete_reasons": [], "status_code": 503,
        "attempts": [{"start_ns": 10, "end_ns": 20, "failed": True, "driver_status_code": 503,
                      "request_charge": 0, "execution_context": "main"}],
    }
    batch.send.side_effect = failure
    with trace.get_tracer("test").start_as_current_span("checkout"):
        with pytest.raises(CosmosHttpResponseError):
            batch.call(tracing_options={"enabled": True})
    attempt, operation, _ = exporter.get_finished_spans()
    assert attempt.name == "cosmosdb.request" and attempt.parent == operation.context
    assert operation.status.status_code == trace.StatusCode.ERROR


def test_unsampled_parent_does_not_request_batch_attempts(batch, spans):
    """A parent span that is not being recorded does not ask for per-request details."""
    trace, _ = spans
    parent = trace.NonRecordingSpan(trace.SpanContext(1, 1, is_remote=False))
    with trace.use_span(parent):
        assert batch.call(tracing_options={"enabled": True})[0]["statusCode"] == 201
    assert "include_attempts" not in batch.send.call_args.kwargs


def test_batch_without_time_limit_sends_none_and_keeps_driver_timeout(batch):
    """With no time limit, none is sent, and a timeout from the connection is raised unchanged."""
    batch.connection.item_client._default_timeout = None
    failure = TimeoutError("connection timed out")
    batch.send.side_effect = failure
    with pytest.raises(TimeoutError) as caught:
        batch.call(timeout=None)
    assert caught.value is failure
    assert "timeout_seconds" not in batch.send.call_args.kwargs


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
def test_async_batch_cancellation_drains_binding_call(timeout):
    """Cancelling an async batch waits for the in-flight request to stop."""
    batch = _Batch(True)
    batch.connection.item_client._default_timeout = None
    hook = Mock()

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
            [("create", (ITEM,))], "bank", timeout=timeout, response_hook=hook,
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
    hook.assert_not_called()


def test_hook_can_run_another_batch():
    """The response hook can run another batch, and each call keeps its own result and headers."""
    batch = _Batch(False)
    inner_headers = {"x-ms-request-charge": "1.0", "x-ms-session-token": "0:2"}
    batch.send.side_effect = [
        _reply([{"statusCode": 201}]),
        (200, 0, inner_headers.copy(), b'[{"statusCode":200}]', None),
    ]
    seen = []

    def hook(headers, result):
        seen.append((dict(headers), list(result)))
        if len(seen) == 1:
            assert batch.call([("read", ("a",))]) == [{"statusCode": 200}]

    result = batch.call(response_hook=hook)
    assert result == [{"statusCode": 201}]
    assert result.get_response_headers() == HEADERS
    assert seen == [(HEADERS, [{"statusCode": 201}])]
    assert batch.send.call_count == 2
