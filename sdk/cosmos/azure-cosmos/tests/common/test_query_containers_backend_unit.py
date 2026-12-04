"""Unit tests for querying the containers in a database (no network).

Querying containers uses the same paging code as listing them, plus a query, and
these tests reuse the listing tests' setup. They check that:

* a query written as plain text, as a dictionary, or as text with separate
  parameters sends the same request;
* the SDK does not change the customer's query or parameters;
* most invalid queries and options are rejected when the pager is built, before
  any request is sent;
* paging, timeouts, and the response hook behave the same as for listing.

Every test runs on four setups: the sync and async clients, each on the current and
old request paths. All responses are faked.
"""
from common.typed_requests import wire_headers, settings_options, settings_from_options
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.

import asyncio
import copy
import inspect
import time
from functools import partial
from unittest.mock import MagicMock

import pytest

from azure.cosmos import exceptions
from azure.cosmos.database import DatabaseProxy
from azure.cosmos.aio._database import DatabaseProxy as AsyncDatabaseProxy
from azure.cosmos._backend.errors import PagePreflightError
from azure.cosmos._backend.operations import OP_LIST_CONTAINERS, OP_QUERY_CONTAINERS
from .test_list_containers_backend_unit import listing_case, _page, _drain, _run


SQL = "SELECT * FROM c WHERE c.id != @excluded"
PARAMETERS = [{"name": "@excluded", "value": "missing"}]


def test_sync_async_parameter_contracts_match_rust():
    """The sync and async versions take exactly the same arguments.

    They are written as separate code, so one can easily gain an option the
    other lacks. A customer moving code from the sync client to the async one
    would then hit a failure that has nothing to do with the change they made.
    """
    sync = inspect.signature(DatabaseProxy.query_containers)
    asynchronous = inspect.signature(AsyncDatabaseProxy.query_containers)
    assert sync.parameters.keys() == asynchronous.parameters.keys()
    for name, parameter in sync.parameters.items():
        other = asynchronous.parameters[name]
        assert parameter.kind == other.kind
        assert parameter.default == other.default
        if name != "response_hook":
            assert parameter.annotation == other.annotation


@pytest.mark.parametrize("form", ["string", "dictionary", "parameters"])
def test_query_payload_and_lazy_resumable_pages_rust(listing_case, form):
    """All three ways of writing a query produce the same request, and the feed pages
    and resumes the same way.

    The query is given as plain text, as a dictionary holding the text and its
    parameters, and as text with parameters passed separately. Every form must
    send the same query text, and the two parameterized forms must send the same
    parameters. If a parameter were dropped, the query would still run and
    return a different set of containers, with nothing to indicate why.

    The plain-text form sends no parameters at all rather than something empty
    standing in for them.

    As with listing, building the pager sends nothing, taking the first page
    makes one request, and the token resumes on a brand-new pager -- two
    requests in total, so resuming did not refetch.

    Afterwards the customer's query and parameters are unchanged, so a
    dictionary reused for a second call is still intact.
    """
    case = listing_case
    query = {"query": SQL, "parameters": PARAMETERS} if form == "dictionary" else SQL
    kwargs = {"parameters": PARAMETERS} if form == "parameters" else {}
    original = copy.deepcopy((query, kwargs))
    hooks = []
    pager = case.database.query_containers(
        query, max_item_count=1,
        response_hook=lambda headers, results: hooks.append((headers, results)), **kwargs
    )
    assert not inspect.isawaitable(pager)
    assert case.requests == [] and hooks == []

    def sync_call():
        pages = pager.by_page()
        first = list(next(pages))
        assert len(first) == 1 and len(case.requests) == 1 and len(hooks) == 1
        assert pages.continuation_token == "next"
        resumed = case.database.query_containers(query, max_item_count=1, **kwargs).by_page(
            continuation_token=pages.continuation_token
        )
        return first + [item for page in resumed for item in page]

    async def async_call():
        pages = pager.by_page()
        first = [item async for item in await pages.__anext__()]
        assert len(first) == 1 and len(case.requests) == 1 and len(hooks) == 1
        assert pages.continuation_token == "next"
        resumed = case.database.query_containers(query, max_item_count=1, **kwargs).by_page(
            continuation_token=pages.continuation_token
        )
        return first + [item async for page in resumed async for item in page]

    assert _run(case, sync_call, async_call) == [{"id": "c1"}, {"id": "c2"}]
    assert hooks[0][1] is pager
    assert hooks[0][0]["x-ms-activity-id"] == "c1"
    assert (query, kwargs) == original
    assert len(case.requests) == 2
    expected_parameters = PARAMETERS if form != "string" else []
    for prepared in case.requests:
        assert prepared.op == OP_QUERY_CONTAINERS
        assert prepared.container_link == "dbs/db1"
        assert prepared.query == SQL
        assert prepared.parameters == tuple(expected_parameters)
        assert prepared.max_item_count == 1
    assert case.requests[1].continuation == "next"


