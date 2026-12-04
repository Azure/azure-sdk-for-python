# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Unit tests for reading a container's properties (no network).

These tests check that:

* settings and match conditions reach the request, and invalid ones are rejected
  before any request is sent;
* the response hook cannot change the result or the client's cached container
  properties;
* a failed read is not retried, and nothing is cached.

Most tests run with both the sync and async clients. All responses are faked.
"""
from common.typed_requests import wire_headers, settings_options, settings_from_options

import asyncio
import copy
import inspect
import json
import time
import warnings
from concurrent.futures import ThreadPoolExecutor
from functools import partial
from threading import Event
from unittest.mock import MagicMock

import pytest
from azure.core import MatchConditions
from azure.core.utils import CaseInsensitiveDict

from azure.cosmos import exceptions
from azure.cosmos._backend.contracts import BackendResponse
from azure.cosmos._backend.operations import OP_READ_CONTAINER
from azure.cosmos._constants import _Constants as Constants
from azure.cosmos._cosmos_responses import CosmosDict
from azure.cosmos._helpers._client_context import CosmosClientContext
from azure.cosmos.container import ContainerProxy
from azure.cosmos.aio._container import ContainerProxy as AsyncContainerProxy
from .test_delete_container_backend_unit import delete_case


@pytest.fixture
def read_case(delete_case):
    """Build a container whose read goes to a fake Rust sender.

    The properties are nested on purpose: a partition key holding a list of paths,
    and an indexing policy holding a list of dictionaries. That lets a test show
    that a response hook's edits do not reach the caller's result or the cached
    copy, which a shallow copy would not guarantee.

    """
    case = delete_case
    case.properties = {
        "id": "c1", "_rid": "rid1", "partitionKey": {"paths": ["/pk"], "kind": "Hash"},
        "indexingPolicy": {"indexingMode": "consistent", "excludedPaths": [{"path": "/hidden/*"}]},
    }
    case.headers = CaseInsensitiveDict({"etag": '"v1"', "x-ms-request-charge": "1", "x-ms-activity-id": "read"})
    case.sender.response = BackendResponse(
        status_code=200, headers=case.headers.copy(),
        body=json.dumps(case.properties).encode(), diagnostics="read trace",
    )

    case.container = case.database.get_container_client("c1")
    return case


def _read(case, *args, **kwargs):
    """Call ``container.read`` and wait for it if the async proxy is under test."""
    result = case.container.read(*args, **kwargs)
    return asyncio.run(result) if inspect.isawaitable(result) else result


def test_recreated_container_metadata_shared_only_with_own_client_rust(read_case):
    case = read_case
    sibling = case.database.get_container_client(case.container.id)
    link = sibling.container_link
    metadata = case.client_context.container_metadata
    other_context = CosmosClientContext(case.sender)
    other = type(case.container)(
        None, case.database.database_link, sibling.id, properties=dict(case.properties, _rid="other"),
        _client_context=other_context,
    )

    def cached(proxy):
        value = proxy._get_properties()
        return asyncio.run(value) if inspect.isawaitable(value) else value

    _read(case)
    assert cached(sibling) is metadata.properties["rid1"]
    new = dict(case.properties, _rid="rid2", partitionKey={"paths": ["/new"]})
    case.sender.response = BackendResponse(status_code=200, headers=case.headers, body=json.dumps(new).encode())
    _read(case)

    assert cached(sibling) is metadata.properties["rid2"] is metadata.properties[link]
    assert cached(sibling)["partitionKey"] == new["partitionKey"]
    assert metadata.properties["rid1"]["container_link"] == link
    assert cached(other)["_rid"] == "other"
    assert set(other_context.container_metadata.properties) == {link, "other"}
    assert case.sender.execute.call_count == 2


def test_concurrent_proxies_share_one_cold_metadata_read_rust(read_case, monkeypatch):
    case = read_case
    metadata = case.client_context.container_metadata
    proxies = [case.container, case.database.get_container_client(case.container.id)]
    ready = asyncio.Event() if case.is_async else Event()
    get_lock = metadata.async_lock_for if case.is_async else metadata.lock_for
    lookups = []

    def lock_for(link):
        lock = get_lock(link)
        lookups.append(link)
        if len(lookups) == 2:
            ready.set()
        return lock

    monkeypatch.setattr(metadata, get_lock.__name__, lock_for)
    if case.is_async:
        async def send(*args, **kwargs):
            await asyncio.wait_for(ready.wait(), timeout=5)
            return case.sender.response

        async def run():
            return await asyncio.gather(*(proxy._get_properties() for proxy in proxies))

        case.sender.execute.side_effect = send
        first, second = asyncio.run(run())
    else:
        def send(*args, **kwargs):
            assert ready.wait(5)
            return case.sender.response

        case.sender.execute.side_effect = send
        with ThreadPoolExecutor(max_workers=2) as pool:
            first, second = pool.map(lambda proxy: proxy._get_properties(), proxies)
    assert first is second
    case.sender.execute.assert_called_once()


def _assert_no_request(case):
    """Check that no read was sent and nothing was cached.

    A rejected read must not leave a stale or half-built entry in the container
    properties cache, because later calls would trust it.
    """
    case.sender.execute.assert_not_called()
    case.client_context.container_metadata.set_properties.assert_not_called()


@pytest.mark.parametrize("with_deadline", [False, True])
def test_metadata_preload_accepts_internal_start_time_and_keeps_time_limit_rust(read_case, with_deadline):
    """Loading container properties for another operation accepts the SDK's internal
    start time in the options.

    The options carry an internal start time, an excluded region, and a timeout,
    with and without an operation time limit. Properties are loaded with one request
    and then served from the cache, and the caller's options are not changed.

    The excluded region, the timeout, and the time limit reach the request, and the
    internal start time is not sent as a header.
    """
    case = read_case
    deadline = time.monotonic() + 30 if with_deadline else None
    options = {Constants.OperationStartTime: time.time() - 1, "excludedLocations": ["West US"], "timeout": 20}
    if deadline is not None:
        options["_item_operation_deadline"] = deadline
    original = copy.deepcopy(options)

    def properties():
        result = case.container._get_properties_with_options(options)
        return asyncio.run(result) if inspect.isawaitable(result) else result

    assert properties()["_rid"] == "rid1"
    assert properties()["_rid"] == "rid1"
    assert options == original
    case.client_context.container_metadata.set_properties.assert_called_once()
    case.sender.execute.assert_called_once()
    call = case.sender.execute.call_args
    assert call.kwargs["deadline"] == deadline
    prepared = call.args[0]
    assert prepared.op == OP_READ_CONTAINER
    assert prepared.settings.excluded_locations == ("West US",)
    assert prepared.settings.timeout_seconds == 20
    assert "operationstarttime" not in {name.lower() for name in wire_headers(prepared)}


def test_expired_metadata_preload_time_limit_sends_no_request_rust(read_case, recwarn):
    """If the operation's time limit has already passed, loading container properties
    raises a timeout error without sending a request or caching anything.
    """
    case = read_case
    options = {
        Constants.OperationStartTime: time.time(),
        "_item_operation_deadline": time.monotonic() - 1,
        "timeout": 20,
    }
    with pytest.raises(exceptions.CosmosClientTimeoutError):
        result = case.container._get_properties_with_options(options)
        if inspect.isawaitable(result):
            asyncio.run(result)
    _assert_no_request(case)
    assert not any("was never awaited" in str(w.message) for w in recwarn)


def test_sync_async_read_parameter_contracts_match_rust():
    """The sync and async container reads take exactly the same parameters, so a
    customer porting code between them does not find an option missing or
    renamed on one side.
    """
    assert inspect.signature(ContainerProxy.read) == inspect.signature(AsyncContainerProxy.read)


@pytest.mark.parametrize("args", [(None,), (None, True), (None, True, True)])
def test_all_settings_require_keywords_rust(read_case, args):
    """Container read takes no positional arguments at all.

    One, two, and three positional values are each a ``TypeError``. Older code
    passed settings this way; accepting them now would bind a value to whatever
    argument happens to sit in that position. Nothing is read and nothing is
    cached.
    """
    with pytest.raises(TypeError):
        _read(read_case, *args)
    _assert_no_request(read_case)


@pytest.mark.parametrize("option,wire_option", [
    ("session_token", "sessionToken"), ("populate_query_metrics", "populateQueryMetrics"),
])
@pytest.mark.parametrize("source", ["keyword", "request_options", "feed_options"])
@pytest.mark.parametrize("value", [None, False, True, "unused"])
def test_obsolete_options_rejected_by_presence_rust(read_case, option, wire_option, source, value):
    """Retired options are rejected because they were passed at all, not because of
    what they were set to.

    ``session_token`` and ``populate_query_metrics`` raise ``TypeError`` for every
    value, including None and False, whether passed as a keyword or inside
    ``request_options`` or ``feed_options``. Ignoring a false value would leave a
    customer believing the setting still applies. The hook does not run, nothing is
    sent, and nothing is cached.
    """
    response_hook = MagicMock()
    kwargs = {option: value} if source == "keyword" else {source: {wire_option: value}}
    with pytest.raises(TypeError, match=option):
        _read(read_case, response_hook=response_hook, **kwargs)
    response_hook.assert_not_called()
    _assert_no_request(read_case)




@pytest.mark.parametrize("kwargs", [
    {"no_response": True}, {"no_response": False}, {"no_response": None},
    {"max_item_count": 5}, {"max_item_count": None},
    {"request_options": {"responsePayloadOnWriteDisabled": False}},
    {"request_options": {"maxItemCount": 5}},
    {"feed_options": {"max_item_count": 5}},
    {"request_options": {}, "feed_options": {"no_response": True}},
    {"request_options": {"maxItemCount": None}, "feed_options": {}},
])
def test_page_and_write_reply_options_rejected_rust(read_case, kwargs):
    """``no_response`` and ``max_item_count`` raise ``TypeError`` for every value, as
    a keyword or inside either options dictionary. The read returns one container's
    properties, so there is no page to size and no write reply to skip. The hook
    does not run, nothing is sent, and the caller's dictionaries are not changed.
    """
    original = copy.deepcopy(kwargs)
    response_hook = MagicMock()
    with pytest.raises(TypeError, match=r"^ContainerProxy\.read\(\) does not support the '(no_response|max_item_count)' option"):
        _read(read_case, response_hook=response_hook, **kwargs)
    assert kwargs == original
    response_hook.assert_not_called()
    _assert_no_request(read_case)


@pytest.mark.parametrize("quota", [None, False, True])
@pytest.mark.parametrize("statistics", [None, False, True])
def test_quota_and_statistics_flags_reach_request_rust(read_case, quota, statistics):
    """The quota and partition statistics flags reach the request as headers.

    When unset, they are left out of the request instead of being sent with a
    default value. A flag set to False is also left out, since asking for no extra
    information is the same as not asking.

    The read returns the container properties and fills the properties cache exactly
    once.
    """
    case = read_case
    result = _read(
        case, populate_quota_info=quota, populate_partition_key_range_statistics=statistics,
        read_consistency_strategy="Session",
    )
    assert isinstance(result, CosmosDict)
    assert result == case.properties
    case.client_context.container_metadata.set_properties.assert_called_once()
    prepared = case.sender.execute.call_args.args[0]
    assert prepared.op == OP_READ_CONTAINER
    assert prepared.settings.read_consistency_strategy == "Session"
    assert prepared.container_link == "dbs/db1/colls/c1"
    assert prepared.body_bytes == b""
    headers = wire_headers(prepared)
    for header, value in [
        ("x-ms-documentdb-populatequotainfo", quota),
        ("x-ms-documentdb-populatepartitionstatistics", statistics),
    ]:
        if not value:
            assert header not in headers
        else:
            assert str(headers[header]).lower() == str(value).lower()


@pytest.mark.parametrize("kwargs,expected", [
    ({}, None),
    ({"etag": '"v1"', "match_condition": MatchConditions.IfModified}, ("IfNoneMatch", '"v1"')),
    ({"etag": "unused", "match_condition": MatchConditions.IfMissing}, ("IfNoneMatch", "*")),
])
def test_conditions_preserved_without_unused_etag_fallback_rust(read_case, kwargs, expected):
    """Conditional reads carry the customer's match condition, with no warning.

    An etag with ``IfModified`` becomes an if-none-match condition. ``IfMissing``
    becomes the wildcard ``*`` form, and the etag passed with it is ignored,
    because that condition does not depend on a version. Ignoring it is correct, and
    no warning is raised.
    """
    case = read_case
    with warnings.catch_warnings(record=True) as notices:
        warnings.simplefilter("always")
        _read(case, **kwargs)
    assert not notices
    conditions = case.sender.execute.call_args.args[0].settings.item
    assert conditions.if_match == (expected[1] if expected and expected[0] == "IfMatch" else None)
    assert conditions.if_none_match == (expected[1] if expected and expected[0] == "IfNoneMatch" else None)


@pytest.mark.parametrize("kwargs", [
    {"etag": '"v1"', "match_condition": MatchConditions.IfNotModified},
    {"etag": "unused", "match_condition": MatchConditions.IfPresent},
    {"if_match": '"v1"'},
])
def test_if_match_is_rejected_before_sending_rust(read_case, kwargs):
    """Reading a container supports only If-None-Match, so If-Match fails before
    any request is sent.
    """
    with pytest.raises(TypeError, match=r"read\(\) does not support If-Match conditions"):
        _read(read_case, **kwargs)
    _assert_no_request(read_case)


@pytest.mark.parametrize("kwargs,error", [
    ({"etag": "v1"}, ValueError),
    ({"match_condition": MatchConditions.IfNotModified}, ValueError),
    ({"match_condition": MatchConditions.IfModified}, ValueError),
    ({"match_condition": "invalid"}, TypeError),
])
def test_invalid_conditions_send_no_request_rust(read_case, kwargs, error):
    """An incomplete or invalid match condition stops the read.

    An etag without a condition, and a condition that needs an etag but has none,
    raise ``ValueError``. A condition that is not a ``MatchConditions`` value raises
    ``TypeError``. Sending any of them would perform an unconditional read for a
    customer who expected a conditional one. Nothing is sent and nothing is cached.
    """
    with pytest.raises(error):
        _read(read_case, **kwargs)
    _assert_no_request(read_case)


@pytest.mark.parametrize("timeout", [None, 1, 1.25, 10])
def test_supported_timeout_rust(read_case, timeout):
    """A valid timeout reaches the request exactly as given, in seconds.

    Whole numbers, fractions, and no timeout at all are covered. Rounding the value
    would give the customer a different limit than the one they set.
    """
    case = read_case
    _read(case, timeout=timeout)
    options = settings_options(case.sender.execute.call_args.args[0])
    assert options.get("timeout_seconds") == timeout


@pytest.mark.parametrize("source", ["request_options", "feed_options"])
def test_read_preserves_options_after_rejecting_nested_timeout_rust(read_case, source):
    options = {"timeout": 10}
    with pytest.raises(TypeError, match="pass timeout directly"):
        _read(read_case, **{source: options})
    assert options == {"timeout": 10}
    _assert_no_request(read_case)


@pytest.mark.parametrize("kwargs", [
    {"timeout": 0.5}, {"timeout": False}, {"timeout": float("nan")},
    {"timeout": float("inf")}, {"timeout": "10"},
    {"connection_timeout": 2}, {"connection_timeout": None},
    {Constants.OperationStartTime: 123, "unsupported_option": True},
])
def test_unsupported_settings_fail_before_request_rust(read_case, kwargs):
    """Settings that the Rust driver does not support raise an error before any
    request is sent.

    The settings are timeouts that are too small, False, NaN, infinite, or a string;
    a connection timeout; and an unknown keyword.

    A timeout of False or a string is the wrong type and raises ``TypeError``.
    Other invalid timeouts raise ``ValueError``. Each of the other settings raises
    ``TypeError`` naming ``ContainerProxy.read``, with nothing sent and nothing
    cached.
    """
    case = read_case
    if "timeout" in kwargs:
        wrong_type = isinstance(kwargs["timeout"], (bool, str))
        with pytest.raises(TypeError if wrong_type else ValueError, match="timeout must be"):
            _read(case, **kwargs)
        _assert_no_request(case)
        return
    with pytest.raises(TypeError, match=r"ContainerProxy\.read"):
        _read(case, **kwargs)
    _assert_no_request(case)


def test_standard_initial_headers_reach_request_rust(read_case):
    """Standard headers such as ``User-Agent`` and ``x-ms-version`` in
    ``initial_headers`` are passed on with the read instead of being rejected.
    """
    case = read_case
    result = _read(case, initial_headers={"User-Agent": "custom", "x-ms-version": "custom"})
    assert result == case.properties
    headers = wire_headers(case.sender.execute.call_args.args[0])
    assert headers["user-agent"] == "custom"
    assert headers["x-ms-version"] == "custom"


@pytest.mark.parametrize("source", ["keyword", "request_options", "feed_options"])
@pytest.mark.parametrize("option,value", [
    ("raw_request_hook", None),
    ("raw_response_hook", False),
    ("connection_verify", False),
    ("transport", None),
    ("proxies", {}),
    ("availability_strategy", {"threshold_steps_ms": 10}),
    ("retry_write", 0),
])
def test_unsupported_transport_settings_raise_type_error_without_request_rust(read_case, source, option, value):
    """Transport settings that the Rust driver does not support raise
    ``TypeError``, wherever they are passed.

    The settings are ``raw_request_hook``, ``raw_response_hook``,
    ``connection_verify``, ``transport``, ``proxies``, ``availability_strategy``,
    and ``retry_write``. Each is passed as a keyword and inside ``request_options``
    and ``feed_options``. No request is sent, nothing is cached, and the hook does
    not run.
    """
    wire_option = "availabilityStrategy" if option == "availability_strategy" else option
    kwargs = {option: value} if source == "keyword" else {source: {wire_option: value}}
    hook = MagicMock()
    with pytest.raises(TypeError):
        _read(read_case, response_hook=hook, **kwargs)
    hook.assert_not_called()
    _assert_no_request(read_case)


@pytest.mark.parametrize("kwargs", [
    {"consistency_level": "Session"},
    {"request_options": {"consistencyLevel": "Session"}},
    {"feed_options": {"consistencyLevel": "Session"}},
    {"initial_headers": {"x-ms-consistency-level": "Session"}},
])
def test_read_rejects_removed_consistency_before_dispatch_rust(read_case, kwargs):
    with pytest.raises(TypeError, match="read_consistency_strategy"):
        _read(read_case, **kwargs)
    _assert_no_request(read_case)


@pytest.mark.parametrize("status,body", [(200, b"{}"), (304, b"")])
def test_empty_read_response_hook_preserves_not_modified_none_rust(read_case, status, body):
    """An empty read response returns an empty result, and the hook can tell a not-
    modified response apart.

    For a 304 (not modified) response the hook receives None. For a 200 response
    with an empty body it receives an empty dictionary that is a separate copy from
    the result. A header the hook changes does not reach the result or the client's
    saved response headers.
    """
    case = read_case
    case.sender.response = BackendResponse(
        status_code=status, headers=case.headers.copy(), body=body,
    )
    received = []

    def response_hook(headers, properties):
        received.append(properties)
        headers["etag"] = "changed"

    result = _read(case, response_hook=response_hook)
    assert isinstance(result, CosmosDict)
    assert result == {}
    assert len(received) == 1
    if status == 304:
        assert received[0] is None
    else:
        assert received[0] == {}
        assert received[0] is not result
    assert result.get_response_headers()["etag"] == '"v1"'
    assert case.client_context.response_state.last_response_headers["etag"] == '"v1"'
    case.sender.execute.assert_called_once()


@pytest.mark.parametrize("warm_cache", [False, True], ids=["cold-cache", "warm-cache"])
def test_not_modified_read_preserves_metadata_cache_rust(read_case, warm_cache):
    """A not-modified (304) read leaves the container properties cache as it was.

    This is checked with an empty cache and with a cache filled by an earlier read.
    The read returns an empty result and writes nothing to the cache. A later
    properties lookup then uses the cached entry if there is one, and otherwise
    reads the real properties.
    """
    case = read_case
    cache = case.client_context.container_metadata.properties
    success = case.sender.response
    if warm_cache:
        _read(case)
    original_cache = copy.deepcopy(cache)
    case.client_context.container_metadata.set_properties.reset_mock()
    case.sender.execute.reset_mock()
    case.sender.response = BackendResponse(
        status_code=304, headers=case.headers.copy(), body=b"",
    )

    result = _read(case, etag='"v1"', match_condition=MatchConditions.IfModified)

    assert result == {}
    assert result.get_response_headers()["etag"] == '"v1"'
    assert cache == original_cache
    case.client_context.container_metadata.set_properties.assert_not_called()
    case.sender.execute.assert_called_once()

    case.sender.response = success
    case.sender.execute.reset_mock()
    properties = case.container._get_properties()
    if case.is_async:
        properties = asyncio.run(properties)
    assert properties["_rid"] == case.properties["_rid"]
    assert properties["partitionKey"] == case.properties["partitionKey"]
    assert case.sender.execute.call_count == (0 if warm_cache else 1)


@pytest.mark.parametrize("response_hook", [False, 1, "not-callable"])
def test_noncallable_response_hook_is_rejected_before_request_rust(read_case, response_hook):
    """A response hook that is not callable raises ``TypeError`` before any request is
    sent.
    """
    with pytest.raises(TypeError, match="response_hook must be callable or None"):
        _read(read_case, response_hook=response_hook)
    _assert_no_request(read_case)


@pytest.mark.parametrize("hook_kind", ["function", "callable", "partial", "async-generator"])
def test_async_response_hook_is_rejected_before_request_rust(read_case, hook_kind):
    """An async response hook raises ``TypeError`` before any request is sent.

    The hook must be a regular (sync) function. An async function, an object with an
    async ``__call__``, ``functools.partial`` around an async function, and an async
    generator function are covered.
    """
    async def hook(headers, properties):
        raise AssertionError("Async hook must not execute")

    class AsyncHook:
        async def __call__(self, headers, properties):
            raise AssertionError("Async hook must not execute")

    async def generator_hook(_headers, properties):
        yield properties

    response_hook = {
        "function": hook,
        "callable": AsyncHook(),
        "partial": partial(hook),
        "async-generator": generator_hook,
    }[hook_kind]
    with pytest.raises(TypeError, match="response_hook must be synchronous"):
        _read(read_case, response_hook=response_hook)
    _assert_no_request(read_case)


def test_not_modified_hook_error_is_not_retried_or_cached_rust(read_case):
    """An error raised by the hook for a not-modified (304) response reaches the caller
    unchanged.

    The hook receives None as the properties and raises. The same exception object
    reaches the caller, the request is sent once, and nothing is cached.
    """
    case = read_case
    case.sender.response = BackendResponse(
        status_code=304, headers=case.headers.copy(), body=b"",
    )
    error = RuntimeError("customer hook failed")

    def fail(headers, properties):
        assert properties is None
        raise error

    response_hook = MagicMock(side_effect=fail)
    with pytest.raises(RuntimeError) as caught:
        _read(case, response_hook=response_hook)
    assert caught.value is error
    response_hook.assert_called_once()
    case.sender.execute.assert_called_once()
    case.client_context.container_metadata.set_properties.assert_not_called()


def test_response_hook_cannot_mutate_results_or_cached_properties_rust(read_case):
    """A response hook cannot change the result or the cached properties, however
    deeply it edits.

    The hook edits the headers, a top-level field, a path inside the partition key,
    a path inside the indexing policy, and the headers attached to the properties.
    It also returns a value, which is ignored: a hook observes the result, it does
    not replace it.

    None of the edits reach the caller. The caller still gets the real properties
    and etag, the client's saved headers still show the real request charge, and the
    cached partition key is unchanged. A changed partition key in the cache would
    send later requests to the wrong place for every caller sharing the client.
    """
    case = read_case
    received = []

    def response_hook(headers, properties):
        received.append(properties)
        headers["x-ms-request-charge"] = "changed"
        properties["id"] = "changed"
        properties["partitionKey"]["paths"][0] = "/changed"
        properties["indexingPolicy"]["excludedPaths"][0]["path"] = "/changed/*"
        properties.get_response_headers()["etag"] = "changed"
        return {"id": "ignored"}

    result = _read(case, response_hook=response_hook)
    assert len(received) == 1 and received[0] is not result
    assert result == case.properties
    assert result.get_response_headers()["etag"] == '"v1"'
    assert case.client_context.response_state.last_response_headers["x-ms-request-charge"] == "1"
    cached = case.client_context.container_metadata.set_properties.call_args.args[1]
    assert cached["partitionKey"] == case.properties["partitionKey"]


def test_false_valued_response_hook_is_called_once_rust(read_case):
    """A hook object that reports itself as false still runs, once.

    It is callable, so it must be called; checking its truth value would skip it.
    Its return value changes nothing. What it receives equals the result but is a
    separate copy, so it cannot change what the caller gets.
    """
    calls = []

    class ResponseHook:
        def __bool__(self):
            return False

        def __call__(self, headers, properties):
            calls.append((headers, properties))
            return False

    result = _read(read_case, response_hook=ResponseHook())
    assert len(calls) == 1
    assert calls[0][1] == result and calls[0][1] is not result


@pytest.mark.parametrize("error_type", [ValueError, NotImplementedError, exceptions.CosmosResourceNotFoundError])
def test_response_hook_error_is_not_retried_or_cached_rust(read_case, error_type):
    """When the customer's hook raises, the read is not repeated and nothing is cached.

    The same exception object reaches the caller, and the request was sent once. The
    not-found case matters most: it is an error type that the SDK normally gets from
    the service, raised here by customer code. Treating it as a service reply would
    turn a broken callback into a wrong answer about whether the container exists.
    """
    case = read_case
    error = (error_type(status_code=404, message="response hook failed")
             if error_type is exceptions.CosmosResourceNotFoundError else error_type("response hook failed"))
    response_hook = MagicMock(side_effect=error)
    with pytest.raises(error_type) as caught:
        _read(case, response_hook=response_hook)
    assert caught.value is error
    response_hook.assert_called_once()
    case.client_context.container_metadata.set_properties.assert_not_called()
    case.sender.execute.assert_called_once()


@pytest.mark.parametrize("status", [403, 404, 412])
def test_service_errors_have_no_success_response_hook_rust(read_case, status):
    """A failed read raises an error with its status code and does not run the hook.

    Forbidden (403), not found (404), and precondition failed (412) are covered. The
    hook does not run because there is no successful response to report, and nothing
    is written to the properties cache. The connection's own read is never tried as
    a second attempt.
    """
    case = read_case
    response_hook = MagicMock()
    case.sender.response = BackendResponse(
        status_code=status, headers=case.headers.copy(), body=b'{"message":"read failed"}',
    )
    with pytest.raises(exceptions.CosmosHttpResponseError) as caught:
        _read(case, response_hook=response_hook)
    assert caught.value.status_code == status
    response_hook.assert_not_called()
    case.client_context.container_metadata.set_properties.assert_not_called()


def test_sender_failure_is_not_retried_rust(read_case):
    """If the request sender reports that it cannot carry out the read, the call fails
    instead of being retried another way.

    The customer must be told, not quietly served by other code with different
    retries and diagnostics. Nothing is cached.
    """
    case = read_case
    case.sender.execute.side_effect = NotImplementedError("not supported")
    with pytest.raises(NotImplementedError):
        _read(case)
    case.client_context.container_metadata.set_properties.assert_not_called()


@pytest.mark.parametrize("delete_case", ["async"], indirect=True)
def test_async_cancellation_is_not_retried_rust(read_case):
    """A cancelled async read stays cancelled.

    Cancellation means the customer or their framework asked the work to stop.
    Catching it and retrying would keep running work that was told to end. Nothing
    is cached. This test runs only with the async client.
    """
    case = read_case
    case.sender.execute.side_effect = asyncio.CancelledError()
    with pytest.raises(asyncio.CancelledError):
        _read(case)
    case.client_context.container_metadata.set_properties.assert_not_called()
