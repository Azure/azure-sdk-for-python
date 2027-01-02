# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Exercise UTF-8 decoding through the driver and the public pagers."""

from contextlib import asynccontextmanager

import pytest

from azure.core.exceptions import DecodeError
from azure.cosmos import CosmosClient
from azure.cosmos.aio import CosmosClient as AsyncCosmosClient
from azure.cosmos.exceptions import CosmosHttpResponseError, CosmosResourceNotFoundError
from _failover_test_gateway import failover_gateway

pytestmark = [pytest.mark.asyncio, pytest.mark.parametrize("asynchronous", [False, True], ids=["sync", "async"])]
LEGACY_MODE = "AZURE_COSMOS_CHARSET_DECODER_ERROR_ACTION_ON_MALFORMED_INPUT"
RANGES = [{"id": "0", "minInclusive": "", "maxExclusive": "20"},
          {"id": "1", "minInclusive": "20", "maxExclusive": "FF"}]


@asynccontextmanager
async def gateway_client(asynchronous, reply, *, cross_partition=False, **kwargs):
    with failover_gateway(200, regions=("East US",), data_reply=reply,
                          partition_ranges=RANGES if cross_partition else None) as (options, _, _):
        if asynchronous:
            async with AsyncCosmosClient(**options, **kwargs) as client:
                yield client
        else:
            with CosmosClient(**options, **kwargs) as client:
                yield client


async def next_page(pages, asynchronous):
    return [row async for row in await anext(pages)] if asynchronous else list(next(pages))


def feed(client, kind, **kwargs):
    database = client.get_database_client("db")
    if kind == "databases":
        return client.list_databases(**kwargs)
    if kind == "containers":
        return database.list_containers(**kwargs)
    if kind == "query_databases":
        return client.query_databases("SELECT * FROM c", **kwargs)
    if kind == "query_containers":
        return database.query_containers("SELECT * FROM c", **kwargs)
    container = database.get_container_client("coll")
    if kind == "change_feed":
        if "continuation" not in kwargs:
            kwargs["start_time"] = "Beginning"
        return container.query_items_change_feed(partition_key="a", **kwargs)
    if kind == "single":
        kwargs["partition_key"] = "a"
    return container.query_items("SELECT * FROM c", **kwargs)


@pytest.mark.parametrize("kind", [
    "single", "cross", "change_feed", "databases", "containers", "query_databases", "query_containers",
])
@pytest.mark.parametrize("client_mode", [None, "Lossy"], ids=["default-strict", "client-lossy"])
async def test_bad_page_resumes_at_last_good_token(monkeypatch, asynchronous, kind, client_mode):
    monkeypatch.setenv(LEGACY_MODE, "REPLACE")
    positions = []

    def reply(operation, headers):
        if operation == "change_feed":
            position = int(headers.get("If-None-Match", "0").strip('"'))
        elif kind == "cross" and headers["x-ms-documentdb-partitionkeyrangeid"] == "1":
            position = 2
        else:
            position = int(headers.get("x-ms-continuation", "0"))
        positions.append(position)
        field = {"databases": b"Databases", "containers": b"DocumentCollections"}.get(operation, b"Documents")
        note = [b"first", b"hello \xc3\x28 world", b"last"][position]
        body = b'{"' + field + b'":[{"id":"' + note + b'"}],"_count":1}'
        response = {"x-ms-activity-id": str(position + 1) * 8 + "-1111-1111-1111-111111111111",
                    "x-ms-request-charge": str(position + 1)}
        if operation == "change_feed":
            response["ETag"] = f'"{position + 1}"'
        elif position < (1 if kind == "cross" else 2):
            response["x-ms-continuation"] = str(position + 1)
        return 200, body, response

    async with gateway_client(asynchronous, reply, cross_partition=kind == "cross",
                              utf8_decoding_mode=client_mode) as client:
        strict = {} if client_mode is None else {"utf8_decoding_mode": "Strict"}
        lossy = {} if client_mode == "Lossy" else {"utf8_decoding_mode": "Lossy"}
        pager = feed(client, kind, max_item_count=1, **strict)
        pages = pager.by_page()
        first = {"id": "first"}
        assert await next_page(pages, asynchronous) == [{"current": first} if kind == "change_feed" else first]
        token = pages.continuation_token
        assert token
        before = dict(pager.get_response_headers())
        with pytest.raises(DecodeError, match="utf8_decoding_mode='Lossy'") as caught:
            await next_page(pages, asynchronous)
        assert pages.continuation_token == token
        assert dict(pager.get_response_headers()) == before
        if kind in ("single", "cross", "change_feed"):
            assert caught.value.continuation_token == token

        resumed = feed(client, kind, max_item_count=1, continuation=token, **lossy)
        pages = resumed.by_page()
        for expected in ("hello \ufffd( world", "last"):
            rows = await next_page(pages, asynchronous)
            item = {"id": expected}
            assert rows == [{"current": item} if kind == "change_feed" else item]
        headers = resumed.get_response_headers()
        assert headers["x-ms-activity-id"] == "33333333-1111-1111-1111-111111111111"
        assert float(headers["x-ms-request-charge"]) == 3
        assert positions == [0, 1, 1, 2]


@pytest.mark.parametrize("kind", [
    "databases", "query_databases", "containers", "query_containers", "throughput", "change_feed",
])
async def test_empty_feed_error_preserves_empty_body(asynchronous, kind):
    async with gateway_client(asynchronous, lambda *_: (400, b"", {})) as client:
        with pytest.raises(CosmosHttpResponseError) as caught:
            if kind == "throughput":
                result = client.get_database_client("db").get_container_client("coll").get_throughput()
                if asynchronous:
                    await result
            else:
                await next_page(feed(client, kind).by_page(), asynchronous)
        assert caught.value.status_code == 400
        assert caught.value.response.body() == b""


@pytest.mark.parametrize("operation", ["read", "query"])
@pytest.mark.parametrize("status,body,mode,error", [
    (200, b'{"id":"\xed\xa0\x80"}', "Strict", DecodeError),
    (200, b'{"id":"\xff"', "Lossy", DecodeError),
    (400, b"", "Strict", CosmosHttpResponseError),
    (404, b'{"message":"\xff"}', "Strict", CosmosResourceNotFoundError),
])
async def test_decoding_does_not_hide_invalid_data_or_errors(
    monkeypatch, asynchronous, operation, status, body, mode, error
):
    monkeypatch.setenv(LEGACY_MODE, "IGNORE")
    if operation == "query" and status == 200:
        body = b'{"Documents":[' + body + b'],"_count":1}'
    async with gateway_client(asynchronous, lambda *_: (status, body, {})) as client:
        with pytest.raises(error) as caught:
            if operation == "read":
                container = client.get_database_client("db").get_container_client("coll")
                result = container.read_item("item", partition_key="pk", utf8_decoding_mode=mode)
                if asynchronous:
                    await result
            else:
                pages = feed(client, "single", utf8_decoding_mode=mode).by_page()
                await next_page(pages, asynchronous)
        if status >= 400:
            assert caught.value.status_code == status
            assert caught.value.response.body() == body
        elif mode == "Lossy":
            assert "JSON" in str(caught.value)
        else:
            assert isinstance(caught.value.__cause__, UnicodeDecodeError)
