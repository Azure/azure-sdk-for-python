# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for
# license information.
# -------------------------------------------------------------------------
"""Check request validation, per-page timeouts, continuation tokens and page delivery."""
from __future__ import annotations
from azure.cosmos._backend.capabilities import OperationRouting
from common.typed_requests import wire_headers, settings_options

import asyncio
import json
import time
from unittest.mock import MagicMock

import pytest
from azure.core.utils import CaseInsensitiveDict

from azure.cosmos import http_constants
from azure.cosmos import CosmosClient
from azure.cosmos.aio import CosmosClient as AsyncCosmosClient
from azure.cosmos._backend.cosmos_adapter import CosmosAdapter
from azure.cosmos._backend.constants import BACKEND_NAME_RUST
from azure.cosmos._availability_strategy_config import CrossRegionHedgingStrategy
from azure.cosmos._backend.errors import (
    BindingProtocolError,
    PagePreflightError,
    UnsupportedQueryError,
)
from azure.cosmos._backend.contracts import BackendResponse, PreparedPageRequest, BackendPage
from azure.cosmos._backend.operations import (
    OP_QUERY_DATABASES, OP_QUERY_ITEMS, OP_READ_ALL_ITEMS,
)
from azure.cosmos._backend.binding_adapter import build_binding_request_from_page as _sync_binding_request_from_page
from azure.cosmos.aio._backend.binding_adapter import (
    build_binding_request_from_page as _async_binding_request_from_page,
)
from azure.cosmos.aio._backend.cosmos_adapter import AsyncCosmosAdapter
from azure.cosmos._constants import _Constants as Constants, TimeoutScope
from azure.cosmos.exceptions import CosmosClientTimeoutError, CosmosHttpResponseError
from azure.cosmos._helpers._client_context import ClientLastResponseHeaders, CosmosClientContext
from azure.cosmos._metadata_feed_requests import (
    build_list_databases_page,
    is_list_databases_supported,
    is_query_databases_supported,
    is_list_containers_supported,
    is_query_containers_supported,
)


class _CapturingSender(CosmosAdapter):
    """A fake sender that keeps the request it was given and returns one page.

    These tests never talk to a real Cosmos account. The fake keeps the
    ``PreparedPageRequest`` that the query code built, so a test can check exactly
    what would have been sent, and returns one prepared page. Queries are read
    page by page, so the single-reply method ``execute`` fails if it is called.
    """

    name = BACKEND_NAME_RUST

    def __init__(self, response: BackendResponse) -> None:
        self._response = response
        self.prepared = None

    def execute_pages(self, prepared, *, deadline=None):
        self.prepared = prepared
        yield BackendPage(
            status_code=self._response.status_code,
            continuation=(
                self._response.headers.get("x-ms-continuation")
                if self._response.headers
                else None
            ),
            sub_status=self._response.sub_status,
            headers=self._response.headers,
            body=self._response.body,
            diagnostics=self._response.diagnostics,
        )

    def execute(self, prepared, *, deadline=None):
        raise AssertionError("single-response execution is not expected")


class _CapturingAsyncSender(AsyncCosmosAdapter):
    """Async twin of ``_CapturingSender``, so both surfaces get the same checks."""

    name = BACKEND_NAME_RUST

    def __init__(self, response: BackendResponse) -> None:
        self._response = response
        self.prepared = None

    async def execute_pages(self, prepared, *, deadline=None):
        self.prepared = prepared
        yield BackendPage(
            status_code=self._response.status_code,
            continuation=(
                self._response.headers.get("x-ms-continuation")
                if self._response.headers
                else None
            ),
            sub_status=self._response.sub_status,
            headers=self._response.headers,
            body=self._response.body,
            diagnostics=self._response.diagnostics,
        )

    async def execute(self, prepared, *, deadline=None):
        raise AssertionError("single-response execution is not expected")


class _SequencedSyncBackend(CosmosAdapter):
    """A stand-in backend that serves two pages instead of one.

    An account with more databases than fit in one page returns a continuation
    token, and the caller is expected to send it back to get the rest. This fake
    reproduces that: the first call (no continuation) returns ``db-1`` plus a
    token, and any call carrying a token returns ``db-2`` and no token. It also
    records every request, so a test can prove the token really made the round
    trip rather than the second page being fetched from scratch.
    """

    name = BACKEND_NAME_RUST

    def __init__(self) -> None:
        self.prepared = []

    def execute_pages(self, prepared, *, deadline=None):
        self.prepared.append(prepared)
        if prepared.continuation is None:
            yield BackendPage(
                status_code=200,
                continuation="next-db-page",
                headers=CaseInsensitiveDict({"x-ms-continuation": "next-db-page"}),
                body=b'{"Databases":[{"id":"db-1"}]}',
            )

        else:
            yield BackendPage(
                status_code=200,
                headers=CaseInsensitiveDict(),
                body=b'{"Databases":[{"id":"db-2"}]}',
            )

    def execute(self, prepared, *, deadline=None):
        raise AssertionError("single-response execution is not expected")


class _SequencedAsyncBackend(AsyncCosmosAdapter):
    """Async twin of ``_SequencedSyncBackend``."""

    name = BACKEND_NAME_RUST

    def __init__(self) -> None:
        self.prepared = []

    async def execute_pages(self, prepared, *, deadline=None):
        self.prepared.append(prepared)
        if prepared.continuation is None:
            yield BackendPage(
                status_code=200,
                continuation="next-db-page",
                headers=CaseInsensitiveDict({"x-ms-continuation": "next-db-page"}),
                body=b'{"Databases":[{"id":"db-1"}]}',
            )

        else:
            yield BackendPage(
                status_code=200,
                headers=CaseInsensitiveDict(),
                body=b'{"Databases":[{"id":"db-2"}]}',
            )

    async def execute(self, prepared, *, deadline=None):
        raise AssertionError("single-response execution is not expected")


