# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for
# license information.
# -------------------------------------------------------------------------
"""Tests for deleting a container.

A delete removes the container and everything in it, and cannot be undone. These
tests focus on three risks.

Deleting the wrong container: the target can be a name, a dictionary, or a proxy,
even a proxy from a different database, and the delete always goes to the container
with that name in the caller's own database.

Deleting twice: a failed delete is never sent again, because a second delete could
remove a container someone created in the meantime.

Returning nothing: a delete has no properties to return, so the hook gets ``None``
as the body and nothing is cached for the deleted container.

All tests run with both the sync and async clients and use fakes, so no Cosmos DB
account is needed.
"""

from common.typed_requests import partition_key_header_text
from common.typed_requests import wire_headers, settings_options
import asyncio
import inspect
import warnings
from collections import UserDict
from copy import deepcopy
from functools import partial
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from azure.core import MatchConditions

from azure.cosmos._backend.contracts import BackendResponse
from azure.cosmos._backend.operations import (
    OP_DELETE_CONTAINER,
    OP_TO_BINDING_FUNCTION_NAME,
)
from azure.cosmos._constants import _Constants as Constants
from azure.cosmos._helpers._request_container import build_delete_container_prepared
from azure.cosmos._helpers._response_parse import process_delete_response
from azure.cosmos.exceptions import CosmosHttpResponseError, CosmosResourceNotFoundError


from common.delete_container_backend_stubs import (
    _call_container_delete,
    _assert_no_request_sent,
    make_delete_case,
)


@pytest.fixture(params=["sync", "async"])
def delete_case(request):
    return make_delete_case(request.param == "async")


@pytest.mark.parametrize("asynchronous", [False, True], ids=["sync", "async"])
@pytest.mark.parametrize("status", [204, 503], ids=["success", "failure"])
def test_delete_works_without_old_request_path_code_rust(
    monkeypatch, asynchronous, status
):
    """Delete works when the old request path code cannot be loaded.

    The old modules are blocked from importing, and the client's old delete and read
    methods are removed. A successful delete returns ``None`` and calls the hook
    with ``None`` as the body. A failed delete raises with its status code, and the
    hook does not run. Either way, one request is sent.
    """
    import builtins
    import runpy
    from importlib.util import resolve_name
    from pathlib import Path

    original_import = builtins.__import__
    forbidden = {
        "azure.cosmos._cosmos_client_connection",
        "azure.cosmos.aio._cosmos_client_connection_async",
    }

    def guarded_import(name, globals=None, locals=None, fromlist=(), level=0):
        absolute = (
            resolve_name("." * level + name, globals["__package__"]) if level else name
        )
        requested = {absolute, *(f"{absolute}.{item}" for item in (fromlist or ()))}
        if requested & forbidden:
            raise ImportError(
                f"Delete tests must not import old request path code: {requested & forbidden}"
            )
        return original_import(name, globals, locals, fromlist, level)

    monkeypatch.setattr(builtins, "__import__", guarded_import)
    common = Path(__file__).parent
    runpy.run_path(str(common / "container_backend_stubs.py"))
    helpers = runpy.run_path(str(common / "delete_container_backend_stubs.py"))
    module = runpy.run_path(__file__)
    case = helpers["make_delete_case"](asynchronous)
    del case.connection.DeleteContainer
    del case.connection.ReadContainer
    case.sender.response = BackendResponse(
        status_code=status,
        headers={"x-ms-activity-id": "delete"},
        body=b"" if status == 204 else b'{"message":"unavailable"}',
    )
    hook = MagicMock()
    if status == 204:
        assert module["_call_container_delete"](case, "c1", response_hook=hook) is None
        hook.assert_called_once()
        assert hook.call_args.args[1] is None
    else:
        with pytest.raises(CosmosHttpResponseError) as raised:
            module["_call_container_delete"](case, "c1", response_hook=hook)
        assert raised.value.status_code == status
        hook.assert_not_called()
    case.sender.execute.assert_called_once()


