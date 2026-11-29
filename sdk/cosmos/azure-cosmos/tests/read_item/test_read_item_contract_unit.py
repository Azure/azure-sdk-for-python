# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for
# license information.
# -------------------------------------------------------------------------
"""Point-read contract through both public clients and their actual dispatch adapters.

Every test here runs four times -- sync/async crossed with legacy/Rust -- so a
rule proved here is proved for all four combinations a customer can hit. The
container, the proxies and the option-merge helpers are all real; only the
network call at the bottom is faked, along with the clock, so the tests can
assert on exact time budgets without sleeping.

The ``point_read.events`` list is the spine of most assertions. It records
``("metadata", budget)`` and ``("read", budget)`` in the order the call made
them, so a test can prove not just the outcome but that a bad argument was
caught *before* anything was sent.
"""
from common.typed_requests import key_from_header_text, partition_key_header_text
from common.typed_requests import wire_headers, settings_options, settings_from_options
import asyncio
import inspect
import json
from functools import partial
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from azure.core import MatchConditions
from azure.core.utils import CaseInsensitiveDict

from azure.cosmos import CosmosDict, _operation_deadline
from azure.cosmos.container import ContainerProxy
from azure.cosmos.aio._container import ContainerProxy as AsyncContainerProxy
from azure.cosmos._backend import binding_adapter as sync_rust
from azure.cosmos.aio._backend import binding_adapter as async_rust
from azure.cosmos._backend.contracts import BackendResponse
from azure.cosmos._backend.legacy import LEGACY_BACKEND
from azure.cosmos.aio._backend.legacy import ASYNC_LEGACY_BACKEND
from azure.cosmos._helpers import _item_prep
from azure.cosmos._helpers._client_context import CosmosClientContext
from azure.cosmos._helpers._response_parse import process_backend_response
from azure.cosmos.exceptions import CosmosAccessConditionFailedError, CosmosClientTimeoutError
from azure.cosmos.partition_key import NonePartitionKeyValue, NullPartitionKeyValue


@pytest.fixture(params=[(False, False), (False, True), (True, False), (True, True)],
                ids=["sync-legacy", "sync-rust", "async-legacy", "async-rust"])
