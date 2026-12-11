# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Offline checks for single-item writes through the sync and async clients.

A fake replaces the compiled extension, so each test can see exactly what would
have been sent, and a test clock controls how much of the time limit is used
before the write starts.
"""

import asyncio
from collections import UserDict
from collections.abc import Mapping
from concurrent.futures import Future
from functools import partial
import json
import logging
import time
from types import MappingProxyType, SimpleNamespace
from unittest.mock import AsyncMock, Mock

from azure.core import MatchConditions
from azure.core.exceptions import ServiceResponseError
import pytest

from azure.cosmos._backend import _write_request, item_client as item_client_module
from azure.cosmos._backend.item_client import ItemOperationClient, _finish
from azure.cosmos._backend.partition_key_input import BindingPartitionKey
from azure.cosmos._cosmos_client_connection import CosmosClientConnection
from azure.cosmos.aio._container import ContainerProxy as AsyncContainerProxy
from azure.cosmos.container import ContainerProxy
from azure.cosmos.exceptions import (
    CosmosAccessConditionFailedError, CosmosClientTimeoutError, CosmosHttpResponseError, CosmosResourceExistsError,
    CosmosResourceNotFoundError,
)
from azure.cosmos.partition_key import NonePartitionKeyValue, NullPartitionKeyValue, _Empty, _Undefined

pytestmark = pytest.mark.cosmosEmulator

CONTAINER_LINK = "dbs/db1/colls/coll1"
HEADERS = {"etag": '"v2"', "x-ms-request-charge": "1"}
NOT_A_NUMBER = float("nan")


class _ResponseError(Exception):
    pass


class _Writes:
    """Calls a public write method and records what reaches the fake extension."""

    def __init__(self, asynchronous, monkeypatch):
        self.asynchronous = asynchronous
        self.now = 1000.0
        self.setup_delay = 0
        self.sent = []
        self.acquired = 0
        self.raise_on_send = None
        self.reply = None
        self.on_acquire = None
        clock = SimpleNamespace(monotonic=lambda: self.now)
        monkeypatch.setattr(item_client_module, "time", clock)
        monkeypatch.setattr(_write_request, "time", clock)
        self.client = ItemOperationClient({})
        self.session = SimpleNamespace(
            get_session_token=Mock(return_value=None), get_session_token_async=AsyncMock(return_value=None),
        )
        self.connection = SimpleNamespace(
            default_headers={}, session=None, _item_session=None, UseMultipleWriteLocations=False,
            connection_policy=SimpleNamespace(ResponsePayloadOnWriteDisabled=False),
            _container_properties_cache={CONTAINER_LINK: {"_rid": "rid1", "partitionKey": {
                "paths": ["/pk"], "kind": "Hash", "version": 2}}},
            _enable_compact_utf8_item_writes=False, _routing_map_provider=None, item_client=self.client,
        )
        for name in ("_ExtractPartitionKey", "_retrieve_partition_key"):
            setattr(self.connection, name, partial(getattr(CosmosClientConnection, name), self.connection))
        self.proxy = SimpleNamespace(container_link=CONTAINER_LINK, client_connection=self.connection)
        self.fake_module = fake_module = SimpleNamespace(
            _DriverResponseError=_ResponseError, _DriverTransportError=ConnectionError,
        )
        for op in ("create_item", "upsert_item", "replace_item", "patch_item", "delete_item",
                   "delete_all_items_by_partition_key"):
            setattr(fake_module, op, self._send)
            setattr(fake_module, op + "_async", self._send_async)
        future = Future()
        future.set_result("handle")

        def acquire(*_):
            self.acquired += 1
            self.now += self.setup_delay
            if self.on_acquire is not None:
                self.on_acquire()
            return fake_module, future

        self.client._acquire = acquire

    def _send(self, _handle, prepared, **options):
        self.sent.append((prepared, options))
        if self.raise_on_send is not None:
            raise self.raise_on_send
        if self.reply is not None:
            return self.reply
        if prepared.op in ("delete_item", "delete_all_items_by_partition_key"):
            return 204, 0, dict(HEADERS), b"", None
        body = b"" if prepared.settings.no_response else prepared.body_bytes
        if prepared.op == "patch_item" and body:
            body = json.dumps({"id": "item1", "pk": "pk1", "n": 2}).encode()
        return 200, 0, dict(HEADERS), body, None

    async def _send_async(self, handle, prepared, **options):
        return self._send(handle, prepared, **options)

    def call(self, operation, *args, **kwargs):
        proxy_type = AsyncContainerProxy if self.asynchronous else ContainerProxy
        result = getattr(proxy_type, operation)(self.proxy, *args, **kwargs)
        return asyncio.run(result) if self.asynchronous else result

    @property
    def nothing_sent(self):
        return self.acquired == 0 and self.sent == []


@pytest.fixture(params=[False, True], ids=["sync", "async"])
def writes(request, monkeypatch):
    return _Writes(request.param, monkeypatch)


def _item(**fields):
    return {"id": "item1", "pk": "pk1", **fields}


@pytest.mark.parametrize("source", ["keyword", "request_options", "feed_options"])
def test_replace_passes_only_remaining_time(writes, source):
    options = {"timeout": 5}
    kwargs = options if source == "keyword" else {source: options}
    writes.setup_delay = 2
    writes.call("replace_item", "item1", _item(n=1), **kwargs)
    [(_, sent_options)] = writes.sent
    assert sent_options["timeout_seconds"] == pytest.approx(3)
    assert options == {"timeout": 5}


@pytest.mark.parametrize("options,expected", [
    ({}, 10),
    ({"timeout": None}, 10),
    ({"request_options": {"timeout": None}}, 10),
    ({"timeout": None, "request_options": {"timeout": 3}}, 10),
    ({"request_options": {"timeout": 3}}, 3),
])
def test_write_time_limit_of_none_uses_client_default(writes, options, expected):
    writes.client._default_timeout = 10
    writes.call("upsert_item", _item(), **options)
    [(_, sent_options)] = writes.sent
    assert sent_options["timeout_seconds"] == pytest.approx(expected)

def test_replace_not_sent_when_setup_uses_all_the_time(writes):
    hook = Mock()
    writes.setup_delay = 6
    with pytest.raises(CosmosClientTimeoutError):
        writes.call("replace_item", "item1", _item(n=1), timeout=5, response_hook=hook)
    assert writes.sent == []
    hook.assert_not_called()


def test_replace_with_no_response_keeps_headers_and_calls_hook_once(writes):
    hook = Mock()
    result = writes.call("replace_item", "item1", _item(n=1), no_response=True, response_hook=hook)
    assert result == {}
    assert result.get_response_headers()["etag"] == '"v2"'
    [(prepared, _)] = writes.sent
    assert prepared.settings.no_response is True
    hook.assert_called_once()
    assert hook.call_args.args[0]["etag"] == '"v2"'
    assert hook.call_args.args[1] == {}


@pytest.mark.parametrize("timeout", [-1, NOT_A_NUMBER, float("inf"), 2**64, "1", True])
@pytest.mark.parametrize("nested", [False, True], ids=["keyword", "request_options"])
def test_patch_rejects_invalid_timeout_before_sending(writes, timeout, nested):
    kwargs = {"request_options": {"timeout": timeout}} if nested else {"timeout": timeout}
    error = TypeError if isinstance(timeout, (bool, str)) else ValueError
    with pytest.raises(error, match="timeout"):
        writes.call("patch_item", "item1", "pk1", [{"op": "set", "path": "/n", "value": 2}], **kwargs)
    assert writes.nothing_sent


@pytest.mark.parametrize("setup_delay", [2, 1], ids=["setup_overruns", "setup_uses_all"])
def test_patch_time_limit_covers_setup(writes, setup_delay):
    hook = Mock()
    writes.setup_delay = setup_delay
    with pytest.raises(CosmosClientTimeoutError):
        writes.call("patch_item", "item1", "pk1", [{"op": "set", "path": "/n", "value": 2}],
                    timeout=1, response_hook=hook)
    assert writes.sent == []
    hook.assert_not_called()


def test_patch_gets_the_time_left_after_setup(writes):
    writes.setup_delay = 0.75
    writes.call("patch_item", "item1", "pk1", [{"op": "set", "path": "/n", "value": 2}], timeout=1)
    [(prepared, options)] = writes.sent
    assert options["timeout_seconds"] == pytest.approx(0.25)
    assert not hasattr(prepared, "deadline")


def test_patch_timing_out_after_sending_skips_the_hook(writes):
    hook = Mock()
    writes.raise_on_send = TimeoutError("time limit reached")
    with pytest.raises(CosmosClientTimeoutError):
        writes.call("patch_item", "item1", "pk1", [{"op": "set", "path": "/n", "value": 2}],
                    timeout=1, response_hook=hook)
    assert len(writes.sent) == 1
    hook.assert_not_called()


@pytest.mark.parametrize("kwargs,error", [
    ({"populate_query_metrics": True}, TypeError),
    ({"populate_query_metrics": False}, TypeError),
    ({"etag": False}, TypeError),
    ({"match_condition": False}, TypeError),
    ({"match_condition": MatchConditions.IfNotModified}, TypeError),
    ({"etag": '"v1"'}, TypeError),
    ({"if_match": '"v1"'}, TypeError),
    ({"if_none_match": "*"}, TypeError),
    ({"access_condition": {"type": "IfMatch", "condition": '"v1"'}}, TypeError),
    ({"initial_headers": {"If-Match": '"v1"'}}, TypeError),
    ({"request_options": {"accessCondition": {"type": "IfMatch", "condition": '"v1"'}}}, TypeError),
    ({"retry_write": 1}, TypeError),
    ({"availability_strategy": False}, TypeError),
    ({"pre_trigger_include": "trigger"}, TypeError),
    ({"connection_timeout": 2}, TypeError),
])
def test_create_rejects_options_before_sending(writes, kwargs, error):
    hook = Mock()
    before = repr(kwargs)
    with pytest.raises(error):
        writes.call("create_item", _item(), response_hook=hook, **kwargs)
    assert repr(kwargs) == before
    assert writes.nothing_sent
    hook.assert_not_called()


@pytest.mark.parametrize("body,error", [
    (None, TypeError), ([], TypeError),
    ({}, ValueError), ({"id": ""}, ValueError), ({"id": None}, ValueError),
    ({"id": 42}, TypeError), ({"id": "bad/id"}, ValueError), ({"id": "bad "}, ValueError),
    ({"id": "item1", "value": NOT_A_NUMBER}, ValueError),
    ({"id": "item1", "value": object()}, TypeError),
    ("{}", TypeError), ({"id": False}, TypeError), ({"id": "item1", "value": float("inf")}, ValueError),
])
def test_create_rejects_invalid_body_before_sending(writes, body, error):
    with pytest.raises(error):
        writes.call("create_item", body)
    assert writes.nothing_sent


def test_create_does_not_change_the_callers_body_or_options(writes):
    original = _item()
    options = {"initialHeaders": {"x-customer": "kept"}}
    result = writes.call("create_item", MappingProxyType(original), request_options=options)
    assert result == original
    assert original == _item()
    assert options == {"initialHeaders": {"x-customer": "kept"}}


def test_automatic_id_is_added_before_the_partition_key_is_read(writes):
    # With multiple write regions the SDK reads the partition key from the body
    # to look up a session token, so the generated id must already be there.
    writes.connection.session = writes.session
    writes.connection.UseMultipleWriteLocations = True
    writes.connection._container_properties_cache[CONTAINER_LINK]["partitionKey"]["paths"] = ["/id"]
    body = {"pk": "pk1", "nested": {"value": 1}}
    result = writes.call("create_item", body, enable_automatic_id_generation=True)
    assert body == {"pk": "pk1", "nested": {"value": 1}}
    generated = result["id"]
    assert isinstance(generated, str) and generated
    [(prepared, _)] = writes.sent
    assert json.loads(prepared.body_bytes)["id"] == generated
    assert prepared.item_id == generated
    lookup = writes.session.get_session_token_async if writes.asynchronous else writes.session.get_session_token
    lookup.assert_called_once()
    assert lookup.call_args.args[1] == generated


@pytest.mark.parametrize("body,error", [
    ({"pk": "pk1"}, ValueError), ({"id": "", "pk": "pk1"}, ValueError),
    ({"id": 42, "pk": "pk1"}, TypeError), ({"id": "bad/id", "pk": "pk1"}, ValueError),
    ({"id": True, "pk": "pk1"}, TypeError), ({"id": ["doc"], "pk": "pk1"}, TypeError),
    ({"id": "doc ", "pk": "pk1"}, ValueError),
])
def test_upsert_rejects_invalid_id_before_sending(writes, body, error):
    with pytest.raises(error):
        writes.call("upsert_item", body)
    assert writes.nothing_sent

def test_condition_in_feed_options_is_sent_when_request_options_is_empty(writes):
    condition = {"type": "IfMatch", "condition": '"v1"'}
    writes.call("replace_item", "item1", _item(n=1), request_options={}, feed_options={"accessCondition": condition})
    [(prepared, _)] = writes.sent
    assert prepared.settings.item.if_match == '"v1"'


@pytest.mark.parametrize("operation,kwargs,error,message", [
    ("replace_item", {"request_options": {"accessCondition": {"type": "IfNoneMatch", "condition": '"v1"'}}},
     TypeError, r"replace_item\(\) does not support If-None-Match conditions"),
    ("create_item", {"request_options": {"accessCondition": {"type": "IfMatch", "condition": '"v1"'}}},
     TypeError, r"create_item\(\) does not support ETag conditions"),
    ("replace_item", {"request_options": {"accessCondition": {"type": "IfMatch", "condition": 1}}},
     TypeError, "An If-Match value must be a string"),
    ("replace_item", {"request_options": {"accessCondition": {"type": "IfMatch", "condition": "  "}}},
     ValueError, "An If-Match value must not be empty"),
    ("replace_item", {"request_options": {"accessCondition": {"type": "IfMatch", "condition": '"v1"'}},
                      "feed_options": {"accessCondition": {"type": "IfMatch", "condition": '"v2"'}}},
     TypeError, r"replace_item\(\) received conflicting If-Match values"),
])
def test_invalid_conditions_are_rejected_before_sending(writes, operation, kwargs, error, message):
    args = (_item(),) if operation == "create_item" else ("item1", _item(n=1))
    with pytest.raises(error, match=message):
        writes.call(operation, *args, **kwargs)
    assert writes.nothing_sent

_PATCH = [{"op": "set", "path": "/n", "value": 2}]
_ALL_WRITES = ["create_item", "upsert_item", "replace_item", "patch_item", "delete_item"]
_TARGETED = ["replace_item", "patch_item", "delete_item"]
_CONDITIONAL = ["upsert_item", "replace_item", "patch_item", "delete_item"]
_CONDITION = {"type": "IfMatch", "condition": '"v1"'}


def _args(operation):
    return {
        "create_item": (_item(),),
        "upsert_item": (_item(),),
        "replace_item": ("item1", _item(n=1)),
        "patch_item": ("item1", "pk1", [dict(op) for op in _PATCH]),
        "delete_item": ("item1", "pk1"),
    }[operation]


@pytest.mark.parametrize("operation", _ALL_WRITES)
@pytest.mark.parametrize("kwargs", [
    {"retry_write": False}, {"request_options": {"retry_write": 1}}, {"feed_options": {"retry_write": 1}},
    {"connection_timeout": 2}, {"request_options": {"read_timeout": 2}},
    {"raw_request_hook": None}, {"raw_response_hook": None},
    {"pre_trigger_include": None}, {"post_trigger_include": "audit"},
    {"request_options": {"preTriggerInclude": "audit"}},
    {"initial_headers": {"X-MS-DOCUMENTDB-PRE-TRIGGER-EXCLUDE": "audit"}},
    {"feed_options": {"initialHeaders": {"x-ms-documentdb-post-trigger-exclude": "audit"}}},
    {"availability_strategy": True}, {"request_options": {"availabilityStrategy": {"threshold_ms": 5}}},
    {"feed_options": {"availabilityStrategy": None}},
    {"populate_query_metrics": None}, {"request_options": {"populateQueryMetrics": False}},
    {"read_consistency_strategy": "Session"},
    {"retry_total": 0}, {"request_options": {"retry_backoff_max": 1}}, {"feed_options": {"retry_on_methods": None}},
    {"proxy": None}, {"feed_options": {"proxy": "http://unused.invalid:3128"}}, {"stream": False},
    {"request_options": {"stream": True}}, {"retry_writes": 1}, {"unknown_setting": False}, {"tracing_enable": False},
])
def test_unsupported_options_are_rejected_before_sending(writes, operation, kwargs):
    hook = Mock()
    before = repr(kwargs)
    with pytest.raises(TypeError):
        writes.call(operation, *_args(operation), response_hook=hook, **kwargs)
    assert repr(kwargs) == before
    assert writes.nothing_sent
    hook.assert_not_called()


@pytest.mark.parametrize("operation,kwargs", [
    (operation, kwargs)
    for operation in _ALL_WRITES
    for kwargs in (
        {"filter_predicate": "FROM c"}, {"request_options": {"filterPredicate": "FROM c"}},
        {"patch_operations": []}, {"enable_automatic_id_generation": True}, {"indexing_directive": 1},
        {"request_options": {"indexingDirective": 1}}, {"max_item_count": 1}, {"request_options": {"maxItemCount": 1}},
        {"continuation": "next-page"}, {"is_query_plan_request": True}, {"item_id": "another-item"},
        {"max_integrated_cache_staleness_in_ms": 1000},
        {"request_options": {"maxIntegratedCacheStaleness": 1000}},
        {"offer_enable_ru_per_minute_throughput": True}, {"no_response": False},
        {"request_options": {"responsePayloadOnWriteDisabled": True}},
    )
    if not (operation == "patch_item" and set(kwargs) & {"filter_predicate", "patch_operations"})
    and not (operation == "patch_item" and kwargs.get("request_options", {}).get("filterPredicate"))
    and not (operation == "create_item" and set(kwargs) & {"enable_automatic_id_generation", "indexing_directive"})
    and not (operation == "create_item" and "indexingDirective" in kwargs.get("request_options", {}))
    and not (operation != "delete_item" and ("no_response" in kwargs or "responsePayloadOnWriteDisabled"
                                              in kwargs.get("request_options", {})))
])
def test_options_for_other_operations_are_rejected_before_sending(writes, operation, kwargs):
    with pytest.raises(TypeError):
        writes.call(operation, *_args(operation), **kwargs)
    assert writes.nothing_sent


@pytest.mark.parametrize("operation,header", [
    (operation, header)
    for operation in _ALL_WRITES
    for header in ("If-None-Match", "If-Match")
    if not (header == "If-Match" and operation != "create_item")
])
@pytest.mark.parametrize("source", ["initial_headers", "request_options", "feed_options", "nested_headers"])
def test_headers_for_other_operations_are_rejected_before_sending(writes, operation, header, source):
    headers = {header: "1"}
    kwargs = {"request_options": {"initialHeaders": headers}} if source == "nested_headers" else {source: headers}
    with pytest.raises(TypeError, match=f"(?i){header}"):
        writes.call(operation, *_args(operation), **kwargs)
    assert headers == {header: "1"}
    assert writes.nothing_sent


@pytest.mark.parametrize("operation", _ALL_WRITES)
@pytest.mark.parametrize("timeout", [0, 0.5])
def test_timeout_below_one_second_is_raised_to_one_second(writes, operation, timeout):
    """A timeout of zero or a fraction of a second is used as one second."""
    writes.call(operation, *_args(operation), timeout=timeout)
    [(prepared, _)] = writes.sent
    assert prepared.settings.timeout_seconds == 1


@pytest.mark.parametrize("operation", _ALL_WRITES)
@pytest.mark.parametrize("header", ["x-ms-documentdb-populatequerymetrics", "X-MS-MAX-ITEM-COUNT"])
@pytest.mark.parametrize("source", ["initial_headers", "request_options", "feed_options", "nested_headers"])
def test_query_headers_are_not_rejected(writes, operation, header, source):
    """A write accepts headers that are usually sent with queries, so callers can share one set of headers.

    The write sends the header on, wherever the caller passed it.
    """
    headers = {header: "true"}
    kwargs = {"request_options": {"initialHeaders": headers}} if source == "nested_headers" else {source: headers}
    writes.call(operation, *_args(operation), **kwargs)
    [(prepared, _)] = writes.sent
    assert prepared.headers[header.lower()] == "true"
    assert headers == {header: "true"}


@pytest.mark.parametrize("operation", _ALL_WRITES)
@pytest.mark.parametrize("name", ["etag", "match_condition", "if_match", "if_none_match", "access_condition"])
def test_conditions_set_to_none_are_ignored(writes, operation, name):
    writes.call(operation, *_args(operation), **{name: None})
    [(prepared, _)] = writes.sent
    assert prepared.settings.item.if_match is None
    assert "if-match" not in prepared.headers and "if-none-match" not in prepared.headers


@pytest.mark.parametrize("operation", _CONDITIONAL)
@pytest.mark.parametrize("kwargs,expected", [
    ({"etag": '"v1"', "match_condition": MatchConditions.IfNotModified}, '"v1"'),
    ({"match_condition": MatchConditions.IfPresent}, "*"),
    ({"if_match": '"v1"'}, '"v1"'),
    ({"access_condition": _CONDITION}, '"v1"'),
    ({"request_options": {"accessCondition": _CONDITION}}, '"v1"'),
    ({"feed_options": {"accessCondition": _CONDITION}}, '"v1"'),
    ({"initial_headers": {"IF-MATCH": '"v1"'}}, '"v1"'),
    ({"request_options": {"If-Match": '"v1"'}}, '"v1"'),
    ({"request_options": {"initialHeaders": {"If-Match": '"v1"'}}}, '"v1"'),
])
def test_every_if_match_spelling_is_sent(writes, operation, kwargs, expected):
    writes.call(operation, *_args(operation), **kwargs)
    [(prepared, _)] = writes.sent
    assert prepared.settings.item.if_match == expected
    assert "if-match" not in prepared.headers


@pytest.mark.parametrize("operation", _CONDITIONAL)
@pytest.mark.parametrize("kwargs,error,message", [
    ({"etag": '"v1"'}, ValueError, "'etag' specified without 'match_condition'."),
    ({"match_condition": MatchConditions.IfNotModified}, ValueError, "'match_condition' specified without 'etag'."),
    ({"match_condition": MatchConditions.IfModified}, ValueError, "'match_condition' specified without 'etag'."),
    ({"match_condition": "invalid"}, TypeError, "Invalid match condition: invalid"),
    ({"etag": 1, "match_condition": MatchConditions.IfNotModified}, TypeError, "etag must be a string."),
    ({"match_condition": MatchConditions.IfMissing}, TypeError, "does not support If-None-Match conditions."),
    ({"etag": '"v1"', "match_condition": MatchConditions.IfModified}, TypeError,
     "does not support If-None-Match conditions."),
])
def test_incomplete_or_unsupported_match_conditions_are_rejected(writes, operation, kwargs, error, message):
    with pytest.raises(error) as raised:
        writes.call(operation, *_args(operation), **kwargs)
    assert str(raised.value).endswith(message)
    assert writes.nothing_sent


@pytest.mark.parametrize("operation", _ALL_WRITES)
@pytest.mark.parametrize("header", ["Accept", "Cache-Control", "uSeR-aGeNt", "x-ms-version", "x-custom-header"])
@pytest.mark.parametrize("source", ["initial_headers", "request_options", "feed_options"])
def test_standard_and_custom_headers_are_sent(writes, operation, header, source):
    headers = {header: "custom"}
    kwargs = {"initial_headers": headers} if source == "initial_headers" else {source: {"initialHeaders": headers}}
    writes.call(operation, *_args(operation), **kwargs)
    [(prepared, _)] = writes.sent
    assert prepared.headers[header.lower()] == "custom"
    assert headers == {header: "custom"}


@pytest.mark.parametrize("operation", _ALL_WRITES)
@pytest.mark.parametrize("client_headers,request_headers,expected", [
    ({"X-Client": "client", "X-Shared": "client"}, None, {"x-client": "client", "x-shared": "client"}),
    ({"X-Client": "client", "X-Shared": "client"}, {"X-Shared": "request"},
     {"x-client": "client", "x-shared": "request"}),
    # The cache age applies only to reads, so a write leaves it out.
    ({"X-Client": "client", "x-ms-dedicatedgateway-max-age": "700"}, None, {"x-client": "client"}),
])
def test_client_headers_are_kept_next_to_request_headers(writes, operation, client_headers, request_headers, expected):
    writes.client._config["headers"] = client_headers
    writes.call(operation, *_args(operation), initial_headers=request_headers)
    [(prepared, _)] = writes.sent
    assert prepared.headers == expected


@pytest.mark.parametrize("asynchronous", [False, True], ids=["sync", "async"])
def test_create_headers_on_wire(asynchronous):
    """A create leaves out the client's cache age, and the indexing option wins over a raw header."""
    from _failover_test_gateway import failover_gateway
    from azure.cosmos import CosmosClient
    from azure.cosmos.aio import CosmosClient as AsyncClient

    raw = {"initial_headers": {"x-ms-indexing-directive": "Exclude"}}
    requests = [{}, {**raw, "indexing_directive": 0}, {**raw, "indexing_directive": "Include"}, raw]
    client_headers = {"x-ms-dedicatedgateway-max-age": "700", "x-custom-client-header": "kept"}
    received = []
    with failover_gateway(201, write_headers=received) as (options, _, _item):
        if asynchronous:
            async def create():
                async with AsyncClient(**options, headers=client_headers) as client:
                    container = client.get_database_client("db").get_container_client("coll")
                    for number, kwargs in enumerate(requests):
                        await container.create_item({"id": f"item{number}", "pk": "pk"}, **kwargs)

            asyncio.run(create())
        else:
            with CosmosClient(**options, headers=client_headers) as client:
                container = client.get_database_client("db").get_container_client("coll")
                for number, kwargs in enumerate(requests):
                    container.create_item({"id": f"item{number}", "pk": "pk"}, **kwargs)
    assert [headers.get("x-ms-dedicatedgateway-max-age") for headers in received] == [None] * 4
    assert [headers.get("x-custom-client-header") for headers in received] == ["kept"] * 4
    # 0 means the container's default, which is sent as no header.
    assert [headers.get("x-ms-indexing-directive") for headers in received] == [None, None, "Include", "Exclude"]


