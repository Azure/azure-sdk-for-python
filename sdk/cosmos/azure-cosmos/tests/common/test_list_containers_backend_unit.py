"""Unit tests for listing the containers in a database (no network).

Listing is a feed: the service returns one page at a time, with a continuation token
for fetching the next page. These tests check that:

* building the pager sends no request; work starts only when the caller iterates;
* a continuation token resumes exactly where the previous page stopped, even on a
  new pager;
* an empty page is still a successful page, and the feed keeps going after it;
* the timeout applies to fetching one page, not to the whole walk.

Every test runs on four setups: the sync and async clients, each on the current and
old request paths. All responses are faked.
"""
from common.typed_requests import wire_headers, settings_options, settings_from_options
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.

import asyncio
from common.async_test_helpers import run_async
import inspect
import json
import time
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from azure.core.utils import CaseInsensitiveDict

from azure.cosmos import exceptions
from azure.cosmos.database import DatabaseProxy
from azure.cosmos.aio._database import DatabaseProxy as AsyncDatabaseProxy
from azure.cosmos._backend.contracts import BackendPage
from azure.cosmos._backend.errors import PagePreflightError
from azure.cosmos._backend.operations import OP_LIST_CONTAINERS
from azure.cosmos._query_rust_routing import can_use_rust_query_containers
from azure.cosmos.http_constants import ResourceType
from .container_feed_stubs import (
    _FakePagedBackend, _AsyncFakePagedBackend,
    _new_sync_connection, _new_async_connection,
)


def _page(ids, continuation=None, status=200):
    """Build one fake feed page holding the named containers.

    The containers are under the `DocumentCollections` key, which is where a
    container feed puts them. The activity id is set from the container names, so a
    test can tell pages apart in the headers a hook receives.
    """
    headers = CaseInsensitiveDict({"x-ms-request-charge": "2", "x-ms-activity-id": ",".join(ids) or "empty"})
    if continuation:
        headers["x-ms-continuation"] = continuation
    return BackendPage(
        status_code=status, continuation=continuation, headers=headers,
        body=json.dumps({"DocumentCollections": [{"id": value} for value in ids]}).encode(),
    )


@pytest.fixture(params=["sync-current", "async-current", "sync-old", "async-old"])
def listing_case(request):
    """Build a container listing for one of the four setups (sync or async client,
    current or old request path).

    By default the feed has two pages: one container with a continuation token, then
    one more container without a token. Tests can replace either page, for example
    with an empty page or an error page, or set `failure` so the next fetch raises.

    Every request is recorded, so tests can check that building a pager sends
    nothing and that a failure is not retried. On the current request path, the
    fixture also checks at the end that the old transport was never called.
    """
    is_async = request.param.startswith("async")
    current_request_path = request.param.endswith("current")
    conn = _new_async_connection() if is_async else _new_sync_connection()
    case = SimpleNamespace(
        connection=conn, is_async=is_async, current_request_path=current_request_path, requests=[], failure=None,
        responses={"": _page(["c1"], "next"), "next": _page(["c2"])},
    )

    def response(token, prepared):
        case.requests.append(prepared)
        if case.failure is not None:
            raise case.failure
        return case.responses[token or ""]

    class Sender(_FakePagedBackend):
        name = "rust"

        def execute_pages(self, prepared, *, deadline=None):
            yield response(prepared.continuation, prepared)

    class AsyncSender(_AsyncFakePagedBackend):
        name = "rust"

        async def execute_pages(self, prepared, *, deadline=None):
            yield response(prepared.continuation, prepared)

    if current_request_path:
        conn._backend = AsyncSender(b"") if is_async else Sender(b"")

    def old_get(_path, _request, headers, **kwargs):
        page = response(headers.get("x-ms-continuation"), dict(headers))
        if page.status_code >= 400:
            raise exceptions.CosmosHttpResponseError(status_code=page.status_code, headers=page.headers)
        return json.loads(page.body), page.headers.copy()

    case.old_get = (AsyncMock if is_async else MagicMock)(side_effect=old_get)
    conn._CosmosClientConnection__Get = case.old_get
    case.database = (AsyncDatabaseProxy if is_async else DatabaseProxy)(conn, "db1")
    yield case
    if case.current_request_path:
        case.old_get.assert_not_called()


def _run(case, sync_call, async_call):
    """Run whichever of the two versions matches the client under test."""
    return run_async(async_call()) if case.is_async else sync_call()


def _drain(case, pager):
    """Walk the whole feed to the end and return every container it yielded."""
    async def collect():
        return [item async for item in pager]
    return _run(case, lambda: list(pager), collect)