def point_read(request, monkeypatch):
    """Set up ``read_item`` four ways: sync or async client, on the old or the current
    request path.

    Yields a context object. ``call(...)`` runs the real public ``read_item``, and
    ``events`` records each step (container lookup or item read) with the time limit
    it was given. Tests change ``metadata_delay``, ``read_delay``, ``init_delay``,
    ``status``, ``body`` and ``headers`` to set up the situation they need.
    """
    async_mode, current_path = request.param
    clock = SimpleNamespace(now=100.0)
    clock.monotonic = lambda: clock.now
    monkeypatch.setattr(_item_prep, "time", clock)
    monkeypatch.setattr(_operation_deadline, "time", clock)
    context = SimpleNamespace(
        clock=clock, events=[], metadata_delay=0.0, read_delay=0.0, init_delay=0.0,
        status=200, body={"id": "item", "nested": {"values": [1]}}, headers={"etag": '"current"'},
        properties={"_rid": "rid", "partitionKey": {"paths": ["/pk"], "kind": "Hash"}},
        current_path=current_path, compiled_calls=0, on_metadata=lambda: None,
    )
    link = "dbs/db/colls/c"
    connection = MagicMock()
    connection._container_properties_cache = {}

    def advance(phase, timeout):
        context.events.append((phase, timeout))
        delay = getattr(context, phase + "_delay")
        if timeout is not None and delay > timeout:
            clock.now += timeout
            if current_path:
                raise TimeoutError("native point-read budget exhausted")
            raise CosmosClientTimeoutError()
        clock.now += delay

    def reply():
        body = b"" if context.status == 304 else json.dumps(context.body).encode()
        return context.status, 0, dict(context.headers), body, None

    def metadata(_driver_handle, _link, *, timeout_seconds=None):
        advance("metadata", timeout_seconds)
        definition = context.properties.get("partitionKey")
        return (
            context.properties["_rid"], tuple(definition["paths"]) if definition else (),
            definition["kind"] if definition else None, definition.get("systemKey") if definition else None,
        )

    def read(_driver_handle, prepared, *, timeout_seconds=None):
        context.prepared = prepared
        timeout_seconds = resolve_for_item(timeout_seconds)
        advance("read", timeout_seconds)
        return reply()

    def resolve_for_item(timeout_seconds):
        context.compiled_calls += 1
        started = clock.now
        context.on_metadata()
        metadata("test-handle", link, timeout_seconds=timeout_seconds)
        if timeout_seconds is not None:
            timeout_seconds -= clock.now - started
            if timeout_seconds <= 0:
                raise TimeoutError("native item budget exhausted during metadata")
        return timeout_seconds

    def ensure_driver_handle(*, deadline=None):
        clock.now += context.init_delay
        _operation_deadline.remaining_timeout(deadline)
        return "test-handle"

    def wrap(function):
        return AsyncMock(side_effect=function) if async_mode else MagicMock(side_effect=function)

    if current_path:
        module = async_rust if async_mode else sync_rust
        binding = SimpleNamespace(
            read_item=wrap(read), read_item_async=wrap(read),
            get_container_metadata=MagicMock(side_effect=AssertionError("Unexpected metadata FFI call")),
            get_container_metadata_async=MagicMock(side_effect=AssertionError("Unexpected metadata FFI call")),
        )
        monkeypatch.setattr(module, "_rust_module", binding)
        backend_type = async_rust.AsyncBindingAdapter if async_mode else sync_rust.BindingAdapter
        backend = backend_type("https://point-read.invalid", master_key="ZmFrZQ==")
        monkeypatch.setattr(backend, "_ensure_driver_handle", wrap(ensure_driver_handle))
    else:
        backend = ASYNC_LEGACY_BACKEND if async_mode else LEGACY_BACKEND

    connection._backend = backend
    client_context = CosmosClientContext(backend)
    proxy = (AsyncContainerProxy if async_mode else ContainerProxy)(
        connection, "dbs/db", "c", _client_context=client_context,
    )

    def legacy_metadata(**kwargs):
        advance("metadata", kwargs.get("timeout"))
        assert "etag" not in kwargs and "match_condition" not in kwargs
        assert "response_hook" not in kwargs
        connection._container_properties_cache[link] = context.properties
        return CosmosDict(context.properties, response_headers={})

    def legacy_read(**kwargs):
        context.options = kwargs["options"]
        context.document_link = kwargs["document_link"]
        assert "response_hook" not in kwargs
        assert not {"etag", "match_condition", "_item_operation_deadline"}.intersection(kwargs)
        advance("read", kwargs.get("timeout"))
        response = BackendResponse(*reply())
        result = process_backend_response(response)
        connection.last_response_headers = result.get_response_headers()
        return result

    proxy.read = wrap(legacy_metadata)
    connection.ReadItem = wrap(legacy_read)

    def call(*args, **kwargs):
        result = proxy.read_item(*args, **kwargs)
        return asyncio.run(result) if inspect.isawaitable(result) else result

    context.resolve_for_item = resolve_for_item
    context.call, context.proxy, context.connection = call, proxy, connection
    context.state = client_context.response_state
    yield context
    if current_path:
        binding.get_container_metadata.assert_not_called()
        binding.get_container_metadata_async.assert_not_called()
        closed = backend.close()
        if inspect.isawaitable(closed):
            asyncio.run(closed)


@pytest.mark.parametrize("value", [None, False, True, 0])
def test_retired_metrics_are_rejected_by_presence_before_metadata_rust(point_read, value):
    """``populate_query_metrics`` is rejected whenever it is supplied at all.

    The argument was retired. Rejection is by presence, not by truthiness, so
    even ``None`` or ``False`` raises rather than being quietly ignored. A
    customer removing this argument gets a clear error instead of silently
    losing whatever they thought it did, and nothing is sent to the service.
    """
    with pytest.raises(TypeError, match="populate_query_metrics"):
        point_read.call("item", "pk", populate_query_metrics=value)
    assert point_read.events == []


@pytest.mark.parametrize(
    "point_read", [(False, True), (True, True)], ids=["sync-rust", "async-rust"], indirect=True
)
@pytest.mark.parametrize("name,internal,value", [
    ("retry_total", "retry_total", 0),
    ("unknown_setting", "unknown_setting", False),
    ("body", "body", {"id": "ignored"}),
    ("populate_query_metrics", "populateQueryMetrics", True),
    ("max_item_count", "maxItemCount", 1),
    ("indexing_directive", "indexingDirective", 1),
])
@pytest.mark.parametrize("empty", [None, False, "supplied"])
@pytest.mark.parametrize("source", ["keyword", "request_options", "feed_options"])
def test_unsupported_read_arguments_fail_before_dispatch_rust(
    point_read, name, internal, value, empty, source
):
    value = value if empty == "supplied" else empty
    key = name if source == "keyword" else internal
    options = {key: value}
    kwargs = options if source == "keyword" else {source: options}
    hook = MagicMock()
    with pytest.raises(TypeError, match=key):
        point_read.call("item", "pk", response_hook=hook, **kwargs)
    assert options == {key: value}
    assert point_read.events == []
    assert point_read.compiled_calls == 0
    hook.assert_not_called()
    point_read.connection.ReadItem.assert_not_called()
    point_read.proxy._client_context.adapter._ensure_driver_handle.assert_not_called()