@pytest.mark.parametrize("source", ["request_options", "feed_options"])
def test_supported_nested_create_options_are_sent(writes, source):
    options = MappingProxyType({
        "partitionKey": "pk1", "indexingDirective": "Include", "sessionToken": "0:-1#1", "throughputBucket": 7,
        "contentType": "application/json", "responsePayloadOnWriteDisabled": False, "timeout": 5,
        "x-ms-custom": "value", "x-ms-activity-id": "create-activity",
    })
    before = dict(options)
    result = writes.call("create_item", _item(), **{source: options})
    assert result["id"] == "item1"
    assert dict(options) == before
    [(prepared, sent_options)] = writes.sent
    settings = prepared.settings
    assert settings.item.indexing_directive == "Include"
    assert settings.session_token == "0:-1#1"
    assert settings.throughput_bucket == 7
    assert settings.activity_id == "create-activity"
    assert settings.resource.content_type == "application/json"
    assert settings.no_response is False
    assert prepared.partition_key == BindingPartitionKey("components", ("pk1",))
    assert prepared.headers["x-ms-custom"] == "value"
    assert sent_options["timeout_seconds"] == 5


def test_supported_create_request_and_logging_options_are_sent(writes):
    hook = Mock()
    options = {"priorityLevel": "Low"}
    result = writes.call(
        "create_item", _item(), request_options=options, priority="High", timeout=5, response_hook=hook,
        initial_headers={"x-ms-custom": "value"}, tracing_options={"enabled": False},
        tracing_attributes={"test": "create"}, logger=logging.getLogger(__name__), logging_enable=False,
    )
    assert result["id"] == "item1"
    assert options == {"priorityLevel": "Low"}
    [(prepared, sent_options)] = writes.sent
    assert prepared.settings.priority == "High"
    assert prepared.headers["x-ms-custom"] == "value"
    assert sent_options["timeout_seconds"] == 5
    hook.assert_called_once()


