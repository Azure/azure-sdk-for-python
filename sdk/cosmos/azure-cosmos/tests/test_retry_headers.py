# The MIT License (MIT)
# Copyright (c) Microsoft Corporation. All rights reserved.

"""Response-header ownership tests using real service/emulator requests."""
# cspell:ignore genexpr

from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import linecache
import sys
import threading

import pytest
from requests.structures import CaseInsensitiveDict

from azure.cosmos import PartitionKey, exceptions
from azure.cosmos._change_feed.change_feed_iterable import ChangeFeedIterable
from azure.cosmos._query_iterable import QueryIterable
from azure.cosmos.http_constants import HttpHeaders, StatusCodes
from _fault_injection_transport import FaultInjectionTransport
import test_config


@pytest.fixture(scope="module")
def retry_headers_container():
    with test_config.TestConfig.create_data_client() as client:
        database = test_config.retry_control_plane(
            client.create_database, id=test_config.unique_database_id("retry-headers")
        )
        try:
            container = test_config.retry_control_plane(
                database.create_container, id="items", partition_key=PartitionKey("/pk")
            )
            for index in range(3):
                container.create_item({"id": str(index), "pk": "repro"})
            yield database.id, container.id
        finally:
            test_config.retry_control_plane(client.delete_database, database.id)


@contextmanager
def _during_query_header_copy(connection, release, done, site):
    iter_code = CaseInsensitiveDict.__iter__.__code__
    observed = []
    armed = False

    def trace(frame, event, _arg):
        nonlocal armed
        if event != "call":
            return None
        if frame.f_code is iter_code and frame.f_locals.get("self") is connection.last_response_headers:
            caller = frame.f_back
            while caller:
                line = linecache.getline(caller.f_code.co_filename, caller.f_lineno).strip()
                if (
                    site == "internal" and caller.f_code.co_name == "_capture_internal_headers"
                    or site == "response" and line.startswith("response_headers.update(")
                ):
                    armed = True
                    break
                caller = caller.f_back
        elif armed and frame.f_code.co_name == "<genexpr>" and frame.f_code.co_filename == iter_code.co_filename:
            # The OrderedDict iterator exists now: a competing request must
            # complete before the query is allowed to resume that iterator.
            sys.settrace(None)
            release.set()
            assert done.wait(30), "Competing request did not complete"
            observed.append(True)
        return None

    previous_trace = sys.gettrace()
    sys.settrace(trace)
    try:
        yield observed
    finally:
        sys.settrace(previous_trace)
        release.set()