@pytest.fixture(params=["sync", "async"])
def listing_client(request):
    """A sync or async client whose database list and query requests go to a fake sender.

    The fake sender returns one page with two databases.
    """
    is_async = request.param == "async"
    conn = ClientLastResponseHeaders()
    client_type = AsyncCosmosClient if is_async else CosmosClient
    client = client_type.__new__(client_type)
    client._response_state = conn
    response = BackendResponse(
        status_code=200,
        headers=CaseInsensitiveDict({
            "x-ms-continuation": "next-db-page",
            "x-ms-activity-id": "page-one",
            "x-ms-request-charge": "2",
        }),
        body=b'{"Databases":[{"id":"db-1"},{"id":"db-2"}]}',
        diagnostics="activity=page-one requests=1",
    )
    sender_type = _CapturingAsyncSender if is_async else _CapturingSender
    sender = sender_type(response)
    sender.execute_pages = MagicMock(wraps=sender.execute_pages)
    context = CosmosClientContext(sender, response_state=conn)
    client._adapter = sender
    client._client_context = context
    conn.last_response_headers = CaseInsensitiveDict({"x-ms-activity-id": "stale"})
    return client, conn, sender, is_async


@pytest.fixture(params=["list", "query", "query-none", "query-dict"])
def database_feed(request, listing_client):
    client, _, _, _ = listing_client
    if request.param == "list":
        return client.list_databases
    query = {
        "query": "SELECT * FROM root r WHERE r.id != @excluded",
        "parameters": [{"name": "@excluded", "value": "excluded"}],
    }
    if request.param == "query-none":
        return lambda **kwargs: client.query_databases(query=None, **kwargs)
    if request.param == "query-dict":
        return lambda **kwargs: client.query_databases(query=query, **kwargs)
    return lambda **kwargs: client.query_databases(**query, **kwargs)


async def _next_listing_page(pager, is_async):
    if is_async:
        return [row async for row in await pager.__anext__()]
    return list(next(pager))


async def _listing_rows(iterable, is_async):
    if is_async:
        return [row async for row in iterable]
    return list(iterable)


@pytest.mark.asyncio
@pytest.mark.parametrize("timeout", [None, 1, 3.5, 10])
async def test_database_feed_public_hook_is_lazy_per_page_and_replayable_rust(listing_client, database_feed, timeout):
    """Listing databases is lazy, calls the hook once per page, and resumes from a token.

    Runs for all four ways of asking -- ``list_databases`` and
    ``query_databases`` given its query positionally, as ``None``, or as a
    dict -- and for several timeouts.

    Building the iterable sends nothing. Taking a page then returns both
    databases and calls the hook **once for the page**, not once per database,
    with that page's activity id, charge and diagnostics.

    The second page carries the continuation token back to the backend. The
    first hook's headers are compared against a copy taken earlier to prove
    page two did not overwrite page one's record.

    Resuming a fresh iterator from the saved token returns the same page two,
    which is what makes a stored token useful.

    The first page request has no timeout setting when none is supplied. Otherwise,
    its remaining timeout is positive and no greater than the supplied value.
    """
    _, conn, backend, is_async = listing_client
    hooks = []
    iterable = database_feed(
        max_item_count=2,
        initial_headers={"x-custom-listing": "value"},
        throughput_bucket=1,
        response_hook=hooks.append,
        timeout=timeout,
    )
    assert hooks == []
    backend.execute_pages.assert_not_called()
    pager = iterable.by_page()
    assert await _next_listing_page(pager, is_async) == [{"id": "db-1"}, {"id": "db-2"}]
    continuation = pager.continuation_token
    assert continuation == "next-db-page"
    assert len(hooks) == 1  # One page, not one callback per database.
    assert hooks[0]["x-ms-activity-id"] == "page-one"
    assert hooks[0]["x-ms-request-charge"] == "2"
    assert hooks[0]["x-ms-cosmos-sdk-diagnostics"] == "activity=page-one requests=1"
    assert backend.prepared.max_item_count == 2
    assert wire_headers(backend.prepared)["x-custom-listing"] == "value"
    assert wire_headers(backend.prepared)["x-ms-cosmos-throughput-bucket"] == '1'
    to_binding_request = _async_binding_request_from_page if is_async else _sync_binding_request_from_page
    binding_request = to_binding_request(backend.prepared)
    if timeout is None:
        assert "timeout_seconds" not in settings_options(binding_request)
    else:
        assert 0 < settings_options(binding_request)["timeout_seconds"] <= timeout
    first_headers = dict(hooks[0])

    backend._response = BackendResponse(
        status_code=200,
        headers=CaseInsensitiveDict({"x-ms-activity-id": "page-two", "x-ms-request-charge": "3"}),
        body=b'{"Databases":[{"id":"db-3"}]}',
        diagnostics="activity=page-two requests=1",
    )
    assert await _next_listing_page(pager, is_async) == [{"id": "db-3"}]
    assert backend.prepared.continuation == continuation
    remaining = settings_options(backend.prepared).get("timeout_seconds")
    assert remaining is None if timeout is None else 0 < remaining <= timeout
    assert len(hooks) == 2
    assert hooks[1]["x-ms-activity-id"] == "page-two"
    assert hooks[1]["x-ms-request-charge"] == "3"
    assert hooks[1]["x-ms-cosmos-sdk-diagnostics"] == "activity=page-two requests=1"
    assert hooks[0] == first_headers
    assert await _next_listing_page(iterable.by_page(continuation), is_async) == [{"id": "db-3"}]
    assert len(hooks) == 3
    remaining = settings_options(backend.prepared).get("timeout_seconds")
    assert remaining is None if timeout is None else 0 < remaining <= timeout
    assert backend.execute_pages.call_count == 3


@pytest.mark.asyncio
async def test_database_feed_hook_cannot_mutate_paging_headers_rust(listing_client, database_feed):
    """A hook that wipes its headers cannot break paging or the recorded response.

    The hook clears the dict it is handed. The continuation token still works
    and the client's last response headers still hold the real activity id, so
    the hook was given its own copy rather than the live paging state.

    Without that, a customer writing a hook that edits headers for logging
    could stop their own enumeration partway through.
    """
    _, conn, backend, is_async = listing_client

    def hook(headers):
        headers.clear()

    pager = database_feed(response_hook=hook).by_page()
    await _next_listing_page(pager, is_async)
    assert pager.continuation_token == "next-db-page"
    assert conn.last_response_headers["x-ms-activity-id"] == "page-one"
    assert backend.execute_pages.call_count == 1