@pytest.mark.parametrize("operation", _ALL_WRITES)
@pytest.mark.parametrize("kwargs,priority,bucket", [
    ({}, "Low", 3),
    ({"priority": "High", "throughput_bucket": 5}, "High", 5),
    ({"request_options": {"priorityLevel": "High", "throughputBucket": 5}}, "High", 5),
    ({"priority": "High", "request_options": {"priorityLevel": "Low"}}, "High", 3),
    ({"priority": None, "throughput_bucket": 0}, "Low", 0),
])
def test_call_settings_win_over_client_priority_and_bucket(writes, operation, kwargs, priority, bucket):
    writes.connection.default_headers = {"x-ms-cosmos-priority-level": "Low", "x-ms-cosmos-throughput-bucket": 3}
    writes.call(operation, *_args(operation), **kwargs)
    [(prepared, _)] = writes.sent
    assert prepared.settings.priority == priority
    assert prepared.settings.throughput_bucket == bucket


@pytest.mark.parametrize("operation", _ALL_WRITES)
def test_priority_and_bucket_headers_replace_client_defaults(writes, operation):
    writes.connection.default_headers = {"x-ms-cosmos-priority-level": "Low", "x-ms-cosmos-throughput-bucket": 3}
    writes.call(operation, *_args(operation), initial_headers={
        "x-ms-cosmos-priority-level": "High", "x-ms-cosmos-throughput-bucket": "7"})
    [(prepared, _)] = writes.sent
    assert prepared.headers["x-ms-cosmos-priority-level"] == "High"
    assert prepared.headers["x-ms-cosmos-throughput-bucket"] == "7"
    assert prepared.settings.priority is None
    assert prepared.settings.throughput_bucket is None