@pytest.mark.parametrize(
    "point_read", [(False, True), (True, True)], ids=["sync-rust", "async-rust"], indirect=True
)
@pytest.mark.parametrize("name,internal,value", [
    ("connection_timeout", "connection_timeout", 5),
    ("retry_write", "retry_write", 1),
    ("initial_headers", "initialHeaders", {"Accept": "custom"}),
    ("initial_headers", "initialHeaders", {"Cache-Control": "custom"}),
    ("initial_headers", "initialHeaders", {"uSeR-aGeNt": "custom"}),
    ("initial_headers", "initialHeaders", {"x-ms-version": "custom"}),
])
@pytest.mark.parametrize("source", ["keyword", "request_options", "feed_options"])
def test_unsupported_read_settings_raise_type_error_rust(point_read, name, internal, value, source):
    kwargs = {name: value} if source == "keyword" else {source: {internal: value}}
    with pytest.raises(TypeError, match=name):
        point_read.call("item", "pk", **kwargs)
    assert point_read.events == []
    assert point_read.compiled_calls == 0
    point_read.connection.ReadItem.assert_not_called()
    point_read.proxy._client_context.adapter._ensure_driver_handle.assert_not_called()


@pytest.mark.parametrize(
    "point_read", [(False, True), (True, True)], ids=["sync-rust", "async-rust"], indirect=True
)
@pytest.mark.parametrize("header", ["x-ms-documentdb-populatequerymetrics", "X-MS-MAX-ITEM-COUNT"])
@pytest.mark.parametrize("source", ["initial_headers", "request_options", "feed_options", "nested_headers"])
def test_inapplicable_read_header_aliases_fail_before_dispatch_rust(point_read, header, source):
    options = {header: "true"}
    kwargs = (
        {"request_options": {"initialHeaders": options}} if source == "nested_headers" else {source: options}
    )
    with pytest.raises(TypeError, match=f"(?i){header}"):
        point_read.call("item", "pk", **kwargs)
    assert options == {header: "true"}
    assert point_read.events == []
    assert point_read.compiled_calls == 0
    point_read.connection.ReadItem.assert_not_called()
    point_read.proxy._client_context.adapter._ensure_driver_handle.assert_not_called()


@pytest.mark.parametrize(
    "point_read", [(False, True), (True, True)], ids=["sync-rust", "async-rust"], indirect=True
)
@pytest.mark.parametrize("source", ["request_options", "feed_options"])
def test_read_validation_preserves_supported_settings_rust(point_read, source):
    options = {
        "partitionKey": "overridden", "priorityLevel": "Low", "throughputBucket": 7,
        "maxIntegratedCacheStaleness": 1000, "sessionToken": "0:-1#1",
        "availabilityStrategy": {"threshold_ms": 100}, "timeout": 5,
        "if-none-match": '"previous"', "x-ms-custom": "value",
    }
    original = dict(options)
    hook = MagicMock()
    result = point_read.call(
        "item", "pk", response_hook=hook, connection_timeout=None, retry_write=None, **{source: options}
    )
    assert result["id"] == "item"
    assert options == original
    assert point_read.compiled_calls == 1
    settings = point_read.prepared.settings
    assert settings.priority == "Low"
    assert settings.throughput_bucket == 7
    assert settings.session_token == "0:-1#1"
    assert partition_key_header_text(point_read.prepared) == '["pk"]'
    assert wire_headers(point_read.prepared)["if-none-match"] == '"previous"'
    assert wire_headers(point_read.prepared)["x-ms-custom"] == "value"
    assert point_read.events[-1] == ("read", 5)
    hook.assert_called_once()
    point_read.connection.ReadItem.assert_not_called()


@pytest.mark.parametrize(
    "point_read", [(False, True), (True, True)], ids=["sync-rust", "async-rust"], indirect=True
)
def test_read_validation_ignores_unselected_feed_options_rust(point_read):
    ignored = {"populateQueryMetrics": True}
    assert point_read.call("item", "pk", request_options=None, feed_options=ignored)["id"] == "item"
    assert ignored == {"populateQueryMetrics": True}
    assert point_read.compiled_calls == 1
    point_read.connection.ReadItem.assert_not_called()


def test_only_item_and_partition_key_are_positional_rust(point_read):
    """Only ``item`` and ``partition_key`` may be passed positionally.

    Everything else is keyword-only, so the SDK can add or reorder options
    later without silently changing what an existing customer call means. A
    third positional argument raises before anything is sent.
    """
    signature = inspect.signature(point_read.proxy.read_item)
    assert [name for name, parameter in signature.parameters.items()
            if parameter.kind == inspect.Parameter.POSITIONAL_OR_KEYWORD] == ["item", "partition_key"]
    assert "post_trigger_include" not in signature.parameters
    for name in ("etag", "match_condition", "response_hook"):
        assert signature.parameters[name].kind == inspect.Parameter.KEYWORD_ONLY
    with pytest.raises(TypeError):
        point_read.call("item", "pk", None)
    assert point_read.events == []


