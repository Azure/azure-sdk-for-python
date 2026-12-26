# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Tests for how container list and container query pages track their continuation
token.

Each pager keeps its own continuation token. Changing the returned headers, running
another listing, or using a second pager cannot change it. A failed pager stops and
must be resumed from the last token it delivered.
"""
import asyncio
import json
from types import SimpleNamespace

import pytest
from common.async_test_helpers import run_async

from azure.core.utils import CaseInsensitiveDict
from azure.cosmos import CosmosClient
from azure.cosmos.aio import CosmosClient as AsyncCosmosClient
from azure.cosmos.exceptions import CosmosHttpResponseError

SQL = "SELECT * FROM c"


def _page(ids, continuation=None, status=200, body=None):
    """Build one fake feed page holding the named containers.

    The containers are under the `DocumentCollections` key, which is where a
    container feed puts them. The activity id is set from the container names, so a
    test can tell pages apart in the response headers.
    """
    headers = {"x-ms-request-charge": "2", "x-ms-activity-id": ",".join(ids) or "empty"}
    if continuation:
        headers["x-ms-continuation"] = continuation
    if body is None:
        body = json.dumps({"DocumentCollections": [{"id": value} for value in ids]}).encode()
    return (status, 0, headers, body, None)


@pytest.fixture(params=["sync", "async"])
def listing_case(request, monkeypatch):
    """Build a container listing for the sync or async client.

    By default the feed has two pages: one container with a continuation token, then
    one more container without a token. Tests can replace either page, for example
    with an empty page or an error page, or set `failure` so the next fetch raises.

    Every request is recorded, so tests can check that a failure is not retried.
    """
    is_async = request.param.startswith("async")
    client = (AsyncCosmosClient if is_async else CosmosClient)("https://example.invalid:443/", "ZmFrZQ==")
    connection = client.client_connection
    case = SimpleNamespace(
        client=client, connection=connection, is_async=is_async, requests=[], failure=None,
        responses={"": _page(["c1"], "next"), "next": _page(["c2"])},
    )

    def response(prepared):
        case.requests.append(prepared)
        if case.failure is not None:
            raise case.failure
        return case.responses[prepared.settings.query.continuation or ""]

    def send_raw(_connection, prepared, _deadline, _telemetry, **_options):
        return response(prepared)

    async def send_raw_async(_connection, prepared, _deadline, _telemetry, **_options):
        return response(prepared)

    monkeypatch.setattr(connection.item_client, "_send_raw", send_raw)
    monkeypatch.setattr(connection.item_client, "_send_raw_async", send_raw_async)
    case.database = client.get_database_client("db1")
    yield case
    if is_async:
        run_async(client.close())
    else:
        client.close()


def _run(case, sync_call, async_call):
    """Run whichever of the two versions matches the client under test."""
    return run_async(async_call()) if case.is_async else sync_call()


def _drain(case, pager):
    """Walk the whole feed to the end and return every container it yielded."""
    async def collect():
        return [item async for item in pager]
    return _run(case, lambda: list(pager), collect)


@pytest.fixture(name="metadata_case", params=["list", "query"])
def metadata_case_setup(listing_case, request):  # pylint: disable=redefined-outer-name
    """Run each test against both `list_containers` and `query_containers`, for every
    client setup in `listing_case`.
    """
    case = listing_case
    case.query = request.param == "query"
    case.listing = (
        (lambda **kwargs: case.database.query_containers(SQL, **kwargs))
        if case.query else case.database.list_containers
    )
    return case


def _next(case, pages):
    """Fetch the next page from `pages` and return its items as a list, for a sync or
    async client.
    """
    async def consume():
        return [item async for item in await pages.__anext__()]
    return _run(case, lambda: list(next(pages)), consume)


def test_strategy_snapshot_reaches_every_metadata_page(metadata_case):
    options = {"read_consistency_strategy": "LatestCommitted"}
    pages = metadata_case.listing(**options).by_page()
    assert _next(metadata_case, pages) == [{"id": "c1"}]
    options["read_consistency_strategy"] = "Default"
    assert _next(metadata_case, pages) == [{"id": "c2"}]
    assert [request.settings.read_consistency_strategy for request in metadata_case.requests] == [
        "LatestCommitted", "LatestCommitted"
    ]


def test_returned_headers_cannot_change_the_continuation_token(metadata_case):
    """The page's headers include its continuation token. Clearing the returned
    headers or changing the client's last response headers does not change the
    token that the pager keeps.
    """
    case = metadata_case
    result = case.listing()
    pages = result.by_page()
    assert _next(case, pages) == [{"id": "c1"}]
    headers = result.get_response_headers()
    assert headers["x-ms-continuation"] == "next"
    headers.clear()
    case.connection.last_response_headers = CaseInsensitiveDict({"x-ms-continuation": "other-operation"})
    assert pages.continuation_token == "next"
    assert result.get_response_headers()["x-ms-continuation"] == "next"
    assert _next(case, pages) == [{"id": "c2"}]


def test_final_empty_page_clears_continuation_token(metadata_case):
    """When the last page is empty and has no continuation token, the pager stops,
    clears its token, and reports the headers of that last response.
    """
    case = metadata_case
    case.responses["next"] = _page([])
    result = case.listing()
    pages = result.by_page()
    assert _next(case, pages) == [{"id": "c1"}]
    assert pages.continuation_token == "next"
    with pytest.raises(StopAsyncIteration if case.is_async else StopIteration):
        _next(case, pages)
    assert pages.continuation_token is None
    assert result.get_response_headers()["x-ms-activity-id"] == "empty"
    assert len(case.requests) == 2


def test_listing_between_pages_keeps_outer_continuation_token(metadata_case):
    """A full listing run between two pages of another pager does not change the
    outer pager's continuation token or headers.
    """
    case = metadata_case
    result = case.listing()
    pages = result.by_page()
    assert _next(case, pages) == [{"id": "c1"}]
    assert _drain(case, case.listing()) == [{"id": "c1"}, {"id": "c2"}]
    assert pages.continuation_token == "next"
    assert result.get_response_headers()["x-ms-activity-id"] == "c1"
    assert _next(case, pages) == [{"id": "c2"}]


@pytest.mark.parametrize("listing_case", ["sync"], indirect=True)
def test_direct_listing_does_not_hide_a_failed_second_page(listing_case):
    case = listing_case
    case.responses[""] = _page(["db1"], "next", body=b'{"Databases":[{"id":"db1"}]}')
    case.responses["next"] = _page([], status=503)
    pager = case.client.list_databases()
    assert next(pager) == {"id": "db1"}
    with pytest.raises(CosmosHttpResponseError):
        next(pager)
    with pytest.raises(RuntimeError, match="page iterator failed"):
        next(pager)
    assert pager.get_response_headers()["x-ms-continuation"] == "next"
    assert len(case.requests) == 2


@pytest.mark.parametrize("skip_empty", [False, True])
def test_page_failure_keeps_continuation_token_and_stops_pager(metadata_case, skip_empty):
    """If the second page fails, the error reaches the caller and the continuation
    token stays at the last delivered page. The pager then refuses further use
    without sending another request.
    """
    case = metadata_case
    if skip_empty:
        case.responses["next"] = _page([], "after-empty")
    case.responses["after-empty" if skip_empty else "next"] = _page([], status=503)
    pager = case.listing()
    pages = pager.by_page()
    assert _next(case, pages) == [{"id": "c1"}]
    headers = dict(pager.get_response_headers())
    delivered = pager.diagnostics
    assert delivered.activity_id == headers["x-ms-activity-id"] == "c1"
    with pytest.raises(CosmosHttpResponseError) as raised:
        _next(case, pages)
    assert raised.value.status_code == 503
    assert raised.value.diagnostics.status_code == 503
    assert pages.continuation_token == "next"
    assert pager.get_response_headers() == headers
    assert pager.diagnostics is delivered
    expected_requests = 3 if skip_empty else 2
    assert len(case.requests) == expected_requests
    with pytest.raises(RuntimeError, match="page iterator failed; start a new iterator to resume"):
        _next(case, pages)
    assert len(case.requests) == expected_requests


def test_pager_resumed_from_saved_token_does_not_change_other_pagers(metadata_case):
    """A pager resumed from a saved token and a pager started from the beginning move
    forward on their own without affecting each other.
    """
    case = metadata_case
    result = case.listing()
    resumed = result.by_page("next")
    original = result.by_page()
    assert _next(case, original) == [{"id": "c1"}]
    assert _next(case, resumed) == [{"id": "c2"}]
    assert resumed.continuation_token is None
    assert original.continuation_token == "next"
    assert _next(case, original) == [{"id": "c2"}]


def _stop(case):
    return StopAsyncIteration if case.is_async else StopIteration


def test_page_charge_includes_skipped_empty_responses(metadata_case):
    """The service can return an empty page before the page that holds results. The
    pager skips the empty one, and the page it returns reports the charge of both
    responses (2 + 2 RU). The other headers come from the response that held the
    results.
    """
    case = metadata_case
    case.responses[""] = _page([], "next")
    result = case.listing()
    pages = result.by_page()
    assert _next(case, pages) == [{"id": "c2"}]
    headers = result.get_response_headers()
    assert float(headers["x-ms-request-charge"]) == 4
    assert headers["x-ms-activity-id"] == "c2"
    assert "x-ms-continuation" not in headers
    assert len(case.requests) == 2


@pytest.mark.parametrize("missing", ["", "next"], ids=["empty-response", "response-with-results"])
def test_page_omits_incomplete_charge(metadata_case, missing):
    case = metadata_case
    case.responses[""] = _page([], "next")
    case.responses["next"] = _page(["c2"], "last")
    case.responses["last"] = _page(["c3"])
    del case.responses[missing][2]["x-ms-request-charge"]
    result = case.listing()
    pages = result.by_page()
    assert _next(case, pages) == [{"id": "c2"}]
    headers = result.get_response_headers()
    assert "x-ms-request-charge" not in headers
    assert result.diagnostics.request_charge is None
    assert headers["x-ms-activity-id"] == "c2"
    assert _next(case, pages) == [{"id": "c3"}]
    assert float(result.get_response_headers()["x-ms-request-charge"]) == result.diagnostics.request_charge == 2


def test_page_charge_does_not_carry_over_to_the_next_page(metadata_case):
    """Each page reports only its own charge, not a running total for the listing."""
    case = metadata_case
    result = case.listing()
    pages = result.by_page()
    for expected in ([{"id": "c1"}], [{"id": "c2"}]):
        assert _next(case, pages) == expected
        assert float(result.get_response_headers()["x-ms-request-charge"]) == 2


def test_trailing_empty_response_charge_is_reported_after_the_last_page(metadata_case):
    """When the request that finds the end of the feed returns no results, its charge
    is still available after iteration stops. It replaces the previous page's charge
    instead of being added to it.
    """
    case = metadata_case
    case.responses["next"] = _page([])
    result = case.listing()
    pages = result.by_page()
    assert _next(case, pages) == [{"id": "c1"}]
    with pytest.raises(_stop(case)):
        _next(case, pages)
    headers = result.get_response_headers()
    assert float(headers["x-ms-request-charge"]) == 2
    assert headers["x-ms-activity-id"] == "empty"
    assert len(case.requests) == 2


def test_feed_with_only_empty_responses_reports_their_total_charge(metadata_case):
    """A listing whose responses are all empty yields no pages, but its charge is
    available after iteration stops.
    """
    case = metadata_case
    case.responses[""] = _page([], "next")
    case.responses["next"] = _page([])
    result = case.listing()
    assert _drain(case, result) == []
    assert float(result.get_response_headers()["x-ms-request-charge"]) == 4
    assert len(case.requests) == 2


def test_asking_again_after_the_end_sends_no_request_and_keeps_headers(metadata_case):
    """Once the feed has ended, asking for another page sends no request and does not
    change the reported headers or charge.
    """
    case = metadata_case
    result = case.listing()
    pages = result.by_page()
    assert _next(case, pages) == [{"id": "c1"}]
    assert _next(case, pages) == [{"id": "c2"}]
    before = dict(result.get_response_headers())
    for _ in range(2):
        with pytest.raises(_stop(case)):
            _next(case, pages)
    assert dict(result.get_response_headers()) == before
    assert len(case.requests) == 2


def test_empty_page_with_unchanged_continuation_token_is_an_error(metadata_case):
    """An empty page that returns the same continuation token it was given raises an
    error after one request instead of looping forever. The pager then refuses
    further use without sending another request.
    """
    case = metadata_case
    case.responses["next"] = _page([], "next")
    pages = case.listing().by_page("next")
    with pytest.raises(RuntimeError, match="without continuation progress"):
        _next(case, pages)
    assert len(case.requests) == 1
    with pytest.raises(RuntimeError, match="page iterator failed"):
        _next(case, pages)
    assert len(case.requests) == 1


@pytest.mark.parametrize("status", [429, 503])
def test_final_service_error_is_not_retried_again(metadata_case, status):
    """Return the driver's final error without sending a second request."""
    case = metadata_case
    case.responses[""] = _page([], status=status)
    with pytest.raises(CosmosHttpResponseError) as raised:
        _drain(case, case.listing())
    assert raised.value.status_code == status
    assert len(case.requests) == 1