def test_lazy_pages_and_continuation_resume_rust(listing_case):
    """No request is sent until the caller iterates, each page is one request, and a
    continuation token resumes on a new pager.

    Creating the pager sends nothing and runs no hook, and on the async client the
    pager is not something to await. Taking the first page sends one request and
    returns a token. A new pager given that token starts at the second container
    instead of starting over, so two requests are sent in total.

    On the current request path, each request is a container listing for this
    database, carries the caller's page size, and the second request carries the
    token.
    """
    case = listing_case
    hooks = []
    pager = case.database.list_containers(
        max_item_count=1, response_hook=lambda headers, results: hooks.append((headers, results))
    )
    assert not inspect.isawaitable(pager)
    assert case.requests == [] and hooks == []

    def sync_call():
        pages = pager.by_page()
        first = list(next(pages))
        assert len(case.requests) == 1 and len(hooks) == 1
        assert pages.continuation_token == "next"
        resumed = case.database.list_containers(max_item_count=1).by_page(
            continuation_token=pages.continuation_token
        )
        return first, [item for page in resumed for item in page]

    async def async_call():
        pages = pager.by_page()
        first = [item async for item in await pages.__anext__()]
        assert len(case.requests) == 1 and len(hooks) == 1
        assert pages.continuation_token == "next"
        resumed = case.database.list_containers(max_item_count=1).by_page(
            continuation_token=pages.continuation_token
        )
        rest = [item async for page in resumed async for item in page]
        return first, rest

    first, rest = _run(case, sync_call, async_call)
    assert hooks[0][1] is pager
    assert hooks[0][0]["x-ms-activity-id"] == "c1"
    assert first == [{"id": "c1"}] and rest == [{"id": "c2"}]
    assert len(case.requests) == 2
    if case.current_request_path:
        assert all(prepared.op == OP_LIST_CONTAINERS for prepared in case.requests)
        assert all(prepared.container_link == "dbs/db1" for prepared in case.requests)
        assert all(prepared.max_item_count == 1 for prepared in case.requests)
        assert case.requests[1].continuation == "next"


@pytest.mark.parametrize("empty_first", [False, True])
def test_falsey_hook_receives_each_page_as_an_isolated_snapshot_rust(listing_case, empty_first):
    """The response hook runs once per page with that page's own headers, and its
    changes do not reach the client.

    The hook reports itself as false when tested as a boolean, and still runs. It
    runs twice, once for each page and never before iteration starts. Each call gets
    the headers of its own page (checked through the activity id), and header
    lookups ignore case. The hook writes to the headers it receives, and the
    client's last response headers do not change.

    The case with an empty first page shows that an empty page still runs the hook.
    """
    case = listing_case
    if empty_first:
        case.responses[""] = _page([], "next")
    snapshots = []

    class Hook:
        def __bool__(self):
            return False

        def __call__(self, headers, results_iterator):
            assert results_iterator is pager
            assert len(case.requests) == len(snapshots) + 1
            assert headers is not case.connection.last_response_headers
            assert headers.get("X-MS-ACTIVITY-ID") == headers["x-ms-activity-id"]
            assert headers["X-Ms-Request-Charge"] == headers["x-ms-request-charge"]
            assert "X-MS-ACTIVITY-ID" in headers
            snapshots.append(headers)
            headers["x-hook-mutation"] = "local"

    pager = case.database.list_containers(response_hook=Hook())
    assert snapshots == []
    items = _drain(case, pager)
    assert [item["id"] for item in items] == (["c2"] if empty_first else ["c1", "c2"])
    assert len(snapshots) == 2
    assert snapshots[0]["x-ms-activity-id"] == ("empty" if empty_first else "c1")
    assert snapshots[1]["x-ms-activity-id"] == "c2"
    assert "x-hook-mutation" not in case.connection.last_response_headers


def test_empty_database_still_reports_its_successful_page_rust(listing_case):
    """A database with no containers returns nothing, but the hook still runs once for
    the successful page.

    This lets a customer who tracks request charges see the request that was made,
    even though it returned no containers.
    """
    case = listing_case
    case.responses[""] = _page([])
    hook = MagicMock()
    pager = case.database.list_containers(response_hook=hook)
    assert _drain(case, pager) == []
    hook.assert_called_once()
    assert hook.call_args.args[1] is pager