@pytest.mark.parametrize("kwargs,error", [
    ({"etag": '"v1"'}, ValueError),
    ({"match_condition": MatchConditions.IfModified}, ValueError),
    ({"etag": "", "match_condition": MatchConditions.IfNotModified}, ValueError),
    ({"match_condition": "invalid"}, TypeError),
])
def test_invalid_conditions_fail_before_metadata_rust(point_read, kwargs, error):
    """A half-specified or malformed access condition fails before any request.

    ``etag`` and ``match_condition`` only mean something together, so either
    one alone is an error, as is an empty etag or a ``match_condition`` that
    is not a ``MatchConditions`` member. Failing up front means the
    customer's traceback points at their own call, not at a service reply.
    """
    with pytest.raises(error):
        point_read.call("item", "pk", **kwargs)
    assert point_read.events == []


@pytest.mark.parametrize(
    "point_read", [(False, True), (True, True)], ids=["sync-rust", "async-rust"], indirect=True
)
@pytest.mark.parametrize("condition", [MatchConditions.IfPresent, MatchConditions.IfMissing])
@pytest.mark.parametrize("etag", ['"v1"', "", False, 0])
def test_etag_with_existence_condition_fails_before_dispatch_rust(point_read, condition, etag):
    options = {"initialHeaders": {"x-customer": "kept"}}
    hook = MagicMock()
    with pytest.raises(TypeError, match="etag cannot be combined with IfPresent or IfMissing"):
        point_read.call(
            "item", "pk", etag=etag, match_condition=condition,
            request_options=options, response_hook=hook,
        )
    assert options == {"initialHeaders": {"x-customer": "kept"}}
    assert point_read.events == []
    assert point_read.compiled_calls == 0
    hook.assert_not_called()
    point_read.connection.ReadItem.assert_not_called()
    point_read.proxy._client_context.adapter._ensure_driver_handle.assert_not_called()


@pytest.mark.parametrize("condition,etag,kind,value", [
    (MatchConditions.IfModified, '"v1"', "IfNoneMatch", '"v1"'),
    (MatchConditions.IfNotModified, '"v1"', "IfMatch", '"v1"'),
    (MatchConditions.IfMissing, None, "IfNoneMatch", "*"),
    (MatchConditions.IfPresent, None, "IfMatch", "*"),
])
def test_conditions_and_options_are_isolated_rust(point_read, condition, etag, kind, value):
    """Each match condition maps to the right header, and the caller's dict is left alone.

    ``IfModified``/``IfMissing`` become ``If-None-Match``;
    ``IfNotModified``/``IfPresent`` become ``If-Match``; the two "existence"
    conditions use ``*``. The ``request_options`` dict the customer passed in
    must come back unchanged, because customers reuse one options dict across
    many calls and a mutation would leak a condition into later reads.
    """
    supplied = {"initialHeaders": {"x-customer": "kept"}}
    result = point_read.call("item", "pk", etag=etag, match_condition=condition, request_options=supplied)
    assert supplied == {"initialHeaders": {"x-customer": "kept"}}
    assert result["id"] == "item"
    if point_read.current_path:
        headers = CaseInsensitiveDict(wire_headers(point_read.prepared))
        assert headers["if-match" if kind == "IfMatch" else "if-none-match"] == value
    else:
        assert point_read.options["accessCondition"] == {"type": kind, "condition": value}
        assert point_read.options["initialHeaders"]["x-customer"] == "kept"


@pytest.mark.parametrize("status", [200, 304])
def test_hook_receives_independent_cosmosdict_and_headers_even_when_falsey_rust(point_read, status):
    """The response hook runs even if it is falsey, and cannot corrupt the result.

    A hook object whose ``__bool__`` is False is still a supplied callback,
    so it must be called -- testing the hook for truthiness instead of for
    ``None`` would silently drop it. Whatever the hook does to the body and
    headers it receives must not show up in what the caller gets back, on
    either a 200 or an empty 304.
    """
    point_read.status = status
    snapshots = []

    class Hook:
        def __bool__(self):
            return False

        def __call__(self, headers, body):
            assert isinstance(body, CosmosDict)
            assert body.get_response_headers()["etag"] == '"current"'
            assert (not body) == (status == 304)
            headers["etag"] = "hook-header"
            assert body.get_response_headers()["etag"] == '"current"'
            body._response_headers["etag"] = "hook-body-header"
            if body:
                body["nested"]["values"].append(2)
            body["added"] = True
            snapshots.append((headers, body))

    result = point_read.call("item", "pk", response_hook=Hook())
    assert isinstance(result, CosmosDict)
    assert "added" not in result
    assert result.get_response_headers()["etag"] == '"current"'
    assert result == ({} if status == 304 else {"id": "item", "nested": {"values": [1]}})
    state = (
        point_read.state.last_response_headers if point_read.current_path
        else point_read.connection.last_response_headers
    )
    assert state["etag"] == '"current"'
    assert len(snapshots) == 1
    assert [phase for phase, _ in point_read.events] == ["metadata", "read"]