@pytest.mark.asyncio
@pytest.mark.parametrize("has_continuation", [False, True])
async def test_database_feed_hook_includes_empty_successful_pages_rust(listing_client, database_feed, has_continuation):
    """An empty page still reaches the hook, and only a token means there is more to come.

    The first page comes back successful but empty, in two variants: with and
    without a continuation token.

    Either way the hook sees that page. A page that cost a request and
    returned nothing is still worth reporting, since it carries a charge and
    an activity id.

    What differs is what happens next. With a token, paging continues and
    picks up the later database; without one, enumeration stops and returns
    nothing. Emptiness alone must not be read as the end of the feed -- a real
    account can return an empty page in the middle of a listing.
    """
    _, _, backend, is_async = listing_client
    hooks = []
    backend._response = BackendResponse(
        status_code=200,
        headers=CaseInsensitiveDict({
            "x-ms-activity-id": "empty-page",
            **({"x-ms-continuation": "next-db-page"} if has_continuation else {}),
        }),
        body=b'{"Databases":[]}',
    )

    def hook(headers):
        hooks.append(headers)
        backend._response = BackendResponse(
            status_code=200,
            headers=CaseInsensitiveDict({"x-ms-activity-id": "last-page"}),
            body=b'{"Databases":[{"id":"db-last"}]}',
        )

    rows = await _listing_rows(database_feed(response_hook=hook), is_async)
    assert rows == ([{"id": "db-last"}] if has_continuation else [])
    assert [headers["x-ms-activity-id"] for headers in hooks] == (
        ["empty-page", "last-page"] if has_continuation else ["empty-page"]
    )
    assert backend.execute_pages.call_count == len(hooks)


@pytest.mark.asyncio
@pytest.mark.parametrize("later_page", [False, True])
async def test_database_feed_hook_not_called_on_failed_page_rust(listing_client, database_feed, later_page):
    """A page that fails does not reach the hook, whether it is the first page or a later one.

    The backend returns 403. The error surfaces with its status, and the hook
    has been called only for whatever pages genuinely succeeded before it --
    none in the first case, one in the second.

    The hook reports delivered pages, so calling it for a failure would
    corrupt a customer's own charge accounting with a page they never got.
    """
    _, conn, backend, is_async = listing_client
    hooks = []
    pager = database_feed(response_hook=hooks.append).by_page()
    if later_page:
        await _next_listing_page(pager, is_async)
    backend._response = BackendResponse(
        status_code=403,
        headers=CaseInsensitiveDict({"x-ms-activity-id": "failed"}),
        body=b'{"code":"Forbidden","message":"denied"}',
    )
    with pytest.raises(CosmosHttpResponseError) as error:
        await _next_listing_page(pager, is_async)
    assert error.value.status_code == 403
    assert len(hooks) == int(later_page)
    assert backend.execute_pages.call_count == 1 + int(later_page)


@pytest.mark.asyncio
@pytest.mark.parametrize("error_type", [ValueError, PagePreflightError, asyncio.CancelledError])
async def test_database_feed_hook_errors_propagate_without_replay_rust(listing_client, database_feed, error_type):
    """A failing hook is never treated as a reason to retry by fetching the page again.

    Three kinds of failure: an ordinary ``ValueError``, a backend capability
    error, and a cancellation. Each reaches the caller as the exact object
    raised.

    The page ran once. Even a capability-shaped
    exception raised by customer code is propagated, not used to replay a page.
    """
    _, conn, backend, is_async = listing_client
    error = error_type("hook failure")
    hook = MagicMock(side_effect=error)
    with pytest.raises(error_type) as raised:
        await _listing_rows(database_feed(response_hook=hook), is_async)
    assert raised.value is error
    hook.assert_called_once()
    assert backend.execute_pages.call_count == 1


def _database_feed_rejects_irrelevant_arguments_before_iteration(listing_client, database_feed, option, value):
    _, conn, backend, is_async = listing_client
    hook = MagicMock()
    if option == "availability_strategy" and (value is None or value is False):
        pager = database_feed(**{option: value}).by_page()
        assert asyncio.run(_next_listing_page(pager, is_async)) == [{"id": "db-1"}, {"id": "db-2"}]
        backend.execute_pages.assert_called_once()
        return
    message = "availability_strategy applies only to item reads" if option == "availability_strategy" else option
    with pytest.raises(TypeError, match=message):
        database_feed(response_hook=hook, **{option: value})
    hook.assert_not_called()
    backend.execute_pages.assert_not_called()


@pytest.mark.parametrize("option", ["session_token", "populate_query_metrics", "availability_strategy"])
@pytest.mark.parametrize("value", [None, False, True, "unused", CrossRegionHedgingStrategy()])
def test_database_feed_rejects_irrelevant_arguments_before_iteration_rust(listing_client, database_feed, option, value):
    """Options that do not apply to database feeds raise TypeError when the feed is
    created, and nothing is sent. ``availability_strategy`` set to None or False
    means it is not set, so the feed works as normal.
    """
    _database_feed_rejects_irrelevant_arguments_before_iteration(listing_client, database_feed, option, value)


@pytest.mark.parametrize("args", [(2,), (2, False)])
def test_list_databases_settings_are_keyword_only_rust(listing_client, args):
    """``list_databases`` takes no positional arguments.

    A positional page size, alone or with a second value, is a ``TypeError``
    rather than being bound to whichever parameter happens to come first. That
    keeps the signature free to change without silently changing what existing
    callers mean.
    """
    client, _, backend, _ = listing_client
    with pytest.raises(TypeError):
        client.list_databases(*args)
    backend.execute_pages.assert_not_called()


@pytest.mark.asyncio
@pytest.mark.parametrize("later_page", [False, True])
@pytest.mark.parametrize("error_type", [PagePreflightError, UnsupportedQueryError])
async def test_database_feed_capability_errors_never_replay_rust(
    listing_client, database_feed, later_page, error_type
):
    """A backend that cannot serve a database page reports it; it does not fall back to legacy.

    The injected capability error reaches the caller unchanged, on the first
    page or a later one. This test does not establish item-query routing rules.

    """
    _, conn, backend, is_async = listing_client
    hooks = []
    pager = database_feed(response_hook=hooks.append).by_page()
    if later_page:
        await _next_listing_page(pager, is_async)
    error = error_type("unsupported database page")
    backend.execute_pages.side_effect = error
    with pytest.raises(error_type) as raised:
        await _next_listing_page(pager, is_async)
    assert raised.value is error
    assert len(hooks) == int(later_page)
    assert backend.execute_pages.call_count == 1 + int(later_page)


