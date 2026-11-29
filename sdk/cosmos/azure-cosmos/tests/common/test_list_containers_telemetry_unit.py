# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Tracing and telemetry tests for listing and querying containers.

Each page request made by `DatabaseProxy.list_containers` or
`DatabaseProxy.query_containers` should create one fetch span and one completion
record for telemetry handlers. These tests check the span names and parents, the
request diagnostics added to each span, error and cancellation handling, and that
telemetry for one listing never mixes with another operation.
"""

import asyncio
import builtins
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from dataclasses import replace
from functools import partial
import json
import time
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest

pytest.importorskip("opentelemetry.sdk.trace")
# pylint: disable=wrong-import-position
from opentelemetry import trace
from opentelemetry.sdk.trace.sampling import ALWAYS_OFF
from telemetry.test_rust_telemetry_unit import (  # pylint: disable=unused-import
    FakeTransportError,
    attempt_spans,
    contribution_response,
    recording_setup,
)
from common.container_feed_stubs import (
    _new_sync_connection,
    _new_async_connection,
)
from common.test_list_databases_telemetry_unit import FakeUnsupportedQueryError
from azure.core.exceptions import ServiceResponseError
from azure.core.settings import settings
from azure.cosmos import _telemetry as telemetry
from azure.cosmos._backend import binding_adapter as sync_adapter_module
from azure.cosmos._backend.errors import BindingProtocolError, UnsupportedQueryError
from azure.cosmos._helpers._client_context import CosmosClientContext
from azure.cosmos.database import DatabaseProxy
from azure.cosmos.aio._database import DatabaseProxy as AsyncDatabaseProxy
from azure.cosmos.aio._backend import binding_adapter as async_adapter_module
from azure.cosmos.exceptions import (
    CosmosClientTimeoutError,
    CosmosResourceNotFoundError,
)

# pylint: enable=wrong-import-position


@pytest.fixture(name="container_operation", params=["list_containers", "query_containers"])
def container_operation_setup(request):
    """Run each test against both `list_containers` and `query_containers`."""
    return request.param


@pytest.mark.parametrize("enabled", [False, True])
def test_call_tracing_options_apply_to_container_page_spans(listing, recording, enabled):
    """Tracing options and attributes passed to the call override the global setting
    and the client attributes for every span made by a page request.
    """
    setup = listing
    settings.tracing_enabled = not enabled
    setup.database._client_context = replace(
        setup.database._client_context, tracing_attributes={"bank.component": "orders"}
    )
    pager = setup.create_iterable(
        tracing_attributes={"bank.component": "catalog"},
        tracing_options={"enabled": enabled, "attributes": {"bank.page": "first"}},
    )
    assert not setup.calls and not fetch_spans(recording) and not attempt_spans(recording)
    recording.exporter.clear()
    assert setup.next(pager.by_page()) == [{"id": "orders"}]
    assert len(setup.calls) == 1 and setup.calls[0][1] is enabled
    spans = recording.exporter.get_finished_spans()
    assert len(spans) == (3 if enabled else 0)
    for span in spans:
        assert span.attributes["bank.component"] == "catalog"
        assert span.attributes["bank.page"] == "first"


@pytest.fixture(name="listing", params=["sync", "async"])
def container_listing_setup(request, recording, monkeypatch, container_operation):  # pylint: disable=unused-argument
    """Build a database client whose container page requests go to a fake sender.

    The fake returns two pages, `orders` then `archive`, and records every request,
    whether request diagnostics were asked for, and the timeout sent. Tests can
    change its status code, raise an error, return a malformed body, or pause an
    async request. The old request path fails the test if it is used.
    """
    asynchronous = request.param == "async"
    connection = _new_async_connection() if asynchronous else _new_sync_connection()
    monkeypatch.setattr(
        connection,
        "_CosmosClientConnection__Get",
        (AsyncMock if asynchronous else Mock)(side_effect=AssertionError("The old request path must not be used")),
    )
    module = async_adapter_module if asynchronous else sync_adapter_module
    adapter_type = async_adapter_module.AsyncBindingAdapter if asynchronous else sync_adapter_module.BindingAdapter
    adapter = adapter_type("https://example.documents.azure.com", master_key="unused")
    monkeypatch.setattr(
        adapter,
        "_ensure_driver_handle",
        (AsyncMock(return_value="client-handle") if asynchronous else Mock(return_value="client-handle")),
    )
    monkeypatch.setattr(module, "_DRIVER_TRANSPORT_ERROR", FakeTransportError)
    monkeypatch.setattr(module, "_UNSUPPORTED_QUERY_ERROR", FakeUnsupportedQueryError)
    connection._backend = adapter
    seen = []
    database = (AsyncDatabaseProxy if asynchronous else DatabaseProxy)(
        connection,
        "sales",
        _client_context=CosmosClientContext(
            adapter,
            response_state=connection._response_state,
            telemetry_handlers=(telemetry.CompletionHandler(seen.append),),
        ),
    )
    setup = SimpleNamespace(
        database=database,
        adapter=adapter,
        connection=connection,
        asynchronous=asynchronous,
        seen=seen,
        calls=[],
        states=[],
        error=None,
        error_has_diagnostics=True,
        status=200,
        gate=None,
        pages={None: ([{"id": "orders"}], "next"), "next": ([{"id": "archive"}], None)},
        transform=lambda value: value,
        malformed=False,
        operation=container_operation,
        create_iterable=(
            database.list_containers
            if container_operation == "list_containers"
            else partial(database.query_containers, "SELECT * FROM root r")
        ),
    )

    def start(handle, prepared, include_attempts, timeout_seconds):
        assert handle == "client-handle"
        setup.calls.append((prepared, include_attempts, timeout_seconds))
        setup.states.append(telemetry._OPERATION.get())

    def finish(prepared, include_attempts):
        _, payload = contribution_response(5, time.time_ns())
        if setup.error:
            if include_attempts and setup.error_has_diagnostics:
                setup.error._cosmos_attempt_payload = payload
            raise setup.error
        rows, continuation = setup.pages[prepared.settings.query.continuation]
        headers = {"x-ms-activity-id": str(len(setup.calls)), "x-ms-request-charge": "5"}
        if continuation:
            headers["x-ms-continuation"] = continuation
        body = {"DocumentCollections": rows} if setup.status == 200 else {"message": "missing"}
        result = setup.transform(
            (
                (
                    setup.status,
                    0,
                    headers,
                    b"invalid-json" if setup.malformed else json.dumps(body).encode(),
                    None,
                ),
                payload,
            )
        )
        return result if include_attempts else result[0]

    def fake_list_page(handle, prepared, *, include_attempts=False, timeout_seconds=None):
        start(handle, prepared, include_attempts, timeout_seconds)
        return finish(prepared, include_attempts)

    async def fake_list_page_async(handle, prepared, *, include_attempts=False, timeout_seconds=None):
        start(handle, prepared, include_attempts, timeout_seconds)
        if setup.gate:
            setup.gate.set()
            await asyncio.Future()
        await asyncio.sleep(0)
        return finish(prepared, include_attempts)

    monkeypatch.setattr(
        module,
        "_rust_module",
        SimpleNamespace(
            **{
                "list_containers_async" if asynchronous else "list_containers": (
                    fake_list_page_async if asynchronous else fake_list_page
                ),
                "query_containers_async" if asynchronous else "query_containers": (
                    fake_list_page_async if asynchronous else fake_list_page
                ),
            }
        ),
    )

    async def next_async(pages):
        return [row async for row in await pages.__anext__()]

    setup.next = lambda pages: (asyncio.run(next_async(pages)) if asynchronous else list(next(pages)))
    setup.next_async = next_async
    return setup


def fetch_spans(recording):
    """Return the finished spans created for container page requests."""
    return [
        s
        for s in recording.exporter.get_finished_spans()
        if s.name
        in (
            "DatabaseProxy.list_containers.fetch",
            "DatabaseProxy.query_containers.fetch",
        )
    ]


@pytest.mark.parametrize("mode", ["enabled", "disabled", "handler-only", "sampled-out", "no-handlers"])
@pytest.mark.parametrize("timeout", [None, 10])
def test_container_listing_records_each_page_and_calls_hook_once_per_page(listing, recording, mode, timeout):
    """Each page request gets one fetch span, one completion record, and one response
    hook call.

    * Creating the pager sends nothing.
    * Each fetch span's parent is the span that was current when the page was read,
      including when resuming from a continuation token.
    * The hook runs before the completion record for that page, even if the hook
      object is falsy.
    * Request diagnostics are collected only when a span or a handler needs them.
    * The timeout reaches every request when one is set.
    """
    setup = listing
    if mode in ("disabled", "handler-only"):
        settings.tracing_enabled = False
    if mode == "sampled-out":
        recording.provider.sampler = ALWAYS_OFF
    collect = mode in ("enabled", "handler-only", "no-handlers")
    setup.database._client_context = replace(
        setup.database._client_context,
        telemetry_handlers=(
            ()
            if mode == "no-handlers"
            else (telemetry.CompletionHandler(setup.seen.append, collect_attempts=mode == "handler-only"),)
        ),
    )
    hooks = []

    class Hook:
        def __bool__(self):
            return False

        def __call__(self, headers, result):
            assert result is iterable
            if mode != "no-handlers":
                assert len(setup.seen) == len(hooks)
            hooks.append(dict(headers))
            headers.clear()

    with trace.get_tracer("customer").start_as_current_span("prepare") as producer:
        iterable = setup.create_iterable(max_item_count=1, timeout=timeout, response_hook=Hook())
    assert not setup.calls and not setup.seen and not fetch_spans(recording)
    pages = iterable.by_page()
    parents = []
    for expected in ([{"id": "orders"}], [{"id": "archive"}]):
        with trace.get_tracer("customer").start_as_current_span("consume") as consumer:
            assert setup.next(pages) == expected
            parents.append(consumer.get_span_context().span_id)
            assert trace.get_current_span() is consumer
        assert telemetry._OPERATION.get() is None
        assert setup.states[-1] is None or setup.states[-1].closed
    assert pages.continuation_token is None
    with pytest.raises(StopAsyncIteration if setup.asynchronous else StopIteration):
        setup.next(pages)
    with trace.get_tracer("customer").start_as_current_span("resume") as consumer:
        assert setup.next(iterable.by_page("next")) == [{"id": "archive"}]
        parents.append(consumer.get_span_context().span_id)
    assert len(setup.calls) == len(hooks) == 3
    assert all(call[0].op == setup.operation and call[0].container_link == "dbs/sales" for call in setup.calls)
    assert all(call[1] == collect for call in setup.calls)
    assert all((call[2] is None) == (timeout is None) for call in setup.calls)
    assert len(setup.seen) == (0 if mode == "no-handlers" else 3)
    for completion in setup.seen:
        assert completion.operation == setup.operation and completion.outcome == "success"
        assert (completion.diagnostics is not None) == collect
    fetch = fetch_spans(recording)
    assert len(fetch) == (3 if mode in ("enabled", "no-handlers") else 0)
    if fetch:
        creation = [s for s in recording.exporter.get_finished_spans() if s.name == f"DatabaseProxy.{setup.operation}"]
        assert creation[0].parent.span_id == producer.context.span_id
        assert all(span.name == f"DatabaseProxy.{setup.operation}.fetch" for span in fetch)
        assert [s.parent.span_id for s in fetch] == parents
        for span in fetch:
            assert span.attributes["azure.cosmosdb.operation.request_count"] == 5
            assert len([s for s in attempt_spans(recording) if s.parent.span_id == span.context.span_id]) == 2
    setup.connection._CosmosClientConnection__Get.assert_not_called()


@pytest.mark.parametrize("terminal", [False, True])
def test_container_listing_empty_pages_are_successes(listing, recording, monkeypatch, terminal):
    """An empty page with a continuation token makes the pager fetch the next page in
    the same call, under the same deadline, so the remaining timeout can only
    shrink. Every request, empty or not, is recorded as a success.
    """
    setup = listing
    deadlines = []
    original = setup.adapter.execute_pages

    def execute_pages(*args, **kwargs):
        deadlines.append(kwargs["deadline"])
        return original(*args, **kwargs)

    monkeypatch.setattr(setup.adapter, "execute_pages", execute_pages)
    setup.pages[None] = ([], None if terminal else "next")
    pages = setup.create_iterable(timeout=10).by_page()
    if terminal:
        with pytest.raises(StopAsyncIteration if setup.asynchronous else StopIteration):
            setup.next(pages)
    else:
        assert setup.next(pages) == [{"id": "archive"}]
        assert deadlines[1] == deadlines[0]
        page_timeouts = [call[0].settings.timeout_seconds for call in setup.calls]
        assert 0 < page_timeouts[1] <= page_timeouts[0] <= 10
    assert len(setup.calls) == len(setup.seen) == len(fetch_spans(recording)) == (1 if terminal else 2)
    assert all(c.outcome == "success" for c in setup.seen)
    assert all(s.status.status_code is trace.StatusCode.UNSET for s in fetch_spans(recording))


@pytest.mark.parametrize("failure", ["service", "transport", "timeout", "parse", "hook"])
@pytest.mark.parametrize("timeout", [None, 10])
def test_container_listing_telemetry_preserves_errors(listing, recording, failure, timeout):
    """Service, network, timeout, parsing, and response hook errors reach the caller as
    the expected exception types, and each failed page is recorded as one error with
    its diagnostics.
    """
    setup = listing
    kwargs = {"timeout": timeout}
    error = None
    if failure == "service":
        setup.status, expected = 404, CosmosResourceNotFoundError
    elif failure == "transport":
        setup.error, expected = FakeTransportError("failed"), ServiceResponseError
    elif failure == "timeout":
        setup.error, expected = TimeoutError("timed out"), (CosmosClientTimeoutError if timeout else TimeoutError)
    elif failure == "parse":
        setup.malformed, expected = True, json.JSONDecodeError
    else:
        error, expected = ValueError("hook failed"), ValueError
        kwargs["response_hook"] = Mock(side_effect=error)
    with pytest.raises(expected) as caught:
        setup.next(setup.create_iterable(**kwargs).by_page())
    if failure == "hook":
        assert caught.value is error
    if failure == "transport" or (failure == "timeout" and timeout):
        assert caught.value.__cause__ is setup.error
    if failure == "timeout" and not timeout:
        assert caught.value is setup.error
    assert len(setup.calls) == len(setup.seen) == len(fetch_spans(recording)) == 1
    assert setup.seen[0].outcome == "error" and setup.seen[0].diagnostics.request_count == 5
    assert fetch_spans(recording)[0].status.status_code is trace.StatusCode.ERROR
    assert telemetry._OPERATION.get() is None


@pytest.mark.parametrize("detail", ["missing", "malformed", "partial", "reporting", "invalid-response"])
def test_container_listing_page_survives_bad_diagnostics_or_reporting_failures(listing, recording, monkeypatch, detail):
    """Missing, malformed, or partial request diagnostics, and failures in span
    recording or in a handler, do not stop the page from being returned. The fetch
    span then has no request count. A response that is not in the expected shape
    fails the page and is recorded as an error.
    """
    setup = listing
    if detail == "missing":
        setup.transform = lambda value: (value[0], None)
    elif detail == "malformed":
        setup.transform = lambda value: (value[0], {"schema_version": 99})
    elif detail == "partial":
        setup.transform = lambda value: (
            value[0],
            {
                **value[1],
                "complete": False,
                "incomplete_reasons": ["metadata_diagnostics_unavailable"],
            },
        )
    elif detail == "invalid-response":
        setup.transform = lambda _: ("invalid",)
    else:
        monkeypatch.setattr(
            telemetry,
            "emit_attempts",
            Mock(side_effect=RuntimeError("recording failed")),
        )
        setup.database._client_context = replace(
            setup.database._client_context,
            telemetry_handlers=(
                telemetry.CompletionHandler(Mock(side_effect=ValueError("handler failed"))),
                telemetry.CompletionHandler(setup.seen.append),
            ),
        )
    pages = setup.create_iterable().by_page()
    if detail == "invalid-response":
        with pytest.raises(BindingProtocolError):
            setup.next(pages)
    else:
        assert setup.next(pages) == [{"id": "orders"}]
    assert len(setup.calls) == len(setup.seen) == len(fetch_spans(recording)) == 1
    assert setup.seen[0].outcome == ("error" if detail == "invalid-response" else "success")
    assert "azure.cosmosdb.operation.request_count" not in fetch_spans(recording)[0].attributes
    assert "azure.cosmosdb.operation.retained_request_count" not in fetch_spans(recording)[0].attributes
    assert len(attempt_spans(recording)) == (2 if detail == "partial" else 0)


def test_container_listing_reads_tracing_setting_when_each_page_is_fetched(listing, recording):
    """The global tracing setting is read when each page is fetched, not when the pager
    is created. Reading items one at a time from a page that is already loaded does
    not send another request.
    """
    setup = listing
    setup.pages[None] = ([{"id": "orders"}, {"id": "archive"}], "next")
    settings.tracing_enabled = False
    iterable = setup.create_iterable()
    settings.tracing_enabled = True
    first = asyncio.run(iterable.__anext__()) if setup.asynchronous else next(iterable)
    assert first == {"id": "orders"}
    assert len(setup.calls) == len(setup.seen) == len(fetch_spans(recording)) == 1
    assert setup.states[0].closed and telemetry._OPERATION.get() is None
    second = asyncio.run(iterable.__anext__()) if setup.asynchronous else next(iterable)
    assert second == {"id": "archive"} and len(setup.calls) == 1
    settings.tracing_enabled = False
    setup.next(iterable.by_page("next"))
    assert [call[1] for call in setup.calls] == [True, False]
    assert len(fetch_spans(recording)) == 1


@pytest.mark.parametrize("scenario", ["unsupported", "disabled-option", "no-import"])
def test_container_listing_telemetry_with_tracing_off_or_rejected_options(listing, recording, monkeypatch, scenario):
    """Turning tracing off for one call still sends a completion record. An unknown
    keyword fails before any request and is recorded as an error. With tracing off
    and no handlers, OpenTelemetry is not imported.
    """
    setup = listing
    if scenario == "disabled-option":
        assert setup.next(setup.create_iterable(tracing_options={"enabled": False}).by_page()) == [{"id": "orders"}]
        assert len(setup.calls) == len(setup.seen) == 1 and setup.seen[0].outcome == "success"
        assert not setup.calls[0][1] and not fetch_spans(recording) and not attempt_spans(recording)
    elif scenario == "unsupported":
        with pytest.raises(TypeError, match="unknown_setting"):
            setup.next(setup.create_iterable(unknown_setting=True).by_page())
        assert not setup.calls and setup.seen[0].outcome == "error"
        assert len(fetch_spans(recording)) == 1
    else:
        settings.tracing_enabled = False
        setup.database._client_context = replace(setup.database._client_context, telemetry_handlers=())
        original_import = builtins.__import__

        def guarded_import(name, *args, **kwargs):
            assert not name.startswith("opentelemetry")
            return original_import(name, *args, **kwargs)

        monkeypatch.setattr(builtins, "__import__", guarded_import)
        assert setup.next(setup.create_iterable().by_page()) == [{"id": "orders"}]
        assert not setup.calls[0][1]


@pytest.mark.parametrize("enabled", [False, True])
def test_container_listing_inside_another_operation_keeps_separate_telemetry(listing, recording, enabled):
    """A listing that runs inside another traced operation records its own telemetry
    and leaves the outer operation unchanged.
    """
    setup = listing
    setup.database._client_context = replace(
        setup.database._client_context,
        telemetry_handlers=(telemetry.CompletionHandler(setup.seen.append, collect_attempts=True),),
    )
    with telemetry._operation_scope(setup.database, "outer", {}, setup.operation):
        outer = telemetry._OPERATION.get()
        setup.database._client_context = replace(setup.database._client_context, telemetry_handlers=())
        settings.tracing_enabled = enabled
        assert setup.next(setup.create_iterable().by_page()) == [{"id": "orders"}]
        assert telemetry._OPERATION.get() is outer
        assert outer.collector.contributions == 0
        assert setup.states[0] is not outer
    assert not setup.seen
    assert setup.calls[0][1] == enabled
    assert len(fetch_spans(recording)) == int(enabled)


@pytest.mark.parametrize("listing", ["sync"], indirect=True)
@pytest.mark.parametrize("collect_attempts", [False, True])
def test_container_listing_started_from_a_hook_keeps_separate_telemetry(listing, recording, collect_attempts):
    """A listing started from a response hook gets its own telemetry, and the outer
    page is still open while the hook runs. Only the outer page gets a fetch span.
    """
    setup = listing
    setup.database._client_context = replace(
        setup.database._client_context,
        telemetry_handlers=(telemetry.CompletionHandler(setup.seen.append, collect_attempts=collect_attempts),),
    )

    def hook(_headers, _result):
        outer = telemetry._OPERATION.get()
        assert setup.next(setup.create_iterable().by_page("next")) == [{"id": "archive"}]
        assert telemetry._OPERATION.get() is outer
        assert not outer.closed

    pages = setup.create_iterable(response_hook=hook).by_page()
    assert setup.next(pages) == [{"id": "orders"}]
    assert pages.continuation_token == "next"
    assert setup.states[0] is not setup.states[1]
    assert len(setup.calls) == len(setup.seen) == 2
    assert [call[1] for call in setup.calls] == [True, collect_attempts]
    assert (setup.seen[0].diagnostics is not None) == collect_attempts
    assert setup.seen[1].diagnostics.request_count == 5
    assert all(state.closed for state in setup.states)
    # Azure Core does not create spans for SDK calls nested inside another traced SDK call,
    # and the nested page's diagnostics must not be added to the outer page span.
    assert len(fetch_spans(recording)) == 1
    assert fetch_spans(recording)[0].attributes["azure.cosmosdb.operation.request_count"] == 5


@pytest.mark.parametrize("listing", ["sync"], indirect=True)
def test_container_listing_page_span_follows_the_reading_thread(listing, recording):
    """When a page is read on another thread, its fetch span's parent is the span
    current on that thread.
    """
    setup = listing
    pages = setup.create_iterable().by_page()

    def consume():
        with trace.get_tracer("customer").start_as_current_span("consumer-thread") as parent:
            assert setup.next(pages) == [{"id": "orders"}]
            return parent.context.span_id

    with ThreadPoolExecutor(max_workers=1) as pool:
        parent = pool.submit(consume).result()
    assert fetch_spans(recording)[0].parent.span_id == parent
    assert setup.seen[0].diagnostics.request_count == 5


@pytest.mark.parametrize("listing", ["async"], indirect=True)
def test_cancelled_container_listing_is_recorded_and_next_listing_works(listing, recording):
    """Cancelling an async page request records the page as cancelled with no
    diagnostics, and a new listing afterwards works with fresh telemetry.
    """
    setup = listing

    async def run():
        setup.gate = asyncio.Event()
        with trace.get_tracer("customer").start_as_current_span("consumer") as parent:
            task = asyncio.create_task(setup.next_async(setup.create_iterable(timeout=10).by_page()))
            await setup.gate.wait()
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task
            assert fetch_spans(recording)[0].parent.span_id == parent.context.span_id
        assert len(setup.calls) == len(setup.seen) == 1
        assert setup.seen[0].outcome == "cancelled" and setup.seen[0].diagnostics is None
        assert setup.states[0].closed and not setup.states[0].delegated_tasks
        setup.gate = None
        assert await setup.next_async(setup.create_iterable().by_page()) == [{"id": "orders"}]
        assert setup.states[0] is not setup.states[1]
        assert telemetry._OPERATION.get() is None

    asyncio.run(run())


@pytest.mark.parametrize("container_operation", ["query_containers"], indirect=True)
@pytest.mark.parametrize("shape", ["parameters", "specification", "projection", "none"])
def test_container_query_telemetry_preserves_inputs_and_rows(listing, recording, shape):
    """Caller edits before iteration must reach the traced page request."""
    setup = listing
    parameters = [{"name": "@id", "value": {"nested": ["original"]}}]
    sql = "SELECT * FROM root r WHERE r.id=@id"
    query = {"query": sql, "parameters": parameters} if shape == "specification" else sql
    kwargs = {} if shape == "specification" else {"parameters": parameters}
    if shape == "projection":
        query = "SELECT VALUE r.id FROM root r"
        setup.pages[None] = (["orders", 17, None, False, {"nested": ["value"]}], None)
    elif shape == "none":
        query, kwargs = None, {}
    iterable = setup.database.query_containers(query, **kwargs)
    parameters[0]["value"]["nested"][0] = "mutated"
    if isinstance(query, dict):
        query["query"] = "SELECT * FROM another"
    expected_query = query["query"] if isinstance(query, dict) else query
    expected_parameters = deepcopy(parameters)
    assert not setup.calls
    assert setup.next(iterable.by_page()) == setup.pages[None][0]
    assert parameters == expected_parameters
    prepared = setup.calls[0][0]
    if shape == "none":
        assert prepared.op == "list_containers" and prepared.body_bytes == b""
    else:
        assert prepared.op == "query_containers"
        body = json.loads(prepared.body_bytes)
        assert body["query"] == expected_query
        assert body["parameters"] == expected_parameters
    assert setup.calls[0][1]
    assert setup.seen[0].operation == "query_containers" and setup.seen[0].diagnostics.request_count == 5
    assert fetch_spans(recording)[0].name == "DatabaseProxy.query_containers.fetch"


@pytest.mark.parametrize("container_operation", ["query_containers"], indirect=True)
@pytest.mark.parametrize("diagnostics", [False, True])
def test_container_query_telemetry_preserves_unsupported_error(listing, recording, diagnostics):
    """A query that the SDK does not support raises `UnsupportedQueryError` with the original
    error as its cause and is recorded as one error. The failed pager cannot be used
    again and sends no more requests.
    """
    setup = listing
    setup.error = FakeUnsupportedQueryError("unsupported query feature")
    setup.error_has_diagnostics = diagnostics
    pages = setup.create_iterable().by_page()
    with pytest.raises(UnsupportedQueryError) as caught:
        setup.next(pages)
    assert str(caught.value) == str(setup.error) and caught.value.__cause__ is setup.error
    assert len(setup.calls) == len(setup.seen) == len(fetch_spans(recording)) == 1
    assert setup.seen[0].outcome == "error"
    assert (setup.seen[0].diagnostics is not None) == diagnostics
    assert len(attempt_spans(recording)) == (2 if diagnostics else 0)
    with pytest.raises(RuntimeError, match="pager failed"):
        setup.next(pages)
    assert len(setup.calls) == 1


@pytest.mark.parametrize("container_operation", ["query_containers"], indirect=True)
def test_container_query_and_listing_telemetry_remain_independent(listing, recording):
    """A listing pager and a query pager read in turns keep separate telemetry. A query
    with no text is sent as a plain listing but still reported as
    `query_containers`.
    """
    setup = listing
    listed = setup.database.list_containers().by_page()
    queried = setup.database.query_containers(None).by_page()
    for pages in (queried, listed, queried, listed):
        setup.next(pages)
    assert all(call[0].op == "list_containers" for call in setup.calls)
    assert [completion.operation for completion in setup.seen] == [
        "query_containers",
        "list_containers",
    ] * 2
    assert [span.name for span in fetch_spans(recording)] == [
        "DatabaseProxy.query_containers.fetch",
        "DatabaseProxy.list_containers.fetch",
    ] * 2
    assert len({id(state) for state in setup.states}) == 4
    assert all(state.closed for state in setup.states)
