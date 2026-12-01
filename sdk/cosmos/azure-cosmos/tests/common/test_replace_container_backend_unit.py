"""Unit tests for replacing a container's definition (no network).

Replacing a container changes its settings in place: indexing, time to live,
conflict resolution, computed properties, and so on. The container keeps its name
and its data, so a mistake here does not fail loudly. It leaves a container that
still works but behaves differently from what the customer asked for.

These tests check that:

* the replacement reaches the caller's own database's container, however the target
  is given;
* every field the customer set is sent under its service name, including values such
  as a time to live of 0 or -1;
* invalid arguments and unsupported settings are rejected before any request is
  sent;
* a failure is never retried on another request path, because a second attempt could
  overwrite the definition twice.

Most tests run with the sync and async clients on the current request path. The old-
request-path variants run only when old-path tests are included. All responses are
faked.
"""
from common.typed_requests import partition_key_header_text
from common.typed_requests import wire_headers, settings_options, settings_from_options
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.

import asyncio
from common.async_test_helpers import run_async
import copy
import inspect
import json
import warnings
from collections import UserDict
from unittest.mock import AsyncMock, MagicMock

import pytest
from azure.core import MatchConditions
from azure.core.utils import CaseInsensitiveDict

from azure.cosmos import exceptions
from azure.cosmos._backend.contracts import BackendResponse
from azure.cosmos._backend.operations import OP_REPLACE_CONTAINER, OP_TO_BINDING_FUNCTION_NAME
from azure.cosmos._cosmos_responses import CosmosDict
from azure.cosmos._helpers._request_container import build_replace_container_prepared
from azure.cosmos.partition_key import PartitionKey
from .test_delete_container_backend_unit import delete_case


PK = PartitionKey(path="/pk")


@pytest.mark.parametrize("method", ["replace_container", "replace_container_async"])
@pytest.mark.parametrize("include_attempts", [False, True])
@pytest.mark.parametrize("timeout", [0, -1, float("inf"), float("nan")])
def test_installed_module_replace_rejects_invalid_timeout_rust(method, include_attempts, timeout):
    """The installed module's replace functions reject a timeout that is zero,
    negative, infinite, or NaN with ``ValueError``.

    Both the sync and async functions are checked, with and without
    ``include_attempts``. The test also checks that ``timeout_seconds`` is a
    keyword-only argument that defaults to None. It is skipped when the compiled
    extension is not installed.
    """
    module = pytest.importorskip("azure.cosmos._rust")
    function = getattr(module, method)
    parameters = inspect.signature(function).parameters
    assert parameters["timeout_seconds"].kind is inspect.Parameter.KEYWORD_ONLY
    assert parameters["timeout_seconds"].default is None
    assert parameters["include_attempts"].default is False
    prepared = build_replace_container_prepared(
        "dbs/sales/colls/orders", {"id": "orders", "partitionKey": PartitionKey(path="/customerId")}, {}
    )
    with pytest.raises(ValueError, match="timeout_seconds"):
        function("unregistered-replacement-test", prepared, timeout_seconds=timeout, include_attempts=include_attempts)


