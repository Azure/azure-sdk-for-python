# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Each query request must carry only the token for its target partition."""

from contextlib import AsyncExitStack
from dataclasses import replace
import json
import os
import subprocess

import pytest

from common.local_cosmos_server import item_response, local_cosmos_server
from common.sdk_subprocess import sdk_python_command


TOKENS = {"0": "0:-1#5", "1": "1:-1#9"}
HEADER = "x-ms-session-token"


@pytest.mark.parametrize("surface", ["sync", "async"])
@pytest.mark.parametrize("scope", ["physical", "full", "space-in-name", "key-feed-pages"])
def test_query_partition_session_token_on_wire(surface, scope):
    """Each query request sends only the session token for the partition it targets."""
    _assert_session_token_on_wire(surface, scope)


@pytest.mark.skip(reason="driver-gap: a logical partition-key query sends cached tokens for unrelated ranges")
@pytest.mark.parametrize("surface", ["sync", "async"])
def test_logical_partition_key_session_token_on_wire(surface):
    """A query for one partition key sends only the session token for that key's partition."""
    _assert_session_token_on_wire(surface, "partition-key")


def _assert_session_token_on_wire(surface, scope):
    result = subprocess.run(
        sdk_python_command(
            "import asyncio; from query_items.test_session_wire_unit import _exercise; "
            "import json; print(json.dumps(asyncio.run(_exercise(*sys.argv[1:]))))", surface, scope,
        ),
        env={**os.environ, "AZURE_COSMOS_CONNECTION_POOL_IS_HTTP2_ALLOWED": "false"},
        capture_output=True, text=True, timeout=40, check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    actual, expected = json.loads(result.stdout)
    assert actual == expected


async def _exercise(surface, scope):
    from azure.cosmos import CosmosClient, CosmosRuntime, ConnectionPoolOptions, PartitionKey
    from azure.cosmos.aio import CosmosClient as AsyncClient
    from azure.cosmos._change_feed.feed_range_internal import FeedRangeInternalEpk
    from azure.cosmos._routing.routing_range import Range

    name = "with space" if scope == "space-in-name" else "coll"
    coll = "/dbs/db/colls/with%20space" if scope == "space-in-name" else "/dbs/db/colls/coll"
    docs = coll + "/docs"
    # Hash-v2 EPKs for 'customer' and 'a' start with 07 and 3A respectively.
    keys = {"customer": "0", "a": "1"}
    ranges = [{"id": "0", "minInclusive": "", "maxExclusive": "20"},
              {"id": "1", "minInclusive": "20", "maxExclusive": "FF"}]
    if scope == "space-in-name":
        keys = {"customer": "0"}
        ranges = [{"id": "0", "minInclusive": "", "maxExclusive": "FF"}]
    pages = []

    def respond(request):
        path = request.path.rstrip("/")
        if path.endswith("/pkranges"):
            headers = {"etag": '"ranges"'}
            if request.headers.get("if-none-match") == headers["etag"]:
                return 304, None, headers
            # cspell:ignore AQAAAAEAAAA
            return 200, {"_rid": "AQAAAAEAAAA=", "_count": len(ranges), "PartitionKeyRanges": ranges}, headers
        if (request.method, path) in (("GET", coll), ("POST", "/dbs/db/colls")):
            status, body = item_response(replace(request, method="GET", path="/dbs/db/colls/coll"))
            return (201 if request.method == "POST" else status), dict(body, id=name)
        if path == docs and request.method == "POST":
            body = json.loads(request.body)
            if request.headers.get("x-ms-cosmos-is-query-plan-request", "").lower() == "true":
                return 200, {"partitionedQueryExecutionInfoVersion": 1, "queryInfo": {},
                             "queryRanges": [{"min": "", "max": "FF", "isMinInclusive": True, "isMaxInclusive": False}]}
            if "id" in body:
                rid = keys[body["pk"]]
                return 201, body, {HEADER: TOKENS[rid], "x-ms-documentdb-partitionkeyrangeid": rid}
            if "query" in body:
                pk = request.headers.get("x-ms-documentdb-partitionkey")
                rid = keys[json.loads(pk)[0]] if pk else request.headers["x-ms-documentdb-partitionkeyrangeid"]
                continuation = request.headers.get("x-ms-continuation")
                pages.append((rid, continuation, request.headers.get(HEADER)))
                headers = {"x-ms-item-count": "1"}
                if scope == "key-feed-pages" and continuation is None:
                    headers["x-ms-continuation"] = "page2"
                return 200, {"Documents": [{"id": rid}], "_count": 1}, headers
        if path == docs + "/customer" and request.method == "GET":
            return 200, {"id": "customer", "pk": "customer"}, {HEADER: TOKENS["0"]}
        return 400, {"code": "UnexpectedRequest", "message": f"{request.method} {path}"}

    with local_cosmos_server(respond) as server:
        options = dict(runtime=CosmosRuntime.create(connection_pool=ConnectionPoolOptions(proxy_allowed=False)),
                       read_consistency_strategy="Session", timeout=5)
        async with AsyncExitStack() as stack:
            if surface == "async":
                client = await stack.enter_async_context(AsyncClient(server.endpoint, "ZmFrZQ==", **options))
            else:
                client = stack.enter_context(CosmosClient(server.endpoint, "ZmFrZQ==", **options))
            db = client.get_database_client("db")
            if scope == "space-in-name":
                result = db.create_container(name, PartitionKey("/pk"))
                container = await result if surface == "async" else result
                assert [r.headers.get(HEADER) for r in server.requests
                        if r.method == "POST" and r.path.rstrip("/") == "/dbs/db/colls"] == [None]
            else:
                container = db.get_container_client(name)
            for key, rid in keys.items():
                result = container.create_item({"id": key, "pk": key}, no_response=False)
                created = await result if surface == "async" else result
                assert created.get_response_headers()[HEADER] == TOKENS[rid]
            assert [r.headers.get(HEADER) for r in server.requests if r.path.rstrip("/") == docs] == [None] * len(keys)

            if scope == "space-in-name":
                result = container.read_item("customer", "customer")
                read = await result if surface == "async" else result
                assert read.get_response_headers()[HEADER] == TOKENS["0"]
                tokens = [r.headers.get(HEADER) for r in server.requests if r.path.rstrip("/") == docs + "/customer"]
                assert tokens == [TOKENS["0"]]
                kwargs = {"partition_key": "customer"}
                expected = [("0", None, TOKENS["0"])]
            elif scope == "partition-key":
                kwargs = {"partition_key": "a"}
                expected = [("1", None, TOKENS["1"])]
            else:
                iterator = container.read_feed_ranges()
                discovered = [fr async for fr in iterator] if surface == "async" else list(iterator)
                assert len(discovered) == 2
                if scope == "physical":
                    kwargs = {"feed_range": discovered[0]}
                    expected = [("0", None, TOKENS["0"])]
                elif scope == "key-feed-pages":
                    target = container.feed_range_from_partition_key("customer")
                    kwargs = {"feed_range": await target if surface == "async" else target}
                    expected = [("0", None, TOKENS["0"]), ("0", "page2", TOKENS["0"])]
                else:
                    kwargs = {"feed_range": FeedRangeInternalEpk(Range("", "FF", True, False)).to_dict()}
                    expected = [("0", None, TOKENS["0"]), ("1", None, TOKENS["1"])]
            results = container.query_items("SELECT * FROM c", max_item_count=1, **kwargs)
            items = [item async for item in results] if surface == "async" else list(results)
            assert sorted(item["id"] for item in items) == sorted(rid for rid, _, _ in expected)
            return sorted(pages, key=lambda p: p[0]), expected