@pytest.mark.parametrize("form", ["parameters", "dictionary"])
@pytest.mark.parametrize("mutation", ["entry", "sequence", "nested"])
def test_query_parameter_changes_after_call_are_not_sent_rust(listing_case, form, mutation):
    """The parameters are copied when the method is called, as for query_databases.

    The parameters are passed separately or inside the query dictionary. Three kinds
    of change are covered: changing a parameter's value, replacing the whole list,
    and changing a value nested inside a parameter. The parameters are changed once
    after the pager is built and again from the hook after the first page. Every
    request still sends the values given to the call.
    """
    case = listing_case
    parameters = [{"name": "@excluded", "value": {"id": "missing"} if mutation == "nested" else "missing"}]
    original = copy.deepcopy(parameters)
    query = {"query": SQL, "parameters": parameters} if form == "dictionary" else SQL
    kwargs = {"parameters": parameters} if form == "parameters" else {}

    def change(value):
        if mutation == "entry":
            parameters[0]["value"] = value
        elif mutation == "sequence":
            parameters[:] = [{"name": "@excluded", "value": value}]
        else:
            parameters[0]["value"]["id"] = value

    def hook(_headers, _pager):
        change("after-first-page")

    pager = case.database.query_containers(query, response_hook=hook, **kwargs)
    change("before-first-page")
    assert case.requests == []
    assert _drain(case, pager) == [{"id": "c1"}, {"id": "c2"}]
    assert [request.parameters for request in case.requests] == [tuple(original), tuple(original)]


def test_query_dictionary_changes_after_call_are_not_sent_rust(listing_case):
    """Replacing the query text and parameters in the query dictionary after the
    call changes nothing: every request sends what the call received.
    """
    case = listing_case
    query = {"query": SQL, "parameters": copy.deepcopy(PARAMETERS)}
    pager = case.database.query_containers(query)
    query["query"] = "SELECT * FROM c WHERE c.id = @id"
    query["parameters"] = [{"name": "@id", "value": "receipts"}]
    assert _drain(case, pager) == [{"id": "c1"}, {"id": "c2"}]
    assert all(request.query == SQL for request in case.requests)
    assert all(request.parameters == tuple(PARAMETERS) for request in case.requests)


def test_parameter_broken_after_call_does_not_fail_iteration_rust(listing_case):
    """Parameters are checked once, when the method is called. Deleting a
    parameter's value afterwards does not fail the loop; the saved copy is sent.
    """
    parameters = copy.deepcopy(PARAMETERS)
    pager = listing_case.database.query_containers(SQL, parameters=parameters)
    del parameters[0]["value"]
    assert _drain(listing_case, pager) == [{"id": "c1"}, {"id": "c2"}]
    assert all(request.parameters == tuple(PARAMETERS) for request in listing_case.requests)


