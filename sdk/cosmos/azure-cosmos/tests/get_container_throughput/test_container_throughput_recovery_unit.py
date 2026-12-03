# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Container-specific recovery is bounded and never changes execution paths."""

import asyncio
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest

from azure.cosmos._helpers._client_context import CosmosClientContext
from azure.cosmos import exceptions
from azure.cosmos.container import ContainerProxy
from azure.cosmos.aio._container import ContainerProxy as AsyncContainerProxy
from azure.cosmos._backend.contracts import BackendResponse
from azure.cosmos._backend.cosmos_backend import CosmosBackend
from azure.cosmos.aio._backend.cosmos_backend import AsyncCosmosBackend
from azure.cosmos.http_constants import HttpHeaders, SubStatusCodes
from common.typed_requests import wire_headers


def response(offers=(), status=200, substatus=0):
    return BackendResponse(
        status_code=status,
        headers={HttpHeaders.SubStatus: str(substatus), "etag": "last-page"},
        body=json.dumps({"Offers": list(offers)}).encode(),
    )


OFFER = {"content": {"offerThroughput": 800}, "_self": "offers/offer/"}


@pytest.fixture(
    params=[(False, False), (True, False), (False, True), (True, True)],
    ids=["sync-get", "async-get", "sync-replace", "async-replace"],
)
def read(request):
    asynchronous, replacement = request.param
    state = SimpleNamespace(
        requests=[], writes=[], responses=[response([OFFER])],
        write_response=BackendResponse(status_code=200, headers={"etag": "last-page"}, body=json.dumps(OFFER).encode()),
    )

    def execute(prepared):
        if prepared.op == "replace_throughput":
            state.writes.append(prepared)
            return state.write_response
        state.requests.append(prepared)
        return state.responses.pop(0)

    class Backend(CosmosBackend):
        name = "rust"

        def execute(self, prepared, *, deadline=None):
            return execute(prepared)

    class AsyncBackend(AsyncCosmosBackend):
        name = "rust"

        async def execute(self, prepared, *, deadline=None):
            return execute(prepared)

    proxy = AsyncContainerProxy if asynchronous else ContainerProxy
    state.container = proxy.__new__(proxy)
    state.container.container_link = "dbs/sales/colls/orders"
    state.container._response_state = SimpleNamespace(
        _backend=AsyncBackend() if asynchronous else Backend(),
        default_headers={}, last_response_headers={},
    )
    state.container._client_context = CosmosClientContext(state.container._response_state._backend)
    mock = AsyncMock if asynchronous else Mock
    state.container._get_properties = mock(return_value={"_rid": "old", "_self": "dbs/db/colls/old/"})
    state.container.read = mock(return_value={"_rid": "new", "_self": "dbs/db/colls/new/"})

    def invoke(**kwargs):
        result = (
            state.container.replace_throughput(800, **kwargs)
            if replacement else state.container.get_throughput(**kwargs)
        )
        return asyncio.run(result) if asynchronous else result

    state.invoke = invoke
    state.replacement = replacement
    return state


@pytest.mark.parametrize("first", [
    response(),
    response(status=400, substatus=SubStatusCodes.COLLECTION_RID_MISMATCH),
    response(status=404, substatus=SubStatusCodes.THROUGHPUT_OFFER_NOT_FOUND),
])
def test_recreated_container_rebuilds_query_once_rust(read, first):
    read.responses = [first, response([OFFER])]
    hook = Mock()
    result = read.invoke(response_hook=hook)
    assert result.offer_throughput == 800
    assert result.get_response_headers()["etag"] == "last-page"
    assert [json.loads(p.body_bytes)["parameters"][0]["value"] for p in read.requests] == [
        "dbs/db/colls/old/", "dbs/db/colls/new/",
    ]
    assert [wire_headers(p)[HttpHeaders.IntendedCollectionRID] for p in read.requests] == ["old", "new"]
    read.container.read.assert_called_once()
    hook.assert_called_once()
    assert len(read.writes) == int(read.replacement)
    if read.replacement:
        assert wire_headers(read.writes[0])[HttpHeaders.IntendedCollectionRID] == "new"


@pytest.mark.parametrize("changed", [False, True])
def test_missing_dedicated_offer_is_typed_and_bounded_rust(read, changed):
    if not changed:
        read.container.read.return_value = read.container._get_properties.return_value
    read.responses = [response(), response()]
    hook = Mock()
    with pytest.raises(exceptions.CosmosResourceNotFoundError) as caught:
        read.invoke(response_hook=hook)
    assert caught.value.status_code == 404
    assert caught.value.sub_status == SubStatusCodes.THROUGHPUT_OFFER_NOT_FOUND
    assert len(read.requests) == (2 if changed else 1)
    read.container.read.assert_called_once()
    hook.assert_not_called()
    assert read.writes == []


def test_failed_retry_does_not_return_partial_success_rust(read):
    read.responses = [response(), response(status=403)]
    with pytest.raises(exceptions.CosmosHttpResponseError) as caught:
        read.invoke()
    assert caught.value.status_code == 403
    assert caught.value.headers["etag"] == "last-page"
    assert len(read.requests) == 2
    read.container.read.assert_called_once()


def test_no_refresh_on_access_error_rust(read):
    read.responses = [response(status=403)]
    with pytest.raises(exceptions.CosmosHttpResponseError):
        read.invoke()
    read.container.read.assert_not_called()


def test_refresh_failure_propagates_without_retry_rust(read):
    error = exceptions.CosmosResourceNotFoundError(status_code=404, message="container deleted")
    read.responses = [response()]
    read.container.read.side_effect = error
    with pytest.raises(exceptions.CosmosResourceNotFoundError) as caught:
        read.invoke()
    assert caught.value is error
    assert len(read.requests) == 1


def test_callback_error_is_not_a_recovery_signal_rust(read):
    error = exceptions.CosmosResourceNotFoundError(
        status_code=404, sub_status=SubStatusCodes.THROUGHPUT_OFFER_NOT_FOUND,
    )
    with pytest.raises(exceptions.CosmosResourceNotFoundError) as caught:
        read.invoke(response_hook=Mock(side_effect=error))
    assert caught.value is error
    read.container.read.assert_not_called()


def test_recovery_error_with_unchanged_container_is_not_replayed_rust(read):
    read.responses = [response(status=400, substatus=SubStatusCodes.COLLECTION_RID_MISMATCH)]
    read.container.read.return_value = read.container._get_properties.return_value
    with pytest.raises(exceptions.CosmosHttpResponseError) as caught:
        read.invoke()
    assert caught.value.status_code == 400
    assert caught.value.sub_status == SubStatusCodes.COLLECTION_RID_MISMATCH
    assert len(read.requests) == 1


def test_write_failure_is_never_a_recovery_signal_rust(read):
    if not read.replacement:
        return
    read.write_response = response(status=400, substatus=SubStatusCodes.COLLECTION_RID_MISMATCH)
    with pytest.raises(exceptions.CosmosHttpResponseError) as caught:
        read.invoke()
    assert caught.value.sub_status == SubStatusCodes.COLLECTION_RID_MISMATCH
    assert len(read.requests) == len(read.writes) == 1
    read.container.read.assert_not_called()