@pytest.mark.parametrize("operation", ["create_item", "upsert_item", "replace_item", "patch_item"])
@pytest.mark.parametrize("kwargs,expected", [
    ({}, True),
    ({"no_response": False}, False),
    ({"request_options": {"responsePayloadOnWriteDisabled": False}}, False),
    ({"no_response": False, "request_options": {"responsePayloadOnWriteDisabled": True}}, False),
])
def test_call_no_response_setting_wins_over_client_default(writes, operation, kwargs, expected):
    writes.connection.connection_policy.ResponsePayloadOnWriteDisabled = True
    writes.call(operation, *_args(operation), **kwargs)
    [(prepared, _)] = writes.sent
    assert prepared.settings.no_response is expected


def test_feed_options_are_ignored_when_request_options_are_given(writes):
    ignored = {"maxItemCount": 1, "timeout": 9, "responsePayloadOnWriteDisabled": True, "throughputBucket": 9}
    result = writes.call("create_item", _item(), request_options=None, feed_options=ignored)
    assert result["id"] == "item1"
    assert ignored == {"maxItemCount": 1, "timeout": 9, "responsePayloadOnWriteDisabled": True, "throughputBucket": 9}
    writes.call("create_item", _item(), request_options={"timeout": 3}, feed_options=ignored)
    [(first, first_options), (second, second_options)] = writes.sent
    assert first.settings.throughput_bucket is None and first.settings.no_response is None
    assert first_options.get("timeout_seconds") is None
    assert second_options["timeout_seconds"] == 3
    assert second.settings.no_response is None