@pytest.mark.parametrize("empty", ["first", "all", "neither"])
@pytest.mark.parametrize("timeout", [None, 10])
def test_page_hooks_are_lazy_independent_and_honor_false_callables_rust(listing_case, empty, timeout):
    """The hook runs once per page with that page's own headers, including for pages
    that matched nothing.

    Three shapes are covered: a first page that matched nothing but has more to
    come, a single page that matched nothing and ends the feed, and two pages that
    both matched.

    Empty pages are normal for a query: a filter can exclude everything in one page
    while later pages still match. So the walk continues and each page is still
    reported. The customer is charged for those requests and needs to see them.

    The hook object reports itself as false (its `__bool__` returns False) and still
    runs. Each call gets its own copy of the headers: the hook adds a key, and the
    client's saved response headers do not change. This holds with and without a
    timeout.
    """
    case = listing_case
    if empty != "neither":
        case.responses[""] = _page([], "next" if empty == "first" else None)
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
            headers["x-local"] = "mutation"

    pager = case.database.query_containers(SQL, response_hook=Hook(), timeout=timeout)
    assert snapshots == [] and case.requests == []
    rows = _drain(case, pager)
    assert rows == ([] if empty == "all" else [{"id": "c2"}] if empty == "first"
                    else [{"id": "c1"}, {"id": "c2"}])
    assert len(snapshots) == (1 if empty == "all" else 2)
    assert snapshots[0]["x-ms-activity-id"] == ("c1" if empty == "neither" else "empty")
    assert "x-local" not in case.connection.last_response_headers


def test_terminal_empty_service_page_still_invokes_hook_rust(listing_case):
    """A final page that matched nothing is still reported.

    The feed is staged as three pages, the last of which is empty and ends the
    walk. All the containers from the first two arrive, and the hook fires three
    times -- once per request, the last for the empty page.

    That last request was made and paid for. Skipping the hook because there was
    nothing to yield would leave a customer's charge accounting short.
    """
    case = listing_case
    case.responses["next"] = _page(["c2"], "last")
    case.responses["last"] = _page([])
    hooks = []
    pager = case.database.query_containers(
        SQL, response_hook=lambda headers, results: hooks.append((headers, results))
    )
    rows = _drain(case, pager)
    assert rows == [{"id": "c1"}, {"id": "c2"}]
    assert len(hooks) == len(case.requests) == 3
    assert hooks[-1][0]["x-ms-activity-id"] == "empty"
    assert all(results is pager for _, results in hooks)


def test_shared_hook_keeps_each_query_iterator_rust(listing_case):
    """One hook shared by two pagers receives the right pager for each page.

    The hook records the pager it receives. Pages from the first pager report the
    first pager and pages from the second report the second, even when the first
    pager is finished later through the pager the hook received.
    """
    case = listing_case
    observed = []

    def hook(headers, results_iterator):
        observed.append((headers["x-ms-activity-id"], results_iterator))

    first = case.database.query_containers(SQL, response_hook=hook)
    second = case.database.query_containers(SQL, response_hook=hook)
    assert observed == [] and case.requests == []

    async def advance_first():
        return await first.__anext__()

    assert _run(case, lambda: next(first), advance_first) == {"id": "c1"}
    assert observed == [("c1", first)]
    assert _drain(case, observed[0][1]) == [{"id": "c2"}]
    assert _drain(case, second) == [{"id": "c1"}, {"id": "c2"}]
    assert observed == [("c1", first), ("c2", first), ("c1", second), ("c2", second)]


@pytest.mark.parametrize("option", [
    "session_token", "populate_query_metrics", "availability_strategy", "enable_cross_partition_query",
    "content_type",
])
@pytest.mark.parametrize("value", [None, False, True])
def test_retired_options_rejected_before_requests_rust(listing_case, option, value):
    """Unsupported options raise TypeError naming the option when the pager is built,
    whatever their value.

    Five options are covered: `session_token`, `populate_query_metrics`,
    `availability_strategy`, `enable_cross_partition_query`, and `content_type`
    (rejected as for query_databases). Each is tried with
    None, False, and True. No request is sent, so the error appears at the call that
    caused it rather than later, when the pager is iterated.

    `availability_strategy` set to None or False means it is not set, so the query
    works as normal. True raises TypeError saying it applies only to item reads and
    queries.
    """
    if option == "availability_strategy" and value in (None, False):
        pager = listing_case.database.query_containers(SQL, **{option: value})
        assert _drain(listing_case, pager) == [{"id": "c1"}, {"id": "c2"}]
        return
    message = "availability_strategy applies only to item reads" if option == "availability_strategy" else option
    with pytest.raises(TypeError, match=message):
        listing_case.database.query_containers(SQL, **{option: value})
    assert listing_case.requests == []