def test_hook_keeps_each_listings_iterator_and_can_retain_it_rust(listing_case):
    """A hook shared by two listings receives each listing's own iterator, and that
    iterator still works after the hook returns.
    """
    case = listing_case
    observed = []

    def hook(headers, results_iterator):
        observed.append((headers["x-ms-activity-id"], results_iterator))

    first = case.database.list_containers(response_hook=hook)
    second = case.database.list_containers(response_hook=hook)
    assert observed == [] and case.requests == []

    async def advance_first():
        return await first.__anext__()

    assert _run(case, lambda: next(first), advance_first) == {"id": "c1"}
    assert observed == [("c1", first)]
    assert _drain(case, observed[0][1]) == [{"id": "c2"}]
    assert _drain(case, second) == [{"id": "c1"}, {"id": "c2"}]
    assert observed == [("c1", first), ("c2", first), ("c1", second), ("c2", second)]


@pytest.mark.parametrize("option", ["session_token", "populate_query_metrics", "availability_strategy"])
@pytest.mark.parametrize("value", [None, False, True])
def test_obsolete_options_fail_before_paging_rust(listing_case, option, value):
    """Retired options are rejected when the pager is built, not on the first fetch.

    `session_token`, `populate_query_metrics` and `availability_strategy` each raise
    TypeError naming the option, whatever the value, and nothing is sent. Failing
    early means the error points at the call that caused it.
    """
    case = listing_case
    with pytest.raises(TypeError, match=option):
        case.database.list_containers(**{option: value})
    assert case.requests == []


@pytest.mark.parametrize("args", [(1,), (1, False)])
def test_options_are_keyword_only_rust(listing_case, args):
    """Listing takes no positional arguments; every option must be passed by name.

    One and two positional values both raise TypeError, and nothing is sent.
    """
    with pytest.raises(TypeError):
        listing_case.database.list_containers(*args)
    assert listing_case.requests == []




@pytest.mark.parametrize("timeout", [None, 1, 1.5, 10])
def test_supported_timeout_and_application_headers_rust(listing_case, timeout):
    """A supported timeout and the customer's own header reach every page request.

    On the current request path, both page requests carry the header. With no
    timeout, no page timeout is set. With a timeout, each page gets a remaining time
    that is more than zero and no larger than the timeout the customer gave.
    """
    case = listing_case
    pager = case.database.list_containers(
        timeout=timeout, initial_headers={"x-company-trace": "listing"}
    )
    assert len(_drain(case, pager)) == 2
    if case.current_request_path:
        for prepared in case.requests:
            assert wire_headers(prepared)["x-company-trace"] == "listing"
            page_timeout = settings_options(prepared).get("timeout_seconds")
            if timeout is None:
                assert page_timeout is None
            else:
                assert 0 < page_timeout <= timeout


@pytest.mark.parametrize("kwargs", [
    {"initial_headers": {"User-Agent": "override"}},
    {"initial_headers": {"x-ms-version": "override"}},
    {"connection_timeout": 10}, {"unknown_option": None},
])
def test_unsupported_options_send_no_request_rust(listing_case, kwargs):
    """Options that the current request path does not support raise TypeError without
    sending a request.

    Building the pager sends nothing. The error is raised when iteration starts,
    still without a request, and the hook does not run. The fixture also checks that
    the old transport was not used instead. This test runs only on the current
    request path.
    """
    case = listing_case
    if not case.current_request_path:
        pytest.skip("Rust-specific option rejection")
    hook = MagicMock()
    pager = case.database.list_containers(response_hook=hook, **kwargs)
    assert case.requests == []
    with pytest.raises(TypeError, match="list_containers"):
        _drain(case, pager)
    assert case.requests == []
    hook.assert_not_called()


@pytest.mark.parametrize("operation", ["list_containers", "query_containers"])
@pytest.mark.parametrize("name,value", [
    ("max_itm_count", 10),
    ("unknown_option", None),
    ("connection_timeout", None),
    ("retry_total", 0),
])
def test_rejected_container_feed_keywords_are_named_before_any_request_rust(
    listing_case, operation, name, value,
):
    """Unknown and unsupported keywords raise TypeError naming the keyword before any
    request is sent.

    Both listing and querying containers are covered. This test runs only on the
    current request path.
    """
    case = listing_case
    if not case.current_request_path:
        pytest.skip("Rust-specific option rejection")
    kwargs = {name: value, "logging_enable": True}
    if operation == "query_containers":
        kwargs["query"] = "SELECT * FROM c"
    pager = getattr(case.database, operation)(**kwargs)
    with pytest.raises(TypeError, match=name):
        _drain(case, pager)
    assert case.requests == []
    case.old_get.assert_not_called()