@pytest.fixture(params=[False, True], ids=["current", "old"])
def replace_case(delete_case, request):
    """Build a container replacement that runs on the current or the old request path.

    Both paths return the same properties and headers, so the response itself does
    not depend on the path. The properties include a nested indexing policy, so a
    test can show that a response hook's edits do not reach the caller's result at
    any depth.

    On the old request path, the fake replace checks the body it is given, so a
    malformed replacement fails the same way it would for a real call. It also
    checks that it is never given the customer's ``response_hook``, because the SDK
    calls the hook itself. On the current request path, calling the old replace
    fails the test.
    """
    case = delete_case
    case.old_path = request.param
    case.properties = {
        "id": "c1", "_rid": "rid", "partitionKey": PK,
        "defaultTtl": 3600, "indexingPolicy": {"indexingMode": "consistent"},
    }
    case.headers = CaseInsensitiveDict({"etag": '"v2"', "x-ms-activity-id": "replace", "x-ms-request-charge": "5"})
    case.sender.response = BackendResponse(
        status_code=200, body=json.dumps(case.properties).encode(),
        headers=case.headers.copy(), diagnostics="replacement trace",
    )
    if case.old_path:
        from azure.cosmos._backend.legacy import LEGACY_BACKEND
        from azure.cosmos.aio._backend.legacy import ASYNC_LEGACY_BACKEND
        from azure.cosmos._base import _validate_resource

        case.connection._backend = ASYNC_LEGACY_BACKEND if case.is_async else LEGACY_BACKEND

        def old_replace(link, collection, options, **kwargs):
            _validate_resource(collection)
            assert "response_hook" not in kwargs
            case.connection.last_response_headers = case.headers
            return CosmosDict(copy.deepcopy(case.properties), response_headers=case.headers)

        replacement = old_replace
    else:
        replacement = AssertionError("the current request path called the old ReplaceContainer")

    case.connection.ReplaceContainer = (AsyncMock if case.is_async else MagicMock)(side_effect=replacement)
    return case


def _replace(case, *args, **kwargs):
    """Call ``database.replace_container`` and wait for it if the client is async."""
    result = case.database.replace_container(*args, **kwargs)
    return run_async(result) if inspect.isawaitable(result) else result


def _assert_no_request(case):
    """Check that no replacement was sent on either request path and nothing was
    cached.

    The read check is included because a rejected replace must not quietly read the
    container either. That would cost a request and could refresh the cache for a
    call that was refused.
    """
    case.sender.execute.assert_not_called()
    case.connection.ReplaceContainer.assert_not_called()
    case.connection.ReadContainer.assert_not_called()
    case.connection._set_container_properties_cache.assert_not_called()


@pytest.mark.parametrize("kind", ["name", "dict", "mapping", "proxy", "other_database_proxy"])
@pytest.mark.parametrize("return_properties", [False, True])
def test_target_forms_replace_container_in_own_database_rust(replace_case, kind, return_properties):
    """However the target container is given, the replacement goes to the caller's own
    database and sends the same request.

    The target is given five ways: as a name, as a dictionary, as a dictionary-like
    mapping, as a container proxy, and as a proxy from a different database. The
    last one matters most. The returned proxy always belongs to this database and
    this client, so passing in a proxy from elsewhere cannot send the replacement to
    another database's container.

    The request body is the same in all five cases. When the target is a dictionary
    with its own settings, those settings are ignored and the arguments passed to
    this call are used, so old values on a dictionary do not silently become the new
    definition.

    No read is sent first, because a replace is one request, and the properties
    cache is refreshed exactly once. When asked, the properties are returned with
    the proxy, with the response etag intact so the customer can use it as a
    condition next time.
    """
    case = replace_case
    target = "c1"
    if kind == "dict":
        target = {"id": "c1", "defaultTtl": 10, "indexingPolicy": {"indexingMode": "none"}}
    elif kind == "mapping":
        target = UserDict(id="c1")
    elif kind == "proxy":
        target = case.database.get_container_client("c1")
    elif kind == "other_database_proxy":
        target = type(case.database)(case.connection, "other").get_container_client("c1")
    result = _replace(case, target, PK, default_ttl=3600, return_properties=return_properties)
    proxy = result[0] if return_properties else result
    assert proxy.id == "c1" and proxy.container_link == "dbs/db1/colls/c1"
    assert proxy.client_connection is case.connection
    assert proxy._client_context is case.database._client_context
    if return_properties:
        assert isinstance(result[1], CosmosDict)
        assert result[1]["defaultTtl"] == 3600
        assert result[1].get_response_headers()["etag"] == '"v2"'
    case.connection.ReadContainer.assert_not_called()
    case.connection._set_container_properties_cache.assert_called_once()
    if case.old_path:
        case.sender.execute.assert_not_called()
        call = case.connection.ReplaceContainer.call_args
        assert call.args == ("dbs/db1/colls/c1",)
        body = call.kwargs["collection"]
    else:
        case.connection.ReplaceContainer.assert_not_called()
        prepared = case.sender.execute.call_args.args[0]
        assert prepared.op == OP_REPLACE_CONTAINER
        assert prepared.container_link == "dbs/db1/colls/c1"
        assert partition_key_header_text(prepared) == "[]" and prepared.item_id is None
        body = json.loads(prepared.body_bytes)
    assert body == {"id": "c1", "partitionKey": PK, "defaultTtl": 3600}