@pytest.mark.parametrize("query", [SQL, None])
@pytest.mark.parametrize("kwargs", [
    {"request_options": {"enableCrossPartitionQuery": None}},
    {"feed_options": {"enableCrossPartitionQuery": False}},
    {"request_options": {"enableCrossPartitionQuery": True}},
    {"request_options": {"enable_cross_partition_query": False}},
    {"feed_options": {"enable_cross_partition_query": None}},
    {"feed_options": {"enable_cross_partition_query": True}},
    {"request_options": {}, "feed_options": {"enableCrossPartitionQuery": False}},
    {"request_options": {"maxItemCount": 1}, "feed_options": {"enable_cross_partition_query": None}},
])
def test_nested_cross_partition_option_rejected_at_construction_rust(listing_case, query, kwargs):
    """`enable_cross_partition_query` is also rejected when it is inside
    `request_options` or `feed_options`.

    Both spellings of the option name are covered, with values None, False, and
    True, with and without a query, and also when another options dictionary is
    passed alongside. The error names the option, the customer's dictionaries are
    not changed, no request is sent, and the hook does not run.
    """
    original = copy.deepcopy(kwargs)
    hook = MagicMock()
    with pytest.raises(TypeError, match="query_containers.*enable_cross_partition_query"):
        listing_case.database.query_containers(query, response_hook=hook, **kwargs)
    assert kwargs == original
    assert listing_case.requests == []
    hook.assert_not_called()


@pytest.mark.parametrize("source", ["request_options", "feed_options"])
@pytest.mark.parametrize("key", ["contentType", "content_type"])
@pytest.mark.parametrize("value", [None, "application/json", "text/plain"])
def test_nested_content_type_rejected_at_construction_rust(listing_case, source, key, value):
    """`content_type` is rejected inside `request_options` and `feed_options` too,
    in both spellings, as for query_databases. The customer's dictionary is not
    changed and no request is sent.
    """
    kwargs = {source: {key: value}}
    original = copy.deepcopy(kwargs)
    with pytest.raises(TypeError, match="query_containers.*content_type"):
        listing_case.database.query_containers(SQL, **kwargs)
    assert kwargs == original
    assert listing_case.requests == []


@pytest.mark.parametrize("args", [(), (SQL, []), (SQL, [], 1), (SQL, [], 1, False)])
def test_query_required_and_only_positional_argument_rust(listing_case, args):
    """The query is required, and it is the only argument that may be positional.

    No arguments at all is refused, and so are one, two, and three extra
    positional values. Older code passed parameters, page size, and a flag by
    position; accepting them now would land a customer's values in whichever
    options happen to sit in those slots today.
    """
    with pytest.raises(TypeError):
        listing_case.database.query_containers(*args)
    assert listing_case.requests == []




@pytest.mark.parametrize("query", [SQL, None])
@pytest.mark.parametrize("timeout", [None, 1, 1.5, 10])
def test_supported_timeout_headers_and_explicit_none_query_rust(listing_case, query, timeout):
    """A timeout and the customer's header reach every page request, and passing None
    as the query lists all containers.

    Passing None as the query is not an error. It means "no filter", and the request
    sent is a container listing rather than a query.

    In both cases the customer's headers are on every page request, including
    standard ones such as ``User-Agent`` and ``x-ms-version``, which are passed
    along rather than rejected. With a timeout,
    each page gets a time limit that is greater than zero and no larger than the
    timeout. Without a timeout, no time limit is set. These request details are
    checked on the current request path.
    """
    case = listing_case
    hooks = []
    rows = _drain(case, case.database.query_containers(
        query, timeout=timeout,
        initial_headers={
            "x-company-trace": "query-containers", "User-Agent": "override", "x-ms-version": "override",
        },
        response_hook=lambda headers, results: hooks.append(headers),
    ))
    assert rows == [{"id": "c1"}, {"id": "c2"}]
    assert len(hooks) == 2
    for prepared in case.requests:
        assert prepared.op == (OP_LIST_CONTAINERS if query is None else OP_QUERY_CONTAINERS)
        assert wire_headers(prepared)["x-company-trace"] == "query-containers"
        assert wire_headers(prepared)["user-agent"] == "override"
        assert wire_headers(prepared)["x-ms-version"] == "override"
        page_timeout = settings_options(prepared).get("timeout_seconds")
        assert page_timeout is None if timeout is None else 0 < page_timeout <= timeout