@pytest.mark.cosmosEmulator
@pytest.mark.parametrize("writer", ["health", "application"])
@pytest.mark.parametrize("status", [StatusCodes.OK, StatusCodes.BAD_REQUEST])
@pytest.mark.parametrize("site", ["internal", "response"])
def test_query_headers_survive_competing_request(retry_headers_container, writer, status, site):
    release = threading.Event()
    done = threading.Event()
    entered = threading.Event()
    writer_errors = []
    injected = []

    def background_trace(frame, event, _arg):
        if (event == "call" and frame.f_code.co_name == "health_check"
                and frame.f_globals.get("__name__") == "azure.cosmos._cosmos_client_connection"):
            entered.set()

            def on_return(_frame, return_event, _return_arg):
                if return_event == "return":
                    done.set()
                return on_return

            return on_return
        return None

    def delay_and_inject(request, inner):
        entered.set()
        assert release.wait(30), "Query never reached header copy"
        response = inner()
        injected.append(status)
        if status != StatusCodes.OK:
            return FaultInjectionTransport.MockHttpResponse(
                request, status, {"code": "BadRequest", "message": "Injected competing request failure"}
            )
        return response

    transport = FaultInjectionTransport()
    transport.add_response_transformation(
        lambda request: (
            FaultInjectionTransport.predicate_is_database_account_call(request)
            if writer == "health" else request.method == "GET" and "/colls/items" in request.url
        ) and threading.current_thread() is not threading.main_thread(),
        delay_and_inject,
    )
    previous_thread_trace = threading.gettrace()
    client = None
    executor = None
    future = None
    if writer == "health":
        threading.settrace(background_trace)
    try:
        client = test_config.TestConfig.create_data_client(transport=transport)
        database_id, container_id = retry_headers_container
        container = client.get_database_client(database_id).get_container_client(container_id)
        container.read()

        if writer == "application":
            refresh = client.client_connection._global_endpoint_manager._refresh_thread
            if refresh:
                refresh.join(30)
                assert not refresh.is_alive()
            executor = ThreadPoolExecutor(max_workers=1)

            def competing_read():
                try:
                    container.read()
                except exceptions.CosmosHttpResponseError as error:
                    writer_errors.append(error)
                    if status == StatusCodes.OK:
                        raise
                    assert error.status_code == status
                finally:
                    done.set()

            future = executor.submit(competing_read)

        assert entered.wait(30), "Competing request did not reach transport"
        with _during_query_header_copy(client.client_connection, release, done, site) as observed:
            pager = container.query_items("SELECT TOP 1 * FROM c", partition_key="repro")
            results = list(pager)
        assert observed, "Test did not exercise the query header-copy window"
        assert len(results) == 1
        assert results[0]["pk"] == "repro"
        assert injected
        assert set(injected) == {status}
        assert pager.get_response_headers()[HttpHeaders.ThrottleRetryCount] == 0
        assert float(pager.get_response_headers()[HttpHeaders.RequestCharge]) > 0
        if future:
            future.result(timeout=30)
            assert len(writer_errors) == (status != StatusCodes.OK)
    finally:
        release.set()
        threading.settrace(previous_thread_trace)
        if executor:
            executor.shutdown(wait=True)
        if client:
            refresh = client.client_connection._global_endpoint_manager._refresh_thread
            if refresh:
                refresh.join(30)
            client.close()


@pytest.mark.cosmosEmulator
@pytest.mark.parametrize("terminal_failure", [False, True])
def test_query_throttle_statistics_with_injected_responses(retry_headers_container, terminal_failure):
    transport = FaultInjectionTransport()
    injected = []

    def inject_throttle(request, inner):
        response = inner()
        if terminal_failure or len(injected) < 2:
            injected.append(StatusCodes.TOO_MANY_REQUESTS)
            response = FaultInjectionTransport.MockHttpResponse(
                request, StatusCodes.TOO_MANY_REQUESTS,
                {"code": "TooManyRequests", "message": "Injected throttle"},
            )
            response.headers[HttpHeaders.RetryAfterInMilliseconds] = "1"
        return response

    transport.add_response_transformation(
        lambda request: request.method == "POST" and request.url.rstrip("/").endswith("/docs"),
        inject_throttle,
    )
    with test_config.TestConfig.create_data_client(transport=transport, retry_throttle_total=2) as client:
        database_id, container_id = retry_headers_container
        container = client.get_database_client(database_id).get_container_client(container_id)
        pager = container.query_items("SELECT * FROM c", partition_key="repro", max_item_count=1)
        if terminal_failure:
            with pytest.raises(exceptions.CosmosHttpResponseError) as raised:
                list(pager)
            assert raised.value.status_code == StatusCodes.TOO_MANY_REQUESTS
            headers = raised.value.headers
        else:
            pages = pager.by_page()
            first = list(next(pages))
            headers = pager.get_response_headers()
            assert headers[HttpHeaders.Continuation]
            remaining = [item for page in pages for item in page]
            assert sorted(item["id"] for item in first + remaining) == ["0", "1", "2"]
            assert pager.get_response_headers()[HttpHeaders.ThrottleRetryCount] == 0
        # A terminal throttle exhausts both the request retry loop and the
        # query callback retry loop (three attempts each).
        assert len(injected) == (9 if terminal_failure else 2)
        assert headers[HttpHeaders.ThrottleRetryCount] == 2
        assert headers[HttpHeaders.ThrottleRetryWaitTimeInMs] == 2


