# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Tests for how container list and container query pages track their continuation
token.

Each pager keeps its own continuation token. A response hook, another listing, or a
second pager cannot change it. A failed pager stops and must be resumed from the
last token it delivered.
"""
import asyncio
from dataclasses import replace
from unittest.mock import MagicMock

import pytest
from common.test_query_containers_backend_unit import query_case, SQL  # pylint: disable=unused-import
from common.test_list_containers_backend_unit import listing_case, _page, _run, _drain  # pylint: disable=unused-import

from azure.core.utils import CaseInsensitiveDict
from azure.cosmos._backend.errors import BindingProtocolError
from azure.cosmos.exceptions import CosmosHttpResponseError


@pytest.fixture(name="metadata_case", params=["list", "query"])
def metadata_case_setup(query_case, request):  # pylint: disable=redefined-outer-name
    """Run each test against both `list_containers` and `query_containers`, for every
    client setup in `query_case`.
    """
    case = query_case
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


def test_hook_cannot_change_the_continuation_token_rust(metadata_case):
    """The hook sees the page's continuation token. Clearing the headers or changing
    the client's last response headers inside the hook does not change the token
    that the pager keeps.
    """
    case = metadata_case

    def hook(headers, results):
        assert results is result
        assert headers["x-ms-continuation"] == "next"
        headers.clear()
        case.connection.last_response_headers = CaseInsensitiveDict({"x-ms-continuation": "other-operation"})

    result = case.listing(response_hook=hook)
    pages = result.by_page()
    assert _next(case, pages) == [{"id": "c1"}]
    assert pages.continuation_token == "next"


def test_final_empty_page_clears_continuation_token_rust(metadata_case):
    """When the last page is empty and has no continuation token, the pager stops,
    clears its token, and still calls the hook for that page.
    """
    case = metadata_case
    case.responses["next"] = _page([])
    hook = MagicMock()
    pages = case.listing(response_hook=hook).by_page()
    assert _next(case, pages) == [{"id": "c1"}]
    assert pages.continuation_token == "next"
    with pytest.raises(StopAsyncIteration if case.is_async else StopIteration):
        _next(case, pages)
    assert pages.continuation_token is None
    assert hook.call_count == 2
    assert len(case.requests) == 2


def test_listing_inside_hook_keeps_outer_continuation_token_rust(metadata_case):
    """A hook can run a full listing of its own. The outer pager still keeps its own
    continuation token.
    """
    case = metadata_case
    if case.is_async:
        pytest.skip("Synchronous nested operation inside a synchronous response hook")

    def hook(headers, _results):
        assert headers["x-ms-continuation"] == "next"
        assert _drain(case, case.listing()) == [{"id": "c1"}, {"id": "c2"}]

    pages = case.listing(response_hook=hook).by_page()
    assert _next(case, pages) == [{"id": "c1"}]
    assert pages.continuation_token == "next"


def test_pager_resumed_from_saved_token_does_not_change_other_pagers_rust(metadata_case):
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


def test_empty_page_with_unchanged_continuation_token_is_an_error_rust(metadata_case):
    """An empty page that returns the same continuation token it was given raises an
    error after one request instead of looping forever. The pager then refuses
    further use without sending another request.
    """
    case = metadata_case
    case.responses["next"] = _page([], "next")
    pages = case.listing().by_page("next")
    with pytest.raises(BindingProtocolError, match="without continuation progress"):
        _next(case, pages)
    assert len(case.requests) == 1
    with pytest.raises(RuntimeError, match="pager failed"):
        _next(case, pages)
    assert len(case.requests) == 1


@pytest.mark.parametrize("hook_error", [StopIteration, StopAsyncIteration, ValueError])
def test_hook_failure_keeps_continuation_token_and_stops_pager_rust(metadata_case, hook_error):
    """If the hook fails on the second page, the error reaches the caller and the
    continuation token stays at the last delivered page. A hook that raises
    `StopIteration` or `StopAsyncIteration` is reported as a `RuntimeError` so it
    cannot silently end the loop. The pager then refuses further use without sending
    another request.
    """
    case = metadata_case
    hook = MagicMock()
    pages = case.listing(response_hook=hook).by_page()
    assert _next(case, pages) == [{"id": "c1"}]
    hook.side_effect = hook_error("response hook failed")
    with pytest.raises(ValueError if hook_error is ValueError else RuntimeError):
        _next(case, pages)
    assert pages.continuation_token == "next"
    assert len(case.requests) == 2
    with pytest.raises(RuntimeError, match="pager failed"):
        _next(case, pages)
    assert len(case.requests) == 2


@pytest.mark.parametrize("status", [429, 503])
def test_final_service_error_is_not_retried_again_rust(metadata_case, monkeypatch, status):
    """On the current request path, an error such as 429 or 503 is returned to the
    caller after one request. The old retry logic is not used.
    """
    case = metadata_case
    if not case.current_request_path:
        pytest.skip("The explicitly selected legacy backend retains its HTTP retry policy")
    from azure.cosmos import _retry_utility
    from azure.cosmos.aio import _retry_utility_async

    old_retry = MagicMock(side_effect=AssertionError("Metadata paging used the old retry logic"))
    monkeypatch.setattr(_retry_utility, "Execute", old_retry)
    monkeypatch.setattr(_retry_utility_async, "ExecuteAsync", old_retry)
    case.responses[""] = _page([], status=status)
    with pytest.raises(CosmosHttpResponseError) as raised:
        _drain(case, case.listing())
    assert raised.value.status_code == status
    assert len(case.requests) == 1
    old_retry.assert_not_called()


def test_query_projection_is_not_forced_to_resource_dictionaries_rust(metadata_case):
    """A container query can return plain values such as strings, numbers or nulls.
    They are returned as they are, not turned into dictionaries.
    """
    case = metadata_case
    if not case.query:
        pytest.skip("Scalar rows are a query projection, not a resource listing")
    case.responses[""] = replace(_page([]), body=b'{"DocumentCollections":["c1",2,null]}')
    assert _drain(case, case.listing()) == ["c1", 2, None]


@pytest.mark.asyncio
async def test_async_cancellation_stops_page_work_and_stops_pager_rust(metadata_case):
    """Cancelling an async page fetch stops the work in progress. The pager clears its
    token and refuses further use.
    """
    case = metadata_case
    if not case.current_request_path or not case.is_async:
        pytest.skip("Async Rust cancellation")
    entered = asyncio.Event()
    stopped = asyncio.Event()

    async def fake_fetch_pages(prepared, *, deadline=None):
        assert prepared.op == ("query_containers" if case.query else "list_containers")
        assert deadline is None
        try:
            entered.set()
            await asyncio.Future()
            yield _page([])
        finally:
            stopped.set()

    case.connection._backend.execute_pages = fake_fetch_pages
    pages = case.listing().by_page()
    task = asyncio.create_task(pages.__anext__())
    await entered.wait()
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert stopped.is_set()
    assert pages.continuation_token is None
    with pytest.raises(RuntimeError, match="pager failed"):
        await pages.__anext__()