def test_all_replacement_fields_preserved_without_mutating_inputs_rust(replace_case):
    """Every settable field reaches the request under its service name, and the
    customer's own dictionaries are not changed.

    All seven fields are set at once: indexing policy, time to live, conflict
    resolution policy, analytical storage time to live, computed properties, full
    text policy, and vector embedding policy. A field that is not sent would leave
    the container with its previous setting while the call reports success.

    Two values are chosen on purpose: a time to live of 0 and an analytical storage
    time to live of -1. Both are real settings, and both look empty to code that
    tests values for truth. They must arrive exactly as given.

    The caller's options are unchanged afterwards, so nested dictionaries were
    copied rather than reused.
    """
    options = {
        "indexing_policy": {"indexingMode": "consistent", "includedPaths": [{"path": "/*"}]},
        "default_ttl": 0,
        "conflict_resolution_policy": {"mode": "LastWriterWins", "conflictResolutionPath": "/ts"},
        "analytical_storage_ttl": -1,
        "computed_properties": [{"name": "lowerName", "query": "SELECT VALUE LOWER(c.name) FROM c"}],
        "full_text_policy": {"defaultLanguage": "en-US", "fullTextPaths": []},
        "vector_embedding_policy": {"vectorEmbeddings": []},
    }
    original = copy.deepcopy(options)
    _replace(replace_case, container="c1", partition_key=PK, **options)
    body = (replace_case.connection.ReplaceContainer.call_args.kwargs["collection"] if replace_case.old_path
            else json.loads(replace_case.sender.execute.call_args.args[0].body_bytes))
    assert body == dict(
        id="c1", partitionKey=PK, indexingPolicy=options["indexing_policy"], defaultTtl=0,
        conflictResolutionPolicy=options["conflict_resolution_policy"], analyticalStorageTtl=-1,
        computedProperties=options["computed_properties"], fullTextPolicy=options["full_text_policy"],
        vectorEmbeddingPolicy=options["vector_embedding_policy"],
    )
    assert options == original


@pytest.mark.parametrize("args,kwargs", [
    ((), {}), (("c1",), {}), ((), {"partition_key": PK}),
    (("c1", PK), {"container": "other"}), (("c1", PK), {"partition_key": PK}),
    (("c1", PK, {}), {}), (("c1", PK, {}, 60), {}),
])
def test_invalid_arguments_fail_before_request_rust(replace_case, args, kwargs):
    """Calls that do not match the method's signature raise ``TypeError`` before any
    request is sent.

    Covered: no arguments, a container without a partition key, a partition key
    without a container, the container given twice, the partition key given twice,
    and one or two extra positional values where older code passed settings.

    Any of these reaching the service could replace the wrong container or replace
    one with an incomplete definition, so nothing is sent, read, or cached.
    """
    with pytest.raises(TypeError):
        _replace(replace_case, *args, **kwargs)
    _assert_no_request(replace_case)


@pytest.mark.parametrize("option", ["session_token", "populate_query_metrics"])
@pytest.mark.parametrize("value", [None, False, True])
def test_retired_keywords_rejected_by_presence_rust(replace_case, option, value):
    """Retired options are rejected because they were passed, whatever their value.

    ``session_token`` and ``populate_query_metrics`` raise ``TypeError`` naming the
    option, even when set to None or False. Accepting a false value would let a
    customer believe the setting still does something.
    """
    with pytest.raises(TypeError, match=option):
        _replace(replace_case, "c1", PK, **{option: value})
    _assert_no_request(replace_case)