@pytest.mark.cosmosEmulator
@pytest.mark.parametrize("writer", ["health", "application"])
@pytest.mark.parametrize("feed", ["query", "read_feed", "change_feed"])
def test_page_checkpoint_survives_competing_failure(retry_headers_container, writer, feed):
    transport = FaultInjectionTransport()
    enabled = threading.Event()
    entered = threading.Event()
    release = threading.Event()
    injected = []

    def fail_competing_request(request, inner):
        entered.set()
        assert release.wait(30), "Page never reached unpacking"
        inner()
        injected.append(StatusCodes.BAD_REQUEST)
        return FaultInjectionTransport.MockHttpResponse(
            request, StatusCodes.BAD_REQUEST,
            {"code": "BadRequest", "message": "Injected competing request failure"},
        )

    transport.add_response_transformation(
        lambda request: enabled.is_set() and (
            FaultInjectionTransport.predicate_is_database_account_call(request)
            if writer == "health" else request.method == "GET" and "/colls/items" in request.url
        ) and threading.current_thread() is not threading.main_thread(),
        fail_competing_request,
    )
    with test_config.TestConfig.create_data_client(transport=transport) as client:
        refresh = client.client_connection._global_endpoint_manager._refresh_thread
        if refresh:
            refresh.join(30)
            assert not refresh.is_alive()
        database_id, container_id = retry_headers_container
        container = client.get_database_client(database_id).get_container_client(container_id)
        container.read()
        enabled.set()

        def make_pager():
            if feed == "query":
                return container.query_items("SELECT * FROM c", partition_key="repro", max_item_count=1)
            if feed == "read_feed":
                return container.read_all_items(max_item_count=1)
            return container.query_items_change_feed(
                partition_key="repro", start_time="Beginning", max_item_count=1
            )

        def competing_failure():
            with pytest.raises(exceptions.CosmosHttpResponseError) as raised:
                if writer == "health":
                    client.client_connection.health_check()
                else:
                    container.read()
            assert raised.value.status_code == StatusCodes.BAD_REQUEST

        observed = []
        with ThreadPoolExecutor(max_workers=1) as pool:
            future = pool.submit(competing_failure)
            previous_trace = sys.gettrace()

            def trace(frame, event, _arg):
                if event == "call" and frame.f_locals.get("self") is pages and frame.f_code in (
                    QueryIterable._unpack.__code__, ChangeFeedIterable._unpack.__code__
                ):
                    sys.settrace(None)
                    release.set()
                    future.result(timeout=30)
                    assert injected
                    assert not client.client_connection.last_response_headers.get(HttpHeaders.Continuation)
                    assert not client.client_connection.last_response_headers.get(HttpHeaders.ETag)
                    observed.append(True)
                return None

            try:
                assert entered.wait(30), "Competing request did not reach transport"
                pages = make_pager().by_page()
                sys.settrace(trace)
                first = list(next(pages))
            finally:
                sys.settrace(previous_trace)
                release.set()
                future.result(timeout=30)

        assert observed, "Test did not exercise the page-unpacking window"
        assert len(first) == 1
        checkpoint = pages.continuation_token
        assert checkpoint, "Successful page lost its resume checkpoint"
        resumed = make_pager().by_page(continuation_token=checkpoint)
        remaining = [item for page in resumed for item in page]
        assert sorted(item["id"] for item in first + remaining) == ["0", "1", "2"]


@pytest.mark.cosmosEmulator
def test_order_by_query_preserves_response_hooks(retry_headers_container):
    with test_config.TestConfig.create_data_client() as client:
        database_id, container_id = retry_headers_container
        container = client.get_database_client(database_id).get_container_client(container_id)
        responses = []

        def response_hook(headers, result):
            responses.append((headers, result))

        pager = container.query_items(
            "SELECT * FROM c ORDER BY c.id", enable_cross_partition_query=True,
            max_item_count=1, response_hook=response_hook,
        )
        assert [item["id"] for item in pager] == ["0", "1", "2"]
        assert responses
        assert all(float(headers[HttpHeaders.RequestCharge]) > 0 for headers, _ in responses)