def test_hook_exception_is_not_replayed_rust(point_read):
    """If the customer's hook raises, that exact error surfaces and the read is not repeated.

    The hook runs after a successful reply, so a failure inside it is the
    customer's bug, not a transport fault. Retrying would send the read
    twice and call the hook twice.
    """
    error = NotImplementedError("customer callback")
    hook = MagicMock(side_effect=error)
    with pytest.raises(NotImplementedError) as raised:
        point_read.call("item", "pk", response_hook=hook)
    assert raised.value is error
    hook.assert_called_once()
    assert [phase for phase, _ in point_read.events] == ["metadata", "read"]


@pytest.mark.parametrize("hook", [False, 0, 1, "not-callable", {}])
def test_invalid_hook_fails_before_metadata_rust(point_read, hook):
    with pytest.raises(TypeError, match="response_hook"):
        point_read.call("item", "pk", response_hook=hook)
    assert point_read.events == []


@pytest.mark.parametrize(
    "point_read", [(False, True), (True, True)], ids=["sync-rust", "async-rust"], indirect=True
)
@pytest.mark.parametrize("kind", ["function", "callable", "partial", "partial-callable", "async-generator"])
def test_async_hook_fails_before_read_dispatch_rust(point_read, kind):
    async def hook(_headers, _body):
        pytest.fail("An asynchronous response hook must not run")

    class AsyncHook:
        async def __call__(self, _headers, _body):
            pytest.fail("An asynchronous response hook must not run")

    async def generator_hook(_headers, body):
        pytest.fail("An asynchronous generator hook must not run")
        yield body

    hooks = {
        "function": hook,
        "callable": AsyncHook(),
        "partial": partial(hook),
        "partial-callable": partial(AsyncHook()),
        "async-generator": generator_hook,
    }
    with pytest.raises(TypeError, match="read_item response_hook must be synchronous"):
        point_read.call("item", "pk", response_hook=hooks[kind])
    assert point_read.events == []
    assert point_read.compiled_calls == 0
    point_read.connection.ReadItem.assert_not_called()
    point_read.proxy._client_context.adapter._ensure_driver_handle.assert_not_called()


@pytest.mark.parametrize(
    "point_read", [(False, True), (True, True)], ids=["sync-rust", "async-rust"], indirect=True
)
@pytest.mark.parametrize("callable_object", [False, True])
def test_sync_partial_hook_still_runs_once_on_read_rust(point_read, callable_object):
    calls = []

    def hook(headers, body):
        calls.append((headers["etag"], body["id"]))

    class Hook:
        def __call__(self, headers, body):
            hook(headers, body)

    result = point_read.call("item", "pk", response_hook=partial(Hook() if callable_object else hook))
    assert result["id"] == "item"
    assert calls == [('"current"', "item")]
    assert point_read.compiled_calls == 1


def test_feed_options_reaches_read_without_mutating_customer_settings_rust(point_read):
    supplied = {
        "timeout": 2,
        "partitionKey": "ignored",
        "sessionToken": "0:-1#42",
        "maxIntegratedCacheStaleness": 500,
        "initialHeaders": {"x-customer": "kept"},
    }
    expected = {**supplied, "initialHeaders": dict(supplied["initialHeaders"])}
    point_read.call("item", "pk", feed_options=supplied)
    assert supplied == expected
    assert point_read.events == [("metadata", 2), ("read", 2)]
    if point_read.current_path:
        headers = CaseInsensitiveDict(wire_headers(point_read.prepared))
        assert headers["x-ms-session-token"] == "0:-1#42"
        assert headers["x-ms-dedicatedgateway-max-age"] == "500"
        assert headers["x-customer"] == "kept"
        assert partition_key_header_text(point_read.prepared) == '["pk"]'
    else:
        assert point_read.options["sessionToken"] == "0:-1#42"
        assert point_read.options["maxIntegratedCacheStaleness"] == 500
        assert point_read.options["partitionKey"] == "pk"


@pytest.mark.parametrize("request_options", [None, {}, {"timeout": 3}])
def test_request_options_presence_wins_over_feed_options_rust(point_read, request_options):
    point_read.call(
        "item", "pk", request_options=request_options, feed_options={"timeout": 2},
    )
    timeout = request_options.get("timeout") if request_options else None
    assert point_read.events == [("metadata", timeout), ("read", timeout)]


