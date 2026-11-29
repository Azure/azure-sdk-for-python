# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Unit tests for paging through database listings and database queries (no network).

These tests check that:

* building a pager sends no request, and the response hook runs once per page;
* the query, its parameters, and the options are copied when the pager is built,
  so later changes by the customer do not affect it;
* invalid queries, options, and page sizes are rejected before any request is sent;
* an error in the hook stops the pager, instead of being retried or silently
  ending the results.

Most tests run on the current and old request paths, each with the sync and async
clients. All responses are faked.
"""
import json
from copy import deepcopy
from unittest.mock import MagicMock

import pytest
from azure.core.utils import CaseInsensitiveDict

from azure.cosmos._backend.contracts import BackendResponse
from azure.cosmos._backend.errors import BindingProtocolError
from azure.cosmos.exceptions import CosmosHttpResponseError
from query_items.test_query_backend_routing_unit import (
    listing_client,
    _configure_legacy_database_feed,
    _next_listing_page,
)

SQL = "SELECT * FROM db WHERE db.id = @id"


@pytest.fixture(params=[False, True], ids=["current", "old"])
def query_client(listing_client, request):
    """Return the client from `listing_client`, set up for the current or the old
    request path.

    For the old request path, the connection's fake GET and POST calls answer with
    the same fake response that the current request path uses. Returns the client,
    its connection, the fake sender, whether the client is async, and whether it
    uses the old request path.
    """
    client, connection, sender, is_async = listing_client
    old_path = request.param
    if old_path:
        _configure_legacy_database_feed(connection, is_async)
        client._adapter = connection._backend

        def respond(*_args, **_kwargs):
            response = sender._response
            headers = CaseInsensitiveDict(response.headers)
            connection.last_response_headers = headers
            return json.loads(response.body), headers

        connection._CosmosClientConnection__Get.side_effect = respond
        connection._CosmosClientConnection__Post.side_effect = respond
    return client, connection, sender, is_async, old_path


def request_count(query_client):
    """Count the requests sent on either request path."""
    _, connection, sender, _, _ = query_client
    return (
        sender.execute_pages.call_count
        + connection._CosmosClientConnection__Get.call_count
        + connection._CosmosClientConnection__Post.call_count
    )


@pytest.mark.asyncio
@pytest.mark.parametrize("operation", ["list_databases", "query_databases"])
async def test_page_hooks_are_lazy_once_per_fetch_and_isolated_rust(query_client, operation):
    """For both listing and querying databases, the hook runs once per page, and only
    after iteration starts.

    Building the pager sends no request and does not run the hook. Each of two pages
    runs the hook once with that page's headers, which can be read with any letter
    case. The hook gets its own copy of the headers: a key it adds does not appear
    in the client's saved response headers or in the response.
    """
    client, connection, sender, is_async, _ = query_client
    snapshots = []

    def hook(headers):
        assert headers.get("X-MS-ACTIVITY-ID") == headers["x-ms-activity-id"]
        assert headers["X-Ms-Request-Charge"] == headers["x-ms-request-charge"]
        assert "X-MS-ACTIVITY-ID" in headers
        snapshots.append(dict(headers))
        headers["x-hook-only"] = "local"

    call = getattr(client, operation)
    pages = call(*([SQL] if operation == "query_databases" else []), response_hook=hook).by_page()
    assert request_count(query_client) == 0
    assert snapshots == []

    for index in range(2):
        activity_id = f"page-{index}"
        headers = CaseInsensitiveDict({"x-ms-activity-id": activity_id, "x-ms-request-charge": "2"})
        if index == 0:
            headers["x-ms-continuation"] = "next"
        sender._response = BackendResponse(
            status_code=200, headers=headers, body=json.dumps({"Databases": [{"id": activity_id}]}).encode()
        )

        assert await _next_listing_page(pages, is_async) == [{"id": activity_id}]
        assert len(snapshots) == request_count(query_client) == index + 1
        assert snapshots[-1]["x-ms-activity-id"] == activity_id
        assert connection.last_response_headers["x-ms-activity-id"] == activity_id
        assert "x-hook-only" not in connection.last_response_headers
        assert "x-hook-only" not in sender._response.headers

    assert [headers["x-ms-activity-id"] for headers in snapshots] == ["page-0", "page-1"]


@pytest.mark.parametrize("source", ["keyword", "request_options", "feed_options"])
@pytest.mark.parametrize(
    "name,key",
    [
        ("session_token", "sessionToken"),
        ("populate_query_metrics", "populateQueryMetrics"),
        ("availability_strategy", "availabilityStrategy"),
        ("enable_cross_partition_query", "enableCrossPartitionQuery"),
        ("no_response", "responsePayloadOnWriteDisabled"),
        ("content_type", "contentType"),
    ],
)
@pytest.mark.parametrize("value", [None, False, True, "customer-value"])
def test_rejected_options_have_no_nested_bypass_rust(query_client, source, name, key, value):
    """Unsupported options raise TypeError naming the option, wherever they are passed.

    Six options are covered: `session_token`, `populate_query_metrics`,
    `availability_strategy`, `enable_cross_partition_query`, `no_response`, and
    `content_type`. Each is passed as a keyword, inside `request_options`, and
    inside `feed_options`, with the values None, False, True, and a string. The
    customer's arguments are not changed and no request is sent.
    """
    kwargs = {name: value} if source == "keyword" else {source: {key: value}}
    original = deepcopy(kwargs)
    with pytest.raises(TypeError, match=name):
        query_client[0].query_databases(SQL, **kwargs)
    assert kwargs == original
    assert request_count(query_client) == 0


@pytest.mark.parametrize("value", [0, -2, 2**63, 2**80, True, 1.5, "invalid"])
@pytest.mark.parametrize("source", ["typed", "initial", "nested", "raw", "default"])
def test_invalid_effective_page_size_fails_before_iteration_rust(query_client, value, source):
    """An invalid page size raises ValueError when the pager is built, wherever it
    comes from.

    The value is passed as `max_item_count`, in `initial_headers`, as
    `initialHeaders` inside `feed_options`, as a header directly in
    `request_options`, and in the client's default headers. The rejected values are
    zero, negative numbers other than -1, numbers of 2**63 or more, booleans,
    fractions, and text that is not a number. The customer's arguments are not
    changed and no request is sent.
    """
    client, connection, _, _, _ = query_client
    header = {"X-MS-MAX-ITEM-COUNT": str(value)}
    if source == "typed":
        kwargs = {"max_item_count": value}
    elif source == "initial":
        kwargs = {"initial_headers": header}
    elif source == "nested":
        kwargs = {"feed_options": {"initialHeaders": header}}
    elif source == "raw":
        kwargs = {"request_options": header}
    else:
        connection.default_headers.update(header)
        kwargs = {}
    original = deepcopy(kwargs)
    with pytest.raises(ValueError, match="max.item.count"):
        client.query_databases(SQL, **kwargs)
    assert kwargs == original
    assert request_count(query_client) == 0


@pytest.mark.asyncio
@pytest.mark.parametrize("count", [-1, 1, 2**63 - 1])
async def test_named_page_size_wins_over_invalid_headers_rust(query_client, count):
    """The `max_item_count` keyword is used even when the headers hold invalid page
    sizes.

    The client's default headers and `initialHeaders` both hold invalid values. The
    request uses the keyword value, and on the current request path the page-size
    header is not also sent. The customer's options are not changed.
    """
    client, connection, sender, is_async, old_path = query_client
    connection.default_headers["x-ms-max-item-count"] = "0"
    options = {"initialHeaders": {"X-MS-MAX-ITEM-COUNT": "invalid"}}
    original = deepcopy(options)
    pager = client.query_databases(SQL, max_item_count=count, request_options=options).by_page()
    await _next_listing_page(pager, is_async)
    assert options == original
    if old_path:
        assert connection._CosmosClientConnection__Post.call_args.args[3]["x-ms-max-item-count"] == count
    else:
        assert sender.prepared.max_item_count == count
        assert "x-ms-max-item-count" not in sender.prepared.headers


@pytest.mark.asyncio
@pytest.mark.parametrize("specification", [False, True])
async def test_query_parameters_and_options_are_snapshotted_rust(query_client, specification):
    """The query, its parameters, and the options are copied when the pager is built.

    After building the pager, the test changes a nested parameter value, the page
    size, a header, and (when the query is a dictionary) the query text. Both page
    requests still use the original values. Building the pager also leaves the
    customer's options unchanged.
    """
    client, connection, sender, is_async, old_path = query_client
    parameters = [{"name": "@id", "value": {"nested": ["original"]}}]
    query = {"query": SQL, "parameters": parameters} if specification else SQL
    options = {"maxItemCount": 1, "initialHeaders": {"x-trace-id": "original"}}
    original = deepcopy(options)
    iterable = client.query_databases(
        query, request_options=options, **({} if specification else {"parameters": parameters}),
    )
    assert options == original
    assert request_count(query_client) == 0
    parameters[0]["value"]["nested"][0] = "changed"
    options["maxItemCount"] = 5
    options["initialHeaders"]["x-trace-id"] = "changed"
    if specification:
        query["query"] = "SELECT * FROM different"
    pager = iterable.by_page()
    for _ in range(2):
        await _next_listing_page(pager, is_async)
        if old_path:
            call = connection._CosmosClientConnection__Post.call_args
            payload = call.args[2]
            assert call.args[3]["x-ms-max-item-count"] == 1
            assert call.args[3]["x-trace-id"] == "original"
            assert payload["query"] == SQL
            values = payload["parameters"]
        else:
            assert sender.prepared.query == SQL
            assert sender.prepared.max_item_count == 1
            assert sender.prepared.headers["x-trace-id"] == "original"
            values = sender.prepared.parameters
        assert values[0]["value"]["nested"][0] == "original"


@pytest.mark.parametrize(
    "query,parameters",
    [
        ("", None), ("  ", None), (False, None), (12, None),
        ({}, None), ({"query": ""}, None), ({"query": SQL, "extra": True}, None),
        ({"query": SQL, "parameters": []}, []),
        (SQL, {}), (SQL, [{"name": "id", "value": 1}]),
        (SQL, [{"name": "@id"}]), (SQL, [{"name": 1, "value": 2}]),
    ],
)
def test_invalid_query_inputs_fail_before_iteration_rust(query_client, query, parameters):
    """Invalid queries and parameters raise ValueError when the pager is built, and no
    request is sent.

    Covered: empty or blank text, False, a number, a dictionary without query text
    or with an unknown key, parameters given both in the dictionary and separately,
    parameters given as a dictionary instead of a list, a parameter name that is not
    a string or has no leading `@`, and a parameter without a value.
    """
    with pytest.raises(ValueError):
        query_client[0].query_databases(query, parameters=parameters)
    assert request_count(query_client) == 0


@pytest.mark.parametrize("hook", [False, 0, "not callable", {}])
def test_invalid_hook_does_not_fetch_a_page_rust(query_client, hook):
    """A response hook that is not callable raises TypeError when the pager is built,
    and no request is sent.
    """
    with pytest.raises(TypeError, match="callable"):
        query_client[0].query_databases(SQL, response_hook=hook)
    assert request_count(query_client) == 0


@pytest.mark.asyncio
@pytest.mark.parametrize("error_type", [StopIteration, StopAsyncIteration, CosmosHttpResponseError])
async def test_hook_failure_is_not_retried_and_stops_the_pager_rust(query_client, error_type):
    """An error raised by the hook reaches the caller, the page is not fetched again,
    and the pager cannot be used afterwards.

    A service-style error (status 429) reaches the caller as the same object, so the
    SDK does not retry it as if the service had throttled the request.
    `StopIteration` and `StopAsyncIteration` are wrapped in a RuntimeError;
    otherwise they would quietly end the iteration, and the caller would think the
    results were complete. Asking the same pager for another page then raises
    RuntimeError. Only one request is sent and the hook runs once.
    """
    client, _, _, is_async, _ = query_client
    error = (
        error_type(status_code=429, message="hook failure")
        if error_type is CosmosHttpResponseError else error_type("hook failure")
    )
    hook = MagicMock(side_effect=error)
    pager = client.query_databases(SQL, response_hook=hook).by_page()
    expected = CosmosHttpResponseError if error_type is CosmosHttpResponseError else RuntimeError
    with pytest.raises(expected) as raised:
        await _next_listing_page(pager, is_async)
    if error_type is CosmosHttpResponseError:
        assert raised.value is error
    else:
        assert raised.value.__cause__ is error
    with pytest.raises(RuntimeError, match="pager failed"):
        await _next_listing_page(pager, is_async)
    assert request_count(query_client) == 1
    hook.assert_called_once()


@pytest.mark.asyncio
async def test_hook_isolation_and_false_valued_callable_rust(query_client):
    """A hook object that reports itself as false still runs, and what it does to the
    headers does not change the pager.

    The hook clears its copy of the headers and replaces the client's saved response
    headers with a different continuation token. The pager's continuation token
    still comes from the page itself.
    """
    client, connection, _, is_async, _ = query_client
    calls = []

    class Hook:
        def __bool__(self):
            return False

        def __call__(self, headers):
            calls.append(dict(headers))
            headers.clear()
            connection.last_response_headers = CaseInsensitiveDict({"x-ms-continuation": "unrelated"})

    pager = client.query_databases(SQL, response_hook=Hook()).by_page()
    assert calls == []
    await _next_listing_page(pager, is_async)
    assert len(calls) == 1
    assert pager.continuation_token == "next-db-page"


@pytest.mark.asyncio
@pytest.mark.parametrize("rows", [[{"id": "sales"}], ["sales", 1, None, True, ["nested"]]])
async def test_query_projection_rows_are_not_forced_into_property_dicts_rust(query_client, rows):
    """Query results are returned as they are, even when they are not dictionaries.

    A query can select single values instead of whole databases, so rows can be
    strings, numbers, None, booleans, or lists. They are returned unchanged.
    """
    client, _, sender, is_async, _ = query_client
    sender._response = BackendResponse(
        status_code=200, headers=CaseInsensitiveDict(), body=json.dumps({"Databases": rows}).encode(),
    )
    assert await _next_listing_page(client.query_databases(SQL).by_page(), is_async) == rows


@pytest.mark.asyncio
async def test_current_path_query_does_not_use_old_query_code_rust(listing_client):
    """A database query on the current request path does not call the old query code.

    The old query functions on the connection are replaced with fakes that fail if
    called, and the query still returns a page.
    """
    client, connection, _, is_async = listing_client
    for name in ("QueryDatabases", "ReadDatabases", "_CosmosClientConnection__QueryFeed",
                 "_CosmosClientConnection__CheckAndUnifyQueryFormat"):
        setattr(connection, name, MagicMock(side_effect=AssertionError("old query code was called")))
    assert await _next_listing_page(client.query_databases(SQL).by_page(), is_async)


@pytest.mark.asyncio
async def test_empty_page_without_new_continuation_raises_error_rust(query_client):
    """An empty page whose continuation token is the same as the one sent raises an
    error instead of fetching again.

    Fetching again with the same token would ask for the same empty page, which
    could repeat forever. One request is sent.
    """
    client, _, sender, is_async, _ = query_client
    sender._response = BackendResponse(
        status_code=200, headers=CaseInsensitiveDict({"x-ms-continuation": "same"}),
        body=b'{"Databases":[]}',
    )
    with pytest.raises(BindingProtocolError, match="without continuation progress"):
        await _next_listing_page(client.query_databases(SQL).by_page("same"), is_async)
    assert request_count(query_client) == 1