@pytest.mark.parametrize("is_query", [False, True], ids=["list", "query"])
@pytest.mark.parametrize(
    "timeout, supported",
    [
        (None, True), (1, True), (3.5, True), (10, True),
        (0.5, False), (0, False), (-1, False), (True, False), (False, False),
        ("10", False), (float("nan"), False), (float("inf"), False),
        (float("-inf"), False), (2**64, False), (2**64 - 1, False),
        pytest.param(10**1000, False, id="overflowing-integer"),
    ],
)
def test_database_feed_gate_only_accepts_representable_timeouts_rust(is_query, timeout, supported):
    """The routing gate only sends a page to Rust when the timeout can be represented.

    Accepted: no timeout at all, and ordinary positive numbers.

    Rejected: sub-second values, zero and negatives, ``True``/``False`` (bools
    are integers in Python and would otherwise pass as 1 and 0), a numeric
    string, ``nan`` and both infinities, and integers at or beyond the 64-bit
    range -- including one far too large for any native integer.

    A timeout the driver cannot express is not a small problem: it could be
    truncated or wrapped into a completely different deadline. The wrapper rejects these values before fetching a page. Checked for both
    listing and querying databases.
    """
    arguments = {
        "options": {"timeout": timeout},
        "kwargs": {"timeout": timeout},
        "is_query_plan": False,
        "resource_type": http_constants.ResourceType.Database,
    }
    if is_query:
        result = is_query_databases_supported(
            query_payload={"query": "SELECT * FROM root r"}, **arguments
        )
    else:
        result = is_list_databases_supported(**arguments)
    assert result is supported


@pytest.mark.parametrize(
    "options, kwargs, supported",
    [
        ({"timeout": 10}, {}, True),
        ({}, {"timeout": 10}, False),
        ({"timeout": 10}, {"timeout": 20}, False),
        ({"timeout": 10}, {"timeout": None}, False),
    ],
)
def test_database_feed_timeout_must_match_the_forwarded_option_rust(options, kwargs, supported):
    """A page only routes to Rust when the timeout in the options is the one being forwarded.

    Routing is allowed when the options carry the timeout and the keyword
    arguments do not contradict it. It is refused when the timeout appears
    only in the keyword arguments, when the two disagree, and when the keyword
    arguments explicitly unset it.

    The gate inspects the options, but the driver is handed the keyword
    arguments. If they can differ, the value checked is not the value used --
    so the honest response is to decline rather than send a request under a
    deadline nobody verified.
    """
    assert is_list_databases_supported(
        options=options, kwargs=kwargs, is_query_plan=False,
        resource_type=http_constants.ResourceType.Database,
    ) is supported


@pytest.mark.parametrize("is_query", [False, True], ids=["list", "query"])
def test_container_feeds_support_page_timeouts_rust(is_query):
    """Container listing and querying accept a page timeout too.

    The same check as for databases, one resource level down, for both listing
    and querying containers. Container feeds are a separate routing gate, so
    without this a timeout could be supported for databases and quietly
    unsupported for containers.
    """
    arguments = {
        "path": "/dbs/db1/colls/",
        "options": {"timeout": 10},
        "kwargs": {"timeout": 10},
        "is_query_plan": False,
        "resource_type": http_constants.ResourceType.Collection,
    }
    if is_query:
        supported = is_query_containers_supported(
            query_payload={"query": "SELECT * FROM root r"}, **arguments
        )
    else:
        supported = is_list_containers_supported(**arguments)
    assert supported is True


async def _database_feed_timeout_resets_per_page_and_replay(listing_client, database_feed, monkeypatch):
    _, _, _, is_async = listing_client
    clock = [100.0]
    monkeypatch.setattr(time, "time", lambda: clock[0])
    monkeypatch.setattr(time, "monotonic", lambda: clock[0])
    iterable = database_feed(timeout=3.5)
    clock[0] += 100  # Constructing the lazy pager does not start its default page budget.
    pager = iterable.by_page()
    assert await _next_listing_page(pager, is_async)
    continuation = pager.continuation_token
    clock[0] += 100  # Application time between pages is not charged to the next page.
    assert await _next_listing_page(pager, is_async)
    clock[0] += 100
    assert await _next_listing_page(iterable.by_page(continuation), is_async)


@pytest.mark.asyncio
async def test_database_feed_timeout_resets_per_page_and_replay_rust(listing_client, database_feed, monkeypatch):
    _, conn, backend, _ = listing_client
    await _database_feed_timeout_resets_per_page_and_replay(listing_client, database_feed, monkeypatch)
    assert backend.execute_pages.call_count == 3
    assert settings_options(backend.prepared)["timeout_seconds"] == 3.5


async def _database_feed_retains_existing_operation_scope_checks(listing_client, database_feed, monkeypatch, fetch_first):
    _, _, _, is_async = listing_client
    clock = [100.0]
    monkeypatch.setattr(time, "time", lambda: clock[0])
    monkeypatch.setattr(time, "monotonic", lambda: clock[0])
    pager = database_feed(
        timeout=3.5, request_options={Constants.TimeoutScope: TimeoutScope.OPERATION}
    ).by_page()
    if fetch_first:
        await _next_listing_page(pager, is_async)
    clock[0] += 4
    with pytest.raises(CosmosClientTimeoutError):
        await _next_listing_page(pager, is_async)


@pytest.mark.asyncio
@pytest.mark.parametrize("fetch_first", [False, True])
async def test_database_feed_retains_existing_operation_scope_checks_rust(listing_client, database_feed, monkeypatch, fetch_first):
    _, conn, backend, _ = listing_client
    await _database_feed_retains_existing_operation_scope_checks(listing_client, database_feed, monkeypatch, fetch_first)
    assert backend.execute_pages.call_count == int(fetch_first)


@pytest.mark.asyncio
async def test_database_feed_empty_pages_do_not_restart_expired_budget_rust(listing_client, database_feed, monkeypatch):
    """An empty page that overruns the budget ends the call instead of quietly paging on.

    The backend returns an empty page with a continuation token, taking 4
    seconds against a 3.5 second budget.

    Empty pages are consumed internally, so the loop would naturally fetch the
    next one. It must check the budget first: a run of slow empty pages would
    otherwise keep a timed-out enumeration going indefinitely, invisible to
    the caller because no rows are being produced.

    Exactly one page is fetched.
    """
    _, conn, backend, is_async = listing_client
    clock = [100.0]
    monkeypatch.setattr(time, "time", lambda: clock[0])
    monkeypatch.setattr(time, "monotonic", lambda: clock[0])
    backend._response = BackendResponse(
        status_code=200,
        headers=CaseInsensitiveDict({"x-ms-continuation": "next-db-page"}),
        body=b'{"Databases":[]}',
    )
    execute = type(backend).execute_pages

    def slow_page(prepared, *, deadline=None):
        clock[0] += 4
        return execute(backend, prepared, deadline=deadline)

    backend.execute_pages.side_effect = slow_page
    with pytest.raises(CosmosClientTimeoutError):
        await _listing_rows(database_feed(timeout=3.5), is_async)
    backend.execute_pages.assert_called_once()