@pytest.mark.parametrize(
    "target_kind", ["name", "dict", "mapping", "proxy", "other_database_proxy"]
)
def test_delete_accepts_target_forms_and_returns_none_rust(delete_case, target_kind):
    """The same container is deleted however it is named, and nothing is returned.

    The target is given five ways: a name, a dictionary, a dictionary-like mapping,
    a container proxy, and a proxy from a *different* database. The last case
    matters most: a proxy from another database must not send the delete to that
    database.

    The dictionary has a made-up resource id, which shows the id is not used to find
    the container.

    The call returns ``None`` and the hook gets ``None`` as the body. Nothing is
    read first and nothing is cached. The request has no body and no item id, and
    the hook's headers include the diagnostics header.
    """
    case = delete_case
    target = "c1"
    if target_kind == "dict":
        target = {"id": "c1", "_rid": "ignored-rid"}
    elif target_kind == "mapping":
        target = UserDict(id="c1")
    elif target_kind == "proxy":
        target = case.database.get_container_client("c1")
    elif target_kind == "other_database_proxy":
        target = type(case.database)(case.connection, "other").get_container_client(
            "c1"
        )
    hook = MagicMock()
    assert _call_container_delete(case, target, response_hook=hook) is None
    hook.assert_called_once()
    assert hook.call_args.args[1] is None
    case.connection.ReadContainer.assert_not_called()
    case.client_context.container_metadata.set_properties.assert_not_called()
    case.connection.DeleteContainer.assert_not_called()
    prepared = case.sender.execute.call_args.args[0]
    assert prepared.op == OP_DELETE_CONTAINER
    assert prepared.container_link == "dbs/db1/colls/c1"
    assert prepared.body_bytes == b""
    assert partition_key_header_text(prepared) == "[]"
    assert prepared.item_id is None
    assert "x-ms-cosmos-sdk-diagnostics" in hook.call_args.args[0]


def test_delete_container_is_registered_rust():
    """Delete container is mapped to its own lower-level ``delete_container`` call."""
    assert OP_TO_BINDING_FUNCTION_NAME[OP_DELETE_CONTAINER] == "delete_container"


@pytest.mark.parametrize("option", ["session_token", "populate_query_metrics"])
@pytest.mark.parametrize("value", [None, False, True, "unused"])
def test_delete_rejects_obsolete_options_rust(delete_case, option, value):
    """Removed options are refused on both clients, whatever their value.

    ``session_token`` and ``populate_query_metrics`` raise ``TypeError`` naming the
    option, even when set to ``None`` or ``False``. Accepting a false value quietly
    would let a caller think the setting still does something.
    """
    case = delete_case
    with pytest.raises(TypeError, match=option):
        _call_container_delete(case, "c1", **{option: value})
    _assert_no_request_sent(case)


@pytest.mark.parametrize(
    "option,key",
    [
        ("session_token", "sessionToken"),
        ("populate_query_metrics", "populateQueryMetrics"),
    ],
)
@pytest.mark.parametrize(
    "source,other_source",
    [
        ("request_options", None),
        ("feed_options", None),
        ("request_options", "feed_options"),
        ("feed_options", "request_options"),
    ],
)
@pytest.mark.parametrize("value", [None, False, "unused"])
def test_delete_rejects_nested_obsolete_options_before_sending_rust(
    delete_case, option, key, source, other_source, value
):
    """Removed options inside ``request_options`` or ``feed_options`` raise
    ``TypeError`` before any request is sent.

    This holds even when the value is ``None`` or ``False``, and when both
    dictionaries are given. The caller's dictionaries are not changed and the hook
    does not run.
    """
    kwargs = {source: {key: value}}
    if other_source is not None:
        kwargs[other_source] = {}
    original = deepcopy(kwargs)
    hook = MagicMock()
    with pytest.raises(TypeError, match=option):
        _call_container_delete(delete_case, "c1", response_hook=hook, **kwargs)
    assert kwargs == original
    _assert_no_request_sent(delete_case)
    hook.assert_not_called()