@pytest.mark.parametrize("timeout", [None, 4])
def test_explicit_timeout_overrides_feed_options_rust(point_read, timeout):
    point_read.call("item", "pk", feed_options={"timeout": 2}, timeout=timeout)
    assert point_read.events == [("metadata", timeout), ("read", timeout)]


def test_invalid_feed_timeout_fails_before_metadata_rust(point_read):
    with pytest.raises(ValueError, match="timeout"):
        point_read.call("item", "pk", feed_options={"timeout": 0.5})
    assert point_read.events == []


@pytest.mark.parametrize("id_fields", [{}, {"id": "item"}, {"id": "different-item"}, {"id": None}, {"id": 42}])
def test_dictionary_target_keeps_original_resource_address_rust(point_read, id_fields):
    item = {
        **id_fields,
        "_self": "dbs/AQAAAA==/colls/AQAAAIABAAA=/docs/AQAAAIABAAABAAAAAAAAAA==/",
    }
    before = dict(item)
    result = point_read.call(item, "pk")
    assert result["id"] == "item"
    assert item == before
    if point_read.current_path:
        assert point_read.prepared.item_id is None
        assert point_read.prepared.item_self_link == item["_self"]
    else:
        assert point_read.document_link == item["_self"]


def test_dictionary_target_requires_self_instead_of_falling_back_to_id_rust(point_read):
    with pytest.raises(KeyError, match="_self"):
        point_read.call({"id": "item"}, "pk")
    assert point_read.events == []


@pytest.mark.parametrize("method", ["read_item", "read_item_async"])
@pytest.mark.parametrize("self_link,error,message", [
    ("dbs/AQAAAA==/colls/AQAAAIABAAA=/docs/AQAAAIABAAABAAAAAAAAAA==/",
     TypeError, "_DriverHandle"),
    (None, ValueError, "item_id is required"),
    ("", ValueError, "target _self"),
    ("dbs/db/colls/c", ValueError, "target _self"),
])
def test_native_read_validates_targets_before_rejecting_string_handle_rust(method, self_link, error, message):
    """Validate targets first; Windows-emulator parity tests cover address-only reads."""
    from azure.cosmos._helpers._request_item import build_read_item_request

    binding = pytest.importorskip("azure.cosmos._rust")
    prepared = build_read_item_request(
        container_link="dbs/db/colls/c", item_id=None, item_self_link=self_link,
        partition_key_value="pk", container_rid=None, request_options={},
    )
    with pytest.raises(error, match=message):
        getattr(binding, method)(driver_handle="invalid-driver-handle", prepared=prepared)


@pytest.mark.parametrize("self_link", [None, 42])
def test_invalid_rust_dictionary_address_does_not_fall_back_to_name_rust(point_read, self_link):
    if not point_read.current_path:
        pytest.skip("Legacy validates the address in its transport preparation.")
    with pytest.raises(TypeError, match="_self"):
        point_read.call({"id": "item", "_self": self_link}, "pk")
    assert point_read.events == []


def test_service_412_is_preserved_and_does_not_invoke_success_hook_rust(point_read):
    """A 412 from the service becomes the typed error, and the success hook stays silent.

    The hook is a success callback. Firing it on a failed precondition would
    let a customer treat a rejected read as a completed one.
    """
    point_read.status = 412
    hook = MagicMock()
    with pytest.raises(CosmosAccessConditionFailedError):
        point_read.call("item", "pk", etag='"old"', match_condition=MatchConditions.IfNotModified,
                        response_hook=hook)
    hook.assert_not_called()


def test_stale_if_match_does_not_invent_local_412_rust(point_read):
    """Pass through the fixture's successful read despite a stale supplied etag.

    The fake response supplies the current etag. This checks that Python does
    not invent a 412, not how a real service evaluates the precondition.
    """
    result = point_read.call("item", "pk", etag='"old"', match_condition=MatchConditions.IfNotModified)
    assert result["id"] == "item"
    assert result.get_response_headers()["etag"] == '"current"'


@pytest.mark.parametrize("timeout", [0, -1, 0.5, True, "2", float("nan"), float("inf"), 2**64, 10**1000])
def test_invalid_timeout_fails_before_metadata_rust(point_read, timeout):
    """A timeout that isn't a usable positive duration is rejected up front.

    Zero and negatives mean "no time at all", booleans and strings are the
    wrong type, NaN and infinity cannot be compared against a clock, and
    huge integers overflow the driver's duration type. All are caught before
    any request so the customer never gets a confusing transport error.
    """
    with pytest.raises(ValueError, match="timeout"):
        point_read.call("item", "pk", timeout=timeout)
    assert point_read.events == []


