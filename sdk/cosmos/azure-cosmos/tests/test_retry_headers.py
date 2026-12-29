# The MIT License (MIT)
# Copyright (c) Microsoft Corporation. All rights reserved.

"""Response-header ownership tests using real service/emulator requests."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager

import pytest
from requests.structures import CaseInsensitiveDict

from azure.cosmos import PartitionKey, exceptions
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


@pytest.fixture
def retry_headers_client(retry_headers_container):
    transport = FaultInjectionTransport()
    with test_config.TestConfig.create_data_client(transport=transport, retry_throttle_total=2) as client:
        refresh = client.client_connection._global_endpoint_manager._refresh_thread
        if refresh:
            refresh.join(30)
            assert not refresh.is_alive(), "Startup health checks did not finish"
        database_id, container_id = retry_headers_container
        container = client.get_database_client(database_id).get_container_client(container_id)
        container.read()
        yield client, container, transport


def _is_query(request):
    return request.method == "POST" and request.url.rstrip("/").endswith("/docs")


@contextmanager
def _competing_request(client, container, transport, writer, status):
    def inject_error(request, inner):
        inner()
        return FaultInjectionTransport.MockHttpResponse(
            request, status, {"code": "BadRequest", "message": "Injected competing request failure"}
        )

    if status != StatusCodes.OK:
        predicate = (
            FaultInjectionTransport.predicate_is_database_account_call
            if writer == "health" else
            lambda request: request.method == "GET" and request.url.rstrip("/").endswith("/colls/items")
        )
        transport.add_response_transformation(predicate, inject_error)

    def send():
        operation = client.client_connection.health_check if writer == "health" else container.read
        if status == StatusCodes.OK:
            operation()
        else:
            with pytest.raises(exceptions.CosmosHttpResponseError) as raised:
                operation()
            assert raised.value.status_code == status

    with ThreadPoolExecutor(max_workers=1) as pool:
        def complete():
            pool.submit(send).result(timeout=30)

        yield complete


class _HeadersDuringIteration(CaseInsensitiveDict):
    """Keep the real header iterator alive while a competing request finishes."""

    def __init__(self, headers, on_iteration):
        super().__init__(headers)
        self._on_iteration = on_iteration

    def __iter__(self):
        iterator = super().__iter__()
        first = next(iterator)
        self._on_iteration(self)
        yield first
        yield from iterator


@pytest.mark.cosmosEmulator
@pytest.mark.parametrize("writer", ["health", "application"])
@pytest.mark.parametrize("status", [StatusCodes.OK, StatusCodes.BAD_REQUEST])
@pytest.mark.parametrize("copy_number", [1, 2], ids=["internal-headers", "response-headers"])
def test_query_headers_survive_competing_request(retry_headers_client, writer, status, copy_number):
    client, container, transport = retry_headers_client
    copies = []
    completed = []
    with _competing_request(client, container, transport, writer, status) as complete:
        def during_iteration(headers):
            if headers is client.client_connection.last_response_headers and not completed:
                copies.append(headers)
                if len(copies) == copy_number:
                    complete()
                    completed.append(True)

        def instrument_headers(_request, inner):
            response = inner()
            response.headers = _HeadersDuringIteration(response.headers, during_iteration)
            return response

        transport.add_response_transformation(_is_query, instrument_headers)
        pager = container.query_items("SELECT TOP 1 * FROM c", partition_key="repro")
        results = list(pager)

    assert completed, "Competing request did not run during header iteration"
    assert len(results) == 1
    assert results[0]["pk"] == "repro"
    assert pager.get_response_headers()[HttpHeaders.ThrottleRetryCount] == 0
    assert float(pager.get_response_headers()[HttpHeaders.RequestCharge]) > 0


def _inject_throttles(transport, count=None):
    injected = []

    def inject(request, inner):
        response = inner()
        if count is None or len(injected) < count:
            injected.append(StatusCodes.TOO_MANY_REQUESTS)
            response = FaultInjectionTransport.MockHttpResponse(
                request, StatusCodes.TOO_MANY_REQUESTS,
                {"code": "TooManyRequests", "message": "Injected throttle"},
            )
            response.headers[HttpHeaders.RetryAfterInMilliseconds] = "1"
        return response

    transport.add_response_transformation(_is_query, inject)
    return injected


@pytest.mark.cosmosEmulator
def test_query_recovers_from_throttling_and_preserves_page_statistics(retry_headers_client):
    _, container, transport = retry_headers_client
    injected = _inject_throttles(transport, count=2)
    pager = container.query_items("SELECT * FROM c", partition_key="repro", max_item_count=1)
    pages = pager.by_page()
    first = list(next(pages))
    headers = pager.get_response_headers()
    assert len(injected) == 2
    assert headers[HttpHeaders.ThrottleRetryCount] == 2
    assert headers[HttpHeaders.ThrottleRetryWaitTimeInMs] == 2
    assert headers[HttpHeaders.Continuation]

    remaining = [item for page in pages for item in page]
    assert sorted(item["id"] for item in first + remaining) == ["0", "1", "2"]
    assert pager.get_response_headers()[HttpHeaders.ThrottleRetryCount] == 0


@pytest.mark.cosmosEmulator
def test_query_exhausts_throttle_retries_and_preserves_error_statistics(retry_headers_client):
    client, container, transport = retry_headers_client
    injected = _inject_throttles(transport)
    pager = container.query_items("SELECT * FROM c", partition_key="repro", max_item_count=1)
    with pytest.raises(exceptions.CosmosHttpResponseError) as raised:
        list(pager)

    assert raised.value.status_code == StatusCodes.TOO_MANY_REQUESTS
    assert len(injected) > 2
    assert raised.value.headers[HttpHeaders.ThrottleRetryCount] == 2
    assert raised.value.headers[HttpHeaders.ThrottleRetryWaitTimeInMs] == 2
    assert client.client_connection.last_response_headers[HttpHeaders.ThrottleRetryCount] == 2


@pytest.mark.cosmosEmulator
def test_callback_preserves_inner_throttle_statistics_on_non_retryable_error(retry_headers_client):
    _, container, transport = retry_headers_client
    statuses = iter([StatusCodes.TOO_MANY_REQUESTS, StatusCodes.TOO_MANY_REQUESTS, StatusCodes.BAD_REQUEST])

    def inject(request, inner):
        inner()
        response = FaultInjectionTransport.MockHttpResponse(
            request, next(statuses), {"message": "Injected query failure"}
        )
        response.headers[HttpHeaders.RetryAfterInMilliseconds] = "1"
        return response

    transport.add_response_transformation(_is_query, inject)
    with pytest.raises(exceptions.CosmosHttpResponseError) as raised:
        list(container.query_items("SELECT * FROM c", partition_key="repro"))

    assert raised.value.status_code == StatusCodes.BAD_REQUEST
    # The outer callback has no throttle retries of its own.
    assert raised.value.headers[HttpHeaders.ThrottleRetryCount] == 2
    assert raised.value.headers[HttpHeaders.ThrottleRetryWaitTimeInMs] == 2


@pytest.mark.cosmosEmulator
@pytest.mark.parametrize("writer", ["health", "application"])
@pytest.mark.parametrize("feed", ["query", "read_feed", "change_feed"])
def test_page_checkpoint_survives_competing_failure(retry_headers_client, writer, feed, monkeypatch):
    client, container, transport = retry_headers_client

    def make_pager():
        if feed == "query":
            return container.query_items("SELECT * FROM c", partition_key="repro", max_item_count=1)
        if feed == "read_feed":
            return container.read_all_items(max_item_count=1)
        return container.query_items_change_feed(partition_key="repro", start_time="Beginning", max_item_count=1)

    pages = make_pager().by_page()
    unpack = pages._extract_data
    with _competing_request(client, container, transport, writer, StatusCodes.BAD_REQUEST) as complete:
        def unpack_after_failure(block):
            complete()
            assert not client.client_connection.last_response_headers.get(HttpHeaders.Continuation)
            assert not client.client_connection.last_response_headers.get(HttpHeaders.ETag)
            return unpack(block)

        # Wrap only the boundary under test; the real unpacking still runs.
        with monkeypatch.context() as patch:
            patch.setattr(pages, "_extract_data", unpack_after_failure)
            first = list(next(pages))

    assert len(first) == 1
    checkpoint = pages.continuation_token
    assert checkpoint, "Successful page lost its resume checkpoint"
    resumed = make_pager().by_page(continuation_token=checkpoint)
    remaining = [item for page in resumed for item in page]
    assert sorted(item["id"] for item in first + remaining) == ["0", "1", "2"]


@pytest.mark.cosmosEmulator
def test_order_by_query_preserves_response_hooks(retry_headers_client):
    _, container, _ = retry_headers_client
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