@pytest.mark.parametrize("kwargs", [
    {"connection_timeout": 10}, {"unknown_option": None},
])
def test_unsupported_options_send_no_request_rust(listing_case, kwargs):
    """Options that the current request path does not support raise TypeError without
    sending a request.

    The error is raised when the method is called, no request is sent, and the
    hook does not run. The fixture also checks that the old request path was not
    used instead. This test runs only on the current request path.
    """
    case = listing_case
    hook = MagicMock()
    with pytest.raises(TypeError, match="query_containers"):
        case.database.query_containers(SQL, response_hook=hook, **kwargs)
    assert case.requests == []
    hook.assert_not_called()


@pytest.mark.parametrize("query,kwargs,error", [
    ([], {}, TypeError), (False, {}, TypeError), ({}, {}, ValueError),
    ({"query": ""}, {}, ValueError), (None, {"parameters": []}, ValueError),
    (None, {"parameters": PARAMETERS}, ValueError),
    ("", {}, ValueError), ("  ", {}, ValueError), ({"query": 123}, {}, TypeError),
    (SQL, {"parameters": {}}, TypeError),
    (SQL, {"parameters": [{"name": "missing-at", "value": 1}]}, ValueError),
    (SQL, {"parameters": [{"name": "@id"}]}, ValueError),
    ({"query": SQL, "parameters": PARAMETERS}, {"parameters": PARAMETERS}, ValueError),
    ({"query": SQL, "unexpected": True}, {}, ValueError),
])
def test_invalid_queries_preserve_errors_at_construction_rust(listing_case, query, kwargs, error):
    """Malformed queries are rejected when the pager is built, and no request is sent.

    A query that is not a string raises TypeError: a list, a boolean, and query
    text that is not a string. Parameters given as a dictionary instead of a list
    also raise TypeError. Values of the right type that cannot be used raise
    ValueError: a dictionary without query text, empty or blank text, a parameter
    name without a leading `@`, a parameter without a value, parameters given both
    in the dictionary and separately, a dictionary with an unknown key, and
    parameters (even `[]`) with no query, as for query_databases.

    None with no parameters is valid and means "no filter".
    """
    with pytest.raises(error):
        listing_case.database.query_containers(query, **kwargs)
    assert listing_case.requests == []


@pytest.mark.parametrize("operation", ["list_containers", "query_containers"])
@pytest.mark.parametrize("kwargs,option", [
    ({"request_options": {"sessionToken": None}}, "session_token"),
    ({"feed_options": {"sessionToken": False}}, "session_token"),
    ({"request_options": {"sessionToken": "0:-1#1"}}, "session_token"),
    ({"request_options": {"populateQueryMetrics": None}}, "populate_query_metrics"),
    ({"feed_options": {"populateQueryMetrics": False}}, "populate_query_metrics"),
    ({"request_options": {"populateQueryMetrics": True}}, "populate_query_metrics"),
    ({"request_options": {"availabilityStrategy": None}}, "availability_strategy"),
    ({"feed_options": {"availabilityStrategy": False}}, "availability_strategy"),
    ({"request_options": {"availabilityStrategy": True}}, "availability_strategy"),
    ({"request_options": {"session_token": None}}, "session_token"),
    ({"feed_options": {"populate_query_metrics": False}}, "populate_query_metrics"),
    ({"request_options": {"availability_strategy": False}}, "availability_strategy"),
    ({"request_options": {}, "feed_options": {"sessionToken": None}}, "session_token"),
    ({"request_options": {"maxItemCount": 1}, "feed_options": {"availabilityStrategy": False}},
     "availability_strategy"),
])
def test_container_feed_excluded_nested_options_fail_at_construction_rust(listing_case, operation, kwargs, option):
    """Unsupported options are also rejected when they are inside `request_options` or
    `feed_options`, for both listing and querying containers.

    `session_token`, `populate_query_metrics`, and `availability_strategy` are
    covered in both spellings (for example `sessionToken`), with None, false, and
    set values, and also when another options dictionary is passed alongside. The
    error names the option, the customer's dictionaries are not changed, no request
    is sent, and the hook does not run.

    `availability_strategy` set to None or False means it is not set, so the call
    works as normal. Any other value raises TypeError saying it applies only to
    item reads and queries.
    """
    original = copy.deepcopy(kwargs)
    hook = MagicMock()
    args = [SQL] if operation == "query_containers" else []
    strategy = next(
        (value for options in kwargs.values() for name, value in options.items()
         if name in ("availabilityStrategy", "availability_strategy")),
        True,
    )
    if option == "availability_strategy" and strategy in (None, False):
        pager = getattr(listing_case.database, operation)(*args, **kwargs)
        assert kwargs == original
        assert _drain(listing_case, pager) == [{"id": "c1"}, {"id": "c2"}]
        assert kwargs == original
        return
    message = "availability_strategy applies only to item reads" if option == "availability_strategy" else rf"{operation}.*{option}"
    with pytest.raises(TypeError, match=message):
        getattr(listing_case.database, operation)(*args, response_hook=hook, **kwargs)
    assert kwargs == original
    assert listing_case.requests == []
    hook.assert_not_called()