def test_remaining_subsecond_budget_reaches_item_without_rounding_rust(point_read):
    """Time left over after resolving the container is passed on exactly.

    Metadata takes 0.75s of a 1s budget, so the read must be given 0.25s --
    not 0 (which would fail a call that had time left) and not 1 (which
    would let the two phases together run for almost twice the budget).
    """
    point_read.metadata_delay = 0.75
    point_read.read_delay = 0.125
    result = point_read.call("item", "pk", timeout=1)
    assert result["id"] == "item"
    assert point_read.events == [("metadata", 1), ("read", 0.25)]


def test_metadata_timeout_never_dispatches_item_rust(point_read):
    """If resolving the container uses up the budget, the read is never sent.

    The customer asked for the whole call to finish within the timeout, so
    once it is gone there is no time left to spend on the read itself. The
    success hook must not fire either.
    """
    point_read.metadata_delay = 2
    hook = MagicMock()
    with pytest.raises(CosmosClientTimeoutError):
        point_read.call("item", "pk", timeout=1, response_hook=hook)
    assert point_read.events == [("metadata", 1)]
    hook.assert_not_called()


def test_combined_phases_cannot_each_restart_budget_rust(point_read):
    """The timeout covers the whole call, not each phase separately.

    Metadata takes 0.75s and the read 0.5s. Neither exceeds the 1s budget on
    its own, but together they do, so the call must fail and the clock must
    show exactly 1s spent. If each phase got its own fresh budget, a
    ``timeout=1`` call could run for 1.25s and still be reported a success.
    """
    point_read.metadata_delay = 0.75
    point_read.read_delay = 0.5
    with pytest.raises(CosmosClientTimeoutError):
        point_read.call("item", "pk", timeout=1)
    assert point_read.events == [("metadata", 1), ("read", 0.25)]
    assert point_read.clock.now == 101


def test_no_read_after_metadata_uses_exact_budget_rust(point_read):
    """Using the budget exactly, with nothing left over, still stops the call.

    The boundary case of the test above: metadata consumes the full 1s. Zero
    remaining is not "a tiny bit remaining", so the read is not attempted.
    """
    point_read.metadata_delay = 1
    with pytest.raises(CosmosClientTimeoutError):
        point_read.call("item", "pk", timeout=1)
    assert point_read.events == [("metadata", 1)]


def test_lazy_driver_handle_initialization_consumes_budget_rust(point_read):
    """Starting the driver on the first call counts against the customer's timeout.

    The Rust driver is built on first use. That setup is time the customer
    is waiting, so it comes out of the budget: if it alone exceeds the
    timeout, the call fails having sent nothing. Rust only -- the legacy
    path has no driver to start.
    """
    if not point_read.current_path:
        return
    point_read.init_delay = 2
    with pytest.raises(CosmosClientTimeoutError):
        point_read.call("item", "pk", timeout=1)
    assert point_read.events == []


def test_expired_cache_lock_does_not_start_metadata_rust(point_read):
    """Time spent queueing behind another call's cache refresh also counts.

    When several calls race to resolve the same container, only one refreshes
    and the rest wait on a lock. That wait is charged to the budget, so a
    call that waited past its timeout stops instead of starting a request it
    has no time for -- and the lock is released either way. Legacy only --
    the Rust path caches inside the driver and takes no such lock.
    """
    if point_read.current_path:
        return
    acquired = []

    def acquire(**kwargs):
        acquired.append(kwargs.get("timeout"))
        point_read.clock.now += 2
        return True

    lock = MagicMock()
    lock.acquire = AsyncMock(side_effect=acquire) if inspect.iscoroutinefunction(
        point_read.proxy.read_item
    ) else MagicMock(side_effect=acquire)
    point_read.proxy.container_cache_lock = lock
    with pytest.raises(CosmosClientTimeoutError):
        point_read.call("item", "pk", timeout=1)
    assert len(acquired) == 1
    lock.release.assert_called_once()
    assert point_read.events == []


@pytest.mark.parametrize("method", [
    "read_item", "read_item_async", "get_container_metadata", "get_container_metadata_async",
    "create_item", "create_item_async",
])
@pytest.mark.parametrize("seconds", [0, -1, float("nan"), float("inf"), 2**64])
def test_native_invalid_timeout_and_handle_validation_order_rust(method, seconds):
    """Item entry points check the duration first; metadata checks the handle first.

    Both supplied arguments are invalid, so this checks error precedence, not
    successful handle use. Windows-emulator binding tests separately verify
    metadata timeout rejection with real handles.
    """
    from azure.cosmos._backend.contracts import PreparedRequest
    binding = pytest.importorskip("azure.cosmos._rust")
    prepared = PreparedRequest(
        method.removesuffix("_async"), "dbs/db/colls/c", b'{"id":"item"}',
        key_from_header_text('["pk"]'), item_id="item",
    )
    argument = prepared if method.startswith(("read_item", "create_item")) else prepared.container_link
    argument_name = "prepared" if method.startswith(("read_item", "create_item")) else "container_link"
    error, message = (
        (TypeError, "_DriverHandle") if method.startswith("get_container_metadata")
        else (ValueError, "timeout_seconds")
    )
    with pytest.raises(error, match=message):
        getattr(binding, method)(
            driver_handle="invalid-driver-handle", **{argument_name: argument}, timeout_seconds=seconds
        )


