# The MIT License (MIT)
# Copyright (c) Microsoft Corporation. All rights reserved.
"""Checks the shared rule for If-Match and If-None-Match conditions.

A call accepts a condition only when the service checks it for that call.
Any other condition raises TypeError before the call runs. The same rule
applies however the condition is given, and two conditions that disagree
also raise TypeError. An accepted condition must reach the request unchanged.
"""
import asyncio
import inspect
import json
from copy import deepcopy
from types import SimpleNamespace

import pytest
from azure.core import MatchConditions

from azure.cosmos import PartitionKey
from azure.cosmos.container import ContainerProxy
from azure.cosmos.cosmos_client import CosmosClient
from azure.cosmos.database import DatabaseProxy
from azure.cosmos.aio._container import ContainerProxy as AsyncContainerProxy
from azure.cosmos.aio._cosmos_client import CosmosClient as AsyncCosmosClient
from azure.cosmos.aio._database import DatabaseProxy as AsyncDatabaseProxy
from azure.cosmos._backend import binding_adapter as sync_rust
from azure.cosmos.aio._backend import binding_adapter as async_rust
from azure.cosmos._helpers._client_context import CosmosClientContext
from azure.cosmos._helpers._conditions import IF_MATCH, IF_NONE_MATCH, check_conditions

IF_MATCH_FORMS = [
    ({"etag": '"1"', "match_condition": MatchConditions.IfNotModified}, "'etag' and 'match_condition'"),
    ({"if_match": '"1"'}, "'if_match'"),
    ({"access_condition": {"type": "IfMatch", "condition": '"1"'}}, "'access_condition'"),
    ({"request_options": {"accessCondition": {"type": "IfMatch", "condition": '"1"'}}},
     "'accessCondition' in request_options"),
    ({"initial_headers": {"IF-MATCH": '"1"'}}, "the 'IF-MATCH' header in initial_headers"),
    ({"feed_options": {"initialHeaders": {"if-match": '"1"'}}},
     "the 'if-match' header in feed_options['initialHeaders']"),
    ({"request_options": {"If-Match": '"1"'}}, "the 'If-Match' key in request_options"),
]


def _method(*supported, hint=""):
    """A method that accepts the given conditions and records each call that runs."""
    calls = []

    @check_conditions(*supported, hint=hint)
    def replace_thing(**kwargs):
        calls.append(kwargs)
        return kwargs

    return replace_thing, calls


@pytest.mark.parametrize("kwargs, source", IF_MATCH_FORMS)
def test_every_form_is_accepted_where_supported_rust(kwargs, source):
    method, calls = _method(IF_MATCH)
    method(**kwargs)
    assert len(calls) == 1


@pytest.mark.parametrize("kwargs, source", IF_MATCH_FORMS)
def test_every_form_is_rejected_where_unsupported_and_names_its_source_rust(kwargs, source):
    method, calls = _method(IF_NONE_MATCH)
    original = deepcopy(kwargs)
    with pytest.raises(TypeError) as error:
        method(**kwargs)
    assert str(error.value) == (
        f"replace_thing() does not support If-Match conditions; remove {source}."
    )
    assert calls == []
    assert kwargs == original


def test_same_value_given_twice_is_accepted_rust():
    method, calls = _method(IF_MATCH)
    method(etag='"1"', match_condition=MatchConditions.IfNotModified, initial_headers={"if-match": '"1"'})
    assert len(calls) == 1


def test_different_values_are_rejected_rust():
    method, calls = _method(IF_MATCH)
    with pytest.raises(TypeError, match=r"received different If-Match values from 'if_match' and "
                                        r"the 'If-Match' header in initial_headers"):
        method(if_match='"1"', initial_headers={"If-Match": '"2"'})
    assert calls == []


def test_both_condition_kinds_are_rejected_even_in_one_dictionary_rust():
    method, calls = _method(IF_MATCH, IF_NONE_MATCH)
    with pytest.raises(TypeError, match=r"cannot use If-Match and If-None-Match together"):
        method(initial_headers={"If-Match": '"1"', "If-None-Match": '"1"'})
    assert calls == []


def test_etag_without_match_condition_keeps_its_error_where_conditions_are_supported_rust():
    method, calls = _method(IF_MATCH)
    with pytest.raises(ValueError, match=r"'etag' specified without 'match_condition'"):
        method(etag='"1"')
    assert calls == []


def test_etag_alone_is_rejected_where_no_condition_is_supported_rust():
    method, calls = _method()
    with pytest.raises(TypeError, match=r"does not support If-Match conditions; remove 'etag'"):
        method(etag='"1"')
    assert calls == []


