# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for
# license information.
# -------------------------------------------------------------------------
"""Offline tests for ``read_item``.

These tests need no account and no emulator. The public ``read_item`` method
runs for real on both the sync and the async client; only the call that would
reach the service is replaced by a fake that records what it was given and
returns a canned reply. A fake clock lets the timeout tests check exact time
limits without sleeping.

Most tests check two things: what the read sends (or the error it raises), and
that a bad argument is caught before anything is sent.
"""
import asyncio
from concurrent.futures import Future
from functools import partial
import inspect
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, Mock

import pytest
from azure.core import MatchConditions

from azure.cosmos import CosmosDict
from azure.cosmos._backend import _item_request, item_client as item_client_module
from azure.cosmos._backend._item_request import PreparedRead, binding_partition_key
from azure.cosmos._backend.item_client import ItemOperationClient
from azure.cosmos._backend.partition_key_input import UNDEFINED_PARTITION_KEY
from azure.cosmos._backend.request_settings import RequestSettings
from azure.cosmos.aio._container import ContainerProxy as AsyncContainerProxy
from azure.cosmos.container import ContainerProxy
from azure.cosmos.exceptions import CosmosAccessConditionFailedError, CosmosClientTimeoutError
from azure.cosmos.partition_key import NonePartitionKeyValue, NullPartitionKeyValue

# The CI pipeline runs only tests with this marker. These tests do not use the emulator.
pytestmark = pytest.mark.cosmosEmulator

_CONTAINER_LINK = "dbs/db/colls/c"
_SELF_LINK = "dbs/AQAAAA==/colls/AQAAAIABAAA=/docs/AQAAAIABAAABAAAAAAAAAA==/"


class _ResponseError(Exception):
    pass


@pytest.fixture(name="point_read", params=[False, True], ids=["sync", "async"])
def point_read_fixture(request, monkeypatch):
    """Run the public ``read_item`` against a fake service call.

    The returned object has ``call(...)``, which runs ``read_item``, and records
    what the read sent in ``prepared`` and ``budgets`` (the time limit given to
    each service call). Tests change ``status``, ``body``, ``headers``,
    ``setup_delay`` and ``read_delay`` to set up the case they need.
    """
    async_mode = request.param
    clock = SimpleNamespace(now=100.0)
    fake_time = SimpleNamespace(monotonic=lambda: clock.now)
    monkeypatch.setattr(item_client_module, "time", fake_time)
    monkeypatch.setattr(_item_request, "time", fake_time)

    context = SimpleNamespace(
        clock=clock, status=200, body={"id": "item", "nested": {"values": [1]}}, headers={"etag": '"current"'},
        setup_delay=0.0, read_delay=0.0, budgets=[], prepared=None,
    )
    ready = Future()
    ready.set_result("handle")
    context.handle = ready

    def read(_handle, prepared, *, timeout_seconds=None, **_):
        context.prepared = prepared
        context.budgets.append(timeout_seconds)
        if timeout_seconds is not None and context.read_delay > timeout_seconds:
            clock.now += timeout_seconds
            raise TimeoutError("the read ran out of time")
        clock.now += context.read_delay
        body = b"" if context.status == 304 else json.dumps(context.body).encode()
        return context.status, 0, dict(context.headers), body, None

    service_call = AsyncMock(side_effect=read) if async_mode else Mock(side_effect=read)
    service = SimpleNamespace(
        read_item=service_call, read_item_async=service_call,
        _DriverResponseError=_ResponseError, _DriverTransportError=ConnectionError,
    )

    def acquire(*_):
        clock.now += context.setup_delay
        return service, context.handle

    client = ItemOperationClient({})
    client._acquire = Mock(side_effect=acquire)
    connection = SimpleNamespace(
        default_headers={}, session=None, _item_session=None, _container_properties_cache={},
        item_client=client, ReadItem=MagicMock(),
    )
    proxy = SimpleNamespace(container_link=_CONTAINER_LINK, client_connection=connection)

    def call(*args, **kwargs):
        if async_mode:
            return asyncio.run(AsyncContainerProxy.read_item(proxy, *args, **kwargs))
        return ContainerProxy.read_item(proxy, *args, **kwargs)

    def assert_nothing_sent():
        service_call.assert_not_called()
        client._acquire.assert_not_called()
        connection.ReadItem.assert_not_called()

    context.call, context.connection, context.service_call = call, connection, service_call
    context.assert_nothing_sent = assert_nothing_sent
    return context


def _key(prepared):
    return prepared.partition_key.kind, prepared.partition_key.values


# ---------------------------------------------------------------------------
# What a plain read sends
# ---------------------------------------------------------------------------


def test_read_sends_item_id_partition_key_and_no_body(point_read):
    """A read by id sends the container, the item id and the partition key, and has no body."""
    result = point_read.call("order-42", "customerA")
    assert result["id"] == "item"
    prepared = point_read.prepared
    assert prepared.op == "read_item"
    assert prepared.container_link == _CONTAINER_LINK
    assert prepared.item_id == "order-42"
    assert prepared.item_self_link is None
    assert prepared.body_bytes == b""
    assert _key(prepared) == ("components", ("customerA",))
    point_read.connection.ReadItem.assert_not_called()


def test_read_sends_known_container_resource_id(point_read):
    """If the client already knows the container's resource id, the read sends it along."""
    point_read.connection._container_properties_cache[_CONTAINER_LINK] = {"_rid": "RID=="}
    point_read.call("item", "pk")
    assert point_read.prepared.settings.resource.container_rid == "RID=="