@pytest.mark.asyncio
async def test_database_feed_driver_timeout_propagates_without_replay_rust(listing_client, database_feed, monkeypatch):
    """A timeout raised by the driver reaches the caller and is not retried by the wrapper.

    The driver itself raises ``CosmosClientTimeoutError``. It surfaces as-is,
    the hook is never called since no page was delivered, and the page ran once.

    A timeout means the deadline passed, not that the backend was incapable.
    Retrying by fetching the page again would ignore the deadline the caller set and
    double the work.
    """
    _, conn, backend, is_async = listing_client
    clock = [100.0]
    monkeypatch.setattr(time, "time", lambda: clock[0])
    error = CosmosClientTimeoutError()

    def timed_out(_prepared, *, deadline=None):
        clock[0] += 4
        raise error

    backend.execute_pages.side_effect = timed_out
    hooks = []
    with pytest.raises(CosmosClientTimeoutError):
        await _listing_rows(database_feed(timeout=3.5, response_hook=hooks.append), is_async)
    assert hooks == []
    backend.execute_pages.assert_called_once()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "kwargs",
    [
        {"timeout": 0.5},
        {"connection_timeout": 1},
        {"unknown_option": True},
    ],
)
async def test_database_feed_unsupported_public_options_never_fall_back_rust(
    listing_client, database_feed, kwargs
):
    """Options the Rust database feed cannot honour fail loudly instead of falling back.

    Covers a sub-second timeout, a connection timeout, and an unrecognised
    keyword.

    These database feeds reject unsupported transport options and unknown
    keywords with ``TypeError`` naming the input. The hook is never
    called and neither transport is used.

    Both listing and query reject every one of these options while constructing
    the iterator, before any page can be requested. A sub-second timeout raises
    ``ValueError``; the others raise ``TypeError``.
    """
    _, conn, backend, is_async = listing_client
    hook = MagicMock()
    error = ValueError if "timeout" in kwargs else TypeError
    with pytest.raises(error, match=next(iter(kwargs))):
        database_feed(response_hook=hook, **kwargs)
    hook.assert_not_called()
    backend.execute_pages.assert_not_called()


@pytest.mark.asyncio
@pytest.mark.parametrize("header", ["Accept", "Cache-Control", "USER-AGENT", "x-ms-version"])
async def test_database_feed_passes_on_standard_initial_headers_rust(listing_client, database_feed, header):
    """Standard headers such as ``User-Agent`` or ``x-ms-version`` in
    ``initial_headers`` are passed on with the database listing or query
    request instead of being rejected.
    """
    _, _, backend, is_async = listing_client
    pager = database_feed(initial_headers={header: "custom"}).by_page()
    assert await _next_listing_page(pager, is_async) == [{"id": "db-1"}, {"id": "db-2"}]
    backend.execute_pages.assert_called_once()
    assert wire_headers(backend.prepared)[header.lower()] == "custom"


@pytest.mark.parametrize("value", [None, False, True])
def test_query_databases_rejects_old_positional_query_metrics_rust(value):
    """The old positional call shape is no longer accepted.

    ``query_databases`` once took several positional arguments ending in a
    query-metrics flag. Passing them now raises ``TypeError`` instead of being
    silently reinterpreted under the current signature, which would bind those
    values to entirely different parameters.
    """
    client = object.__new__(CosmosClient)
    with pytest.raises(TypeError):
        client.query_databases("SELECT * FROM root r", None, False, 20, value)


@pytest.mark.parametrize("client_type", [CosmosClient, AsyncCosmosClient])
@pytest.mark.parametrize(
    "args",
    [
        (),
        ("SELECT * FROM root r", []),
        ("SELECT * FROM root r", [], True),
        ("SELECT * FROM root r", [], True, 20),
    ],
)
def test_query_databases_requires_query_and_keyword_only_settings_rust(client_type, args):
    """The query is required, and everything after it must be passed by name.

    No arguments at all fails, and so does any call that passes parameters,
    the cross-partition flag, or a page size positionally after the query.

    Checked on both the sync and async clients so the two signatures cannot
    drift apart. Nothing is dispatched and the hook is never called.
    """
    client = object.__new__(client_type)
    hook = MagicMock()
    with pytest.raises(TypeError):
        client.query_databases(*args, response_hook=hook)
    hook.assert_not_called()


@pytest.mark.asyncio
@pytest.mark.parametrize("query_by_keyword", [False, True])
async def test_query_databases_accepts_positional_or_named_query_with_keyword_settings_rust(listing_client, query_by_keyword):
    """The query may be given positionally or by name, and both build the same request.

    The positive counterpart to the signature tests. Either way the query and
    its parameters are packed into one payload and the page size is translated
    to its wire name.

    The cross-partition flag is absent from the options. Database queries are
    never partitioned, so sending it would be meaningless -- and it is
    rejected outright if a caller passes it.
    """
    client, connection, backend, is_async = listing_client
    query = "SELECT * FROM root r WHERE r.id = @id"
    parameters = [{"name": "@id", "value": "db-1"}]
    options = {"parameters": parameters, "max_item_count": 20}
    if query_by_keyword:
        result = client.query_databases(query=query, **options)
    else:
        result = client.query_databases(query, **options)
    backend.execute_pages.assert_not_called()
    assert await _next_listing_page(result.by_page(), is_async)
    assert backend.prepared.query == query
    assert dict(backend.prepared.parameters[0]) == parameters[0]
    assert backend.prepared.max_item_count == 20
    assert "x-ms-documentdb-query-enablecrosspartition" not in backend.prepared.headers


def _query_databases_rejects_cross_partition_option_before_iteration(listing_client, value, query, source):
    client, conn, backend, _ = listing_client
    hook = MagicMock()
    kwargs = (
        {"enable_cross_partition_query": value}
        if source == "keyword" else {source: {"enableCrossPartitionQuery": value}}
    )
    with pytest.raises(TypeError, match="'enable_cross_partition_query'"):
        client.query_databases(query, response_hook=hook, **kwargs)
    hook.assert_not_called()
    backend.execute_pages.assert_not_called()