@pytest.mark.parametrize("key", [None, NullPartitionKeyValue, NonePartitionKeyValue])
@pytest.mark.parametrize("system_key", [False, True])
def test_partition_key_sentinels_preserve_native_unknown_system_key_fallback_rust(point_read, key, system_key):
    """The three "no partition key value" spellings each keep their own meaning.

    ``None`` and ``NullPartitionKeyValue`` both mean a stored JSON null and
    go on the wire as ``[null]``; ``NonePartitionKeyValue`` means the
    property is absent from the item and goes as ``[{}]``. They are not
    interchangeable -- swapping them reads a different row. This holds
    whether or not the container uses a system key, and the container is
    resolved once, not once per spelling.
    """
    point_read.properties["partitionKey"]["systemKey"] = system_key
    point_read.metadata_delay = 0.75
    point_read.call("item", key, timeout=1)
    assert point_read.events == [("metadata", 1), ("read", 0.25)]
    if point_read.current_path:
        # The actual driver never retains the fixture's systemKey field.
        expected = "[{}]" if key == NonePartitionKeyValue else "[null]"
        assert partition_key_header_text(point_read.prepared) == expected
        assert point_read.compiled_calls == 1


@pytest.mark.parametrize("source", ["request_options", "feed_options", "initial_headers"])
@pytest.mark.parametrize("level", ["Eventual", "ConsistentPrefix", "Session", "BoundedStaleness", "Strong"])
def test_read_consistency_reaches_binding_settings_rust(point_read, source, level):
    kwargs = {
        source: {
            "x-ms-consistency-level" if source == "initial_headers" else "consistencyLevel": level,
        },
    }
    point_read.call("item", "pk", **kwargs)
    if point_read.current_path:
        assert wire_headers(point_read.prepared)["x-ms-consistency-level"] == level
    else:
        options = point_read.options
        if source == "initial_headers":
            assert options["initialHeaders"]["x-ms-consistency-level"] == level
        else:
            assert options["consistencyLevel"] == level


@pytest.mark.parametrize("method", ["read_item", "read_item_async"])
@pytest.mark.parametrize("level", ["Unknown", "LatestCommitted", "GlobalStrong", "Default", "eventual"])
@pytest.mark.parametrize("raw_header", [False, True])
@pytest.mark.parametrize("timeout_seconds", [None, float("nan")])
def test_native_unknown_read_consistency_fails_before_driver_lookup_rust(
    method, level, raw_header, timeout_seconds
):
    from azure.cosmos._backend.contracts import PreparedRequest
    from azure.cosmos._backend.request_settings import RequestSettings

    binding = pytest.importorskip("azure.cosmos._rust")
    prepared = PreparedRequest(
        "read_item", "dbs/db/colls/c", b"",
        key_from_header_text('["pk"]'), item_id="item",
        headers={"x-ms-consistency-level": level} if raw_header else {},
        settings=RequestSettings(consistency_level=None if raw_header else level),
    )
    with pytest.raises(ValueError, match="per-call consistency"):
        getattr(binding, method)(
            driver_handle="invalid-driver-handle", prepared=prepared, timeout_seconds=timeout_seconds
        )


@pytest.mark.parametrize("method", ["read_item", "read_item_async"])
@pytest.mark.parametrize("level", ["Eventual", "ConsistentPrefix", "Session", "BoundedStaleness", "Strong", None])
@pytest.mark.parametrize("raw_header", [False, True])
def test_native_supported_read_consistency_reaches_handle_validation_rust(method, level, raw_header):
    """Supported settings reach handle validation; service parity tests check read outcomes."""
    from azure.cosmos._backend.contracts import PreparedRequest
    from azure.cosmos._backend.request_settings import RequestSettings

    binding = pytest.importorskip("azure.cosmos._rust")
    prepared = PreparedRequest(
        "read_item", "dbs/db/colls/c", b"",
        key_from_header_text('["pk"]'), item_id="item",
        headers={"x-ms-consistency-level": level} if raw_header and level is not None else {},
        settings=RequestSettings(consistency_level=None if raw_header else level),
    )
    with pytest.raises(TypeError, match="_DriverHandle"):
        getattr(binding, method)(driver_handle="invalid-driver-handle", prepared=prepared)