def test_arguments_passed_as_none_change_nothing(point_read):
    """Passing every optional argument as ``None`` sends the same read as leaving them out."""
    point_read.call("item", "pk")
    plain = point_read.prepared
    point_read.call(
        "item", "pk", etag=None, match_condition=None, session_token=None, initial_headers=None,
        max_integrated_cache_staleness_in_ms=None, priority=None, throughput_bucket=None,
        availability_strategy=None, response_hook=None, read_consistency_strategy=None,
    )
    assert point_read.prepared.settings == plain.settings
    assert point_read.prepared.headers == plain.headers == {}


@pytest.mark.parametrize("value,expected", [(5000, 5000), (0, None)])
def test_cache_staleness_is_sent_only_when_positive(point_read, value, expected):
    """A positive ``max_integrated_cache_staleness_in_ms`` is sent; ``0`` sends nothing.

    A positive value lets a dedicated gateway answer from its cache if the
    cached copy is no older than that. ``0`` is treated as "not set".
    """
    point_read.call("item", "pk", max_integrated_cache_staleness_in_ms=value)
    assert point_read.prepared.settings.item.max_staleness_ms == expected
    assert "x-ms-dedicatedgateway-max-age" not in point_read.prepared.headers


@pytest.mark.parametrize("value,error", [("", ValueError), ([], TypeError), (False, TypeError), (0.0, TypeError)])
def test_invalid_cache_staleness_is_not_treated_as_unset(point_read, value, error):
    with pytest.raises(error):
        point_read.call("item", "pk", max_integrated_cache_staleness_in_ms=value)
    point_read.assert_nothing_sent()


def test_priority_throughput_bucket_and_timeout_are_sent(point_read):
    """``priority``, ``throughput_bucket`` and ``timeout`` each reach the request settings."""
    point_read.call("item", "pk", priority="High", throughput_bucket=1, timeout=30)
    settings = point_read.prepared.settings
    assert (settings.priority, settings.throughput_bucket, settings.timeout_seconds) == ("High", 1, 30)
    assert point_read.budgets == [30]


@pytest.mark.parametrize("initial_headers", [{}, {"x-ms-cosmos-throughput-bucket": "9"}])
def test_zero_bucket_overrides_header_and_client_default(point_read, initial_headers):
    header = "x-ms-cosmos-throughput-bucket"
    point_read.connection.default_headers[header] = 7
    point_read.call("item", "pk", throughput_bucket=0, initial_headers=initial_headers)
    assert point_read.prepared.settings.throughput_bucket == 0
    assert header not in point_read.prepared.headers
    point_read.call("item", "pk")
    assert point_read.prepared.settings.throughput_bucket == 7


def test_read_rejects_hedging_step_interval(point_read):
    with pytest.raises(TypeError, match="threshold_ms"):
        point_read.call("item", "pk", availability_strategy={"threshold_ms": 100, "threshold_steps_ms": 50})
    point_read.assert_nothing_sent()


@pytest.mark.parametrize("asynchronous", [False, True], ids=["sync", "async"])
@pytest.mark.parametrize("client_bucket", [0, 7])
def test_client_bucket_and_zero_override_on_wire(asynchronous, client_bucket):
    from _failover_test_gateway import failover_gateway
    from azure.cosmos import CosmosClient
    from azure.cosmos.aio import CosmosClient as AsyncClient

    headers = []
    with failover_gateway(200, read_headers=headers) as (options, _, item):
        requests = [{}, {"throughput_bucket": 0}, {}]
        if asynchronous:
            async def read():
                async with AsyncClient(**options, throughput_bucket=client_bucket) as client:
                    container = client.get_database_client("db").get_container_client("coll")
                    for kwargs in requests:
                        assert await container.read_item(item["id"], item["pk"], **kwargs) == item

            asyncio.run(read())
        else:
            with CosmosClient(**options, throughput_bucket=client_bucket) as client:
                container = client.get_database_client("db").get_container_client("coll")
                for kwargs in requests:
                    assert container.read_item(item["id"], item["pk"], **kwargs) == item
    assert [h.get("x-ms-cosmos-throughput-bucket") for h in headers] == [str(client_bucket), "0", str(client_bucket)]


@pytest.mark.parametrize("asynchronous", [False, True], ids=["sync", "async"])
@pytest.mark.parametrize("client_age", [False, True], ids=["request-age", "client-age"])
def test_cache_staleness_overrides_raw_header_on_wire(asynchronous, client_age):
    from _failover_test_gateway import failover_gateway
    from azure.cosmos import CosmosClient
    from azure.cosmos.aio import CosmosClient as AsyncClient

    header = "x-ms-dedicatedgateway-max-age"
    client_headers = {"X-Client": "first", "x-client": "kept", "X-Shared": "default"}
    request_headers = {"x-shared": "override", "x-extra": "sent"}
    (client_headers if client_age else request_headers)[header] = "700"
    requests = [{"initial_headers": request_headers, "max_integrated_cache_staleness_in_ms": value}
                for value in (0, None, 100)]
    received = []
    with failover_gateway(200, read_headers=received) as (options, _, item):
        options["headers"] = client_headers
        if asynchronous:
            async def read():
                async with AsyncClient(**options) as client:
                    container = client.get_database_client("db").get_container_client("coll")
                    for kwargs in requests:
                        await container.read_item(item["id"], item["pk"], **kwargs)

            asyncio.run(read())
        else:
            with CosmosClient(**options) as client:
                container = client.get_database_client("db").get_container_client("coll")
                for kwargs in requests:
                    container.read_item(item["id"], item["pk"], **kwargs)
    assert [headers.get(header) for headers in received] == [None, "700", "100"]
    assert all((h.get("x-client"), h.get("x-shared"), h.get("x-extra")) == ("kept", "override", "sent")
               for h in received)