@pytest.mark.parametrize("hook", [False, 0, "not callable", {}])
def test_delete_rejects_non_callable_hook_before_sending_rust(delete_case, hook):
    """A hook that cannot be called raises ``TypeError`` before anything is deleted."""
    with pytest.raises(
        TypeError, match="delete_container response_hook must be callable or None"
    ):
        _call_container_delete(delete_case, "c1", response_hook=hook)
    _assert_no_request_sent(delete_case)


@pytest.mark.parametrize(
    "kind",
    [
        "function",
        "method",
        "partial",
        "callable",
        "partial-callable",
        "async-generator",
    ],
)
def test_delete_rejects_async_hook_before_sending_rust(delete_case, kind):
    """An async hook raises ``TypeError`` before anything is deleted.

    This covers async functions, methods, partials, callable objects, and async
    generators. Otherwise the container would be deleted and the hook would never
    actually run.
    """
    async def hook(_headers, _body):
        pytest.fail("An asynchronous response hook must not run")

    class AsyncHook:
        def __bool__(self):
            return False

        async def __call__(self, _headers, _body):
            pytest.fail("An asynchronous response hook must not run")

    async def generator_hook(_headers, body):
        pytest.fail("An asynchronous generator hook must not run")
        yield body

    callable_hook = AsyncHook()
    hooks = {
        "function": hook,
        "method": callable_hook.__call__,
        "partial": partial(hook),
        "callable": callable_hook,
        "partial-callable": partial(callable_hook),
        "async-generator": generator_hook,
    }
    with pytest.raises(
        TypeError, match="delete_container response_hook must be synchronous"
    ):
        _call_container_delete(delete_case, "c1", response_hook=hooks[kind])
    _assert_no_request_sent(delete_case)


@pytest.mark.parametrize(
    "args, kwargs", [((), {}), (("c1", None), {}), (("c1",), {"container": "c2"})]
)
def test_delete_rejects_wrong_arguments_and_keeps_signature_rust(delete_case, args, kwargs):
    """Calls that don't match the method signature fail before anything is deleted.

    Three mistakes are covered: no container, an extra positional value, and the
    container given twice. Each raises ``TypeError``, and no request is sent.

    The signature is also checked: the container is the only positional argument,
    and ``initial_headers`` must be passed by name.
    """
    case = delete_case
    with pytest.raises(TypeError):
        _call_container_delete(case, *args, **kwargs)
    _assert_no_request_sent(case)
    signature = inspect.signature(case.database.delete_container)
    assert list(signature.parameters) == ["container", "initial_headers", "kwargs"]
    assert (
        signature.parameters["initial_headers"].kind == inspect.Parameter.KEYWORD_ONLY
    )


@pytest.mark.parametrize(
    "kwargs",
    [
        {"timeout": 0.5},
        {"timeout": False},
        {"timeout": 0},
        {"timeout": -1},
        {"timeout": float("nan")},
        {"timeout": float("inf")},
        {"timeout": "10"},
        {"timeout": 2**64 - 1},
        {"timeout": 10**400},
        {"connection_timeout": 2},
        {"unknown_option": None},
        {"request_options": {"timeout": 10}},
        {"feed_options": {"timeout": 10}},
        {"request_options": {Constants.ContainerRID: "unexpected"}},
    ],
)
def test_delete_rejects_unsupported_settings_before_sending_rust(
    delete_case, kwargs
):
    """Settings the SDK cannot apply stop the delete before any request is sent.

    The cases are 9 bad timeout values, ``connection_timeout`` and an unknown
    keyword. Two more cases come from ``request_options``: a timeout given only there, and a
    container resource id.

    A timeout of False or a string is the wrong type and raises ``TypeError``.
    Other bad timeouts raise ``ValueError``; the rest raise ``TypeError``. The
    hook does not run.
    """
    hook = MagicMock()
    if "timeout" in kwargs:
        wrong_type = isinstance(kwargs["timeout"], (bool, str))
        error, message = (TypeError if wrong_type else ValueError), "timeout must be"
    else:
        error, message = TypeError, "delete_container"
    with pytest.raises(error, match=message) as caught:
        _call_container_delete(delete_case, "c1", response_hook=hook, **kwargs)
    supplied_options = kwargs.get("request_options", kwargs.get("feed_options", {}))
    if "timeout" in supplied_options:
        assert supplied_options == {"timeout": 10}
        assert "pass timeout directly as a keyword argument" in str(caught.value)
    _assert_no_request_sent(delete_case)
    hook.assert_not_called()