@pytest.mark.parametrize("error", [
    ValueError("hook failed"), PagePreflightError("hook failed"),
    exceptions.CosmosResourceNotFoundError(status_code=404),
    exceptions.CosmosHttpResponseError(status_code=429),
    exceptions.CosmosHttpResponseError(status_code=500),
])
def test_hook_failure_does_not_fetch_again_or_fall_back_rust(listing_case, error):
    """An error raised by the customer's hook stops the walk without fetching the page
    again.

    Five errors are raised from the hook, including a preflight error and errors
    that look like service responses (not found, throttled, server error). The SDK
    must not treat any of them as its own error to retry. The same exception object
    reaches the caller after one request, and the hook runs once. Fetching again
    would charge the customer twice for a page they already received.
    """
    case = listing_case
    hook = MagicMock(side_effect=error)
    with pytest.raises(type(error)) as raised:
        _drain(case, case.database.list_containers(response_hook=hook))
    assert raised.value is error
    assert len(case.requests) == 1
    hook.assert_called_once()


@pytest.mark.parametrize("status", [403, 404, 429, 500])
def test_error_page_does_not_invoke_success_hook_rust(listing_case, status):
    """A failed page keeps its status code and does not run the response hook.

    Four status codes are covered. Each reaches the caller with its status code, and
    the hook does not run because no page succeeded. A 429 (throttled) response may
    be retried, so it may send more than one request; the others send exactly one.
    """
    case = listing_case
    case.responses[""] = _page([], status=status)
    hook = MagicMock()
    with pytest.raises(exceptions.CosmosHttpResponseError) as raised:
        _drain(case, case.database.list_containers(response_hook=hook))
    assert raised.value.status_code == status
    hook.assert_not_called()
    assert len(case.requests) >= 1
    if status != 429:
        assert len(case.requests) == 1


@pytest.mark.parametrize("error", [
    PagePreflightError("unsupported page"), ValueError("send failure"), asyncio.CancelledError(),
])
def test_sender_failures_are_not_retried_rust(listing_case, error):
    """An error from the request sender, including cancellation, ends the walk after
    one request.

    A preflight error, an ordinary error and cancellation each reach the caller as
    the same exception object. A preflight error must not cause the feed to restart
    on another request path, which would charge for the same page twice.
    Cancellation must pass through unchanged so the caller's request to stop is
    honored. This test runs only on the current request path.
    """
    case = listing_case
    if not case.current_request_path:
        pytest.skip("Rust-specific binding failure")
    case.failure = error
    with pytest.raises(type(error)) as raised:
        _drain(case, case.database.list_containers())
    assert raised.value is error
    assert len(case.requests) == 1


def test_timeout_restarts_between_public_page_fetches_rust(listing_case, monkeypatch):
    """The timeout covers fetching one page, not the whole walk.

    The clock moves forward ten seconds before the first page and ten more before
    the second, far past the one-second timeout, and both pages still arrive.
    Customers often take time between pages, so the timeout limits how long each
    page fetch may take.
    """
    case = listing_case
    clock = [100.0]
    monkeypatch.setattr(time, "monotonic", lambda: clock[0])
    pager = case.database.list_containers(timeout=1).by_page()
    clock[0] += 10

    def sync_call():
        first = list(next(pager))
        clock[0] += 10
        second = list(next(pager))
        return first + second

    async def async_call():
        first = [item async for item in await pager.__anext__()]
        clock[0] += 10
        second = [item async for item in await pager.__anext__()]
        return first + second

    assert len(_run(case, sync_call, async_call)) == 2


def test_empty_service_page_does_not_reset_current_page_budget_rust(listing_case, monkeypatch):
    """Time spent skipping empty pages counts against the page the caller is waiting
    for.

    When the service returns an empty page with a continuation token, the SDK
    fetches again on its own. That extra fetch must not restart the timeout. Here
    the hook moves the clock forward two seconds against a one-second timeout, and
    the walk raises a timeout error after one request. Otherwise a run of empty
    pages could keep the caller waiting much longer than the timeout. This test runs
    only on the current request path.
    """
    case = listing_case
    if not case.current_request_path:
        pytest.skip("Legacy transport timeout checks are bypassed by the fake HTTP response")
    clock = [100.0]
    monkeypatch.setattr(time, "monotonic", lambda: clock[0])
    case.responses[""] = _page([], "next")

    def hook(headers, results_iterator):
        clock[0] += 2

    with pytest.raises(exceptions.CosmosClientTimeoutError):
        _drain(case, case.database.list_containers(timeout=1, response_hook=hook))
    assert len(case.requests) == 1


def test_query_container_timeout_policy_matches_listing_rust():
    """A container query with a normal timeout can run on the current request path,
    just like a container listing.

    The two feeds are built by separate code, so this checks that a timeout does not
    make a query take a different request path than a listing.
    """
    assert can_use_rust_query_containers(
        path="/dbs/db1/colls/", query_payload={"query": "SELECT * FROM c"},
        options={"timeout": 10}, kwargs={"timeout": 10},
        is_query_plan=False, resource_type=ResourceType.Collection,
    )