@pytest.mark.parametrize("operation", ["list_containers", "query_containers"])
@pytest.mark.parametrize("source", ["keyword", "request_options", "feed_options"])
@pytest.mark.parametrize("name,value", [
    ("max_item_count", 0), ("max_item_count", False), ("max_item_count", True),
    ("max_item_count", -2), ("max_item_count", 1.5), ("max_item_count", "2"),
    ("max_item_count", 2**31),
    ("timeout", 0), ("timeout", 0.5), ("timeout", False), ("timeout", True),
    ("timeout", -1), ("timeout", float("nan")), ("timeout", float("inf")),
    ("timeout", "10"), ("timeout", 2**64 - 1), ("timeout", 10**400),
])
def test_container_feed_invalid_settings_fail_at_construction_rust(listing_case, operation, source, name, value):
    """Invalid `max_item_count` and `timeout` values raise an error when the pager is
    built, for both listing and querying containers.

    Each value is passed as a keyword, inside `request_options`, and inside
    `feed_options`. Values of the wrong type raise TypeError: booleans and strings
    for both settings, and fractions for `max_item_count`. Numbers out of range
    raise ValueError: for `max_item_count`, zero, negative numbers other than -1,
    and numbers above 2147483647; for `timeout`, values below one second, negative
    numbers, NaN, infinity, and very large numbers. No request is sent and the hook
    does not run.
    """
    option = "maxItemCount" if name == "max_item_count" else name
    kwargs = {name: value} if source == "keyword" else {source: {option: value}}
    wrong_type = isinstance(value, (bool, str)) or (name == "max_item_count" and isinstance(value, float))
    hook = MagicMock()
    with pytest.raises(TypeError if wrong_type else ValueError, match=name):
        getattr(listing_case.database, operation)(
            *([SQL] if operation == "query_containers" else []), response_hook=hook, **kwargs,
        )
    assert listing_case.requests == []
    hook.assert_not_called()


@pytest.mark.parametrize("operation", ["list_containers", "query_containers"])
@pytest.mark.parametrize("hook", [False, 0, "not callable", {}])
def test_container_feed_invalid_hook_fails_at_construction_rust(listing_case, operation, hook):
    """A response hook that is not callable raises TypeError when the pager is built,
    and no request is sent.

    The values covered are False, 0, a string, and an empty dictionary.
    """
    with pytest.raises(TypeError, match="response_hook must be callable"):
        getattr(listing_case.database, operation)(
            *([SQL] if operation == "query_containers" else []), response_hook=hook,
        )
    assert listing_case.requests == []