@pytest.mark.parametrize(
    "kwargs",
    [
        {"retry_write": 0},
        {"retry_write": False},
        {"retry_write": 2},
        {"request_options": {"retry_write": 0}},
        {"feed_options": {"retry_write": False}},
        {"retry_write": None, "request_options": {"retry_write": 2}},
        {"request_options": {}, "feed_options": {"retry_write": 0}},
        {
            "request_options": {"retry_write": None},
            "feed_options": {"retry_write": False},
        },
    ],
)
def test_delete_rejects_retry_write_before_sending_rust(delete_case, kwargs):
    """Any ``retry_write`` value other than ``None`` raises ``TypeError``, whether it
    is a keyword or inside ``request_options`` or ``feed_options``.

    The SDK handles write retries itself. The caller's dictionaries are not changed,
    no request is sent, and the hook does not run.
    """
    original = deepcopy(kwargs)
    hook = MagicMock()
    with pytest.raises(TypeError, match="retry_write is not supported.*write failures"):
        _call_container_delete(delete_case, "c1", response_hook=hook, **kwargs)
    assert kwargs == original
    _assert_no_request_sent(delete_case)
    hook.assert_not_called()


@pytest.mark.parametrize(
    "kwargs",
    [
        {"max_item_count": 2},
        {"max_item_count": None},
        {"max_item_count": -1},
        {"request_options": {"maxItemCount": 2}},
        {"feed_options": {"max_item_count": None}},
        {"request_options": {}, "feed_options": {"maxItemCount": 2}},
    ],
)
def test_delete_rejects_max_item_count_before_sending_rust(delete_case, kwargs):
    """``max_item_count`` raises ``TypeError`` for every value, because deleting a
    container returns no pages.

    The caller's dictionaries are not changed, no request is sent, and the hook
    does not run.
    """
    original = deepcopy(kwargs)
    hook = MagicMock()
    with pytest.raises(TypeError, match=r"^delete_container\(\) does not support the 'max_item_count' option"):
        _call_container_delete(delete_case, "c1", response_hook=hook, **kwargs)
    assert kwargs == original
    _assert_no_request_sent(delete_case)
    hook.assert_not_called()


@pytest.mark.parametrize(
    "kwargs",
    [
        {"no_response": True},
        {"no_response": False},
        {"no_response": None},
        {"request_options": {"responsePayloadOnWriteDisabled": True}},
        {"feed_options": {"no_response": False}},
    ],
)
def test_delete_rejects_no_response_before_sending_rust(delete_case, kwargs):
    """``no_response`` raises ``TypeError`` for every value, because a delete
    returns no body to skip.

    The caller's dictionaries are not changed, no request is sent, and the hook
    does not run.
    """
    original = deepcopy(kwargs)
    hook = MagicMock()
    with pytest.raises(TypeError, match=r"^delete_container\(\) does not support the 'no_response' option"):
        _call_container_delete(delete_case, "c1", response_hook=hook, **kwargs)
    assert kwargs == original
    _assert_no_request_sent(delete_case)
    hook.assert_not_called()