@pytest.mark.parametrize("value", [None, False, True])
@pytest.mark.parametrize("query", [None, "SELECT * FROM root r"])
@pytest.mark.parametrize("source", ["keyword", "request_options", "feed_options"])
def test_query_databases_rejects_cross_partition_option_before_iteration_rust(listing_client, value, query, source):
    _query_databases_rejects_cross_partition_option_before_iteration(listing_client, value, query, source)


@pytest.mark.parametrize(
    "adapter",
    [_sync_binding_request_from_page, _async_binding_request_from_page],
)
def test_rust_page_adapter_preserves_zero_max_item_count_rust(adapter):
    """Typed paging fields are authoritative, including an explicit zero."""
    prepared = PreparedPageRequest(
        op=OP_READ_ALL_ITEMS,
        container_link="dbs/db/colls/c",
        continuation="typed-continuation",
        max_item_count=0,
        headers={
            "x-ms-continuation": "stale-header",
            "x-ms-max-item-count": "99",
        },
    )

    request = adapter(prepared)

    assert wire_headers(request)["x-ms-continuation"] == "typed-continuation"
    assert wire_headers(request)["x-ms-max-item-count"] == "0"


def test_rust_feed_prep_has_one_paging_authority_rust():
    """Typed options win; raw-header-only paging is promoted rather than lost.

    Standard headers such as ``Accept``, ``User-Agent`` and ``Authorization``
    are passed on.
    """
    prepared = build_list_databases_page(
        options={
            "continuation": "typed-continuation",
            "maxItemCount": 0,
        },
        req_headers={
            "Accept": "application/json",
            "AUTHORIZATION": "legacy-signature",
            "Cache-Control": "no-cache",
            "User-Agent": "legacy-agent",
            "X-MS-DATE": "legacy-date",
            "x-ms-version": "legacy-version",
            "X-MS-CONTINUATION": "generated-continuation",
            "x-ms-max-item-count": "0",
            "x-ms-documentdb-isquery": "true",
            "x-customer-header": "preserved",
        },
    )

    assert wire_headers(prepared) == {
        "accept": "application/json",
        "authorization": "legacy-signature",
        "cache-control": "no-cache",
        "user-agent": "legacy-agent",
        "x-ms-date": "legacy-date",
        "x-ms-version": "legacy-version",
        "x-ms-documentdb-isquery": "true",
        "x-customer-header": "preserved",
    }
    assert prepared.continuation == "typed-continuation"
    assert prepared.max_item_count == 0
    prepared = build_list_databases_page(
        options={},
        req_headers={
            "x-ms-continuation": "customer-continuation",
            "x-ms-max-item-count": "7",
        },
    )
    assert prepared.continuation == "customer-continuation"
    assert prepared.max_item_count == 7
    assert wire_headers(prepared) == {}


@pytest.mark.parametrize("count", ["", "not-an-integer", "2.5"])
def test_rust_feed_rejects_invalid_raw_page_size_rust(count):
    """A page size supplied as a raw header must be a whole number.

    Callers can set paging headers directly. An empty string, a word, and
    ``"2.5"`` are each rejected with a message naming the header.

    The value becomes a native integer, so a non-integer would otherwise fail
    somewhere deep in the driver with no hint of which header caused it.
    """
    with pytest.raises(ValueError, match="x-ms-max-item-count must be an integer"):
        build_list_databases_page(
            options={"initialHeaders": {"X-MS-MAX-ITEM-COUNT": count}}, req_headers={},
        )


@pytest.mark.parametrize("typed", [False, True])
def test_rust_feed_header_and_paging_precedence_is_case_insensitive_rust(typed):
    """Header names match regardless of case, and typed settings outrank raw headers.

    The caller supplies upper-case headers over lower-case defaults. Matching
    is case-insensitive, so the caller's value wins each time rather than both
    surviving as two spellings of one header.

    Paging headers are consumed rather than forwarded: continuation and page
    size become typed fields and disappear from the wire headers. When typed
    values are also given they take precedence -- including ``maxItemCount=0``,
    which a truthiness check would wrongly discard in favour of the header.

    The typed throughput bucket likewise beats the raw header. Options that
    belong to other resource kinds, such as a container id or an item session
    token, are ignored here, while a genuine raw session token and activity id
    pass through.

    Neither the caller's options nor the defaults dict is modified, so a
    caller reusing either across calls is safe.
    """
    options = {
        "initialHeaders": {
            "X-MS-CONTINUATION": "caller-token", "X-MS-MAX-ITEM-COUNT": "7",
            "X-APP": "caller", "X-MS-COSMOS-THROUGHPUT-BUCKET": "2",
            "X-MS-ACTIVITY-ID": "caller-activity", "X-MS-SESSION-TOKEN": "raw-session",
        },
        "throughputBucket": 3,
        "containerRID": "not-a-database-header",
        "sessionToken": "not-a-master-resource-token",
    }
    if typed:
        options.update(maxItemCount=0, continuation="typed-token")
    defaults = {
        "x-ms-continuation": "default-token", "x-ms-max-item-count": "3",
        "x-app": "default", "x-app-default": "retained",
    }
    prepared = build_list_databases_page(options=options, req_headers=defaults)
    assert prepared.max_item_count == (0 if typed else 7)
    assert prepared.continuation == ("typed-token" if typed else "caller-token")
    assert wire_headers(prepared) == {
        "x-app": "caller", "x-ms-cosmos-throughput-bucket": "3",
        "x-ms-activity-id": "caller-activity", "x-ms-session-token": "raw-session",
        "x-app-default": "retained",
    }
    assert defaults["x-app"] == "default"
    assert options["initialHeaders"]["X-MS-MAX-ITEM-COUNT"] == "7"


@pytest.mark.parametrize(
    ("options", "is_query_plan"),
    [
        ({}, True),
        ({"changeFeedState": object()}, False),
    ],
)
def test_list_databases_gate_rejects_non_read_feed_shapes_rust(options, is_query_plan):
    """The gate refuses shapes the Rust database page does not serve yet.

    A query-plan request and a change-feed read both reach this code but are not
    plain "list the databases" calls, so Rust dispatch rejects them.
    """
    assert not is_list_databases_supported(
        options=options,
        kwargs={},
        is_query_plan=is_query_plan,
        resource_type=http_constants.ResourceType.Database,
    )