@pytest.mark.parametrize("operation", _ALL_WRITES)
@pytest.mark.parametrize("hook", [False, 0, "hook", {}, 42])
def test_hooks_that_cannot_be_called_are_rejected_before_sending(writes, operation, hook):
    with pytest.raises(TypeError, match="response_hook must be a synchronous callable"):
        writes.call(operation, *_args(operation), response_hook=hook)
    assert writes.nothing_sent


async def _async_hook(headers, body):
    pass


async def _async_generator_hook(headers, body):
    yield


class _AsyncCallable:
    async def __call__(self, headers, body):
        pass


@pytest.mark.parametrize("operation", _ALL_WRITES)
@pytest.mark.parametrize("hook", [
    _async_hook, AsyncMock(), partial(_async_hook), partial(partial(_async_hook, {})), _AsyncCallable(),
    _async_generator_hook,
], ids=["function", "mock", "partial", "nested_partial", "callable_object", "generator"])
def test_async_hooks_are_rejected_before_sending(writes, operation, hook):
    with pytest.raises(TypeError, match="response_hook must be a synchronous callable"):
        writes.call(operation, *_args(operation), response_hook=hook)
    assert writes.nothing_sent


@pytest.mark.parametrize("operation", _ALL_WRITES)
def test_hook_that_returns_an_awaitable_fails_after_one_send(writes, operation):
    with pytest.raises(TypeError, match="response_hook must be synchronous"):
        writes.call(operation, *_args(operation), response_hook=lambda headers, body: _async_hook(headers, body))
    assert len(writes.sent) == 1


class _SyncCallable:
    def __init__(self):
        self.calls = []

    def __call__(self, headers, body):
        self.calls.append((headers, body))


@pytest.mark.parametrize("operation", _ALL_WRITES)
@pytest.mark.parametrize("wrap", [False, True], ids=["callable_object", "partial"])
def test_sync_hook_runs_once_with_headers_and_body(writes, operation, wrap):
    target = _SyncCallable()
    hook = partial(target) if wrap else target
    result = writes.call(operation, *_args(operation), response_hook=hook)
    [(headers, body)] = target.calls
    assert headers["etag"] == '"v2"'
    if operation == "delete_item":
        assert result is None and body is None
    else:
        assert body == result


class _FalsyHook:
    def __init__(self):
        self.calls = 0

    def __bool__(self):
        return False

    def __call__(self, headers, body):
        self.calls += 1
        headers["etag"] = "changed"
        body["added"] = True
        for value in body.values():
            if isinstance(value, dict):
                value["changed"] = True


@pytest.mark.parametrize("operation", ["create_item", "patch_item"])
def test_falsy_hook_gets_its_own_copies(writes, operation, monkeypatch):
    if operation == "patch_item":
        reply = {"id": "item1", "pk": "pk1", "nested": {"value": 1}}
        monkeypatch.setattr(writes, "reply", (200, 0, dict(HEADERS), json.dumps(reply).encode(), None))
        args = _args(operation)
    else:
        args = (_item(nested={"value": 1}),)
    hook = _FalsyHook()
    result = writes.call(operation, *args, response_hook=hook)
    assert hook.calls == 1
    assert result == _item(nested={"value": 1})
    assert result.get_response_headers()["etag"] == '"v2"'


@pytest.mark.parametrize("operation", _ALL_WRITES)
def test_hook_failure_is_raised_without_sending_again(writes, operation):
    failure = RuntimeError("hook failed")
    with pytest.raises(RuntimeError) as raised:
        writes.call(operation, *_args(operation), response_hook=Mock(side_effect=failure))
    assert raised.value is failure
    assert len(writes.sent) == 1


@pytest.mark.parametrize("operation", _ALL_WRITES)
@pytest.mark.parametrize("status,error_type", [
    (400, CosmosHttpResponseError), (404, CosmosResourceNotFoundError),
    (409, CosmosResourceExistsError), (412, CosmosAccessConditionFailedError),
])
def test_service_errors_keep_their_type_and_skip_the_hook(writes, operation, status, error_type):
    hook = Mock()
    writes.reply = (status, 0, {"etag": '"current"'}, b'{"message":"service said no"}', None)
    with pytest.raises(error_type) as raised:
        writes.call(operation, *_args(operation), response_hook=hook)
    assert raised.value.status_code == status
    assert "service said no" in raised.value.message
    assert raised.value.response.headers["etag"] == '"current"'
    assert len(writes.sent) == 1
    hook.assert_not_called()


@pytest.mark.parametrize("operation", _ALL_WRITES)
def test_failed_reply_replaces_the_last_response_headers(writes, operation):
    writes.reply = (200, 0, {"etag": '"previous"'}, b'{"id":"item1","pk":"pk1"}', None)
    writes.call(operation, *_args(operation))
    assert writes.connection.last_response_headers["etag"] == '"previous"'
    hook = Mock()
    writes.reply = (412, 0, {"etag": '"current"'}, b'{"message":"service said no"}', None)
    with pytest.raises(CosmosAccessConditionFailedError) as raised:
        writes.call(operation, *_args(operation), response_hook=hook)
    assert writes.connection.last_response_headers["etag"] == '"current"'
    assert writes.connection.last_response_headers is not raised.value.response.headers
    hook.assert_not_called()


@pytest.mark.parametrize("operation", _ALL_WRITES)
@pytest.mark.parametrize("failure,error_type", [
    (TimeoutError("write outcome unknown"), TimeoutError),
    (ConnectionError("connection dropped"), ServiceResponseError),
])
def test_failed_send_is_not_retried(writes, operation, failure, error_type):
    hook = Mock()
    writes.raise_on_send = failure
    with pytest.raises(error_type) as raised:
        writes.call(operation, *_args(operation), response_hook=hook)
    if error_type is TimeoutError:
        assert raised.value is failure
    assert len(writes.sent) == 1
    hook.assert_not_called()


@pytest.mark.parametrize("operation", ["create_item", "replace_item", "patch_item"])
def test_reading_the_reply_counts_against_the_time_limit(writes, operation, monkeypatch):
    hook = Mock()

    def slow_loads(text):
        writes.now += 2
        return json.loads(text)

    monkeypatch.setattr(item_client_module, "json", SimpleNamespace(loads=slow_loads))
    with pytest.raises(CosmosClientTimeoutError):
        writes.call(operation, *_args(operation), timeout=1, response_hook=hook)
    assert len(writes.sent) == 1
    hook.assert_not_called()