@pytest.mark.parametrize(
    "kwargs",
    [
        {},
        {"retry_write": None},
        {"request_options": {"retry_write": None}},
        {"feed_options": {"retry_write": None}},
        {
            "retry_write": None,
            "request_options": {"retry_write": None},
            "feed_options": {"retry_write": None},
        },
    ],
)
def test_delete_allows_default_write_retries_rust(delete_case, kwargs):
    """``retry_write=None``, as a keyword or in either dictionary, is the same as
    leaving it out. The delete is sent, and no retry setting is added.
    """
    assert _call_container_delete(delete_case, "c1", **kwargs) is None
    delete_case.sender.execute.assert_called_once()
    prepared = delete_case.sender.execute.call_args.args[0]
    assert "retry_write" not in settings_options(prepared)
    delete_case.connection.DeleteContainer.assert_not_called()


@pytest.mark.parametrize("timeout", [None, 1, 1.5, 10])
def test_delete_forwards_supported_timeout_and_application_headers_rust(
    delete_case, timeout
):
    """A supported timeout and the caller's own headers reach the request.

    With no timeout, no timeout setting is added; with one, it is sent in seconds as
    given. Callers use their own headers to trace calls in their logs, so the header
    must not be dropped. Standard headers such as ``User-Agent`` and
    ``x-ms-version`` are passed on too instead of being rejected; the SDK still
    uses its own value for headers it sets itself. No read is made first.
    """
    headers = {"x-company-trace": "cleanup", "User-Agent": "override", "x-ms-version": "override"}
    assert (
        _call_container_delete(
            delete_case,
            "c1",
            timeout=timeout,
            initial_headers=headers,
        )
        is None
    )
    prepared = delete_case.sender.execute.call_args.args[0]
    assert all(
        wire_headers(prepared).get(key.lower()) == str(value)
        for key, value in headers.items()
    )
    if timeout is None:
        assert "__overall_timeout_seconds" not in wire_headers(prepared)
    else:
        assert settings_options(prepared)["timeout_seconds"] == timeout
    delete_case.connection.ReadContainer.assert_not_called()


@pytest.mark.parametrize(
    "kwargs, expected",
    [
        ({}, None),
        (
            {"etag": '"v1"', "match_condition": MatchConditions.IfNotModified},
            ("IfMatch", '"v1"'),
        ),
        (
            {"etag": "unused", "match_condition": MatchConditions.IfPresent},
            ("IfMatch", "*"),
        ),
    ],
)
def test_delete_conditions_are_sent_without_warnings_rust(
    delete_case, kwargs, expected
):
    """A conditional delete carries its condition, and an unconditional one carries
    none.

    An etag with ``IfNotModified`` becomes an if-match condition. ``IfPresent``
    becomes the ``*`` form, and any etag passed with it is ignored. With no
    condition, neither is set.

    The condition is sent as a request setting, not as a raw header, and no warning
    is raised.
    """
    case = delete_case
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        _call_container_delete(case, "c1", **kwargs)
    assert not caught
    prepared = case.sender.execute.call_args.args[0]
    condition = prepared.settings.item
    if expected:
        assert (
            getattr(
                condition, "if_match" if expected[0] == "IfMatch" else "if_none_match"
            )
            == expected[1]
        )
        assert (
            getattr(
                condition, "if_none_match" if expected[0] == "IfMatch" else "if_match"
            )
            is None
        )
    else:
        assert condition.if_match is None
        assert condition.if_none_match is None
    assert not {"if-match", "if-none-match"}.intersection(
        (key.lower() for key in prepared.headers)
    )


