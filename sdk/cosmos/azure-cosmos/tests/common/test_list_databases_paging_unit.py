# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Tests for listing and querying databases one page at a time (no network).

Listing is different from a single read: results arrive in pages, and the caller can
stop between them, pass the pager around, or start a second pager from a saved
continuation token. These tests focus on three things.

* The continuation token. It is the value a caller saves to resume listing later, so
  it must match the pages the caller has actually received. A response hook that
  runs other work, or a second pager started from a different token, must not change
  it.
* The response hook. It runs between pages, so an error raised inside it must reach
  the caller as their error. It must not be retried, hidden, or mistaken for the end
  of the list.
* The timeout. One timeout covers each page the caller asks for, including client
  setup and any empty pages the service returns first. The next page gets a fresh
  timeout, so time the application spends between pages does not count.

Most tests run on both the current request path and the old request path, using the
same pager. They check that both paths behave the same way; they do not compare
against earlier SDK versions.
"""
import asyncio
import json
import time
from copy import deepcopy
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from azure.core.utils import CaseInsensitiveDict

from azure.cosmos._backend import binding_adapter as sync_adapter_module
from azure.cosmos.aio._backend import binding_adapter as async_adapter_module
from azure.cosmos._backend.contracts import BackendResponse
from azure.cosmos._backend.errors import BindingProtocolError
from azure.cosmos._helpers import _list_containers, _list_databases
from azure.cosmos._helpers._client_context import CosmosClientContext
from azure.cosmos.exceptions import CosmosClientTimeoutError, CosmosHttpResponseError
from query_items.test_query_backend_routing_unit import (
    listing_client,
    _configure_legacy_database_feed,
    _next_listing_page,
)


@pytest.fixture(params=[False, True], ids=["current", "old"])
def listing(listing_client, request):
    """Give each test the same client twice: once on the current request path and once
    on the old request path.

    The old request path run replaces the old request method so it returns the same
    page as the current path's fake. Both paths get identical answers, so any
    difference in behavior comes from the code under test.

    With the sync and async versions of `listing_client`, every test runs four ways.
    """
    client, connection, adapter, is_async = listing_client
    old_path = request.param
    if old_path:
        _configure_legacy_database_feed(connection, is_async)
        client._adapter = connection._backend

        def respond(*args, **kwargs):
            reply = adapter._response
            headers = CaseInsensitiveDict(reply.headers)
            connection.last_response_headers = headers
            return json.loads(reply.body), headers

        connection._CosmosClientConnection__Get.side_effect = respond
    return client, connection, adapter, is_async, old_path


@pytest.mark.parametrize("module,config_type", [
    (_list_databases, _list_databases.ListDatabasesConfig),
    (_list_containers, _list_containers.ListContainersConfig),
])
@pytest.mark.parametrize("scope,expected", [("operation", 101), ("page", 104)])
def test_listing_timeout_accounts_for_option_preparation_rust(monkeypatch, module, config_type, scope, expected):
    clock = [100]
    monkeypatch.setattr(time, "monotonic", lambda: clock[0])

    def slow_copy(options):
        clock[0] += 3
        return deepcopy(options)

    monkeypatch.setattr(module, "deepcopy", slow_copy)
    config = config_type(MagicMock(), {"timeout": 1, "request_options": {"timeoutScope": scope}})
    assert config.deadline() == expected


def requests(listing):
    """Return the mock that counts requests for the path being tested.

    The two paths send requests through different methods, so a test that checks
    "exactly one request was sent" needs the right one.
    """
    _, connection, adapter, _, old_path = listing
    return connection._CosmosClientConnection__Get if old_path else adapter.execute_pages


@pytest.mark.asyncio
@pytest.mark.parametrize("operation", ["list_databases", "query_databases"])
@pytest.mark.parametrize("name,value,hint", [
    ("max_itm_count", 10, "max_itm_count"),
    ("unknown_option", None, "unknown_option"),
    ("connection_timeout", None, "ConnectionPoolOptions.connection_timeout"),
    ("retry_total", 0, "retry_throttle_total"),
    ("retry_backoff_max", 0, "throttle_retry_wait_threshold_seconds"),
    ("retry_connect", 0, "Remove these options"),
    ("retry_read", 0, "Remove these options"),
    ("retry_status", 0, "Remove these options"),
    ("retry_backoff_factor", 0, "Remove these options"),
    ("retry_on_methods", None, "Remove these options"),
    ("stream", False, "Remove these options"),
    ("proxy", None, "ConnectionPoolOptions.proxy_allowed"),
    ("feed_range", None, "Remove these options"),
])
async def test_rejected_database_feed_keywords_are_named_before_any_request_rust(
    listing_client, operation, name, value, hint,
):
    """Unsupported inputs raise TypeError with actionable guidance without sending a page."""
    client, connection, adapter, is_async = listing_client
    kwargs = {name: value, "logging_enable": True}
    if operation == "query_databases":
        kwargs["query"] = "SELECT * FROM c"
    pager = getattr(client, operation)(**kwargs).by_page()
    with pytest.raises(TypeError, match=name) as raised:
        await _next_listing_page(pager, is_async)
    assert hint in str(raised.value)
    adapter.execute_pages.assert_not_called()
    connection._CosmosClientConnection__Get.assert_not_called()
    connection._CosmosClientConnection__Post.assert_not_called()


@pytest.mark.asyncio
@pytest.mark.parametrize("operation", ["list_databases", "query_databases"])
@pytest.mark.parametrize("source", ["request_options", "feed_options"])
@pytest.mark.parametrize("options,name,hint", [
    ({"connection_timeout": None}, "connection_timeout", "ConnectionPoolOptions.connection_timeout"),
    ({"retry_total": 0}, "retry_total", "retry_throttle_total"),
    ({"changeFeedState": {}}, "changeFeedState", "do not support change feed state"),
    ({"initialHeaders": {"USER-AGENT": "custom"}}, "user-agent", "user_agent_suffix"),
    ({"initialHeaders": {"x-ms-version": "custom"}}, "x-ms-version", "remove these headers"),
])
async def test_rejected_database_feed_dictionary_options_are_named_rust(
    listing_client, operation, source, options, name, hint,
):
    """Unsupported settings passed inside `request_options` or `feed_options` raise
    `TypeError` that names the setting and suggests a fix. The caller's dictionary
    is not changed and no request is sent.
    """
    client, connection, adapter, is_async = listing_client
    original = deepcopy(options)
    kwargs = {source: options}
    if operation == "query_databases":
        kwargs["query"] = "SELECT * FROM c"
    pager = getattr(client, operation)(**kwargs).by_page()
    with pytest.raises(TypeError, match=name) as raised:
        await _next_listing_page(pager, is_async)
    assert hint in str(raised.value)
    assert options == original
    adapter.execute_pages.assert_not_called()
    connection._CosmosClientConnection__Get.assert_not_called()
    connection._CosmosClientConnection__Post.assert_not_called()


@pytest.mark.asyncio
async def test_pager_keeps_its_own_continuation_token_when_hook_runs_other_work_rust(listing):
    """The pager's continuation token comes from its own page, not from whatever the
    client did most recently.

    The callback is deliberately hostile: it empties the headers it was given
    and then points the client's shared record of the last response at some
    other operation, imitating a customer who runs a different query from inside
    their callback. The pager still reports its own position.

    Reading that shared record instead would be the bug, and a quiet one: the
    caller would save a position belonging to an unrelated call and resume the
    listing somewhere meaningless, skipping databases without any error.
    """
    client, connection, _, is_async, _ = listing
    def hook(headers):
        assert headers["x-ms-continuation"] == "next-db-page"
        headers.clear()
        connection.last_response_headers = CaseInsensitiveDict({"x-ms-continuation": "other-operation"})
    pager = client.list_databases(response_hook=hook).by_page()
    assert await _next_listing_page(pager, is_async)
    assert pager.continuation_token == "next-db-page"


@pytest.mark.asyncio
@pytest.mark.parametrize("status", [429, 410, 503])
async def test_callback_service_error_is_not_retried_or_swallowed_rust(listing, status):
    """An error raised inside the caller's response hook reaches them unchanged and
    does not cause a retry.

    The hook raises the three errors the SDK would normally retry on its own: too
    many requests (429), gone (410), and service unavailable (503). Raised from a
    hook they are not retried, because the request already succeeded. The failure is
    in the caller's code, and repeating the request would charge them again for
    something that will fail the same way.

    The exact error object is passed through, so their own error handling still
    matches it.

    Afterwards the pager refuses to continue. Its position is no longer known to be
    correct, so resuming could skip a page. A clear refusal is better than silently
    missing databases.
    """
    client, _, _, is_async, _ = listing
    error = CosmosHttpResponseError(status_code=status, message="customer hook error")
    hook = MagicMock(side_effect=error)
    pager = client.list_databases(response_hook=hook).by_page()
    with pytest.raises(CosmosHttpResponseError) as raised:
        await _next_listing_page(pager, is_async)
    assert raised.value is error
    requests(listing).assert_called_once()
    hook.assert_called_once()
    with pytest.raises(RuntimeError, match="pager failed"):
        await _next_listing_page(pager, is_async)
    requests(listing).assert_called_once()


@pytest.mark.asyncio
@pytest.mark.parametrize("kind", [StopIteration, StopAsyncIteration])
async def test_iteration_stop_callback_cannot_hide_results_rust(listing, kind):
    """A callback that raises one of the end-of-loop signals is reported as a real error
    rather than treated as the end of the list.

    Both the sync and async end-of-loop signals are covered. These are the
    values Python uses to mean "nothing more", so letting one escape a callback
    would end the listing quietly and hand the caller a short list of databases
    with no sign anything went wrong.

    Instead it becomes a plain error with the original attached as its cause, so
    the customer can still see what their callback raised.
    """
    client, _, _, is_async, _ = listing
    error = kind("customer hook error")
    pager = client.list_databases(response_hook=MagicMock(side_effect=error)).by_page()
    with pytest.raises(RuntimeError, match="iteration-stop") as raised:
        await _next_listing_page(pager, is_async)
    assert raised.value.__cause__ is error
    requests(listing).assert_called_once()


@pytest.mark.parametrize("hook", [False, 0, "not callable", {}])
def test_invalid_hook_rejected_without_request_rust(listing, hook):
    """A callback that cannot be called is refused before any request goes out.

    Four values that are not callable are covered, including two that are
    falsey. Checking only whether a value is present would let those two through
    and then fail partway into the listing, after the caller had already been
    billed for a page.

    Nothing reaches the service, so the mistake costs nothing and points at the
    argument.
    """
    with pytest.raises(TypeError, match="callable"):
        listing[0].list_databases(response_hook=hook)
    requests(listing).assert_not_called()


@pytest.mark.parametrize("source", ["keyword", "request_options", "feed_options"])
@pytest.mark.parametrize(
    "name,key",
    [
        ("session_token", "sessionToken"),
        ("populate_query_metrics", "populateQueryMetrics"),
        ("availability_strategy", "availabilityStrategy"),
        ("no_response", "responsePayloadOnWriteDisabled"),
    ],
)
@pytest.mark.parametrize("value", [None, False, True, "customer-value"])
def test_inapplicable_options_rejected_through_each_input_route_rust(listing, source, name, key, value):
    """Options that do not apply to listing databases are rejected when the pager is
    created, whether passed as a keyword or inside `request_options` or
    `feed_options`. The caller's input is not changed and no request is sent.
    """
    kwargs = {name: value} if source == "keyword" else {source: {key: value}}
    original = deepcopy(kwargs)
    with pytest.raises(TypeError, match=name):
        listing[0].list_databases(**kwargs)
    assert kwargs == original
    requests(listing).assert_not_called()


@pytest.mark.asyncio
@pytest.mark.parametrize("source", ["keyword", "request_options", "feed_options"])
@pytest.mark.parametrize("content_type", [None, "", "application/json", "application/vnd.alpha-bank+json"])
async def test_content_type_forwarded_without_mutating_options_rust(listing, source, content_type):
    """A content type given as a keyword or inside the options is sent with the
    request, and an empty value sends none. The caller's input is not changed.
    """
    client, _, adapter, is_async, old_path = listing
    kwargs = {"content_type": content_type} if source == "keyword" else {source: {"contentType": content_type}}
    original = deepcopy(kwargs)
    assert await _next_listing_page(client.list_databases(**kwargs).by_page(), is_async)
    if old_path:
        actual = CaseInsensitiveDict(requests(listing).call_args.args[2]).get("content-type")
    else:
        actual = adapter.prepared.settings.resource.content_type
    assert actual == (content_type or None)
    assert kwargs == original


@pytest.mark.asyncio
async def test_named_content_type_overrides_dictionary_and_header_rust(listing):
    """The `content_type` keyword wins over `contentType` in the options and over a
    `Content-Type` header. The SDK does not change the caller's options.
    """
    client, _, adapter, is_async, old_path = listing
    options = {"contentType": "text/plain", "initialHeaders": {"Content-Type": "application/xml"}}
    original = deepcopy(options)
    pager = client.list_databases(content_type="application/json", request_options=options).by_page()
    options["contentType"] = "application/octet-stream"
    assert await _next_listing_page(pager, is_async)
    if old_path:
        assert CaseInsensitiveDict(requests(listing).call_args.args[2])["content-type"] == "application/json"
    else:
        assert adapter.prepared.settings.resource.content_type == "application/json"
        assert "content-type" not in adapter.prepared.headers
    assert options == {**original, "contentType": "application/octet-stream"}


@pytest.mark.parametrize("source", ["initial_headers", "request_options", "feed_options", "raw_option", "default"])
@pytest.mark.parametrize("value", ["0", "-2", str(2**63), str(2**80), "True", "1.5", "invalid"])
def test_invalid_header_page_size_rejected_before_iteration_rust(listing, source, value):
    """An invalid page-size header is rejected with `ValueError` when the pager is
    created, wherever it comes from: initial headers, options, a raw option key, or
    the client's default headers. No request is sent.
    """
    client, connection, _, _, _ = listing
    headers = {"X-MS-MAX-ITEM-COUNT": value}
    if source == "default":
        connection.default_headers.update(headers)
        kwargs = {}
    elif source == "initial_headers":
        kwargs = {source: headers}
    elif source == "raw_option":
        kwargs = {"request_options": headers}
    else:
        kwargs = {source: {"initialHeaders": headers}}
    original = deepcopy(kwargs)
    with pytest.raises(ValueError, match="max.item.count"):
        client.list_databases(**kwargs)
    assert kwargs == original
    requests(listing).assert_not_called()


@pytest.mark.asyncio
@pytest.mark.parametrize("count", [-1, 1, 2**63 - 1])
@pytest.mark.parametrize("typed", [False, True])
async def test_effective_page_size_is_validated_and_forwarded_rust(listing, count, typed):
    """The page size that applies is checked and sent with the request. A valid
    `max_item_count` keyword wins over an invalid header, and edits the caller makes
    to the headers after the pager is created are not used.
    """
    client, connection, adapter, is_async, old_path = listing
    connection.default_headers["x-ms-max-item-count"] = "0"
    headers = {"X-MS-MAX-ITEM-COUNT": "invalid" if typed else str(count)}
    options = {"initialHeaders": headers}
    kwargs = {"request_options": options, "max_item_count": count} if typed else {"feed_options": options}
    original = deepcopy(kwargs)
    pager = client.list_databases(**kwargs).by_page()
    assert kwargs == original
    headers["X-MS-MAX-ITEM-COUNT"] = "-2"
    assert await _next_listing_page(pager, is_async)
    if old_path:
        sent = CaseInsensitiveDict(requests(listing).call_args.args[2])
        assert str(sent["x-ms-max-item-count"]) == str(count)
    else:
        assert adapter.prepared.max_item_count == count
        assert "x-ms-max-item-count" not in adapter.prepared.headers
    assert options == {"initialHeaders": {"X-MS-MAX-ITEM-COUNT": "-2"}}


@pytest.mark.asyncio
async def test_raw_option_page_size_overrides_headers_without_mutation_rust(listing):
    """A page-size key placed directly in `request_options` wins over the same header
    in `initialHeaders` and the client default. The caller's options are not
    changed.
    """
    client, connection, adapter, is_async, old_path = listing
    connection.default_headers["x-ms-max-item-count"] = "0"
    options = {"initialHeaders": {"X-MS-MAX-ITEM-COUNT": "-2"}, "X-MS-MAX-ITEM-COUNT": "3"}
    original = deepcopy(options)
    assert await _next_listing_page(client.list_databases(request_options=options).by_page(), is_async)
    if old_path:
        assert str(CaseInsensitiveDict(requests(listing).call_args.args[2])["x-ms-max-item-count"]) == "3"
    else:
        assert adapter.prepared.max_item_count == 3
    assert options == original


@pytest.mark.asyncio
async def test_default_header_page_size_is_read_when_pager_is_created_rust(listing):
    """The client's default page-size header is read when the pager is created.
    Changing it afterwards does not affect that pager.
    """
    client, connection, adapter, is_async, old_path = listing
    connection.default_headers["X-MS-MAX-ITEM-COUNT"] = "2"
    pager = client.list_databases().by_page()
    connection.default_headers["X-MS-MAX-ITEM-COUNT"] = "0"
    assert await _next_listing_page(pager, is_async)
    if old_path:
        assert str(CaseInsensitiveDict(requests(listing).call_args.args[2])["x-ms-max-item-count"]) == "2"
    else:
        assert adapter.prepared.max_item_count == 2


@pytest.mark.asyncio
@pytest.mark.parametrize("named_count", [None, 3])
async def test_effective_option_overrides_invalid_raw_page_sizes_rust(listing, named_count):
    """A valid `maxItemCount` in `request_options`, or the `max_item_count` keyword
    when given, sets the page size. Other invalid page-size values passed with it
    are ignored, and the caller's options are not changed.
    """
    client, _, adapter, is_async, old_path = listing
    options = {
        "initialHeaders": {"X-MS-MAX-ITEM-COUNT": "invalid"},
        "x-ms-max-item-count": "0",
        "maxItemCount": 2,
    }
    original = deepcopy(options)
    pages = client.list_databases(
        request_options=options, feed_options={"maxItemCount": -2}, max_item_count=named_count,
    )
    assert await _next_listing_page(pages.by_page(), is_async)
    count = 2 if named_count is None else named_count
    if old_path:
        assert str(CaseInsensitiveDict(requests(listing).call_args.args[2])["x-ms-max-item-count"]) == str(count)
    else:
        assert adapter.prepared.max_item_count == count
    assert options == original


@pytest.mark.asyncio
@pytest.mark.parametrize("option_name", ["request_options", "feed_options"])
async def test_nested_input_is_copied_before_iteration_rust(listing, option_name):
    """Options handed in are copied deeply, so later edits by the caller change nothing,
    and the SDK never writes into them.

    The headers inside the options are changed after the call is set up but
    before the first page is fetched, and the page still carries the original
    values. A shallow copy would fail here, because the headers live one level
    down.

    Nothing is written back either. The SDK tracks a start time and a position
    while listing, and both are kept in its own state -- a caller who reuses the
    same options for a second listing must not inherit a stale position from the
    first and silently resume in the middle.

    Both names for the same options are checked.
    """
    client, _, adapter, is_async, old_path = listing
    headers = {"x-my-app": "original"}
    options = {"initialHeaders": headers, "maxItemCount": 2}
    pages = client.list_databases(**{option_name: options})
    assert options == {"initialHeaders": {"x-my-app": "original"}, "maxItemCount": 2}
    headers["x-my-app"] = "changed"
    options["maxItemCount"] = 99
    assert await _next_listing_page(pages.by_page(), is_async)
    if old_path:
        sent = requests(listing).call_args.args[2]
        assert sent["x-my-app"] == "original"
        assert str(sent["x-ms-max-item-count"]) == "2"
    else:
        assert adapter.prepared.headers["x-my-app"] == "original"
        assert adapter.prepared.max_item_count == 2
    assert "operationStartTime" not in options
    assert "continuation" not in options


@pytest.mark.asyncio
async def test_second_pager_from_saved_token_does_not_change_first_pager_rust(listing):
    """Starting a second pager from a saved position leaves the first pager's position
    alone.

    One listing is used to start two pagers, the second from a different saved
    position, and each keeps its own. This is the ordinary shape of resuming
    work: a saved position is used later while the original listing is still
    open.

    If the position were kept on the shared listing rather than on each pager,
    the second would overwrite the first, and a caller holding the first would
    resume from somewhere it never reached.
    """
    client, _, adapter, is_async, _ = listing
    items = client.list_databases()
    first = items.by_page()
    await _next_listing_page(first, is_async)
    adapter._response = BackendResponse(
        status_code=200, headers=CaseInsensitiveDict(), body=b'{"Databases":[{"id":"last"}]}',
    )
    second = items.by_page("different-start")
    await _next_listing_page(second, is_async)
    assert second.continuation_token is None
    assert first.continuation_token == "next-db-page"


@pytest.mark.asyncio
@pytest.mark.parametrize("spent", [3.0, 4.75])
async def test_empty_service_page_uses_remaining_timeout_rust(listing, monkeypatch, spent):
    """Empty pages from the service share the timeout of the page the caller asked for.

    The clock is controlled, and the service returns an empty first page that still
    points at more results, which is normal and not an error. The first request gets
    the full timeout; the second gets the timeout minus the time the first one took.

    Restarting the timeout after each empty page could stop the call from ever
    timing out. Two different amounts of elapsed time are covered, to show the real
    elapsed time is subtracted rather than a fixed amount.

    The response hook still runs for the empty page, because it was a real request
    the caller was charged for.
    """
    client, connection, adapter, is_async, old_path = listing
    clock = [100.0]
    monkeypatch.setattr(time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(time, "time", lambda: clock[0])
    page_timeouts = []
    pages = [
        BackendResponse(status_code=200, headers={"x-ms-continuation": "next"}, body=b'{"Databases":[]}'),
        BackendResponse(status_code=200, headers={}, body=b'{"Databases":[{"id":"last"}]}'),
    ]
    original = type(adapter).execute_pages
    def response():
        page = pages[len(page_timeouts) - 1]
        if len(page_timeouts) == 1:
            clock[0] += spent
        return page
    if old_path:
        def old_request(*args, **kwargs):
            page_timeouts.append(kwargs["timeout"])
            page = response()
            headers = CaseInsensitiveDict(page.headers)
            connection.last_response_headers = headers
            return json.loads(page.body), headers
        requests(listing).side_effect = old_request
    else:
        def execute(prepared, *, deadline=None):
            page_timeouts.append(prepared.settings.timeout_seconds)
            assert deadline == 105
            adapter._response = response()
            return original(adapter, prepared, deadline=deadline)
        requests(listing).side_effect = execute
    hooks = []
    assert await _next_listing_page(client.list_databases(timeout=5, response_hook=hooks.append).by_page(), is_async)
    assert page_timeouts == [5, 5 - spent]
    assert len(hooks) == 2


@pytest.mark.parametrize("timeout", [False, 0, 0.25, "5", float("nan"), float("inf"), 2**64])
def test_invalid_timeout_rejected_before_iteration_rust(listing, timeout):
    """A timeout that is not a usable number is refused before any request is sent.

    The timeout must be a finite number of seconds, at least 1 and below 2**64.
    Seven values are covered: `False`, zero, a value under one second, text, not-a-
    number, infinity, and a number that is too large. Each would otherwise fail
    later and in a different way. For example, not-a-number compares false against
    everything, so the timeout would never expire.

    Refusing up front turns all of them into one clear message about the argument.
    """
    with pytest.raises(ValueError, match="timeout"):
        listing[0].list_databases(timeout=timeout)
    requests(listing).assert_not_called()


@pytest.mark.parametrize("count", [False, 0, -2, 2.5, "2", 2**63])
def test_invalid_page_size_rejected_before_iteration_rust(listing, count):
    """A page size that is not a positive whole number, -1, or None is refused before
    any request is sent.

    Six values are covered: `False`, zero, a negative number other than -1, a
    fraction, text, and a number too large for a 64-bit integer. `False` and zero
    matter most. A check that only asks whether a value was given would treat both
    as "no page size", ignore the caller's mistake, and let the service choose a
    size.

    The message names the argument, so the fix is clear.
    """
    with pytest.raises(ValueError, match="max_item_count"):
        listing[0].list_databases(max_item_count=count)
    requests(listing).assert_not_called()


@pytest.mark.asyncio
async def test_explicit_none_clears_nested_timeout_rust(listing):
    """Passing no time limit directly beats a limit buried in the options, and the
    caller's options are left as they were.

    The argument the caller wrote at the call site is the more specific one, so
    an explicit "no limit" removes the one inherited from a shared options
    object. Treating it as "not supplied" instead would leave the caller unable
    to opt out of a limit they did not set.

    Their options object still reads the same afterwards, so the same object can
    be reused for another call without having been quietly emptied.
    """
    client, _, _, is_async, _ = listing
    options = {"timeout": 2}
    pager = client.list_databases(request_options=options, timeout=None).by_page()
    assert pager.state.config.timeout is None
    await _next_listing_page(pager, is_async)
    assert options == {"timeout": 2}


@pytest.mark.asyncio
@pytest.mark.parametrize("setup_seconds", [2, 4.75, 5, 6])
async def test_client_setup_time_counts_against_the_timeout_rust(listing_client, monkeypatch, setup_seconds):
    """Time spent setting up the client's connection comes out of the caller's timeout.
    If setup uses up the whole timeout, the call fails before any request is sent.

    The clock is moved forward during setup to make it slow. Under the limit, the
    request gets only the time that is left. At or over the limit, the call raises
    `CosmosClientTimeoutError` and nothing is sent.

    Both cases matter. Not subtracting setup time would let a call run past its
    timeout, and sending after the timeout had passed would charge the caller for an
    answer that is already too late.

    This test uses the real request code instead of a fake, so it checks where the
    subtraction actually happens.
    """
    client, connection, _, is_async = listing_client
    clock = [100.0]
    monkeypatch.setattr(time, "monotonic", lambda: clock[0])
    module = async_adapter_module if is_async else sync_adapter_module
    adapter_type = module.AsyncBindingAdapter if is_async else module.BindingAdapter
    adapter = adapter_type("https://listing.invalid", master_key="unused")
    client._adapter = connection._backend = adapter
    client._client_context = CosmosClientContext(adapter, response_state=connection._response_state)
    client_handle = object()

    def slow_setup(*, deadline=None):
        clock[0] += setup_seconds
        return client_handle

    def fake_send(handle, prepared, *, timeout_seconds):
        assert handle is client_handle
        assert prepared.op == "list_databases"
        return 200, 0, {}, b'{"Databases":[{"id":"sales"}]}'

    mock = AsyncMock if is_async else MagicMock
    handle_setup = mock(side_effect=slow_setup)
    fake_list_databases = mock(side_effect=fake_send)
    monkeypatch.setattr(adapter, "_ensure_driver_handle", handle_setup)
    monkeypatch.setattr(
        module,
        "_rust_module",
        SimpleNamespace(**{"list_databases_async" if is_async else "list_databases": fake_list_databases}),
    )
    pager = client.list_databases(timeout=5).by_page()
    if setup_seconds >= 5:
        with pytest.raises(CosmosClientTimeoutError):
            await _next_listing_page(pager, is_async)
        fake_list_databases.assert_not_called()
    else:
        assert await _next_listing_page(pager, is_async) == [{"id": "sales"}]
        fake_list_databases.assert_called_once()
        assert fake_list_databases.call_args.kwargs["timeout_seconds"] == 5 - setup_seconds
        if is_async:
            fake_list_databases.assert_awaited_once()
    if is_async:
        handle_setup.assert_awaited_once_with()
    else:
        handle_setup.assert_called_once_with(deadline=105)
    connection._CosmosClientConnection__Get.assert_not_called()
    connection._CosmosClientConnection__Post.assert_not_called()


@pytest.mark.asyncio
async def test_async_cancellation_stops_page_work_and_skips_hook_rust(listing_client):
    """Cancelling while a page is in flight unwinds the work and fires no callback.

    The fetch is made to hang, then cancelled. The cancellation reaches the
    caller as a cancellation, the hanging work is actually unwound instead of
    being left running, and the customer's callback never fires -- there was no
    page, so calling it would hand them nothing while looking like a result.

    Afterwards the pager refuses to continue, because nobody knows how far the
    cancelled fetch got. Resuming from a position that may or may not include
    that page could skip databases.

    Async only; there is nothing to cancel on the sync client.
    """
    client, _, adapter, is_async = listing_client
    if not is_async:
        return
    started = asyncio.Event()
    stopped = asyncio.Event()
    async def execute(prepared, *, deadline=None):
        try:
            started.set()
            await asyncio.Event().wait()
            yield None
        finally:
            stopped.set()
    adapter.execute_pages = execute
    hooks = []
    pager = client.list_databases(timeout=5, response_hook=hooks.append).by_page()
    task = asyncio.create_task(_next_listing_page(pager, True))
    await started.wait()
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert stopped.is_set()
    assert hooks == []
    with pytest.raises(RuntimeError, match="pager failed"):
        await _next_listing_page(pager, True)


@pytest.mark.asyncio
async def test_async_timeout_stops_page_work_and_skips_hook_rust(listing_client):
    """Running out of time in the middle of a page stops the work and does not call the
    hook.

    Only a small part of the timeout is left when the fetch starts, which is normal
    once earlier pages have used most of it. The fetch is made to hang, and the
    timeout reaches the caller as `CosmosClientTimeoutError`.

    Two things must follow. The hanging work is stopped rather than left running, or
    it would keep holding resources. And the caller's hook is not called, because no
    page arrived.

    Async only.
    """
    client, _, adapter, is_async = listing_client
    if not is_async:
        return
    stopped = asyncio.Event()
    async def execute(prepared, *, deadline=None):
        try:
            await asyncio.Event().wait()
            yield None
        finally:
            stopped.set()
    adapter.execute_pages = execute
    hook = MagicMock()
    pager = client.list_databases(timeout=1, response_hook=hook).by_page()
    # Leave only a small part of the timeout, as if earlier pages had used the rest.
    pager.state.config.deadline = lambda: time.monotonic() + 0.02
    with pytest.raises(CosmosClientTimeoutError):
        await _next_listing_page(pager, True)
    assert stopped.is_set()
    hook.assert_not_called()


@pytest.mark.asyncio
async def test_failed_fetch_does_not_advance_continuation_token_rust(listing):
    """A failed fetch leaves the position where the last delivered page left it.

    One page is received, the next fetch is refused by the service, and the
    reported position still points just past the page the caller actually got.
    Moving it forward on a failure would mean a caller who saves it resumes past
    a page they never saw.

    The pager then refuses further use and the request count stays at two, so
    the refusal is not itself sending more requests.
    """
    client, _, _, is_async, _ = listing
    pager = client.list_databases().by_page()
    await _next_listing_page(pager, is_async)
    requests(listing).side_effect = CosmosHttpResponseError(status_code=403, message="denied")
    with pytest.raises(CosmosHttpResponseError):
        await _next_listing_page(pager, is_async)
    assert pager.continuation_token == "next-db-page"
    with pytest.raises(RuntimeError, match="pager failed"):
        await _next_listing_page(pager, is_async)
    assert requests(listing).call_count == 2


@pytest.mark.asyncio
async def test_concurrent_fetch_rejected_without_breaking_first_fetch_rust(listing_client):
    """Asking one pager for two pages at once is refused, and the fetch already running
    still completes normally.

    A fetch is held open, a second is attempted on the same pager and refused,
    then the first is released and returns its page. The pager is not left in a
    failed state.

    Both halves matter. Allowing both would have two fetches writing one
    position, so whichever finished last would win and a page could be lost. But
    the caller's mistake must not damage the fetch they started correctly --
    marking the pager failed would turn a recoverable misuse into a lost
    listing.

    Async only, since two fetches cannot overlap on the sync client this way.
    """
    client, _, adapter, is_async = listing_client
    if not is_async:
        return
    started, release = asyncio.Event(), asyncio.Event()
    original = type(adapter).execute_pages
    async def execute(prepared, *, deadline=None):
        started.set()
        await release.wait()
        async for page in original(adapter, prepared, deadline=deadline):
            yield page
    adapter.execute_pages = execute
    pager = client.list_databases().by_page()
    first = asyncio.create_task(_next_listing_page(pager, True))
    await started.wait()
    with pytest.raises(RuntimeError, match="Concurrent"):
        await _next_listing_page(pager, True)
    release.set()
    assert await first
    assert not pager.state.failed


@pytest.mark.asyncio
@pytest.mark.parametrize("body", [b"{}", b'{"Databases":{}}', b'{"Databases":[3]}'])
async def test_malformed_page_is_an_error_rust(listing_client, body):
    """A page that does not hold a proper list of databases is an error, not an empty
    result.

    Three shapes are covered: the list missing entirely, the list replaced by a
    set of values, and a list holding a number where a database should be.

    Each could plausibly be read as "no databases" by lenient code, and that is
    the danger -- a caller would see an empty list and conclude their account
    has none. The error names the part that was wrong instead.

    The customer's callback is not called, since there is no page to report.
    """
    client, _, adapter, is_async = listing_client
    adapter._response = BackendResponse(status_code=200, headers={}, body=body)
    hook = MagicMock()
    with pytest.raises(BindingProtocolError, match="invalid Databases"):
        await _next_listing_page(client.list_databases(response_hook=hook).by_page(), is_async)
    hook.assert_not_called()


@pytest.mark.asyncio
async def test_final_empty_page_clears_continuation_token_rust(listing):
    """Reaching the end of the list clears the position, so nothing is left to resume
    from.

    After a first page the position points at more results; after the final
    empty page the iteration ends and the position is cleared. Leaving the old
    value there would invite a caller to save it and fetch the same page again
    forever, since it would never look finished.

    The callback fired for both pages, including the empty final one, which was
    still a real request the customer paid for.
    """
    client, _, adapter, is_async, _ = listing
    hook = MagicMock()
    pager = client.list_databases(response_hook=hook).by_page()
    await _next_listing_page(pager, is_async)
    assert pager.continuation_token == "next-db-page"
    adapter._response = BackendResponse(status_code=200, headers={}, body=b'{"Databases":[]}')
    if is_async:
        with pytest.raises(StopAsyncIteration):
            await pager.__anext__()
    else:
        with pytest.raises(StopIteration):
            next(pager)
    assert pager.continuation_token is None
    assert hook.call_count == 2


@pytest.mark.asyncio
async def test_empty_page_with_unchanged_continuation_token_is_an_error_rust(listing):
    """A page that is empty and hands back the position it was given is treated as an
    error rather than followed.

    Nothing was returned and the position did not move, so asking again would
    send the identical request and get the identical answer. Following it would
    be an endless loop of billed requests that never finishes and never fails --
    the worst kind of bug to diagnose from the outside.

    Exactly one request is made, and then it stops with a message naming the
    lack of progress.
    """
    client, _, adapter, is_async, _ = listing
    adapter._response = BackendResponse(
        status_code=200, headers={"x-ms-continuation": "same"}, body=b'{"Databases":[]}',
    )
    pager = client.list_databases().by_page("same")
    with pytest.raises(BindingProtocolError, match="without continuation progress"):
        await _next_listing_page(pager, is_async)
    requests(listing).assert_called_once()


def test_listing_inside_hook_keeps_outer_continuation_token_rust(listing):
    """A complete second listing run from inside the response hook does not change the
    outer pager's continuation token.

    The hook lists databases again, start to finish, on the same client. Callers
    really do this, for example to look something up in response to a page they just
    received. The outer pager still reports its own position afterwards.

    This is a stronger version of
    `test_pager_keeps_its_own_continuation_token_when_hook_runs_other_work_rust`.
    That test only changes shared values from the hook; this one runs a full
    listing. Any position stored on the client instead of the pager would be
    overwritten by the inner listing.

    Sync only, because it needs the inner listing to finish inside the hook.
    """
    client, _, adapter, is_async, _ = listing
    if is_async:
        return
    def hook(headers):
        adapter._response = BackendResponse(
            status_code=200, headers={}, body=b'{"Databases":[{"id":"nested"}]}',
        )
        assert list(client.list_databases()) == [{"id": "nested"}]
    pager = client.list_databases(response_hook=hook).by_page()
    assert list(next(pager))
    assert pager.continuation_token == "next-db-page"


def test_concurrent_fetch_is_blocked_until_continuation_token_is_saved_rust(listing):
    """The one-at-a-time protection is still in force while the position is being updated,
    not released a moment early.

    A second fetch is attempted from inside the step where the page is unpacked
    and the position recorded, and it is refused. The natural mistake is to drop
    the protection as soon as the request returns -- but the position has not
    been written yet at that point, so a second fetch slipping in there could
    overwrite it and lose a page.

    The original fetch then finishes normally, the position is correct, the
    pager is not left in a failed state, and only one request was ever sent.

    Sync only.
    """
    client, _, _, is_async, _ = listing
    if is_async:
        return
    pager = client.list_databases().by_page()
    original = pager._extract_data
    def extract(value):
        with pytest.raises(RuntimeError, match="Concurrent"):
            pager.next()
        return original(value)
    pager._extract_data = extract
    assert list(next(pager))
    assert pager.continuation_token == "next-db-page"
    assert not pager.state.failed
    requests(listing).assert_called_once()