@pytest.mark.parametrize("asynchronous", [False, True], ids=["sync", "async"])
def test_cache_staleness_overrides_client_header_on_wire(asynchronous):
    """The read option replaces a client-wide header of the same name; other client-wide headers are kept."""
    from _failover_test_gateway import failover_gateway
    from azure.cosmos import CosmosClient
    from azure.cosmos.aio import CosmosClient as AsyncClient

    header = "x-ms-dedicatedgateway-max-age"
    client_headers = {header: "700", "x-custom-client-header": "kept"}
    requests = [{"max_integrated_cache_staleness_in_ms": value} for value in (0, None, 100)]
    received = []
    with failover_gateway(200, read_headers=received) as (options, _, item):
        if asynchronous:
            async def read():
                async with AsyncClient(**options, headers=client_headers) as client:
                    container = client.get_database_client("db").get_container_client("coll")
                    for kwargs in requests:
                        await container.read_item(item["id"], item["pk"], **kwargs)

            asyncio.run(read())
        else:
            with CosmosClient(**options, headers=client_headers) as client:
                container = client.get_database_client("db").get_container_client("coll")
                for kwargs in requests:
                    container.read_item(item["id"], item["pk"], **kwargs)
    assert [headers.get(header) for headers in received] == [None, "700", "100"]
    assert [headers.get("x-custom-client-header") for headers in received] == ["kept"] * 3


def test_initial_headers_are_sent_as_given(point_read):
    """A custom header in ``initial_headers`` is sent with its value unchanged."""
    point_read.call("item", "pk", initial_headers={"x-trace-id": "abc-123"})
    assert point_read.prepared.headers["x-trace-id"] == "abc-123"
    assert "initial_headers" not in point_read.prepared.headers


@pytest.mark.parametrize("header", ["Accept", "Cache-Control", "uSeR-aGeNt", "x-ms-version"])
def test_standard_headers_are_sent(point_read, header):
    """Standard headers such as ``User-Agent`` in ``initial_headers`` are sent, not rejected."""
    assert point_read.call("item", "pk", initial_headers={header: "custom"})["id"] == "item"
    assert point_read.prepared.headers[header.lower()] == "custom"


# ---------------------------------------------------------------------------
# Arguments a read does not accept
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("name,option_name,value", [
    ("retry_total", "retry_total", 0),
    ("unknown_setting", "unknown_setting", False),
    ("body", "body", {"id": "ignored"}),
    ("populate_query_metrics", "populateQueryMetrics", True),
    ("max_item_count", "maxItemCount", 1),
    ("indexing_directive", "indexingDirective", 1),
    ("post_trigger_include", "postTriggerInclude", "auditRead"),
    ("no_response", "no_response", True),
])
@pytest.mark.parametrize("given", [None, False, "value"])
@pytest.mark.parametrize("source", ["keyword", "request_options", "feed_options"])
def test_unsupported_arguments_fail_before_sending(point_read, name, option_name, value, given, source):
    """An argument a read does not use is rejected, even when its value is ``None`` or ``False``.

    The error names the argument, the caller's options dictionary is left
    unchanged, and nothing is sent.
    """
    value = value if given == "value" else given
    key = name if source == "keyword" else option_name
    options = {key: value}
    kwargs = options if source == "keyword" else {source: options}
    hook = MagicMock()
    with pytest.raises(TypeError, match=key):
        point_read.call("item", "pk", response_hook=hook, **kwargs)
    assert options == {key: value}
    hook.assert_not_called()
    point_read.assert_nothing_sent()


@pytest.mark.parametrize("name,value", [("connection_timeout", 5), ("retry_write", None), ("retry_write", 1)])
@pytest.mark.parametrize("source", ["keyword", "request_options", "feed_options"])
def test_write_and_connection_settings_are_rejected(point_read, name, value, source):
    """``connection_timeout`` and ``retry_write`` do not apply to a single read, so they are rejected."""
    kwargs = {name: value} if source == "keyword" else {source: {name: value}}
    with pytest.raises(TypeError, match=name):
        point_read.call("item", "pk", **kwargs)
    point_read.assert_nothing_sent()


@pytest.mark.parametrize("header", ["x-ms-documentdb-query-enablecrosspartition", "X-MS-MAX-ITEM-COUNT"])
@pytest.mark.parametrize("source", ["initial_headers", "request_options", "feed_options", "nested_headers"])
def test_query_headers_are_not_rejected(point_read, header, source):
    """A read accepts headers that are usually sent with queries, so callers can share one set of headers.

    The read sends the header on, wherever the caller passed it.
    """
    options = {header: "true"}
    kwargs = {"request_options": {"initialHeaders": options}} if source == "nested_headers" else {source: options}
    assert point_read.call("item", "pk", **kwargs)["id"] == "item"
    assert point_read.prepared.headers[header.lower()] == "true"
    assert options == {header: "true"}


def test_partition_key_header_does_not_replace_the_partition_key_argument(point_read):
    """The partition key passed to read_item is the one used, even if a raw partition key header is also given."""
    point_read.call("item", "pk", initial_headers={"x-ms-documentdb-partitionkey": '["other"]'})
    assert _key(point_read.prepared) == ("components", ("pk",))