@pytest.mark.parametrize("operation", ["list_containers", "query_containers"])
@pytest.mark.parametrize(
    "kind", ["function", "method", "partial", "callable", "partial-callable", "async-generator"],
)
def test_container_feed_async_hook_fails_at_construction_rust(listing_case, operation, kind):
    """An async response hook raises TypeError when the pager is built, for both
    listing and querying containers, on both the sync and async clients.

    The hook must be a regular (sync) function. Six async forms are covered: an
    async function, a bound async method, `functools.partial` around an async
    function, an object with an async `__call__` (which also reports itself as
    false), `partial` around that object, and an async generator function. None of
    them run, and no request is sent.
    """
    async def hook(_headers, _results):
        pytest.fail("An asynchronous response hook must not run")

    class AsyncHook:
        def __bool__(self):
            return False

        async def __call__(self, _headers, _results):
            pytest.fail("An asynchronous response hook must not run")

    async def generator_hook(_headers, results):
        pytest.fail("An asynchronous generator hook must not run")
        yield results

    callable_hook = AsyncHook()
    hooks = {
        "function": hook,
        "method": callable_hook.__call__,
        "partial": partial(hook),
        "callable": callable_hook,
        "partial-callable": partial(callable_hook),
        "async-generator": generator_hook,
    }
    with pytest.raises(TypeError, match=f"{operation} response_hook must be synchronous"):
        getattr(listing_case.database, operation)(
            *([SQL] if operation == "query_containers" else []), response_hook=hooks[kind],
        )
    assert listing_case.requests == []


@pytest.mark.parametrize("operation", ["list_containers", "query_containers"])
@pytest.mark.parametrize("source", ["initial_headers", "request_options", "feed_options", "raw_option", "default"])
def test_container_feed_invalid_header_page_size_fails_at_construction_rust(listing_case, operation, source):
    """A page-size header of "0" raises ValueError when the pager is built.

    The header is placed in five ways: in `initial_headers`, as `initialHeaders`
    inside `request_options` or `feed_options`, directly in `request_options`, and
    in the client's default headers. The customer's arguments are not changed and no
    request is sent.
    """
    headers = {"X-MS-MAX-ITEM-COUNT": "0"}
    if source == "default":
        listing_case.database._client_context.default_headers.update(headers)
        kwargs = {}
    elif source == "initial_headers":
        kwargs = {source: headers}
    elif source == "raw_option":
        kwargs = {"request_options": headers}
    else:
        kwargs = {source: {"initialHeaders": headers}}
    original = copy.deepcopy(kwargs)
    with pytest.raises(ValueError, match="max.item.count"):
        getattr(listing_case.database, operation)(
            *([SQL] if operation == "query_containers" else []), **kwargs,
        )
    assert kwargs == original
    assert listing_case.requests == []


@pytest.mark.parametrize("operation", ["list_containers", "query_containers"])
@pytest.mark.parametrize("count", [-1, 1, 2**31 - 1])
@pytest.mark.parametrize("typed", [False, True])
def test_container_feed_page_size_precedence_and_snapshot_rust(listing_case, operation, count, typed):
    """The page size follows a fixed order of precedence and is read once, when the
    pager is built.

    From highest to lowest: the `max_item_count` keyword, a page-size header placed
    directly in `request_options`, a page-size header in `initial_headers`, and the
    client's default headers. The lower-priority places hold invalid values, so the
    test fails if one of them is used.

    After the pager is built, the test changes the header in `request_options` to
    "0". Every request still uses the original page size, and the SDK does not
    change the customer's arguments.
    """
    case = listing_case
    case.database._client_context.default_headers["x-ms-max-item-count"] = "0"
    options = {
        "initialHeaders": {"X-MS-MAX-ITEM-COUNT": "-2"},
        "X-MS-MAX-ITEM-COUNT": "invalid" if typed else str(count),
    }
    kwargs = {"request_options": options}
    if typed:
        kwargs["max_item_count"] = count
    original = copy.deepcopy(kwargs)
    pager = getattr(case.database, operation)(
        *([SQL] if operation == "query_containers" else []), **kwargs,
    )
    assert case.requests == []
    assert kwargs == original
    options["X-MS-MAX-ITEM-COUNT"] = "0"
    assert len(_drain(case, pager)) == 2
    for prepared in case.requests:
        assert prepared.max_item_count == count