@pytest.mark.parametrize("metadata_case", ["query"], indirect=True)
def test_query_projection_is_not_forced_to_resource_dictionaries(metadata_case):
    """A container query can return plain values such as strings, numbers or nulls.
    They are returned as they are, not turned into dictionaries.
    """
    case = metadata_case
    case.responses[""] = _page([], body=b'{"DocumentCollections":["c1",2,null]}')
    assert _drain(case, case.listing()) == ["c1", 2, None]


@pytest.mark.asyncio
@pytest.mark.parametrize("listing_case", ["async"], indirect=True)
async def test_async_cancellation_stops_page_work_and_stops_pager(metadata_case):
    """Cancelling an async page fetch stops the work in progress. The pager clears its
    token and refuses further use.
    """
    case = metadata_case
    entered = asyncio.Event()
    stopped = asyncio.Event()

    async def fake_send_raw_async(_connection, prepared, deadline, _telemetry, **_options):
        assert prepared.op == ("query_containers" if case.query else "list_containers")
        assert deadline is None
        try:
            entered.set()
            await asyncio.Future()
            return _page([])
        finally:
            stopped.set()

    case.connection.item_client._send_raw_async = fake_send_raw_async
    pages = case.listing().by_page()
    task = asyncio.create_task(pages.__anext__())
    await entered.wait()
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert stopped.is_set()
    assert pages.continuation_token is None
    with pytest.raises(RuntimeError, match="page iterator failed"):
        await pages.__anext__()