def test_async_create_reads_its_body_and_starts_its_time_limit_when_awaited(monkeypatch):
    writes = _Writes(True, monkeypatch)
    body = _item(n=1)
    pending = AsyncContainerProxy.create_item(writes.proxy, body, timeout=5)
    body["n"] = 2
    writes.now += 10
    result = asyncio.run(pending)
    assert result["n"] == 2
    [(prepared, options)] = writes.sent
    assert json.loads(prepared.body_bytes)["n"] == 2
    assert options["timeout_seconds"] == pytest.approx(5)


def test_async_write_cancelled_while_sending_skips_the_hook(monkeypatch):
    writes = _Writes(True, monkeypatch)
    hook = Mock()
    started = asyncio.Event()

    async def hang(handle, prepared, **options):
        writes.sent.append((prepared, options))
        started.set()
        await asyncio.sleep(3600)

    for op in _ALL_WRITES:
        setattr(writes.fake_module, op + "_async", hang)

    async def run():
        task = asyncio.ensure_future(AsyncContainerProxy.replace_item(
            writes.proxy, "item1", _item(n=1), response_hook=hook))
        await started.wait()
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    asyncio.run(run())
    assert len(writes.sent) == 1
    hook.assert_not_called()


def test_changes_made_during_setup_are_not_sent(writes):
    body = _item(nested={"value": 1})
    headers = {"x-ms-custom": "before"}
    regions = ["East US"]
    options = {"throughputBucket": 1}

    def change_inputs():
        body["nested"]["value"] = 2
        body["pk"] = "other"
        headers["x-ms-custom"] = "after"
        regions.append("West US")
        options["throughputBucket"] = 2

    writes.on_acquire = change_inputs
    writes.call("create_item", body, initial_headers=headers, excluded_locations=regions,
                request_options=MappingProxyType(options))
    [(prepared, _)] = writes.sent
    assert json.loads(prepared.body_bytes) == _item(nested={"value": 1})
    assert prepared.headers["x-ms-custom"] == "before"
    assert prepared.settings.excluded_locations == ("East US",)
    assert prepared.settings.throughput_bucket == 1


def test_patch_changes_made_during_setup_are_not_sent(writes):
    operations = [{"op": "set", "path": "/nested", "value": {"n": 1}}]

    def change_inputs():
        operations[0]["value"]["n"] = 2
        operations.append({"op": "remove", "path": "/other"})

    writes.on_acquire = change_inputs
    writes.call("patch_item", "item1", "pk1", operations, filter_predicate="FROM c WHERE c.n = 1")
    [(prepared, _)] = writes.sent
    assert json.loads(prepared.body_bytes) == {
        "operations": [{"op": "set", "path": "/nested", "value": {"n": 1}}],
        "condition": "FROM c WHERE c.n = 1",
    }


@pytest.mark.parametrize("operation", _ALL_WRITES)
def test_excluded_regions_are_sent_without_changing_the_callers_list(writes, operation):
    regions = ["East US", "West US"]
    writes.call(operation, *_args(operation), excluded_locations=regions)
    [(prepared, _)] = writes.sent
    assert prepared.settings.excluded_locations == ("East US", "West US")
    assert regions == ["East US", "West US"]


@pytest.mark.parametrize("operation", _ALL_WRITES)
def test_excluded_regions_given_as_text_are_rejected(writes, operation):
    with pytest.raises(TypeError, match="excluded_locations"):
        writes.call(operation, *_args(operation), excluded_locations="East US")
    assert writes.nothing_sent


class _Target(Mapping):
    def __init__(self, fields):
        self.fields = fields
        self.lookups = []

    def __getitem__(self, key):
        self.lookups.append(key)
        return self.fields[key]

    def __iter__(self):
        return iter(self.fields)

    def __len__(self):
        return len(self.fields)


def _with_target(operation, target):
    return (target,) + _args(operation)[1:]


@pytest.mark.parametrize("operation", _TARGETED)
@pytest.mark.parametrize("fields", [
    {"_self": "dbs/rid/colls/rid/docs/doc-rid/"},
    {"_self": "dbs/rid/colls/rid/docs/doc-rid/", "id": "other-id"},
], ids=["self_only", "self_and_id"])
def test_item_given_as_a_mapping_is_sent_to_its_self_link(writes, operation, fields):
    target = _Target(dict(fields))
    writes.call(operation, *_with_target(operation, target))
    [(prepared, _)] = writes.sent
    assert prepared.item_self_link == fields["_self"]
    assert prepared.item_id is None
    assert prepared.container_link == CONTAINER_LINK
    assert target.lookups == ["_self"]


@pytest.mark.parametrize("operation", _TARGETED)
def test_item_given_as_an_id_is_sent_by_id(writes, operation):
    writes.call(operation, *_args(operation))
    [(prepared, _)] = writes.sent
    assert prepared.item_id == "item1"
    assert prepared.item_self_link is None


@pytest.mark.parametrize("operation", _TARGETED)
@pytest.mark.parametrize("target,error", [
    ({"id": "item1"}, KeyError), ({"id": "item1", "_self": None}, TypeError), ({"_self": 42}, TypeError),
])
def test_item_mapping_without_a_valid_self_link_is_rejected(writes, operation, target, error):
    with pytest.raises(error):
        writes.call(operation, *_with_target(operation, target))
    assert writes.nothing_sent


@pytest.mark.parametrize("operation", _TARGETED)
@pytest.mark.parametrize("key", ["document_link", "_item_self_link"])
def test_keywords_cannot_change_the_target_item(writes, operation, key):
    with pytest.raises(TypeError):
        writes.call(operation, *_args(operation), **{key: "dbs/other/colls/other/docs/other"})
    assert writes.nothing_sent


def test_replace_targets_the_given_item_not_the_body_id(writes):
    writes.call("replace_item", "A", {"id": "B", "pk": "pk1"})
    [(prepared, _)] = writes.sent
    assert prepared.item_id == "A"
    assert json.loads(prepared.body_bytes)["id"] == "B"


def test_replace_does_not_add_a_missing_id(writes):
    body = {"pk": "pk1", "n": 1}
    writes.call("replace_item", "item1", body)
    [(prepared, _)] = writes.sent
    assert body == {"pk": "pk1", "n": 1}
    assert json.loads(prepared.body_bytes) == {"pk": "pk1", "n": 1}


@pytest.mark.parametrize("body", [UserDict(_item(n=1)), MappingProxyType(_item(n=1))], ids=["UserDict", "proxy"])
def test_replace_accepts_any_mapping_body(writes, body):
    result = writes.call("replace_item", "item1", body)
    assert result == _item(n=1)
    [(prepared, _)] = writes.sent
    assert json.loads(prepared.body_bytes) == _item(n=1)


@pytest.mark.parametrize("body", [
    '{"id": "item1", "pk": "pk1"}', b'{"id": "item1", "pk": "pk1"}', bytearray(b'{"id":"item1","pk":"pk1"}'),
], ids=["str", "bytes", "bytearray"])
def test_replace_sends_an_encoded_body_as_given(writes, body):
    writes.call("replace_item", "item1", body)
    [(prepared, _)] = writes.sent
    assert prepared.body_bytes == (body.encode() if isinstance(body, str) else bytes(body))
    assert prepared.item_id == "item1"


@pytest.mark.parametrize("item_id,error", [
    ("bad/id", ValueError), ("bad\\id", ValueError), ("bad#id", ValueError), ("bad?id", ValueError),
    ("bad ", ValueError), (42, TypeError),
])
def test_replace_rejects_an_invalid_body_id(writes, item_id, error):
    with pytest.raises(error):
        writes.call("replace_item", "item1", {"id": item_id, "pk": "pk1"})
    assert writes.nothing_sent