@pytest.mark.parametrize(
    "kwargs",
    [
        {"etag": '"v1"', "match_condition": MatchConditions.IfModified},
        {"etag": "unused", "match_condition": MatchConditions.IfMissing},
        {"if_none_match": '"v1"'},
    ],
)
def test_delete_rejects_if_none_match_before_sending_rust(delete_case, kwargs):
    """Deleting a container supports only If-Match, so If-None-Match fails before
    any request is sent.
    """
    with pytest.raises(
        TypeError, match=r"delete_container\(\) does not support If-None-Match conditions"
    ):
        _call_container_delete(delete_case, "c1", **kwargs)
    delete_case.sender.execute.assert_not_called()
    delete_case.connection.DeleteContainer.assert_not_called()


@pytest.mark.parametrize(
    "kwargs, error",
    [
        ({"etag": "v1"}, ValueError),
        ({"match_condition": MatchConditions.IfNotModified}, ValueError),
        ({"match_condition": MatchConditions.IfModified}, ValueError),
        ({"match_condition": "invalid"}, TypeError),
    ],
)
def test_delete_invalid_conditions_fail_before_sending_rust(
    delete_case, kwargs, error
):
    """An incomplete or invalid condition stops the delete.

    An etag with no condition, or an etag-based condition with no etag, raises
    ``ValueError``. A condition that is not a ``MatchConditions`` value raises
    ``TypeError``. Sending any of these would delete the container without the check
    the caller expected.
    """
    with pytest.raises(error):
        _call_container_delete(delete_case, "c1", **kwargs)
    _assert_no_request_sent(delete_case)


@pytest.mark.parametrize("falsey", [False, True])
def test_delete_hook_runs_once_with_own_headers_and_none_rust(delete_case, falsey):
    """The hook runs once and gets ``None`` as the body, and it cannot change what the
    client records.

    It is tried both as an ordinary hook and as one that tests as false; it runs
    either way.

    The body is ``None`` rather than an empty dictionary, so a deleted container
    cannot be mistaken for one with no settings. The headers are the hook's own
    copy: it changes the request charge, and the client's record still has the real
    value.
    """
    case = delete_case
    seen = []

    class Hook:

        def __bool__(self):
            return not falsey

        def __call__(self, headers, body):
            assert body is None
            assert headers["X-MS-REQUEST-CHARGE"] == "3"
            assert headers is not case.client_context.response_state.last_response_headers
            headers["x-ms-request-charge"] = "changed"
            seen.append(body)

    assert _call_container_delete(case, "c1", response_hook=Hook()) is None
    assert seen == [None]
    assert case.client_context.response_state.last_response_headers["x-ms-request-charge"] == "3"


@pytest.mark.parametrize(
    "error",
    [
        ValueError("hook"),
        NotImplementedError("hook"),
        CosmosResourceNotFoundError(status_code=404),
    ],
)
def test_delete_hook_errors_do_not_resend_the_delete_rust(delete_case, error):
    """An error from the hook never causes a second delete.

    The same exception reaches the caller, the hook runs once, and one request is
    sent. The container is already gone, so a second delete would either fail with
    "not found" or remove a new container with the same name.

    The not-found case matters most: an error type the SDK normally gets from the
    service, raised here by the caller's code.
    """
    case = delete_case
    hook = MagicMock(side_effect=error)
    with pytest.raises(type(error)) as raised:
        _call_container_delete(case, "c1", response_hook=hook)
    assert raised.value is error
    hook.assert_called_once()
    assert case.connection.DeleteContainer.call_count == 0
    assert case.sender.execute.call_count == 1