@pytest.mark.parametrize("kwargs", [
    {"timeout": 0.5}, {"timeout": False}, {"timeout": 0}, {"timeout": -1},
    {"timeout": float("nan")}, {"timeout": float("inf")}, {"timeout": "10"},
    {"timeout": 2**64 - 1}, {"timeout": 10**400},
    {"connection_timeout": 2}, {"unknown_option": None},
    {"initial_headers": {"User-Agent": "override"}}, {"initial_headers": {"x-ms-version": "override"}},
    {"request_options": {"timeout": 10}},
    {"feed_options": {"timeout": 10}},
])
def test_unsupported_options_send_no_request_rust(replace_case, kwargs):
    """Settings that the current request path does not support stop the replacement
    instead of moving it to the old request path.

    Nine invalid timeouts are covered: too small, False, zero, negative, NaN,
    infinite, a string, and two values that are too large. Also covered are a
    connection timeout, an unknown keyword, custom ``User-Agent`` and ``x-ms-
    version`` headers, and a ``timeout`` inside ``request_options``.

    An invalid timeout raises ``ValueError``. Each of the other settings raises
    ``TypeError``. Nothing is sent, so a customer's container is never changed by a
    request path they did not choose. The test is skipped on the old request path.
    """
    case = replace_case
    if case.old_path:
        pytest.skip("Rust-specific eligibility")
    error, message = (
        (ValueError, "timeout must be") if "timeout" in kwargs
        else (TypeError, r"replace_container\(\)")
    )
    with pytest.raises(error, match=message) as caught:
        _replace(case, "c1", PK, **kwargs)
    for name in ("request_options", "feed_options"):
        if name in kwargs:
            assert kwargs[name] == {"timeout": 10}
    if "initial_headers" in kwargs:
        assert next(iter(kwargs["initial_headers"])) in str(caught.value)
        assert "the SDK sets these headers" in str(caught.value)
    _assert_no_request(case)


@pytest.mark.parametrize("timeout", [None, 1, 1.5, 10])
def test_supported_timeouts_and_application_headers_rust(replace_case, timeout):
    """A valid timeout and the customer's own header both reach the request unchanged,
    and no read is sent along the way.

    Customers use their own headers to link a request to their own logs, so a
    dropped header loses that link. The request details are checked on the current
    request path.
    """
    case = replace_case
    _replace(case, "c1", PK, timeout=timeout, initial_headers={"x-company-trace": "replace"})
    if not case.old_path:
        headers = case.sender.execute.call_args.args[0].headers
        assert all(headers.get(key.lower()) == str(value) for key, value in ({"x-company-trace": "replace"}).items())
        assert settings_options(case.sender.execute.call_args.args[0]).get("timeout_seconds") == timeout
    case.connection.ReadContainer.assert_not_called()


@pytest.mark.parametrize("kwargs,expected", [
    ({}, None),
    ({"etag": '"v1"', "match_condition": MatchConditions.IfNotModified}, ("IfMatch", '"v1"')),
    ({"etag": '"v1"', "match_condition": MatchConditions.IfModified}, ("IfNoneMatch", '"v1"')),
    ({"etag": "unused", "match_condition": MatchConditions.IfPresent}, ("IfMatch", "*")),
    ({"etag": "unused", "match_condition": MatchConditions.IfMissing}, ("IfNoneMatch", "*")),
])
def test_conditions_forwarded_without_ignored_warnings_rust(replace_case, kwargs, expected):
    """A conditional replacement carries its match condition, with no warning raised.

    An etag with ``IfNotModified`` becomes an if-match condition, and with
    ``IfModified`` an if-none-match condition. ``IfPresent`` and ``IfMissing``
    become the wildcard ``*`` form, and the etag passed with them is ignored,
    because those conditions do not depend on a version.

    The condition protects the customer from overwriting a definition that changed
    since they last read it. Ignoring the unused etag is correct, so no warning is
    raised for it. On the current request path, the condition is not also added as a
    raw header.
    """
    case = replace_case
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        _replace(case, "c1", PK, **kwargs)
    assert not caught
    if case.old_path:
        call = case.connection.ReplaceContainer.call_args
        assert "etag" not in call.kwargs
        assert call.kwargs["options"].get("accessCondition") == (
            {"type": expected[0], "condition": expected[1]} if expected else None
        )
    else:
        prepared = case.sender.execute.call_args.args[0]
        assert prepared.settings.item.if_match == (
            expected[1] if expected and expected[0] == "IfMatch" else None
        )
        assert prepared.settings.item.if_none_match == (
            expected[1] if expected and expected[0] == "IfNoneMatch" else None
        )
        assert not any(name.lower() in ("if-match", "if-none-match") for name in prepared.headers)