# ---------------------------------------------------------------------------
# list_databases
#
# The customer call is ``client.list_databases()`` -- "tell me every database in
# this account". It is worth its own group of tests because it is the first
# operation that pages *and* is scoped to the whole account rather than to one
# container, so parts of the request that every other paged call fills in are
# empty here.
#
# The call crosses three layers. Python decides whether the request shape can go
# to Rust and builds the request; the binding (our .rs files) carries it across;
# the Rust driver, which we do not own, sends it and returns the reply. Any of
# the three could change what the customer sees, so the tests below pin down the
# handoffs rather than the internals of any one layer.
#
# What this group checks, in order:
#   * the gate says no to shapes Rust does not serve yet
#   * the request is built correctly -- empty container link, no partition key,
#     page size and continuation as typed fields, customer headers kept
#   * headers Python generated are not sent again as custom driver headers
#   * an unsupported option raises instead of switching to the old path
#   * an error from the service is raised once, not retried on the old path
#   * paging works across two pages, with the token making the round trip
#
# Every check is written twice, once for the sync client and once for async,
# because a customer can use either and they must behave the same.
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("fail_on_page", [1, 2])
def test_sync_list_databases_capability_error_does_not_repeat_pages_rust(fail_on_page):
    """Propagate page errors without restarting at the first page."""
    class FailingBackend(_SequencedSyncBackend):

        def execute_pages(self, prepared, *, deadline=None):
            if len(self.prepared) + 1 == fail_on_page:
                self.prepared.append(prepared)
                raise PagePreflightError("unsupported database page")
            yield from super().execute_pages(prepared)

    conn = ClientLastResponseHeaders()
    context = CosmosClientContext(FailingBackend(), response_state=conn)
    client = object.__new__(CosmosClient)
    client._response_state = conn
    client._adapter = context.adapter
    client._client_context = context
    items = iter(client.list_databases(max_item_count=1))
    if fail_on_page == 2:
        assert next(items) == {"id": "db-1"}
    with pytest.raises(PagePreflightError, match="unsupported database page"):
        next(items)
    assert len(context.adapter.prepared) == fail_on_page
    if fail_on_page == 2:
        assert context.adapter.prepared[-1].continuation == "next-db-page"


@pytest.mark.parametrize("fail_on_page", [1, 2])
def test_async_list_databases_capability_error_does_not_repeat_pages_rust(fail_on_page):
    """Propagate async page errors without restarting at the first page."""
    class FailingBackend(_SequencedAsyncBackend):

        async def execute_pages(self, prepared, *, deadline=None):
            if len(self.prepared) + 1 == fail_on_page:
                self.prepared.append(prepared)
                raise PagePreflightError("unsupported database page")
            async for page in super().execute_pages(prepared):
                yield page

    async def run():
        conn = ClientLastResponseHeaders()
        context = CosmosClientContext(FailingBackend(), response_state=conn)
        client = object.__new__(AsyncCosmosClient)
        client._response_state = conn
        client._adapter = context.adapter
        client._client_context = context
        items = client.list_databases(max_item_count=1).__aiter__()
        if fail_on_page == 2:
            assert await items.__anext__() == {"id": "db-1"}
        with pytest.raises(PagePreflightError, match="unsupported database page"):
            await items.__anext__()
        assert len(context.adapter.prepared) == fail_on_page
        if fail_on_page == 2:
            assert context.adapter.prepared[-1].continuation == "next-db-page"

    asyncio.run(run())


def test_sync_read_databases_keeps_python_paging_and_rust_fetches_each_page_rust():
    """Looping over two pages of databases works, and the page token is carried over.

    An account with more databases than one page holds is returned in pieces.
    Python still owns the loop the customer writes; Rust just fetches one page
    each time it is asked. This checks the customer sees both databases in
    order, that the second request carried the token the first page returned,
    and that the requested page size was applied to both.
    """
    conn = ClientLastResponseHeaders()
    backend = _SequencedSyncBackend()
    context = CosmosClientContext(backend, response_state=conn)

    client = CosmosClient.__new__(CosmosClient)
    client._client_context = context
    assert list(client.list_databases(max_item_count=1)) == [
        {"id": "db-1"},
        {"id": "db-2"},
    ]
    assert [request.continuation for request in backend.prepared] == [
        None,
        "next-db-page",
    ]
    assert all(request.max_item_count == 1 for request in backend.prepared)


def test_async_read_databases_keeps_python_paging_and_rust_fetches_each_page_rust():
    """Same as the sync paging test above, on the async client."""
    async def _run() -> None:
        conn = ClientLastResponseHeaders()
        backend = _SequencedAsyncBackend()
        context = CosmosClientContext(backend, response_state=conn)


        client = AsyncCosmosClient.__new__(AsyncCosmosClient)
        client._client_context = context
        results = [item async for item in client.list_databases(max_item_count=1)]

        assert results == [{"id": "db-1"}, {"id": "db-2"}]
        assert [request.continuation for request in backend.prepared] == [
            None,
            "next-db-page",
        ]
        assert all(request.max_item_count == 1 for request in backend.prepared)

    asyncio.run(_run())


def test_sync_driver_unsupported_query_never_replays_rust():
    """Query planning is execution, not a static preflight capability check."""

    class _UnsupportedBackend(CosmosAdapter):
        def execute(self, prepared, *, deadline=None):
            raise AssertionError("single-response execution is not expected")

        def execute_pages(self, prepared, *, deadline=None):
            del prepared
            raise UnsupportedQueryError("unsupported query plan")
            yield  # pragma: no cover

    prepared = PreparedPageRequest(
        op=OP_QUERY_ITEMS,
        container_link="dbs/db/colls/c",
        query="SELECT VALUE COUNT(1) FROM c",
    )

    with pytest.raises(UnsupportedQueryError, match="unsupported query plan"):
        _UnsupportedBackend().run_page_operation(
            build_request=lambda: prepared,
            routing=OperationRouting(OP_QUERY_ITEMS),
            process_response=lambda _page: "rust",
        )


def test_async_driver_unsupported_query_never_replays_rust():
    """Async execution failures cannot switch transports."""

    class _UnsupportedBackend(AsyncCosmosAdapter):
        async def execute(self, prepared, *, deadline=None):
            raise AssertionError("single-response execution is not expected")

        async def execute_pages(self, prepared, *, deadline=None):
            del prepared
            raise UnsupportedQueryError("unsupported query plan")
            yield  # pragma: no cover

    async def _run():
        prepared = PreparedPageRequest(
            op=OP_QUERY_ITEMS,
            container_link="dbs/db/colls/c",
            query="SELECT * FROM c ORDER BY c.ts",
        )

        def _prepare_request():
            return prepared

        with pytest.raises(
            UnsupportedQueryError, match="unsupported query plan"
        ):
            await _UnsupportedBackend().run_page_operation(
                build_request=_prepare_request,
                routing=OperationRouting(OP_QUERY_ITEMS),
                process_response=lambda _page: "rust",
            )

    asyncio.run(_run())