def test_only_item_and_partition_key_are_positional():
    """Only ``item`` and ``partition_key`` can be passed by position; everything else is keyword-only.

    This lets the SDK add options later without changing what an existing call
    means. ``retry_write`` and ``no_response`` are not parameters of a read.
    """
    for method in (ContainerProxy.read_item, AsyncContainerProxy.read_item):
        parameters = inspect.signature(method).parameters
        assert [name for name, parameter in parameters.items()
                if parameter.kind == inspect.Parameter.POSITIONAL_OR_KEYWORD] == ["self", "item", "partition_key"]
        for name in ("etag", "match_condition", "response_hook"):
            assert parameters[name].kind == inspect.Parameter.KEYWORD_ONLY
        for name in ("post_trigger_include", "retry_write", "no_response"):
            assert name not in parameters


def test_third_positional_argument_fails_before_sending(point_read):
    """A third positional argument raises before anything is sent."""
    with pytest.raises(TypeError):
        point_read.call("item", "pk", None)
    point_read.assert_nothing_sent()


# ---------------------------------------------------------------------------
# Options passed in request_options or feed_options
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("source", ["request_options", "feed_options"])
def test_supported_options_are_used_and_caller_dict_is_not_changed(point_read, source):
    """Supported settings in ``request_options`` or ``feed_options`` reach the read.

    The ``partitionKey`` entry is ignored because the ``partition_key`` argument
    always wins, and the caller's dictionary is not changed.
    """
    options = {
        "partitionKey": "overridden", "priorityLevel": "Low", "throughputBucket": 7,
        "maxIntegratedCacheStaleness": 1000, "sessionToken": "0:-1#1",
        "availabilityStrategy": {"threshold_ms": 100}, "timeout": 5,
        "if-none-match": '"previous"', "x-ms-custom": "value",
    }
    original = dict(options)
    hook = MagicMock()
    assert point_read.call("item", "pk", response_hook=hook, **{source: options})["id"] == "item"
    assert options == original
    settings = point_read.prepared.settings
    assert (settings.priority, settings.throughput_bucket, settings.session_token) == ("Low", 7, "0:-1#1")
    assert settings.item.max_staleness_ms == 1000
    assert settings.item.if_none_match == '"previous"'
    assert settings.hedging.threshold_ms == 100
    assert point_read.prepared.headers["x-ms-custom"] == "value"
    assert _key(point_read.prepared) == ("components", ("pk",))
    assert point_read.budgets == [5]
    hook.assert_called_once()


# ---------------------------------------------------------------------------
# Hedging: sending a copy of a slow read to another region
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("value, expected", [
    (None, None), (False, (False, None)), (True, (True, 500)), ({"threshold_ms": 200}, (True, 200)),
], ids=["not-set", "off", "on", "custom-wait"])
def test_request_hedging_setting_reaches_read(point_read, value, expected):
    """Not set leaves the client's setting in place; False, True or a wait time is sent with the read."""
    point_read.call("item", "pk", availability_strategy=value)
    hedging = point_read.prepared.settings.hedging
    assert (None if hedging is None else (hedging.enabled, hedging.threshold_ms)) == expected


class _FakeConnection:
    """Stands in for the client's connection so no account is contacted."""

    def __init__(self, *, item_client, connection_policy, availability_strategy, **_):
        from azure.cosmos._availability_strategy_config import validate_client_hedging_strategy
        self.item_client = item_client
        self.connection_policy = connection_policy
        self.given_availability_strategy = availability_strategy
        self.availability_strategy = validate_client_hedging_strategy(availability_strategy)
        self.url_connection, self.master_key, self.aad_credentials = "https://account.local", "key", None


@pytest.mark.parametrize("async_client", [False, True], ids=["sync", "async"])
@pytest.mark.parametrize("value, expected", [
    ("not-set", (None, None)), (False, (False, None)), (True, (True, 500)), ({"threshold_ms": 200}, (True, 200)),
], ids=["not-set", "off", "on", "custom-wait"])
def test_client_hedging_setting_reaches_driver(monkeypatch, async_client, value, expected):
    """The client's hedging setting reaches the driver in one of three states.

    Not set leaves the driver's default (hedging on), False turns hedging off,
    and True or a wait time turns it on with that wait. Other operations still
    see False when the setting is not given, as before.
    """
    from azure.cosmos import _rust
    from azure.cosmos import cosmos_client as sync_module
    from azure.cosmos.aio import _cosmos_client as async_module

    module = async_module if async_client else sync_module
    monkeypatch.setattr(module, "CosmosClientConnection", _FakeConnection)
    sent = {}
    monkeypatch.setattr(_rust, "acquire_driver_handle", lambda _url, _key, config, *_: sent.setdefault("c", config))
    monkeypatch.setattr(_rust, "release_driver_handle", lambda _handle: None)
    kwargs = {} if value == "not-set" else {"availability_strategy": value}

    client = module.CosmosClient("https://account.local", "a2V5", **kwargs)
    connection = client.client_connection
    _, ready = connection.item_client._acquire(connection, None)
    ready.result(timeout=10)
    config = sent["c"]
    assert (config.hedging_enabled, config.hedging_threshold_ms) == expected
    assert connection.given_availability_strategy == (False if value == "not-set" else value)
    connection.item_client.close()


def test_feed_options_reach_read_without_changing_caller_dict(point_read):
    """Settings in ``feed_options``, including nested headers, reach the read unchanged."""
    supplied = {
        "timeout": 2, "partitionKey": "ignored", "sessionToken": "0:-1#42",
        "maxIntegratedCacheStaleness": 500, "initialHeaders": {"x-customer": "kept"},
    }
    expected = {**supplied, "initialHeaders": dict(supplied["initialHeaders"])}
    point_read.call("item", "pk", feed_options=supplied)
    assert supplied == expected
    settings = point_read.prepared.settings
    assert (settings.session_token, settings.item.max_staleness_ms) == ("0:-1#42", 500)
    assert point_read.prepared.headers["x-customer"] == "kept"
    assert _key(point_read.prepared) == ("components", ("pk",))
    assert point_read.budgets == [2]