@pytest.mark.parametrize("value", [{}, {"type": "Other"}, "IfMatch"])
def test_malformed_access_condition_is_left_to_the_call_where_no_condition_is_supported_rust(value):
    method, calls = _method()
    method(access_condition=value)
    assert len(calls) == 1


def test_values_set_to_none_are_not_conditions_rust():
    method, calls = _method()
    method(etag=None, match_condition=None, if_match=None, initial_headers={"If-None-Match": None})
    assert len(calls) == 1


def test_condition_keywords_set_to_none_are_removed_before_the_call_runs_rust():
    """A call's own keyword check never sees a condition keyword that is None."""
    method, _ = _method()
    unset = dict.fromkeys(("etag", "match_condition", "if_match", "if_none_match", "access_condition"))
    assert method(**unset, other=None) == {"other": None}


def test_hint_is_added_to_the_rejection_rust():
    method, _ = _method(hint="Use continuation instead.")
    with pytest.raises(TypeError, match=r"remove 'if_none_match'\. Use continuation instead\.$"):
        method(if_none_match='"1"')


def test_async_method_is_checked_before_its_body_runs_rust():
    calls = []

    @check_conditions(IF_NONE_MATCH)
    async def read_thing(**kwargs):
        calls.append(kwargs)
        return kwargs

    with pytest.raises(TypeError, match=r"read_thing\(\) does not support If-Match conditions"):
        asyncio.run(read_thing(if_match='"1"'))
    assert asyncio.run(read_thing(if_none_match='"1"')) == {"if_none_match": '"1"'}
    assert len(calls) == 1


def _forms(kind, value):
    """Every way to give one condition, each paired with an unrelated header."""
    keyword = "if_match" if kind == IF_MATCH else "if_none_match"
    access_type = "IfMatch" if kind == IF_MATCH else "IfNoneMatch"
    match_condition = MatchConditions.IfNotModified if kind == IF_MATCH else MatchConditions.IfModified
    trace = {"X-Trace": "2"}
    return {
        "etag": {"etag": value, "match_condition": match_condition, "initial_headers": trace},
        "keyword": {keyword: value, "initial_headers": trace},
        "access_condition": {"access_condition": {"type": access_type, "condition": value},
                             "initial_headers": trace},
        "options_access_condition": {
            "request_options": {"accessCondition": {"type": access_type, "condition": value}},
            "initial_headers": trace},
        "initial_headers": {"initial_headers": {**trace, kind: value}},
        "options_initial_headers": {"request_options": {"initialHeaders": {kind: value}},
                                    "initial_headers": trace},
        "options_key": {"request_options": {kind: value}, "initial_headers": trace},
        "feed_options_next_to_request_options": {
            "request_options": {}, "feed_options": {"initialHeaders": {kind: value}}, "initial_headers": trace},
    }


_OPERATIONS = {
    "read_item": (IF_NONE_MATCH, lambda c, d, client, kw: c.read_item("x", "x", **kw)),
    "read_container": (IF_NONE_MATCH, lambda c, d, client, kw: c.read(**kw)),
    "read_database": (IF_NONE_MATCH, lambda c, d, client, kw: d.read(**kw)),
    "replace_item": (IF_MATCH, lambda c, d, client, kw: c.replace_item("x", {"id": "x", "pk": "x"}, **kw)),
    "upsert_item": (IF_MATCH, lambda c, d, client, kw: c.upsert_item({"id": "x", "pk": "x"}, **kw)),
    "patch_item": (IF_MATCH, lambda c, d, client, kw: c.patch_item(
        "x", "x", [{"op": "add", "path": "/v", "value": 1}], **kw)),
    "delete_item": (IF_MATCH, lambda c, d, client, kw: c.delete_item("x", "x", **kw)),
    "replace_container": (IF_MATCH, lambda c, d, client, kw: d.replace_container("c", PartitionKey("/pk"), **kw)),
    "delete_container": (IF_MATCH, lambda c, d, client, kw: d.delete_container("c", **kw)),
    "delete_database": (IF_MATCH, lambda c, d, client, kw: client.delete_database("db", **kw)),
}

_BODY = json.dumps({
    "id": "x", "pk": "x", "_etag": '"e"', "_rid": "r", "_self": "s",
    "partitionKey": {"paths": ["/pk"], "kind": "Hash"},
}).encode()


class _RecordingDriver:
    """Stands in for the Rust driver: records each request and returns a success."""

    def __init__(self):
        self.requests = []

    def __getattr__(self, name):
        def call(*args, **_kwargs):
            self.requests.append(next(arg for arg in args if hasattr(arg, "settings")))
            return 200, 0, {"etag": '"e"'}, _BODY, None

        async def call_async(*args, **kwargs):
            return call(*args, **kwargs)

        return call_async if name.endswith("_async") else call


