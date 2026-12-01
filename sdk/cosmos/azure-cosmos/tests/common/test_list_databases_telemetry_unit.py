# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Tracing and telemetry tests for listing and querying databases.

Each page request made by `CosmosClient.list_databases` or
`CosmosClient.query_databases` should create one fetch span and one completion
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
from query_items.test_query_backend_routing_unit import (
    listing_client,
)  # pylint: disable=unused-import
from azure.core.exceptions import ServiceResponseError
from azure.core.settings import settings
from azure.cosmos import _telemetry as telemetry
from azure.cosmos._backend import binding_adapter as sync_adapter_module
from azure.cosmos._backend.errors import BindingProtocolError, UnsupportedQueryError
from azure.cosmos._helpers._client_context import CosmosClientContext
from azure.cosmos.aio._backend import binding_adapter as async_adapter_module
from azure.cosmos.exceptions import (
    CosmosClientTimeoutError,
    CosmosResourceNotFoundError,
)

# pylint: enable=wrong-import-position


class FakeUnsupportedQueryError(RuntimeError):
    """Stands in for the error raised when a query uses a feature the SDK does not
    support.
    """


@pytest.fixture(name="listing_telemetry", params=["list_databases", "query_databases"])
def listing_telemetry_setup(
    listing_client, recording, monkeypatch, request
):  # pylint: disable=redefined-outer-name,unused-argument
    """Build a client whose database page requests go to a fake sender.

    Runs once for `list_databases` and once for `query_databases`. The fake returns
    two pages, `sales` then `archive`, and records every request, whether request
    diagnostics were asked for, and the timeout sent. Tests can change its status
    code, raise an error, return a malformed body, start with an empty page, or
    pause an async request.
    """
    client, connection, _, asynchronous = listing_client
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
    client._adapter = connection._backend = adapter
    seen = []
    client._client_context = CosmosClientContext(
        adapter,
        response_state=connection._response_state,
        telemetry_handlers=(telemetry.CompletionHandler(seen.append),),
    )
    setup = SimpleNamespace(
        client=client,
        adapter=adapter,
        asynchronous=asynchronous,
        seen=seen,
        calls=[],
        states=[],
        payloads=[],
        error=None,
        error_has_diagnostics=True,
        gate=None,
        status=200,
        pages=[([{"id": "sales"}], "next"), ([{"id": "archive"}], None)],
        transform=lambda value: value,
        malformed_body=False,
        empty_start=False,
        operation=request.param,
        create_iterable=(
            client.list_databases
            if request.param == "list_databases"
            else partial(client.query_databases, "SELECT * FROM root r")
        ),
    )

    def start(handle, prepared, include_attempts, timeout_seconds):
        assert handle == "client-handle"
        setup.calls.append((prepared, include_attempts, timeout_seconds))
        setup.states.append(telemetry._OPERATION.get())

    def finish(prepared, include_attempts):
        _, payload = contribution_response(5, time.time_ns())
        setup.payloads.append(payload)
        if setup.error:
            if include_attempts and setup.error_has_diagnostics:
                setup.error._cosmos_attempt_payload = payload
            raise setup.error
        token = prepared.settings.query.continuation
        if setup.empty_start and token is None:
            rows, continuation = [], "empty"
        else:
            rows, continuation = setup.pages[int(token == "next")]
        body = {"Databases": rows} if setup.status == 200 else {"message": "missing"}
        response = (
            setup.status,
            0,
            {
                "x-ms-continuation": continuation,
                "x-ms-activity-id": str(len(setup.calls)),
            },
            b"invalid-json" if setup.malformed_body else json.dumps(body).encode(),
            None,
        )
        result = setup.transform((response, payload))
        return result if include_attempts else result[0]

    def fake_list_page(handle, prepared, *, include_attempts=False, timeout_seconds=None):
        start(handle, prepared, include_attempts, timeout_seconds)
        return finish(prepared, include_attempts)

    async def fake_list_page_async(handle, prepared, *, include_attempts=False, timeout_seconds=None):
        start(handle, prepared, include_attempts, timeout_seconds)
        if setup.gate is not None:
            setup.gate.set()
            await asyncio.Future()
        await asyncio.sleep(0)
        return finish(prepared, include_attempts)

    monkeypatch.setattr(
        module,
        "_rust_module",
        SimpleNamespace(
            **{
                "list_databases_async" if asynchronous else "list_databases": (
                    fake_list_page_async if asynchronous else fake_list_page
                ),
                "query_databases_async" if asynchronous else "query_databases": (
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
    """Return the finished spans created for database page requests."""
    return [
        s
        for s in recording.exporter.get_finished_spans()
        if s.name in ("CosmosClient.list_databases.fetch", "CosmosClient.query_databases.fetch")
    ]


@pytest.mark.parametrize("enabled", [False, True])
def test_call_tracing_options_apply_to_database_page_spans(listing_telemetry, recording, enabled):
    """Tracing options and attributes passed to the call override the global setting
    and the client attributes for every span made by a page request.
    """
    setup = listing_telemetry
    settings.tracing_enabled = not enabled
    setup.client._client_context = replace(
        setup.client._client_context, tracing_attributes={"bank.component": "orders"}
    )
    pager = setup.create_iterable(
        tracing_attributes={"bank.component": "catalog"},
        tracing_options={"enabled": enabled, "attributes": {"bank.page": "first"}},
    )
    assert not setup.calls and not fetch_spans(recording) and not attempt_spans(recording)
    recording.exporter.clear()
    assert setup.next(pager.by_page()) == [{"id": "sales"}]
    assert len(setup.calls) == 1 and setup.calls[0][1] is enabled
    spans = recording.exporter.get_finished_spans()
    assert len(spans) == (3 if enabled else 0)
    for span in spans:
        assert span.attributes["bank.component"] == "catalog"
        assert span.attributes["bank.page"] == "first"


@pytest.mark.parametrize("mode", ["enabled", "disabled", "handler-only", "sampled-out", "no-handlers"])
@pytest.mark.parametrize("timeout", [None, 10])
def test_database_listing_records_each_page_and_calls_hook_once_per_page(listing_telemetry, recording, mode, timeout):
    """Each page request gets one fetch span, one completion record, and one response
    hook call.

    * Creating the pager sends nothing.
    * Each fetch span's parent is the span that was current when the page was read,
      including when resuming from a continuation token.
    * The hook runs before the completion record for that page.
    * Request diagnostics are collected only when a span or a handler needs them.
    * The timeout reaches every request when one is set.
    """
    setup = listing_telemetry
    if mode in ("disabled", "handler-only"):
        settings.tracing_enabled = False
    if mode == "sampled-out":
        recording.provider.sampler = ALWAYS_OFF
    collect = mode in ("enabled", "handler-only", "no-handlers")
    setup.client._client_context = replace(
        setup.client._client_context,
        telemetry_handlers=(
            ()
            if mode == "no-handlers"
            else (telemetry.CompletionHandler(setup.seen.append, collect_attempts=mode == "handler-only"),)
        ),
    )
    hooks = []

    def hook(headers):
        assert telemetry._OPERATION.get() is not None or mode == "no-handlers"
        if mode != "no-handlers":
            assert len(setup.seen) == len(hooks)
        hooks.append(headers)
        headers.clear()

    with trace.get_tracer("customer").start_as_current_span("prepare") as producer:
        iterable = setup.create_iterable(response_hook=hook, timeout=timeout)
        pages = iterable.by_page()
    assert not setup.calls and not setup.seen and not fetch_spans(recording)
    parents = []
    for expected in ([{"id": "sales"}], [{"id": "archive"}]):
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
    assert [call[1] for call in setup.calls] == [collect] * 3
    assert all((call[2] is None) == (timeout is None) for call in setup.calls)
    assert len(setup.seen) == (0 if mode == "no-handlers" else 3)
    for completion in setup.seen:
        assert completion.operation == setup.operation and completion.outcome == "success"
        assert (completion.diagnostics is not None) == collect
        if collect:
            assert completion.diagnostics.request_count == 5
    fetch = fetch_spans(recording)
    assert len(fetch) == (3 if mode in ("enabled", "no-handlers") else 0)
    if fetch:
        creation = [s for s in recording.exporter.get_finished_spans() if s.name == f"CosmosClient.{setup.operation}"]
        assert all(s.name == f"CosmosClient.{setup.operation}.fetch" for s in fetch)
        assert creation[0].parent.span_id == producer.context.span_id
        assert [s.parent.span_id for s in fetch] == parents
        assert all(s.attributes["azure.cosmosdb.operation.request_count"] == 5 for s in fetch)
        assert all(s.status.status_code is trace.StatusCode.UNSET for s in fetch)
        for span in fetch:
            assert len([s for s in attempt_spans(recording) if s.parent.span_id == span.context.span_id]) == 2


@pytest.mark.parametrize("terminal", [False, True])
def test_database_listing_empty_pages_are_successes(listing_telemetry, recording, terminal):
    """An empty page with a continuation token makes the pager fetch the next page in
    the same call, and the second request never gets more time than the first. Every
    request, empty or not, is recorded as a success.
    """
    setup = listing_telemetry
    setup.empty_start = not terminal
    if terminal:
        setup.pages = [([], None)]
    pages = setup.create_iterable(timeout=10).by_page()
    if terminal:
        with pytest.raises(StopAsyncIteration if setup.asynchronous else StopIteration):
            setup.next(pages)
    else:
        assert setup.next(pages) == [{"id": "sales"}]
        assert setup.calls[1][2] <= setup.calls[0][2]
    assert len(setup.calls) == len(setup.seen) == len(fetch_spans(recording)) == (1 if terminal else 2)
    assert all(c.outcome == "success" for c in setup.seen)
    assert all(s.status.status_code is trace.StatusCode.UNSET for s in fetch_spans(recording))


@pytest.mark.parametrize(
    "failure",
    ["service", "transport", "timeout", "parse", "hook", "hook-stop", "nonprogress"],
)
@pytest.mark.parametrize("timeout", [None, 10])
def test_database_listing_telemetry_preserves_errors(listing_telemetry, recording, failure, timeout):
    """Errors reach the caller as the expected exception types, and each failed page is
    recorded as an error with its diagnostics.

    Covered: a service error, a network error, a timeout, a body that is not JSON,
    an error raised by the response hook, a hook that raises `StopIteration`, and
    empty pages that keep returning the same continuation token. After the failure
    the pager refuses to continue and sends no more requests.
    """
    setup = listing_telemetry
    kwargs = {"timeout": timeout}
    error = None
    if failure == "service":
        setup.status, expected = 404, CosmosResourceNotFoundError
    elif failure == "transport":
        setup.error, expected = (
            FakeTransportError("transport failed"),
            ServiceResponseError,
        )
    elif failure == "timeout":
        setup.error, expected = TimeoutError("request timed out"), (
            CosmosClientTimeoutError if timeout else TimeoutError
        )
    elif failure == "parse":
        setup.malformed_body, expected = True, json.JSONDecodeError
    elif failure in ("hook", "hook-stop"):
        error = ValueError("hook failed") if failure == "hook" else StopIteration("hook ended")
        kwargs["response_hook"] = Mock(side_effect=error)
        expected = ValueError if failure == "hook" else RuntimeError
    else:
        setup.pages = [([], "next"), ([], "next")]
        expected = BindingProtocolError
    pages = setup.create_iterable(**kwargs).by_page()
    with pytest.raises(expected) as caught:
        setup.next(pages)
    if failure == "hook":
        assert caught.value is error
    if failure == "hook-stop":
        assert caught.value.__cause__ is error
    if failure == "transport" or (failure == "timeout" and timeout):
        assert caught.value.__cause__ is setup.error
    if failure == "timeout" and not timeout:
        assert caught.value is setup.error
    count = 2 if failure == "nonprogress" else 1
    assert len(setup.calls) == len(setup.seen) == len(fetch_spans(recording)) == count
    assert setup.seen[-1].outcome == "error" and setup.seen[-1].diagnostics.request_count == 5
    assert fetch_spans(recording)[-1].status.status_code is trace.StatusCode.ERROR
    assert pages.continuation_token is None
    with pytest.raises(RuntimeError, match="pager failed"):
        setup.next(pages)
    assert len(setup.calls) == count
    assert telemetry._OPERATION.get() is None


@pytest.mark.parametrize("detail", ["missing", "malformed", "partial", "reporting", "envelope"])
def test_database_listing_page_survives_bad_diagnostics_or_reporting_failures(
    listing_telemetry, recording, monkeypatch, detail
):
    """Missing, malformed, or partial request diagnostics, a response sent without its
    diagnostics, and failures in span recording or in a handler do not stop the page
    from being returned. The page is fetched only once, and the fetch span then has
    no request count.
    """
    setup = listing_telemetry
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
    elif detail == "envelope":
        setup.transform = lambda value: value[0]
    else:
        monkeypatch.setattr(telemetry, "emit_attempts", Mock(side_effect=RuntimeError("report failed")))
        setup.client._client_context = replace(
            setup.client._client_context,
            telemetry_handlers=(
                telemetry.CompletionHandler(Mock(side_effect=ValueError("handler failed"))),
                telemetry.CompletionHandler(setup.seen.append),
            ),
        )
    assert setup.next(setup.create_iterable().by_page()) == [{"id": "sales"}]
    assert len(setup.calls) == len(setup.seen) == 1
    assert setup.seen[0].outcome == "success"
    span = fetch_spans(recording)[0]
    assert "azure.cosmosdb.operation.request_count" not in span.attributes
    assert "azure.cosmosdb.operation.retained_request_count" not in span.attributes
    assert len(attempt_spans(recording)) == (2 if detail == "partial" else 0)


def test_database_listing_reads_tracing_setting_when_each_page_is_fetched(listing_telemetry, recording):
    """The global tracing setting is read when each page is fetched, not when the pager
    is created.
    """
    setup = listing_telemetry
    settings.tracing_enabled = False
    pages = setup.create_iterable().by_page()
    settings.tracing_enabled = True
    setup.next(pages)
    settings.tracing_enabled = False
    setup.next(pages)
    assert [call[1] for call in setup.calls] == [True, False]
    assert len(fetch_spans(recording)) == 1


@pytest.mark.parametrize("enabled", [False, True])
def test_database_listing_inside_another_operation_keeps_separate_telemetry(listing_telemetry, recording, enabled):
    """A listing that runs inside another traced operation records its own telemetry
    and leaves the outer operation as it was.
    """
    setup = listing_telemetry
    setup.client._client_context = replace(
        setup.client._client_context,
        telemetry_handlers=(telemetry.CompletionHandler(setup.seen.append, collect_attempts=True),),
    )
    with telemetry._operation_scope(setup.client, "outer", {}, setup.operation):
        outer = telemetry._OPERATION.get()
        assert outer is not None
        setup.client._client_context = replace(setup.client._client_context, telemetry_handlers=())
        settings.tracing_enabled = enabled
        assert setup.next(setup.create_iterable().by_page()) == [{"id": "sales"}]
        assert telemetry._OPERATION.get() is outer
        assert outer.collector.contributions == 0
        assert setup.states[0] is not outer
    assert not setup.seen
    assert setup.calls[0][1] == enabled
    assert len(fetch_spans(recording)) == int(enabled)


def test_database_listing_invalid_response_is_an_error_and_not_retried(listing_telemetry, recording):
    """A response that is not in the expected shape fails the page after one request
    and is recorded as an error with no diagnostics.
    """
    setup = listing_telemetry
    setup.transform = lambda _value: ("invalid-response",)
    with pytest.raises(BindingProtocolError) as failure:
        setup.next(setup.create_iterable().by_page())
    assert str(failure.value) == "The operation returned a response in an unexpected format."
    assert len(setup.calls) == len(setup.seen) == len(fetch_spans(recording)) == 1
    assert setup.seen[0].outcome == "error" and setup.seen[0].diagnostics is None


def test_database_listing_page_telemetry_closes_before_items_are_read(listing_telemetry, recording):
    """The page's telemetry is finished as soon as the page arrives, before the
    application reads its items. Reading the next item from the same page sends no
    request.
    """
    setup = listing_telemetry
    setup.pages = [([{"id": "sales"}, {"id": "archive"}], None)]
    iterable = setup.create_iterable()
    first = asyncio.run(iterable.__anext__()) if setup.asynchronous else next(iterable)
    assert first == {"id": "sales"}
    assert len(setup.calls) == len(setup.seen) == len(fetch_spans(recording)) == 1
    assert setup.states[0].closed and telemetry._OPERATION.get() is None
    second = asyncio.run(iterable.__anext__()) if setup.asynchronous else next(iterable)
    assert second == {"id": "archive"}
    assert len(setup.calls) == len(setup.seen) == len(fetch_spans(recording)) == 1


@pytest.mark.parametrize("scenario", ["construction", "unsupported", "explicit-disable", "no-import"])
def test_database_listing_telemetry_with_tracing_off_or_rejected_options(
    listing_telemetry, recording, monkeypatch, scenario
):
    """An invalid page size fails when the pager is created and records nothing.
    Turning tracing off for one call still sends a completion record. An unknown
    keyword fails before any request and is recorded as an error. With tracing off
    and no handlers, OpenTelemetry is not imported.
    """
    setup = listing_telemetry
    if scenario == "construction":
        with pytest.raises(ValueError):
            setup.create_iterable(max_item_count=0)
        assert not setup.calls and not setup.seen and not fetch_spans(recording)
        return
    if scenario == "explicit-disable":
        pages = setup.create_iterable(tracing_options={"enabled": False}).by_page()
        assert setup.next(pages) == [{"id": "sales"}]
        assert len(setup.calls) == len(setup.seen) == 1 and setup.seen[0].outcome == "success"
        assert not setup.calls[0][1] and not fetch_spans(recording) and not attempt_spans(recording)
        return
    if scenario == "unsupported":
        pages = setup.create_iterable(unknown_setting=True).by_page()
        with pytest.raises(TypeError, match="unknown_setting"):
            setup.next(pages)
        assert not setup.calls and len(setup.seen) == 1 and setup.seen[0].outcome == "error"
        assert len(fetch_spans(recording)) == 1
        return
    settings.tracing_enabled = False
    setup.client._client_context = replace(setup.client._client_context, telemetry_handlers=())
    original_import = builtins.__import__

    def import_without_telemetry(name, *args, **kwargs):
        assert not name.startswith("opentelemetry")
        return original_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", import_without_telemetry)
    assert setup.next(setup.create_iterable().by_page()) == [{"id": "sales"}]
    assert not setup.calls[0][1]


@pytest.mark.parametrize("listing_client", ["sync"], indirect=True)
def test_database_listing_page_span_follows_the_reading_thread(listing_telemetry, recording):
    """When a page is read on another thread, its fetch span's parent is the span
    current on that thread.
    """
    setup = listing_telemetry
    pages = setup.create_iterable().by_page()

    def consume():
        with trace.get_tracer("customer").start_as_current_span("consumer-thread") as parent:
            assert setup.next(pages) == [{"id": "sales"}]
            return parent.context.span_id

    with ThreadPoolExecutor(max_workers=1) as pool:
        parent = pool.submit(consume).result()
    assert fetch_spans(recording)[0].parent.span_id == parent
    assert setup.seen[0].diagnostics.request_count == 5
    assert telemetry._OPERATION.get() is None


@pytest.mark.parametrize("listing_client", ["async"], indirect=True)
def test_cancelled_database_listing_is_recorded_and_concurrent_fetch_is_refused(listing_telemetry, recording):
    """While an async page request is running, a second read from the same pager is
    refused. Cancelling the running request records it as cancelled with no
    diagnostics, and the pager cannot be used again. A new listing afterwards works
    with fresh telemetry.
    """
    setup = listing_telemetry

    async def run():
        setup.gate = asyncio.Event()
        pages = setup.create_iterable(timeout=10).by_page()
        with trace.get_tracer("customer").start_as_current_span("consumer") as parent:
            task = asyncio.create_task(setup.next_async(pages))
            await setup.gate.wait()
            with pytest.raises(RuntimeError, match="Concurrent"):
                await setup.next_async(pages)
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task
            assert fetch_spans(recording)[0].parent.span_id == parent.context.span_id
        assert len(setup.calls) == len(setup.seen) == 1
        assert setup.seen[0].outcome == "cancelled" and setup.seen[0].diagnostics is None
        assert setup.states[0].closed and not setup.states[0].delegated_tasks
        with pytest.raises(RuntimeError, match="pager failed"):
            await setup.next_async(pages)
        setup.gate = None
        assert await setup.next_async(setup.create_iterable().by_page()) == [{"id": "sales"}]
        assert len(setup.calls) == len(setup.seen) == 2
        assert setup.states[0] is not setup.states[1]
        assert telemetry._OPERATION.get() is None

    asyncio.run(run())


@pytest.mark.parametrize("listing_telemetry", ["query_databases"], indirect=True)
@pytest.mark.parametrize("shape", ["parameters", "specification", "projection", "none"])
def test_database_query_telemetry_preserves_inputs_and_rows(listing_telemetry, recording, shape):
    """The query text and parameters are copied when the pager is created, so edits the
    caller makes afterwards are not sent. Rows that are not objects are returned as
    they are. A query with no text is sent as a plain listing but still reported as
    `query_databases`.
    """
    setup = listing_telemetry
    parameters = [{"name": "@id", "value": {"nested": ["original"]}}]
    sql = "SELECT * FROM root r WHERE r.id = @id"
    query = {"query": sql, "parameters": parameters} if shape == "specification" else sql
    if shape == "projection":
        query = "SELECT VALUE r.id FROM root r"
        setup.pages = [(["sales", 17, None, False, {"nested": ["value"]}], None)]
    elif shape == "none":
        query = None
    original = deepcopy(parameters)
    kwargs = {} if shape == "specification" else {"parameters": parameters}
    iterable = setup.client.query_databases(query, **kwargs)
    parameters[0]["value"]["nested"][0] = "mutated"
    if isinstance(query, dict):
        query["query"] = "SELECT * FROM another"
    assert not setup.calls
    rows = setup.next(iterable.by_page())
    assert rows == setup.pages[0][0]
    prepared = setup.calls[0][0]
    if shape == "none":
        assert prepared.op == "list_databases" and prepared.body_bytes == b""
    else:
        assert prepared.op == "query_databases"
        body = json.loads(prepared.body_bytes)
        assert body["query"] == (query if isinstance(query, str) else sql)
        assert body["parameters"] == original
    assert setup.calls[0][1]
    assert setup.seen[0].operation == "query_databases"
    assert setup.seen[0].diagnostics.request_count == 5
    assert fetch_spans(recording)[0].name == "CosmosClient.query_databases.fetch"


@pytest.mark.parametrize("listing_telemetry", ["query_databases"], indirect=True)
@pytest.mark.parametrize("diagnostics", [False, True])
def test_database_query_telemetry_preserves_unsupported_error(listing_telemetry, recording, diagnostics):
    """A query that the SDK does not support raises `UnsupportedQueryError` with the
    original error as its cause and is recorded as one error. The failed pager
    cannot be used again and sends no more requests.
    """
    setup = listing_telemetry
    setup.error = FakeUnsupportedQueryError("unsupported query feature")
    setup.error_has_diagnostics = diagnostics
    pages = setup.create_iterable().by_page()
    with pytest.raises(UnsupportedQueryError) as caught:
        setup.next(pages)
    assert str(caught.value) == str(setup.error) and caught.value.__cause__ is setup.error
    assert len(setup.calls) == len(setup.seen) == 1
    assert setup.seen[0].outcome == "error"
    assert (setup.seen[0].diagnostics is not None) == diagnostics
    assert len(attempt_spans(recording)) == (2 if diagnostics else 0)
    assert fetch_spans(recording)[0].status.status_code is trace.StatusCode.ERROR
    with pytest.raises(RuntimeError, match="pager failed"):
        setup.next(pages)
    assert len(setup.calls) == 1


@pytest.mark.parametrize("listing_telemetry", ["query_databases"], indirect=True)
def test_database_query_and_listing_telemetry_remain_independent(listing_telemetry, recording):
    """A listing pager and a query pager read in turns keep separate telemetry, with
    their own spans and completion records.
    """
    setup = listing_telemetry
    listing = setup.client.list_databases().by_page()
    query = setup.client.query_databases("SELECT * FROM root r").by_page()
    for pages in (query, listing, query, listing):
        setup.next(pages)
    assert [c.operation for c in setup.seen] == ["query_databases", "list_databases"] * 2
    assert [s.name for s in fetch_spans(recording)] == [
        "CosmosClient.query_databases.fetch",
        "CosmosClient.list_databases.fetch",
    ] * 2
    assert len({id(state) for state in setup.states}) == 4
    assert all(state.closed for state in setup.states)
    assert all(c.diagnostics.request_count == 5 for c in setup.seen)