@pytest.mark.parametrize("operation", ["create_item", "upsert_item", "replace_item"])
def test_sent_bodies_are_compact_json(writes, operation):
    body = {"id": "item1", "pk": "pk1", "z": 1, "a": 99.5, "flags": [True, False, None],
            "nested": {"text": "caf\u00e9"}}
    args = ("item1", body) if operation == "replace_item" else (body,)
    writes.call(operation, *args)
    [(prepared, _)] = writes.sent
    assert prepared.body_bytes == (
        b'{"id":"item1","pk":"pk1","z":1,"a":99.5,"flags":[true,false,null],"nested":{"text":"caf\\u00e9"}}'
    )


@pytest.mark.parametrize("operation,args,kwargs", [
    ("create_item", ({"id": "item1", "pk": "pk1", "text": "日本"},), {}),
    ("upsert_item", ({"id": "item1", "pk": "pk1", "text": "日本"},), {}),
    ("replace_item", ("item1", {"id": "item1", "pk": "pk1", "text": "日本"}), {}),
    ("patch_item", ("item1", "pk1", [{"op": "set", "path": "/text", "value": "日本"}]), {}),
    ("patch_item", ("item1", "pk1", [{"op": "set", "path": "/n", "value": 1}]),
     {"filter_predicate": "FROM c WHERE c.text = '日本'"}),
])
def test_compact_utf8_setting_sends_non_ascii_text_unescaped(writes, operation, args, kwargs):
    writes.connection._enable_compact_utf8_item_writes = True
    writes.call(operation, *args, **kwargs)
    [(prepared, _)] = writes.sent
    assert "日本".encode("utf-8") in prepared.body_bytes
    assert b"\\u65e5" not in prepared.body_bytes


@pytest.mark.parametrize("kwargs,condition", [
    ({"filter_predicate": "FROM c WHERE c.n = 1"}, "FROM c WHERE c.n = 1"),
    ({"filter_predicate": ""}, ""),
    ({"filter_predicate": "FROM c WHERE c.name = 'caf\u00e9'"}, "FROM c WHERE c.name = 'caf\u00e9'"),
    ({"request_options": {"filterPredicate": "FROM c"}}, "FROM c"),
    ({"feed_options": {"filterPredicate": "FROM c"}}, "FROM c"),
    ({"filter_predicate": "FROM c", "request_options": {"filterPredicate": "FROM d"}}, "FROM c"),
])
def test_patch_sends_its_filter_in_the_body(writes, kwargs, condition):
    writes.call("patch_item", "item1", "pk1", _PATCH, **kwargs)
    [(prepared, _)] = writes.sent
    assert json.loads(prepared.body_bytes) == {"operations": _PATCH, "condition": condition}


def test_patch_ignores_a_feed_filter_when_request_options_are_given(writes):
    writes.call("patch_item", "item1", "pk1", _PATCH, request_options={},
                feed_options={"filterPredicate": "FROM c"})
    [(prepared, _)] = writes.sent
    assert json.loads(prepared.body_bytes) == {"operations": _PATCH}


def test_patch_sends_increment_as_incr_and_keeps_other_operations(writes):
    operations = [
        {"op": "increment", "path": "/n", "value": 1}, {"op": "incr", "path": "/m", "value": 1},
        {"op": "add", "path": "/tags/-", "value": "x"}, {"op": "replace", "path": "/b", "value": 2},
        {"op": "remove", "path": "/c"}, {"op": "move", "from": "/d", "path": "/e"},
    ]
    before = json.loads(json.dumps(operations))
    writes.call("patch_item", "item1", "pk1", operations)
    [(prepared, _)] = writes.sent
    assert json.loads(prepared.body_bytes) == {"operations": [{**before[0], "op": "incr"}] + before[1:]}
    assert operations == before


@pytest.mark.parametrize("operations,kwargs,error", [
    ([], {}, ValueError), ({}, {}, TypeError), ([1], {}, TypeError), (object(), {}, TypeError),
    ([{"op": "set", "path": "/n", "value": NOT_A_NUMBER}], {}, ValueError),
    (_PATCH, {"filter_predicate": 1}, TypeError),
])
def test_patch_rejects_invalid_operations_before_sending(writes, operations, kwargs, error):
    with pytest.raises(error):
        writes.call("patch_item", "item1", "pk1", operations, **kwargs)
    assert writes.nothing_sent


@pytest.mark.parametrize("operation", _ALL_WRITES)
@pytest.mark.parametrize("multiple_write_regions,session_token,expected", [
    (False, None, None),
    (True, None, "0:-1#5"),
    (True, "0:-1#9", "0:-1#9"),
])
def test_session_token_is_sent_only_when_given_or_multi_region(writes, operation, multiple_write_regions, session_token, expected):
    writes.connection.session = writes.session
    writes.connection.UseMultipleWriteLocations = multiple_write_regions
    lookup = writes.session.get_session_token_async if writes.asynchronous else writes.session.get_session_token
    lookup.return_value = "0:-1#5"
    writes.call(operation, *_args(operation), session_token=session_token)
    [(prepared, _)] = writes.sent
    assert prepared.settings.session_token == expected
    assert lookup.call_count == (1 if expected == "0:-1#5" else 0)


class _Text(str):
    def __str__(self):
        return "wrong"


class _Number(int):
    def __int__(self):
        return 999


class _Real(float):
    def __float__(self):
        return 999.0


@pytest.mark.parametrize("operation", ["patch_item", "delete_item"])
@pytest.mark.parametrize("value,kind,values", [
    ("pk1", "components", ("pk1",)),
    (True, "components", (True,)),
    (0, "components", (0,)),
    (None, "components", (None,)),
    (NullPartitionKeyValue, "components", (None,)),
    (_Undefined(), "components", (Ellipsis,)),
    (NonePartitionKeyValue, "components", (Ellipsis,)),
    (_Empty(), "empty_sentinel", ()),
    ([], "empty_sequence", ()),
    (("tenant", 7), "components", ("tenant", 7)),
    (["tenant", _Undefined()], "components", ("tenant", None)),
    (_Text("tenant"), "components", ("tenant",)),
    (_Number(7), "components", (7,)),
    (_Real(1.25), "components", (1.25,)),
    ("\ud83d\ude00", "components", ("\U0001f600",)),
    ("\ud800", "components", ("\ud800",)),
])
def test_partition_key_values_keep_their_meaning(writes, operation, value, kind, values):
    args = ("item1", value, _PATCH) if operation == "patch_item" else ("item1", value)
    writes.call(operation, *args)
    [(prepared, _)] = writes.sent
    assert prepared.partition_key == BindingPartitionKey(kind, values)


@pytest.mark.parametrize("operation", ["create_item", "upsert_item", "replace_item"])
@pytest.mark.parametrize("options,expected", [
    ({}, BindingPartitionKey("extract")),
    ({"partitionKey": None}, BindingPartitionKey("components", (None,))),
    ({"partitionKey": False}, BindingPartitionKey("components", (False,))),
    ({"partitionKey": 0}, BindingPartitionKey("components", (0,))),
    ({"partitionKey": ""}, BindingPartitionKey("components", ("",))),
])
def test_body_partition_key_is_used_only_when_no_key_is_given(writes, operation, options, expected):
    writes.call(operation, *_args(operation), request_options=options)
    [(prepared, _)] = writes.sent
    assert prepared.partition_key == expected


@pytest.mark.parametrize("value", [
    NOT_A_NUMBER, float("inf"), 10**500, {"invalid": 1}, [1, 2, 3, 4], b"bytes", [[1]], Ellipsis, [Ellipsis],
])
def test_invalid_partition_keys_are_rejected_before_sending(writes, value):
    with pytest.raises((TypeError, ValueError)):
        writes.call("delete_item", "item1", value)
    assert writes.nothing_sent