@pytest.fixture(params=[False, True], ids=["sync", "async"])
def clients(request, monkeypatch):
    """Real public clients and adapter, with only the Rust driver replaced."""
    asynchronous = request.param
    driver = _RecordingDriver()
    monkeypatch.setattr(async_rust if asynchronous else sync_rust, "_rust_module", driver)
    adapter = (async_rust.AsyncBindingAdapter if asynchronous else sync_rust.BindingAdapter)(
        "https://conditions.invalid", master_key="ZmFrZQ=="
    )

    def handle(**_kwargs):
        return "handle"

    async def handle_async(**_kwargs):
        return "handle"

    monkeypatch.setattr(adapter, "_ensure_driver_handle", handle_async if asynchronous else handle)
    connection = SimpleNamespace(_adapter=adapter)
    context = CosmosClientContext(adapter)
    container = (AsyncContainerProxy if asynchronous else ContainerProxy)(
        connection, "dbs/db", "c", _client_context=context)
    database = (AsyncDatabaseProxy if asynchronous else DatabaseProxy)(connection, "db", _client_context=context)
    client_type = AsyncCosmosClient if asynchronous else CosmosClient
    client = client_type.__new__(client_type)
    client._response_state = SimpleNamespace(last_response_headers={})
    client._adapter, client._client_context, client.client_connection = adapter, context, connection

    def run(operation, kwargs):
        result = _OPERATIONS[operation][1](container, database, client, kwargs)
        return asyncio.run(result) if inspect.isawaitable(result) else result

    yield SimpleNamespace(run=run, requests=driver.requests)
    closed = adapter.close()
    if inspect.isawaitable(closed):
        asyncio.run(closed)


@pytest.mark.parametrize("form", list(_forms(IF_MATCH, "")))
@pytest.mark.parametrize("operation", list(_OPERATIONS))
def test_accepted_condition_reaches_the_request_with_other_headers_rust(clients, operation, form):
    """Each form of an accepted condition reaches the request, next to an unrelated header.

    Other headers must not push the condition out of the request. If they did, a
    conditional delete would run without its condition.
    """
    kind = _OPERATIONS[operation][0]
    clients.run(operation, _forms(kind, '"v1"')[form])
    (request,) = clients.requests
    expected = ('"v1"', None) if kind == IF_MATCH else (None, '"v1"')
    assert (request.settings.item.if_match, request.settings.item.if_none_match) == expected
    assert dict(request.headers) == {"x-trace": "2"}


@pytest.mark.parametrize("form", ["initial_headers", "options_initial_headers", "options_key"])
@pytest.mark.parametrize("operation", list(_OPERATIONS))
def test_condition_header_set_to_none_is_not_sent_rust(clients, operation, form):
    """A condition header set to None means "not set", so nothing is sent for it.

    Without this, the header would be sent as the text "None", which is not a real
    ETag. The caller's dictionaries are left unchanged.
    """
    kind = _OPERATIONS[operation][0]
    kwargs = _forms(kind, None)[form]
    original = deepcopy(kwargs)
    clients.run(operation, kwargs)
    (request,) = clients.requests
    assert (request.settings.item.if_match, request.settings.item.if_none_match) == (None, None)
    assert dict(request.headers) == {"x-trace": "2"}
    assert kwargs == original


@pytest.mark.parametrize("form", ["keyword", "access_condition", "initial_headers", "options_key"])
@pytest.mark.parametrize("operation", list(_OPERATIONS))
def test_empty_condition_is_rejected_before_sending_rust(clients, operation, form):
    """An empty condition would be dropped, so the call is rejected instead of running unprotected."""
    kind = _OPERATIONS[operation][0]
    with pytest.raises(ValueError, match=f"empty {kind} value"):
        clients.run(operation, _forms(kind, "")[form])
    assert clients.requests == []


@pytest.mark.parametrize("value", [0, False, b"v1"], ids=["zero", "false", "bytes"])
@pytest.mark.parametrize("form", list(_forms(IF_MATCH, "")))
@pytest.mark.parametrize("operation", list(_OPERATIONS))
def test_condition_that_is_not_a_string_is_rejected_before_sending_rust(clients, operation, form, value):
    """A condition must be a string ETag.

    Other values could be dropped, so the call would run without its condition, or
    could be sent as text that is not a real ETag. The call is rejected instead.
    """
    kind = _OPERATIONS[operation][0]
    message = f"must be a string, not {type(value).__name__}|requires a string condition"
    with pytest.raises(TypeError, match=message):
        clients.run(operation, _forms(kind, value)[form])
    assert clients.requests == []