def test_request_options_none_ignores_feed_options(point_read):
    """When ``request_options=None`` is passed, the settings in ``feed_options`` are not used."""
    unused = {"priorityLevel": "Low"}
    assert point_read.call("item", "pk", request_options=None, feed_options=unused)["id"] == "item"
    assert unused == {"priorityLevel": "Low"}
    assert point_read.prepared.settings.priority is None


@pytest.mark.parametrize("request_options,expected", [(None, None), ({}, None), ({"timeout": 3}, 3)])
def test_request_options_win_over_feed_options(point_read, request_options, expected):
    """If ``request_options`` is passed at all, even empty, ``feed_options`` is ignored."""
    point_read.call("item", "pk", request_options=request_options, feed_options={"timeout": 2})
    assert point_read.prepared.settings.timeout_seconds == expected


@pytest.mark.parametrize("timeout", [None, 4])
def test_timeout_argument_wins_over_feed_options(point_read, timeout):
    """The ``timeout`` argument, even ``None``, replaces the timeout in ``feed_options``."""
    point_read.call("item", "pk", feed_options={"timeout": 2}, timeout=timeout)
    assert point_read.prepared.settings.timeout_seconds == timeout


# ---------------------------------------------------------------------------
# etag and match_condition
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("kwargs,error,message", [
    ({"etag": '"v1"'}, ValueError, "'etag' specified without 'match_condition'"),
    ({"match_condition": MatchConditions.IfModified}, ValueError, "'match_condition' specified without 'etag'"),
    ({"etag": "", "match_condition": MatchConditions.IfNotModified}, ValueError, "without 'etag'"),
    ({"match_condition": "invalid"}, TypeError, "Invalid match condition"),
])
def test_incomplete_or_invalid_condition_fails_before_sending(point_read, kwargs, error, message):
    """``etag`` and ``match_condition`` only make sense together.

    Passing only one of them, an empty etag, or a ``match_condition`` that is
    not a ``MatchConditions`` value raises before anything is sent.
    """
    with pytest.raises(error, match=message):
        point_read.call("item", "pk", **kwargs)
    point_read.assert_nothing_sent()


@pytest.mark.parametrize("condition", [MatchConditions.IfPresent, MatchConditions.IfMissing])
@pytest.mark.parametrize("etag", ['"v1"', "", False, 0])
def test_etag_with_exists_or_missing_condition_fails_before_sending(point_read, condition, etag):
    """``IfPresent`` and ``IfMissing`` do not take an etag, so passing one raises before anything is sent."""
    options = {"initialHeaders": {"x-customer": "kept"}}
    hook = MagicMock()
    with pytest.raises(TypeError, match="etag cannot be combined with IfPresent or IfMissing"):
        point_read.call("item", "pk", etag=etag, match_condition=condition, request_options=options,
                        response_hook=hook)
    assert options == {"initialHeaders": {"x-customer": "kept"}}
    hook.assert_not_called()
    point_read.assert_nothing_sent()


@pytest.mark.parametrize("kwargs,value", [
    ({"etag": '"v1"', "match_condition": MatchConditions.IfModified}, '"v1"'),
    ({"match_condition": MatchConditions.IfMissing}, "*"),
    ({"request_options": {"accessCondition": {"type": "IfNoneMatch", "condition": "abc"}}}, "abc"),
])
def test_if_none_match_conditions_are_sent(point_read, kwargs, value):
    """``IfModified``, ``IfMissing`` and an ``IfNoneMatch`` access condition all become If-None-Match.

    ``IfMissing`` uses ``*``. The caller's options dictionary is not changed, so
    reusing it for later reads does not carry a condition along.
    """
    options = kwargs.get("request_options", {"initialHeaders": {"x-customer": "kept"}})
    original = json.loads(json.dumps(options))
    result = point_read.call("item", "pk", **{**kwargs, "request_options": options})
    assert result["id"] == "item"
    assert options == original
    assert point_read.prepared.settings.item.if_none_match == value
    assert "if-match" not in point_read.prepared.headers
    assert "if-none-match" not in point_read.prepared.headers


@pytest.mark.parametrize("kwargs", [
    {"etag": '"v1"', "match_condition": MatchConditions.IfNotModified},
    {"match_condition": MatchConditions.IfPresent},
    {"if_match": '"v1"'},
    {"request_options": {"accessCondition": {"type": "IfMatch", "condition": '"v1"'}}},
    {"initial_headers": {"If-Match": '"v1"'}},
])
def test_if_match_is_rejected_before_sending(point_read, kwargs):
    """A read supports only If-None-Match, so any If-Match condition raises before anything is sent."""
    hook = MagicMock()
    with pytest.raises(TypeError, match=r"read_item\(\) does not support If-Match"):
        point_read.call("item", "pk", response_hook=hook, **kwargs)
    hook.assert_not_called()
    point_read.assert_nothing_sent()


def test_service_412_raises_and_skips_response_hook(point_read):
    """A 412 reply raises ``CosmosAccessConditionFailedError`` and the response hook is not called.

    The hook only runs for a successful read, so a failed condition is never
    reported to it as a success.
    """
    point_read.status = 412
    hook = MagicMock()
    with pytest.raises(CosmosAccessConditionFailedError):
        point_read.call("item", "pk", etag='"old"', match_condition=MatchConditions.IfModified, response_hook=hook)
    hook.assert_not_called()