@pytest.mark.parametrize("kwargs,error", [
    ({"etag": "v1"}, ValueError), ({"match_condition": MatchConditions.IfNotModified}, ValueError),
    ({"match_condition": MatchConditions.IfModified}, ValueError), ({"match_condition": "invalid"}, TypeError),
])
def test_invalid_conditions_send_no_request_rust(replace_case, kwargs, error):
    """An incomplete or invalid match condition stops the replacement.

    An etag without a condition, and a condition that needs an etag but has none,
    raise ``ValueError``. A condition that is not a ``MatchConditions`` value raises
    ``TypeError``. Sending any of them would change the container unconditionally
    for a customer who expected a conditional change. Nothing is sent and nothing is
    cached.
    """
    with pytest.raises(error):
        _replace(replace_case, "c1", PK, **kwargs)
    _assert_no_request(replace_case)


@pytest.mark.parametrize("falsey", [False, True])
def test_hooks_cannot_change_headers_body_or_cached_properties_rust(replace_case, falsey):
    """A response hook cannot change the result, and runs whether or not it reports
    itself as false.

    The hook is tried as a normal callable object and as one that reports itself as
    false when tested as a boolean. It runs exactly once in both cases, because
    being callable is what matters.

    The hook edits the headers, the container id, a nested indexing setting, and the
    headers attached to the properties. None of the edits reach the caller: the
    indexing mode is still what the service returned, the etag is unchanged, and the
    client's saved response headers still hold the real etag.
    """
    case = replace_case
    calls = []

    class Hook:
        def __bool__(self):
            return not falsey

        def __call__(self, headers, body):
            assert headers["ETAG"] == '"v2"'
            headers["etag"] = "changed"
            body["id"] = "wrong"
            body["indexingPolicy"]["indexingMode"] = "none"
            body.get_response_headers()["etag"] = "body-header-change"
            calls.append(body)

    proxy, properties = _replace(case, "c1", PK, return_properties=True, response_hook=Hook())
    assert len(calls) == 1 and proxy.id == "c1"
    assert properties["indexingPolicy"]["indexingMode"] == "consistent"
    assert properties.get_response_headers()["etag"] == '"v2"'
    assert case.connection.last_response_headers["etag"] == '"v2"'


@pytest.mark.parametrize("error", [ValueError("hook"), exceptions.CosmosResourceNotFoundError(status_code=404)])
def test_hook_errors_do_not_repeat_replacement_rust(replace_case, error):
    """An error from the customer's hook never causes a second replacement.

    The same exception object reaches the caller, the hook ran once, and exactly one
    request was sent. The container has already been replaced by then, so repeating
    the call would change the definition a second time and could overwrite a change
    another caller made in between.

    The not-found case matters most: it is an error type that the SDK normally gets
    from the service, raised here by customer code.
    """
    hook = MagicMock(side_effect=error)
    with pytest.raises(type(error)) as raised:
        _replace(replace_case, "c1", PK, response_hook=hook)
    assert raised.value is error
    hook.assert_called_once()
    assert replace_case.sender.execute.call_count == int(not replace_case.old_path)
    assert replace_case.connection.ReplaceContainer.call_count == int(replace_case.old_path)