@pytest.mark.parametrize("operation,status,body,expected", [
    ("delete_item", 204, b"", None),
    ("upsert_item", 200, b'{"id":"order"}', {"id": "order"}),
])
def test_acknowledged_write_returns_result_and_calls_hook(operation, status, body, expected):
    diagnostics_log = Mock(operation=operation)
    callback = Mock(return_value=None)
    result = _finish((status, 0, {"etag": "saved"}, body, None), SimpleNamespace(),
                     callback, time.monotonic() - 1, None, diagnostics_log, "dbs/db/colls/orders")
    assert result == expected
    callback.assert_called_once_with({"etag": "saved"}, expected)


@pytest.mark.parametrize("partition_key,expected", [
    ("pk1", BindingPartitionKey("components", ("pk1",))),
    (["a", 1], BindingPartitionKey("components", ("a", 1))),
    (None, BindingPartitionKey("components", (None,))),
])
def test_delete_all_sends_only_the_partition_key(writes, partition_key, expected):
    hook = Mock()
    result = writes.call("delete_all_items_by_partition_key", partition_key, response_hook=hook)
    assert result is None
    [(prepared, _)] = writes.sent
    assert prepared.op == "delete_all_items_by_partition_key"
    assert prepared.partition_key == expected
    assert prepared.body_bytes == b""
    hook.assert_called_once()
    assert hook.call_args.args[0]["etag"] == '"v2"'
    assert hook.call_args.args[1] is None


def test_delete_all_passes_session_token_throughput_bucket_and_excluded_regions(writes):
    writes.call("delete_all_items_by_partition_key", "pk1", session_token="0:1#5", throughput_bucket=3,
                excluded_locations=["East US"])
    [(prepared, _)] = writes.sent
    assert prepared.settings.session_token == "0:1#5"
    assert prepared.settings.throughput_bucket == 3
    assert prepared.settings.excluded_locations == ("East US",)


_DELETE_ALL_REJECTED_OPTIONS = [
    {"etag": '"v1"', "match_condition": MatchConditions.IfNotModified},
    {"no_response": True},
    {"pre_trigger_include": "trigger1"},
    {"post_trigger_include": "trigger1"},
    {"request_options": {"responsePayloadOnWriteDisabled": True}},
    {"availability_strategy": {"threshold_ms": 100, "threshold_steps_ms": 50}},
    {"raw_request_hook": lambda request: None},
    {"raw_response_hook": lambda response: None},
    {"transport": object()},
    {"content_type": "application/json"},
    {"utf8_decoding_mode": "Strict"},
    {"request_options": {"contentType": "application/json"}},
    {"feed_options": {"contentType": "application/json"}},
    {"request_options": {"utf8DecodingMode": "Strict"}},
]


@pytest.mark.parametrize("kwargs", _DELETE_ALL_REJECTED_OPTIONS)
def test_delete_all_rejects_options_that_do_not_apply(writes, kwargs):
    with pytest.raises(TypeError):
        writes.call("delete_all_items_by_partition_key", "pk1", **kwargs)
    assert writes.nothing_sent


def test_delete_all_requires_a_partition_key(writes):
    with pytest.raises(TypeError):
        writes.call("delete_all_items_by_partition_key")
    assert writes.nothing_sent


_DELETE_ALL_REJECTED_HEADERS = [
    "x-ms-documentdb-partitionkey", "X-MS-DOCUMENTDB-PARTITIONKEYRANGEID", "x-ms-max-item-count",
    "x-ms-documentdb-populatequerymetrics", "x-ms-continuation", "x-ms-dedicatedgateway-max-age", "Content-Type",
]


@pytest.mark.parametrize("header", _DELETE_ALL_REJECTED_HEADERS)
@pytest.mark.parametrize("source", ["initial_headers", "request_options", "feed_options", "nested_headers"])
def test_delete_all_rejects_headers_that_pick_a_partition_or_do_not_apply(writes, header, source):
    """The partition_key argument alone picks the partition to delete, so headers that set a partition
    key or range are rejected, as are headers for options that do not apply to this operation."""
    headers = {header: "1"}
    kwargs = {"request_options": {"initialHeaders": headers}} if source == "nested_headers" else {source: headers}
    with pytest.raises(TypeError, match=f"(?i){header}"):
        writes.call("delete_all_items_by_partition_key", "pk1", **kwargs)
    assert headers == {header: "1"}
    assert writes.nothing_sent


@pytest.mark.parametrize("header", ["x-custom-header", "Accept"])
def test_delete_all_sends_unrelated_headers(writes, header):
    writes.call("delete_all_items_by_partition_key", "pk1", initial_headers={header: "1"})
    [(prepared, _)] = writes.sent
    assert prepared.headers[header.lower()] == "1"


def test_delete_all_client_routing_header_is_not_sent(writes):
    writes.connection.default_headers = {"x-ms-documentdb-partitionkey": '["other"]'}
    writes.call("delete_all_items_by_partition_key", "pk1")
    [(prepared, _)] = writes.sent
    assert "x-ms-documentdb-partitionkey" not in prepared.headers
    assert prepared.partition_key == BindingPartitionKey("components", ("pk1",))


def _container_properties(writes, system_key):
    properties = {"_rid": "rid1", "partitionKey": {"paths": ["/_partitionKey"], "kind": "Hash", "version": 2}}
    if system_key:
        properties["partitionKey"]["systemKey"] = True
    lookup = AsyncMock(return_value=properties) if writes.asynchronous else Mock(return_value=properties)
    writes.proxy._get_properties = lookup
    return lookup


def test_delete_all_without_a_key_is_rejected_for_a_container_without_a_partition_key(writes):
    hook = Mock()
    _container_properties(writes, system_key=True)
    with pytest.raises(ValueError, match="does not support partitionless containers"):
        writes.call("delete_all_items_by_partition_key", NonePartitionKeyValue, response_hook=hook)
    assert writes.sent == []
    hook.assert_not_called()


def test_delete_all_without_a_key_is_sent_as_undefined_for_a_partitioned_container(writes):
    _container_properties(writes, system_key=False)
    writes.call("delete_all_items_by_partition_key", NonePartitionKeyValue)
    [(prepared, _)] = writes.sent
    assert prepared.partition_key == BindingPartitionKey("components", (Ellipsis,))


@pytest.mark.parametrize("excluded", [None, ["East US"]])
def test_container_lookup_for_a_missing_key_uses_the_delete_time_limit_and_regions(writes, excluded):
    lookup = _container_properties(writes, system_key=False)
    kwargs = {} if excluded is None else {"excluded_locations": excluded}
    writes.call("delete_all_items_by_partition_key", NonePartitionKeyValue, timeout=5, **kwargs)
    expected = {"_resource_deadline": writes.now + 5}
    if excluded is not None:
        expected["excluded_locations"] = excluded
    lookup.assert_called_once_with(**expected)


@pytest.mark.parametrize("partition_key", ["pk1", None])
def test_container_is_not_looked_up_for_other_keys(writes, partition_key):
    lookup = _container_properties(writes, system_key=True)
    writes.call("delete_all_items_by_partition_key", partition_key)
    lookup.assert_not_called()
    assert len(writes.sent) == 1


@pytest.mark.parametrize("kwargs", _DELETE_ALL_REJECTED_OPTIONS)
def test_delete_all_options_are_checked_before_the_container_lookup(writes, kwargs):
    lookup = _container_properties(writes, system_key=True)
    with pytest.raises(TypeError):
        writes.call("delete_all_items_by_partition_key", NonePartitionKeyValue, **kwargs)
    lookup.assert_not_called()
    assert writes.nothing_sent