def test_older_etag_returns_service_reply_unchanged(point_read):
    """With an older etag, the SDK returns what the service sent and does not compare etags itself."""
    result = point_read.call("item", "pk", etag='"old"', match_condition=MatchConditions.IfModified)
    assert result["id"] == "item"
    assert result.get_response_headers()["etag"] == '"current"'


# ---------------------------------------------------------------------------
# response_hook
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("status", [200, 304])
def test_hook_gets_its_own_copies_and_runs_even_when_falsey(point_read, status):
    """The response hook runs even if the hook object is falsey, and cannot change the result.

    A hook whose ``__bool__`` returns False is still a hook, so it must be called.
    Whatever it does to the body and headers it receives must not show up in
    what the caller gets back, for both a normal reply and an empty 304.
    """
    point_read.status = status
    calls = []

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
            calls.append(1)

    result = point_read.call("item", "pk", response_hook=Hook())
    assert isinstance(result, CosmosDict)
    assert "added" not in result
    assert result.get_response_headers()["etag"] == '"current"'
    assert result == ({} if status == 304 else {"id": "item", "nested": {"values": [1]}})
    assert point_read.connection.last_response_headers["etag"] == '"current"'
    assert calls == [1]
    point_read.service_call.assert_called_once()


def test_hook_error_is_raised_and_read_is_not_repeated(point_read):
    """If the response hook raises, that same error reaches the caller and the read is not sent again."""
    error = NotImplementedError("customer callback")
    hook = MagicMock(side_effect=error)
    with pytest.raises(NotImplementedError) as raised:
        point_read.call("item", "pk", response_hook=hook)
    assert raised.value is error
    hook.assert_called_once()
    point_read.service_call.assert_called_once()


@pytest.mark.parametrize("hook", [False, 0, 1, "not-callable", {}])
def test_hook_that_cannot_be_called_fails_before_sending(point_read, hook):
    """A ``response_hook`` that is not callable raises before anything is sent."""
    with pytest.raises(TypeError, match="response_hook"):
        point_read.call("item", "pk", response_hook=hook)
    point_read.assert_nothing_sent()


@pytest.mark.parametrize("kind", ["function", "callable", "partial", "partial-callable", "async-generator"])
def test_async_hook_fails_before_sending(point_read, kind):
    """``read_item`` only accepts a synchronous response hook, on both clients.

    An ``async`` function, an object with an ``async`` ``__call__``, either of
    those wrapped in ``functools.partial``, and an async generator are all
    rejected before anything is sent.
    """
    async def hook(_headers, _body):
        pytest.fail("An asynchronous response hook must not run")

    class AsyncHook:
        async def __call__(self, _headers, _body):
            pytest.fail("An asynchronous response hook must not run")

    async def generator_hook(_headers, body):
        pytest.fail("An asynchronous generator hook must not run")
        yield body

    hooks = {
        "function": hook, "callable": AsyncHook(), "partial": partial(hook),
        "partial-callable": partial(AsyncHook()), "async-generator": generator_hook,
    }
    with pytest.raises(TypeError, match="read_item response_hook must be a synchronous callable"):
        point_read.call("item", "pk", response_hook=hooks[kind])
    point_read.assert_nothing_sent()


@pytest.mark.parametrize("callable_object", [False, True])
def test_hook_wrapped_in_partial_runs_once(point_read, callable_object):
    """A synchronous hook wrapped in ``functools.partial`` runs once with the reply."""
    calls = []

    def hook(headers, body):
        calls.append((headers["etag"], body["id"]))

    class Hook:
        def __call__(self, headers, body):
            hook(headers, body)

    result = point_read.call("item", "pk", response_hook=partial(Hook() if callable_object else hook))
    assert result["id"] == "item"
    assert calls == [('"current"', "item")]


# ---------------------------------------------------------------------------
# Reading by item dictionary
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("id_fields", [{}, {"id": "item"}, {"id": "different-item"}, {"id": None}, {"id": 42}])
def test_item_dictionary_is_read_by_its_self_link(point_read, id_fields):
    """When ``item`` is a dictionary, the read uses its ``_self`` link and ignores its ``id``.

    The dictionary the caller passed is not changed.
    """
    item = {**id_fields, "_self": _SELF_LINK}
    before = dict(item)
    assert point_read.call(item, "pk")["id"] == "item"
    assert item == before
    assert point_read.prepared.item_id is None
    assert point_read.prepared.item_self_link == _SELF_LINK


def test_item_dictionary_without_self_link_fails_before_sending(point_read):
    """A dictionary without ``_self`` raises ``KeyError``; the read does not fall back to its ``id``."""
    with pytest.raises(KeyError, match="_self"):
        point_read.call({"id": "item"}, "pk")
    point_read.assert_nothing_sent()


@pytest.mark.parametrize("self_link", [None, 42])
def test_item_dictionary_with_invalid_self_link_fails_before_sending(point_read, self_link):
    """A ``_self`` value that is not a string raises; the read does not fall back to the ``id``."""
    with pytest.raises(TypeError, match="_self"):
        point_read.call({"id": "item", "_self": self_link}, "pk")
    point_read.assert_nothing_sent()