@pytest.mark.parametrize("status", [400, 401, 403, 404, 409, 412, 429, 500])
def test_service_errors_keep_status_and_do_not_call_hook_rust(replace_case, status):
    """Every failure status from the service reaches the caller unchanged, without
    running the hook or trying a second time.

    Eight statuses are covered, from bad request (400) through conflict (409) and
    precondition failed (412) to server error (500). Each keeps its status code and
    its activity id, which a customer quotes when asking support what happened. Not
    found (404) keeps its specific type so it can be caught on its own.

    The hook does not run because nothing succeeded, and the old request path is not
    tried. A precondition failure especially must not be retried: it might pass the
    second time and overwrite exactly what the customer was protecting. The test is
    skipped on the old request path.
    """
    case = replace_case
    if case.old_path:
        pytest.skip("Rust response mapping")
    case.sender.response = BackendResponse(
        status_code=status, body=b'{"message":"replacement failed"}', headers={"x-ms-activity-id": "error"},
    )
    hook = MagicMock()
    with pytest.raises(exceptions.CosmosHttpResponseError) as raised:
        _replace(case, "c1", PK, response_hook=hook)
    assert raised.value.status_code == status
    assert raised.value.headers["x-ms-activity-id"] == "error"
    if status == 404:
        assert isinstance(raised.value, exceptions.CosmosResourceNotFoundError)
    hook.assert_not_called()
    case.connection.ReplaceContainer.assert_not_called()


@pytest.mark.parametrize(
    "error", [ValueError("send failure"), NotImplementedError("not supported"), asyncio.CancelledError()]
)
def test_sender_failures_and_cancellation_are_not_retried_rust(replace_case, error):
    """A failure from the request sender, including cancellation, reaches the caller
    unchanged and is not retried on the old request path.

    An ordinary error, a "not supported" error, and cancellation each reach the
    caller as the same exception object, after exactly one attempt. Cancellation
    must not be turned into another error, or the caller's request to stop would be
    ignored.

    Retrying could replace the container twice, because a reported failure does not
    prove the service never applied the change. The test is skipped on the old
    request path.
    """
    case = replace_case
    if case.old_path:
        pytest.skip("Rust binding failures")
    case.sender.execute.side_effect = error
    with pytest.raises(type(error)) as raised:
        _replace(case, "c1", PK)
    assert raised.value is error
    case.sender.execute.assert_called_once()
    case.connection.ReplaceContainer.assert_not_called()


def test_replace_operation_mapping_and_invalid_links_rust():
    """Replace maps to the right function, rejects links that do not name a container,
    and does not change the caller's options.

    The rejected links are: empty, a database with no container, a container link
    with an empty name, and a link to an item instead of a container. Accepting any
    of them would aim a replacement at something other than the intended container.

    A link with leading and trailing slashes is accepted and cleaned up to the
    standard form, so a harmless formatting difference is not an error.

    A retired session token in the options is not sent as a header, and the caller's
    own dictionary still holds it. The SDK reads options; it does not edit them.
    """
    assert OP_TO_BINDING_FUNCTION_NAME[OP_REPLACE_CONTAINER] == "replace_container"
    for link in ["", "dbs/db1", "dbs/db1/colls/", "dbs/db1/colls/c1/docs/i1"]:
        with pytest.raises(ValueError):
            build_replace_container_prepared(link, {"id": "c1", "partitionKey": PK}, {})
    options = {"sessionToken": "ignored", "initialHeaders": {"x-company-trace": "replace"}}
    prepared = build_replace_container_prepared("/dbs/db1/colls/c1/", {"id": "c1", "partitionKey": PK}, options)
    assert prepared.container_link == "dbs/db1/colls/c1"
    assert "sessionToken" not in wire_headers(prepared) and options["sessionToken"] == "ignored"