@pytest.mark.parametrize("status", [400, 401, 403, 404, 409, 412, 429, 500])
def test_delete_service_errors_keep_status_and_headers_rust(
    delete_case, status
):
    """Every failure status from the service reaches the caller with its details, and
    the delete is not sent again.

    Covered: 400, 401, 403, 404, 409, 412, 429 and 500. Each keeps its status code
    and activity id, which the caller can give to support, and 404 raises
    ``CosmosResourceNotFoundError`` so it can be caught on its own.

    The hook does not run. A failed conditional delete (412) especially must not be
    sent again, because the condition could pass the second time and delete the
    container the caller meant to protect.
    """
    case = delete_case
    case.sender.response = BackendResponse(
        status_code=status,
        headers={"x-ms-activity-id": "failed"},
        body=b'{"message":"delete failed"}',
    )
    hook = MagicMock()
    with pytest.raises(CosmosHttpResponseError) as raised:
        _call_container_delete(case, "c1", response_hook=hook)
    assert raised.value.status_code == status
    if status == 404:
        assert isinstance(raised.value, CosmosResourceNotFoundError)
    assert raised.value.headers["x-ms-activity-id"] == "failed"
    hook.assert_not_called()
    case.sender.execute.assert_called_once()
    case.connection.DeleteContainer.assert_not_called()


@pytest.mark.parametrize(
    "error",
    [ValueError("request"), NotImplementedError("request"), asyncio.CancelledError()],
)
def test_delete_request_errors_and_cancellation_are_not_retried_rust(
    delete_case, error
):
    """An error while sending the delete, including cancellation, is raised unchanged
    and not retried.

    An ordinary error, ``NotImplementedError`` and cancellation all reach the caller
    as the same exception after one attempt, and the hook does not run.

    A failure does not prove the service never deleted the container, so trying
    again could remove a container created in the meantime. Cancellation must pass
    through unchanged, or the caller's request to stop would be ignored.
    """
    case = delete_case
    case.sender.execute.side_effect = error
    hook = MagicMock()
    with pytest.raises(type(error)) as raised:
        _call_container_delete(case, "c1", response_hook=hook)
    assert raised.value is error
    hook.assert_not_called()
    case.connection.DeleteContainer.assert_not_called()
    case.sender.execute.assert_called_once()


@pytest.mark.parametrize(
    "link", ["", "dbs/db1", "dbs/db1/colls/", "dbs/db1/colls/c1/docs/i1"]
)
def test_delete_builder_rejects_malformed_targets_rust(link):
    """A link that does not name a container is refused rather than guessed at.

    Four cases are covered: an empty link, a database link, a container link with an
    empty name, and an item link. Accepting any of them would send a delete that
    cannot be undone to the wrong place.
    """
    with pytest.raises(ValueError):
        build_delete_container_prepared(link, {})


def test_delete_builder_does_not_mutate_options_or_forward_session_token_rust():
    """Building the request cleans up the link, leaves out the session token, and does
    not change the caller's options.

    Leading and trailing slashes in the link are removed. The session token is not
    sent, but the caller's dictionary still has it, so the same dictionary can be
    reused for a later call.
    """
    options = {
        "sessionToken": "unused",
        "initialHeaders": {"x-company-trace": "cleanup"},
    }
    prepared = build_delete_container_prepared("/dbs/db1/colls/c1/", options)
    assert prepared.container_link == "dbs/db1/colls/c1"
    assert "sessionToken" not in wire_headers(prepared)
    assert options["sessionToken"] == "unused"


def test_delete_parser_returns_none_and_does_not_expose_empty_properties_rust():
    """A delete reply becomes ``None``, never an empty dictionary.

    A 204 reply has no body. Returning an empty dictionary would make a deleted
    container look like one with no settings, so ``None`` is returned and the hook
    also gets ``None``.

    The hook's headers are a separate copy from the client's record, so a hook that
    edits them cannot change what the client records.
    """
    connection = SimpleNamespace(last_response_headers={})
    hook = MagicMock()
    response = BackendResponse(
        status_code=204, headers={"x-ms-request-charge": "1"}, body=b""
    )
    assert (
        process_delete_response(
            response, response_state=connection, response_hook=hook
        )
        is None
    )
    hook.assert_called_once()
    assert hook.call_args.args[1] is None
    assert hook.call_args.args[0] is not connection.last_response_headers