# ---------------------------------------------------------------------------
# Timeouts
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("timeout", [-1, -0.5, True, "2", float("nan"), float("inf"), 2**64, 10**1000])
def test_unusable_timeout_fails_before_sending(point_read, timeout):
    """A timeout that is not a usable number of seconds raises before anything is sent.

    The timeout must not be negative and must be less than ``2**64``. Booleans
    and strings raise ``TypeError``; the other values raise ``ValueError``.
    """
    error = TypeError if isinstance(timeout, (bool, str)) else ValueError
    with pytest.raises(error, match="timeout"):
        point_read.call("item", "pk", timeout=timeout)
    point_read.assert_nothing_sent()


def test_unusable_timeout_in_feed_options_fails_before_sending(point_read):
    """The same timeout rules apply to a timeout passed in ``feed_options``."""
    with pytest.raises(ValueError, match="timeout"):
        point_read.call("item", "pk", feed_options={"timeout": -1})
    point_read.assert_nothing_sent()


@pytest.mark.parametrize("timeout", [0, 0.5])
def test_timeout_below_one_second_is_raised_to_one_second(point_read, timeout):
    """A timeout of zero or a fraction of a second is used as one second."""
    assert point_read.call("item", "pk", timeout=timeout)["id"] == "item"
    assert point_read.prepared.settings.timeout_seconds == 1
    assert point_read.budgets == [1]


def test_client_default_timeout_below_one_second_is_raised_to_one_second(point_read):
    """The client's default timeout follows the same rule as a per-call timeout."""
    point_read.connection.item_client._default_timeout = 0.5
    assert point_read.call("item", "pk")["id"] == "item"
    assert point_read.prepared.settings.timeout_seconds == 1
    assert point_read.budgets == [1]


def test_time_left_after_setup_is_passed_on_exactly(point_read):
    """If client setup takes 0.75s of a 1s timeout, the read is given exactly the 0.25s left."""
    point_read.setup_delay = 0.75
    point_read.read_delay = 0.125
    assert point_read.call("item", "pk", timeout=1)["id"] == "item"
    assert point_read.budgets == [0.25]


def test_setup_that_uses_up_timeout_never_sends_read(point_read):
    """If client setup uses up the whole timeout, the read is never sent and the hook does not run."""
    point_read.setup_delay = 2
    hook = MagicMock()
    with pytest.raises(CosmosClientTimeoutError):
        point_read.call("item", "pk", timeout=1, response_hook=hook)
    point_read.service_call.assert_not_called()
    hook.assert_not_called()


def test_setup_that_uses_exact_timeout_never_sends_read(point_read):
    """Using exactly the whole timeout on setup leaves no time, so the read is not sent."""
    point_read.setup_delay = 1
    with pytest.raises(CosmosClientTimeoutError):
        point_read.call("item", "pk", timeout=1)
    point_read.service_call.assert_not_called()


def test_timeout_covers_the_whole_call(point_read):
    """The timeout covers the whole call, not each step on its own.

    Setup takes 0.75s and the read would take 0.5s. Neither is over 1s alone,
    but together they are, so the call fails after exactly 1s.
    """
    point_read.setup_delay = 0.75
    point_read.read_delay = 0.5
    with pytest.raises(CosmosClientTimeoutError):
        point_read.call("item", "pk", timeout=1)
    assert point_read.budgets == [0.25]
    assert point_read.clock.now == 101


def test_waiting_for_first_time_setup_counts_against_timeout(point_read):
    """On the first read the client finishes its setup, and that wait counts against the timeout.

    Here setup never finishes, so the call raises a timeout error after one
    second without sending the read.
    """
    point_read.handle = Future()
    with pytest.raises(CosmosClientTimeoutError):
        point_read.call("item", "pk", timeout=1)
    point_read.service_call.assert_not_called()


# ---------------------------------------------------------------------------
# Partition key values that mean "no value"
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("key,expected", [
    (None, (None,)),
    (NullPartitionKeyValue, (None,)),
    (NonePartitionKeyValue, (UNDEFINED_PARTITION_KEY,)),
])
def test_empty_partition_key_values_keep_their_meaning(point_read, key, expected):
    """``None`` and ``NullPartitionKeyValue`` mean a stored JSON null; ``NonePartitionKeyValue`` means
    the property is missing from the item.

    These are different partition keys, so mixing them up would read a
    different item.
    """
    point_read.call("item", key)
    assert _key(point_read.prepared) == ("components", expected)


# ---------------------------------------------------------------------------
# read_consistency_strategy
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("source", ["keyword", "request_options", "feed_options"])
@pytest.mark.parametrize("strategy", [None, "Default", "Eventual", "Session", "LatestCommitted", "GlobalStrong"])
def test_read_consistency_strategy_reaches_settings(point_read, source, strategy):
    """``read_consistency_strategy`` reaches the request settings and is not sent as a raw header."""
    option = {"read_consistency_strategy": strategy}
    point_read.call("item", "pk", **(option if source == "keyword" else {source: option}))
    assert point_read.prepared.settings.read_consistency_strategy == strategy
    assert "x-ms-consistency-level" not in point_read.prepared.headers
    assert "x-ms-cosmos-read-consistency-strategy" not in point_read.prepared.headers


@pytest.mark.parametrize("source", ["keyword", "request_options", "feed_options"])
@pytest.mark.parametrize("strategy", ["Strong", "ConsistentPrefix", "BoundedStaleness", "", "session", False])
def test_unknown_read_consistency_strategy_fails_before_sending(point_read, source, strategy):
    """An unknown strategy name raises ``ValueError``; names are case-sensitive. A non-string raises ``TypeError``."""
    option = {"read_consistency_strategy": strategy}
    with pytest.raises(TypeError if strategy is False else ValueError, match="read_consistency_strategy"):
        point_read.call("item", "pk", **(option if source == "keyword" else {source: option}))
    point_read.assert_nothing_sent()


