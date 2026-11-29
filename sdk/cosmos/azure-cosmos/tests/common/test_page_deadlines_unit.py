# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Tests for fetching one page of results with an optional time limit, in both the sync
and async clients.

They check the arguments passed to each page function, how its result becomes a
page, and how its errors and cancellation reach the caller.
"""
import asyncio
from common.async_test_helpers import run_async
import time
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from azure.cosmos._backend import binding_adapter as sync_adapter_module
from azure.cosmos.aio._backend import binding_adapter as async_adapter_module
from azure.cosmos._backend.contracts import PreparedPageRequest
from azure.cosmos._backend.operations import STATELESS_PAGE_BINDING_FUNCTION_NAMES, RETAINED_PAGE_BINDING_FUNCTION_NAMES
from azure.cosmos._backend.binding_adapter import build_binding_request_from_page
from azure.cosmos.exceptions import CosmosClientTimeoutError


@pytest.mark.parametrize("async_mode", [False, True])
@pytest.mark.parametrize("time_limit", ["none", "future", "expired"])
@pytest.mark.parametrize("uses_cursor,op,method", [
    (cursor, op, method)
    for cursor, methods in ((False, STATELESS_PAGE_BINDING_FUNCTION_NAMES), (True, RETAINED_PAGE_BINDING_FUNCTION_NAMES))
    for op, method in methods.items()
])
def test_every_page_call_passes_cursor_and_time_limit_rust(
    monkeypatch, async_mode, time_limit, uses_cursor, op, method
):
    """Each page operation, sync and async, passes the right arguments and returns the
    page correctly.

    * Operations that keep a cursor between pages pass that cursor as an extra
      argument.
    * With a time limit, the remaining time is passed as `timeout_seconds`.
    * If the time limit has already passed, `CosmosClientTimeoutError` is raised and
      the page function is never called.
    * The page keeps the status code, sub-status, body, diagnostics, headers and
      continuation token.
    """
    module = async_adapter_module if async_mode else sync_adapter_module
    cls = module.AsyncBindingAdapter if async_mode else module.BindingAdapter
    adapter = cls("https://paging.invalid", master_key="test-key")
    get_handle = AsyncMock(return_value="handle") if async_mode else MagicMock(return_value="handle")
    monkeypatch.setattr(adapter, "_ensure_driver_handle", get_handle)
    response = (206, 7, {"x-ms-continuation": "next", "x-custom": "value"}, b"{}", {"elapsed": 2})
    fake_page_call = (AsyncMock if async_mode else MagicMock)(return_value=response)
    monkeypatch.setattr(module, "_rust_module", SimpleNamespace(
        **{method + ("_async" if async_mode else ""): fake_page_call}
    ))
    prepared = PreparedPageRequest(
        op=op, container_link="dbs/d/colls/c", query="SELECT * FROM c", change_feed={},
        cursor=SimpleNamespace(has_more=False, continuation_supported=True) if uses_cursor else None,
    )
    deadline = None if time_limit == "none" else time.monotonic() + (-1 if time_limit == "expired" else 10)

    async def collect():
        return [page async for page in adapter.execute_pages(prepared, deadline=deadline)]

    def run():
        return asyncio.run(collect()) if async_mode else list(adapter.execute_pages(prepared, deadline=deadline))

    if time_limit == "expired":
        with pytest.raises(CosmosClientTimeoutError):
            run()
        fake_page_call.assert_not_called()
    else:
        pages = run()
        assert len(pages) == 1
        page = pages[0]
        assert (page.status_code, page.sub_status, page.body, page.diagnostics) == (
            206, 7, b"{}", {"elapsed": 2}
        )
        assert page.continuation == "next"
        assert page.headers["x-custom"] == "value"
        assert page.has_more is (
            False if uses_cursor and op in ("query_items", "read_items", "read_all_items") else None
        )
        assert page.continuation_supported is True
        args, kwargs = fake_page_call.call_args
        assert args[0] == "handle"
        assert args[1].op == op
        assert len(args) == (3 if uses_cursor else 2)
        if uses_cursor:
            assert args[2] is prepared.cursor
        if deadline is not None:
            assert 0 < kwargs["timeout_seconds"] <= 10
        else:
            assert kwargs == ({"timeout_seconds": None} if uses_cursor else {})


@pytest.mark.parametrize("async_mode", [False, True])
@pytest.mark.parametrize("has_deadline", [False, True])
@pytest.mark.parametrize("error_kind", ["timeout", "unsupported", "transport", "cancelled"])
def test_page_error_translation_preserves_cause_and_cancellation_rust(
    monkeypatch, async_mode, has_deadline, error_kind
):
    """Errors from a page call are turned into SDK errors, and the original error is
    kept.

    * `TimeoutError` becomes `CosmosClientTimeoutError` only when a time limit was
      set; otherwise it is raised unchanged.
    * An unsupported-query error becomes `UnsupportedQueryError`.
    * A network error becomes `ServiceResponseError`.
    * Cancellation is raised unchanged.

    When an error is converted, the original error is its `__cause__`. The page
    function is called only once.
    """
    from azure.core.exceptions import ServiceResponseError
    from azure.cosmos._backend.errors import UnsupportedQueryError

    class FakeUnsupportedQueryError(Exception):
        pass

    class FakeTransportError(Exception):
        pass

    error = {
        "timeout": TimeoutError,
        "unsupported": FakeUnsupportedQueryError,
        "transport": FakeTransportError,
        "cancelled": asyncio.CancelledError,
    }[error_kind]("page call failed")
    module = async_adapter_module if async_mode else sync_adapter_module
    cls = module.AsyncBindingAdapter if async_mode else module.BindingAdapter
    adapter = cls("https://paging.invalid", master_key="test-key")
    mock = AsyncMock if async_mode else MagicMock
    monkeypatch.setattr(adapter, "_ensure_driver_handle", mock(return_value="handle"))
    fake_page_call = mock(side_effect=error)
    method = "list_databases_async" if async_mode else "list_databases"
    monkeypatch.setattr(module, "_rust_module", SimpleNamespace(**{method: fake_page_call}))
    monkeypatch.setattr(module, "_UNSUPPORTED_QUERY_ERROR", FakeUnsupportedQueryError)
    monkeypatch.setattr(module, "_DRIVER_TRANSPORT_ERROR", FakeTransportError)
    prepared = PreparedPageRequest(op="list_databases", container_link="")
    deadline = time.monotonic() + 10 if has_deadline else None
    expected = {
        "timeout": CosmosClientTimeoutError if has_deadline else TimeoutError,
        "unsupported": UnsupportedQueryError,
        "transport": ServiceResponseError,
        "cancelled": asyncio.CancelledError,
    }[error_kind]

    async def collect():
        return [page async for page in adapter.execute_pages(prepared, deadline=deadline)]

    with pytest.raises(expected) as caught:
        if async_mode:
            run_async(collect())
        else:
            list(adapter.execute_pages(prepared, deadline=deadline))
    if error_kind == "cancelled" or (error_kind == "timeout" and not has_deadline):
        assert caught.value is error
    else:
        assert caught.value.__cause__ is error
    assert fake_page_call.call_count == 1


def test_async_page_cancellation_stops_pending_page_call_rust(monkeypatch):
    """Cancelling an async page fetch that is still waiting also cancels the page call,
    and its cleanup code runs.
    """
    adapter = async_adapter_module.AsyncBindingAdapter("https://paging.invalid", master_key="test-key")
    monkeypatch.setattr(adapter, "_ensure_driver_handle", AsyncMock(return_value="handle"))

    async def run():
        entered, stopped = asyncio.Event(), asyncio.Event()

        async def fake_page_call(*args, **kwargs):
            entered.set()
            try:
                await asyncio.Future()
            finally:
                stopped.set()

        monkeypatch.setattr(async_adapter_module, "_rust_module", SimpleNamespace(list_databases_async=fake_page_call))
        pages = adapter.execute_pages(PreparedPageRequest(op="list_databases", container_link=""))
        pending = asyncio.create_task(pages.__anext__())
        try:
            await asyncio.wait_for(entered.wait(), timeout=1)
            pending.cancel()
            with pytest.raises(asyncio.CancelledError):
                await pending
            assert stopped.is_set()
        finally:
            pending.cancel()
            await asyncio.gather(pending, return_exceptions=True)
            await pages.aclose()

    asyncio.run(run())


@pytest.mark.parametrize("async_mode", [False, True])
@pytest.mark.parametrize("op,method", list(STATELESS_PAGE_BINDING_FUNCTION_NAMES.items()))
def test_installed_page_functions_check_handle_before_timeout_rust(op, method, async_mode):
    """The installed page functions reject a value that is not a client handle with
    `TypeError`, even when the timeout is zero.
    """
    from azure.cosmos import _rust

    link = "" if "databases" in op else "dbs/d" if "containers" in op else "dbs/d/colls/c"
    prepared = build_binding_request_from_page(
        PreparedPageRequest(op=op, container_link=link, query="SELECT * FROM c")
    )
    call = getattr(_rust, method + ("_async" if async_mode else ""))
    with pytest.raises(TypeError, match="_DriverHandle"):
        call("not-a-handle", prepared, timeout_seconds=0)