def test_sync_unrelated_not_implemented_error_is_not_replayed_rust():
    """Unexpected backend errors propagate instead of triggering a second request."""
    class _BrokenBackend(CosmosAdapter):
        def execute(self, prepared, *, deadline=None):
            raise AssertionError("single-response execution is not expected")

        def execute_pages(self, prepared, *, deadline=None):
            del prepared
            raise NotImplementedError("unexpected parser failure")
            yield  # pragma: no cover

    prepared = PreparedPageRequest(
        op=OP_QUERY_ITEMS,
        container_link="dbs/db/colls/c",
        query="SELECT * FROM c",
    )

    with pytest.raises(NotImplementedError, match="unexpected parser failure"):
        _BrokenBackend().run_page_operation(
            build_request=lambda: prepared,
            routing=OperationRouting(OP_QUERY_ITEMS, True),
            process_response=lambda _page: "rust",
        )


def test_async_unrelated_not_implemented_error_is_not_replayed_rust():
    """Async unexpected backend errors also propagate without fallback."""
    class _BrokenBackend(AsyncCosmosAdapter):
        async def execute(self, prepared, *, deadline=None):
            raise AssertionError("single-response execution is not expected")

        async def execute_pages(self, prepared, *, deadline=None):
            del prepared
            raise NotImplementedError("unexpected async parser failure")
            yield  # pragma: no cover

    async def _run():
        prepared = PreparedPageRequest(
            op=OP_QUERY_ITEMS,
            container_link="dbs/db/colls/c",
            query="SELECT * FROM c",
        )
        def _prepare_request():
            return prepared

        with pytest.raises(NotImplementedError, match="unexpected async parser failure"):
            await _BrokenBackend().run_page_operation(
                build_request=_prepare_request,
                routing=OperationRouting(OP_QUERY_ITEMS, True),
                process_response=lambda _page: "rust",
            )


    asyncio.run(_run())


def test_sync_empty_page_iterator_is_not_replayed_rust():
    """A missing Rust page raises one public error and does not repeat the call."""
    class _EmptyBackend(CosmosAdapter):
        def execute(self, prepared, *, deadline=None):
            raise AssertionError("single-response execution is not expected")

        def execute_pages(self, prepared, *, deadline=None):
            del prepared
            return iter(())

    with pytest.raises(BindingProtocolError, match="returned no page"):
        _EmptyBackend().run_page_operation(
            build_request=lambda: PreparedPageRequest(
                op=OP_QUERY_ITEMS, container_link="dbs/db/colls/c"
            ),
            routing=OperationRouting(OP_QUERY_ITEMS, True),
            process_response=lambda _page: "rust",
        )


def test_async_empty_page_iterator_is_not_replayed_rust():
    """A missing async Rust page raises one public error and is not repeated."""
    class _EmptyBackend(AsyncCosmosAdapter):
        async def execute(self, prepared, *, deadline=None):
            raise AssertionError("single-response execution is not expected")

        async def execute_pages(self, prepared, *, deadline=None):
            del prepared
            if False:
                yield BackendPage(status_code=200)

    async def _run():
        def _prepare_request():
            return PreparedPageRequest(op=OP_QUERY_ITEMS, container_link="dbs/db/colls/c")

        with pytest.raises(BindingProtocolError, match="returned no page"):
            await _EmptyBackend().run_page_operation(
                build_request=_prepare_request,
                routing=OperationRouting(OP_QUERY_ITEMS, True),
                process_response=lambda _page: "rust",
            )

    asyncio.run(_run())


# Database-query routing preserves query text, options, pages, and continuations.


@pytest.mark.parametrize(
    ("query_payload", "options", "is_query_plan", "resource_type"),
    [
        (None, {}, False, http_constants.ResourceType.Database),
        ({"query": "SELECT * FROM root r"}, {}, True, http_constants.ResourceType.Database),
        ({"query": "SELECT * FROM root r"}, {}, False, http_constants.ResourceType.Document),
        (
            {"query": "SELECT * FROM root r"},
            {"changeFeedState": object()},
            False,
            http_constants.ResourceType.Database,
        ),
        (
            {"query": "SELECT * FROM root r"},
            {Constants.Kwargs.AVAILABILITY_STRATEGY: False},
            False,
            http_constants.ResourceType.Database,
        ),
        (
            "SELECT * FROM root r",
            {},
            False,
            http_constants.ResourceType.Database,
        ),
    ],
)
def test_query_databases_gate_rejects_shapes_rust_cannot_serve_rust(
    query_payload, options, is_query_plan, resource_type
):
    """Unsupported database-query shapes use Python."""
    assert not is_query_databases_supported(
        query_payload=query_payload,
        options=options,
        kwargs={},
        is_query_plan=is_query_plan,
        resource_type=resource_type,
    )


def test_query_databases_gate_accepts_a_plain_account_query_rust():
    """A supported parameterized database query uses Rust."""
    assert is_query_databases_supported(
        query_payload={
            "query": "SELECT * FROM root r WHERE r.id = @id",
            "parameters": [{"name": "@id", "value": "db-1"}],
        },
        options={"maxItemCount": 10},
        kwargs={},
        is_query_plan=False,
        resource_type=http_constants.ResourceType.Database,
    )


def test_query_databases_binding_request_carries_the_query_body_rust():
    """The Rust request contains the complete database query body."""
    binding_request = _sync_binding_request_from_page(
        PreparedPageRequest(
            op=OP_QUERY_DATABASES,
            container_link="",
            query="SELECT * FROM root r WHERE r.id = @id",
            parameters=({"name": "@id", "value": "db-1"},),
            max_item_count=2,
            continuation="token",
            headers={},
        )
    )

    assert binding_request.op == OP_QUERY_DATABASES
    assert binding_request.container_link == ""
    assert json.loads(binding_request.body_bytes) == {
        "query": "SELECT * FROM root r WHERE r.id = @id",
        "parameters": [{"name": "@id", "value": "db-1"}],
    }
    assert wire_headers(binding_request)["x-ms-max-item-count"] == "2"
    assert wire_headers(binding_request)["x-ms-continuation"] == "token"