@pytest.mark.parametrize("source", ["initial_headers", "request_options", "feed_options"])
@pytest.mark.parametrize("name", ["X-MS-CONSISTENCY-LEVEL", "X-Ms-Cosmos-Read-Consistency-Strategy"])
def test_raw_consistency_header_is_rejected(point_read, source, name):
    """A raw consistency header is rejected, even next to ``read_consistency_strategy``.

    The error points the caller to ``read_consistency_strategy`` instead.
    """
    with pytest.raises(TypeError, match="read_consistency_strategy"):
        point_read.call("item", "pk", read_consistency_strategy="Session", **{source: {name: None}})
    point_read.assert_nothing_sent()


# ---------------------------------------------------------------------------
# Checks done by the low-level read functions before they use the client handle
# ---------------------------------------------------------------------------


def _prepared(item_id="item", self_link=None, **settings):
    return PreparedRead(_CONTAINER_LINK, item_id, self_link, binding_partition_key("pk"),
                        RequestSettings(**settings), {})


@pytest.mark.parametrize("method", ["read_item", "read_item_async"])
@pytest.mark.parametrize("self_link,error,message", [
    (_SELF_LINK, TypeError, "_DriverHandle"),
    (None, ValueError, "read_item requires an item id or a _self link"),
    ("", ValueError, "target _self"),
    ("dbs/db/colls/c", ValueError, "target _self"),
])
def test_low_level_read_checks_item_target_first(method, self_link, error, message):
    """A missing or malformed item address is rejected before the handle is checked.

    A valid ``_self`` link passes this check and then fails only because the
    test passes a fake handle.
    """
    functions = pytest.importorskip("azure.cosmos._rust")
    with pytest.raises(error, match=message):
        getattr(functions, method)("invalid-handle", _prepared(None, self_link))


@pytest.mark.parametrize("method", ["read_item", "read_item_async"])
@pytest.mark.parametrize("seconds", [0, -1, float("nan"), float("inf"), 2**64])
def test_low_level_read_checks_timeout_first(method, seconds):
    """A time limit that is not a finite positive number is rejected before the handle is checked."""
    functions = pytest.importorskip("azure.cosmos._rust")
    with pytest.raises(ValueError, match="timeout_seconds"):
        getattr(functions, method)("invalid-handle", _prepared(), timeout_seconds=seconds)


@pytest.mark.parametrize("method", ["read_item", "read_item_async"])
@pytest.mark.parametrize("strategy", ["Default", "Eventual", "Session", "LatestCommitted", "GlobalStrong", None])
def test_low_level_read_accepts_every_supported_strategy(method, strategy):
    """Every supported ``read_consistency_strategy`` passes the setting checks.

    The call then fails only because the test passes a fake handle.
    """
    functions = pytest.importorskip("azure.cosmos._rust")
    with pytest.raises(TypeError, match="_DriverHandle"):
        getattr(functions, method)("invalid-handle", _prepared(read_consistency_strategy=strategy))


def _refresh_client(handle="handle", client_timeout=None):
    client = ItemOperationClient({"timeout": client_timeout})
    client._binding = SimpleNamespace(
        refresh_container_if_recreated=Mock(return_value=True),
        refresh_container_if_recreated_async=AsyncMock(return_value=True),
    )
    client._handle = handle
    return client


def _refresh(client, use_async, rid, options):
    if use_async:
        return asyncio.run(client.refresh_recreated_container_async(_CONTAINER_LINK, rid, options))
    return client.refresh_recreated_container(_CONTAINER_LINK, rid, options)


def _refresh_call(client, use_async):
    binding = client._binding
    return binding.refresh_container_if_recreated_async if use_async else binding.refresh_container_if_recreated


@pytest.mark.parametrize("use_async", [False, True])
@pytest.mark.parametrize("read_timeout, client_timeout, expected_seconds", [
    (10, None, 6.0),  # The read started 4 seconds ago with a 10 second limit.
    (None, 5, 1.0),   # Without a limit on the read, the client's limit applies.
    (None, None, None),
])
def test_container_read_refresh_keeps_the_read_limits(
    monkeypatch, use_async, read_timeout, client_timeout, expected_seconds
):
    """After ``container.read()``, the refresh gets the time left and the read's excluded regions."""
    monkeypatch.setattr(item_client_module.time, "time", lambda: 104.0)
    client = _refresh_client(client_timeout=client_timeout)
    options = {"operationStartTime": 100.0, "excludedLocations": ("West US",)}
    if read_timeout is not None:
        options["timeout"] = read_timeout

    assert _refresh(client, use_async, "new-rid", options) is True
    _refresh_call(client, use_async).assert_called_once_with(
        "handle", _CONTAINER_LINK, "new-rid", expected_seconds, ["West US"])


@pytest.mark.parametrize("use_async", [False, True])
@pytest.mark.parametrize("handle, rid, now", [
    (None, "new-rid", 101.0),     # No item operation has run, so there is nothing to update.
    ("handle", None, 101.0),      # The read returned no resource ID.
    ("handle", "new-rid", 110.0), # The read used up its 10 second limit.
])
def test_container_read_refresh_is_skipped(monkeypatch, use_async, handle, rid, now):
    """The refresh does nothing when it has nothing to update or no time left."""
    monkeypatch.setattr(item_client_module.time, "time", lambda: now)
    client = _refresh_client(handle=handle)
    options = {"timeout": 10, "operationStartTime": 100.0}

    assert _refresh(client, use_async, rid, options) is False
    _refresh_call(client, use_async).assert_not_called()