@pytest.mark.parametrize("error", [
    ValueError("hook failed"), PagePreflightError("hook failed"),
    exceptions.CosmosResourceNotFoundError(status_code=404),
    exceptions.CosmosHttpResponseError(status_code=429),
    exceptions.CosmosHttpResponseError(status_code=500),
])
def test_hook_error_propagates_without_repeating_page_rust(listing_case, error):
    """An error raised by the customer's hook stops the walk without fetching the page
    again.

    Five errors are raised from the hook, including a `PagePreflightError` and
    errors that look like service responses (not found, throttled, server error).
    The SDK must not treat any of them as its own error to retry. The same exception
    object reaches the caller after one request, and the hook runs once. Fetching
    again would charge the customer twice for a page they already received.
    """
    hook = MagicMock(side_effect=error)
    with pytest.raises(type(error)) as raised:
        _drain(listing_case, listing_case.database.query_containers(SQL, response_hook=hook))
    assert raised.value is error
    assert len(listing_case.requests) == 1
    hook.assert_called_once()


@pytest.mark.parametrize("status", [403, 404, 429, 500])
def test_service_error_does_not_call_success_hook_rust(listing_case, status):
    """A failed page keeps its status and does not run the success hook.

    Four statuses are covered, each reaching the caller with its status code
    intact. The hook stays silent because nothing succeeded -- firing it here
    would report a charge for a page the customer never received.

    Throttling is allowed more than one request, being the one status the client
    is expected to retry; the others must produce exactly one.
    """
    listing_case.responses[""] = _page([], status=status)
    hook = MagicMock()
    with pytest.raises(exceptions.CosmosHttpResponseError) as raised:
        _drain(listing_case, listing_case.database.query_containers(SQL, response_hook=hook))
    assert raised.value.status_code == status
    hook.assert_not_called()
    assert len(listing_case.requests) == 1 if status != 429 else len(listing_case.requests) >= 1


@pytest.mark.parametrize("error", [
    PagePreflightError("unsupported"), ValueError("send failure"), asyncio.CancelledError(),
])
def test_sender_failures_are_not_retried_rust(listing_case, error):
    """An error from the request sender, including cancellation, ends the walk after
    one request.

    A `PagePreflightError`, an ordinary error, and cancellation each reach the
    caller as the same exception object. A `PagePreflightError` must not cause the
    query to restart on another request path, which would charge for the same page
    twice and could mix results from two separate walks. Cancellation must pass
    through unchanged so the caller's request to stop is honored. This test runs
    only on the current request path.
    """
    listing_case.failure = error
    with pytest.raises(type(error)) as raised:
        _drain(listing_case, listing_case.database.query_containers(SQL))
    assert raised.value is error
    assert len(listing_case.requests) == 1


def test_timeout_restarts_between_public_pages_rust(listing_case, monkeypatch):
    """The timeout covers fetching one page, not the whole walk.

    The clock moves forward ten seconds before the first page and ten more before
    the second, far past the one-second timeout, and both pages still arrive.
    Customers often process each page before asking for the next, so the timeout
    limits how long each page fetch may take.
    """
    case = listing_case
    clock = [100.0]
    monkeypatch.setattr(time, "monotonic", lambda: clock[0])
    pages = case.database.query_containers(SQL, timeout=1).by_page()
    clock[0] += 10

    def sync_call():
        first = list(next(pages))
        clock[0] += 10
        return first + list(next(pages))

    async def async_call():
        first = [item async for item in await pages.__anext__()]
        clock[0] += 10
        return first + [item async for item in await pages.__anext__()]

    assert len(_run(case, sync_call, async_call)) == 2


def test_empty_page_does_not_reset_current_page_timeout_rust(listing_case, monkeypatch):
    """Time spent skipping pages that matched nothing counts against the page the
    caller is waiting for.

    When a page matches nothing but has a continuation token, the SDK fetches the
    next page on its own. That extra fetch must not restart the timeout. This
    matters for queries, because a selective filter can return many empty pages in a
    row. Here the hook moves the clock forward two seconds against a one-second
    timeout, and the walk raises a timeout error after one request. This test runs
    only on the current request path.
    """
    case = listing_case
    clock = [100.0]
    monkeypatch.setattr(time, "monotonic", lambda: clock[0])
    case.responses[""] = _page([], "next")

    def hook(headers, results_iterator):
        clock[0] += 2

    with pytest.raises(exceptions.CosmosClientTimeoutError):
        _drain(case, case.database.query_containers(SQL, timeout=1, response_hook=hook))
    assert len(case.requests) == 1
