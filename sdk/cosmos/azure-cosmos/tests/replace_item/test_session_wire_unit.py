# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Check which session token the SDK sends on each request when none is given."""

from contextlib import AsyncExitStack
import json
import os
import subprocess

import pytest

from common.local_cosmos_server import item_response, local_cosmos_server
from common.sdk_subprocess import sdk_python_command


TOKEN = "x-ms-session-token"
COLL = "/dbs/db/colls/coll"
DOCS = COLL + "/docs"
ITEM = {"id": "order", "pk": "customer"}


@pytest.mark.parametrize("surface", ["sync", "async"])
@pytest.mark.parametrize("topology", ["single-write", "multi-write"])
@pytest.mark.parametrize("scenario", [
    "item-operations", "explicit-batch-token", "read-many-page-failure", "replica-lag", "replaced-container",
    "excluded-read-region", "excluded-read-many-region", "malformed-first-token", "malformed-after-valid-token",
    "disable-on-request", "disable-on-client",
])
def test_automatic_session_token_on_wire(surface, topology, scenario):
    """Check the session token sent on each request when the customer app gives none, and that
    a token given by the app is used instead.

    If a write succeeds but returns a malformed token, the next read uses the last valid
    token, or none if there isn't one.

    When automatic session handling is turned off, no saved token is sent and the response's
    token is not saved.
    """
    result = subprocess.run(
        sdk_python_command(
            "import asyncio; from replace_item.test_session_wire_unit import _exercise; "
            "asyncio.run(_exercise(*sys.argv[1:]))",
            surface, topology, scenario,
        ),
        env={**os.environ, "AZURE_COSMOS_CONNECTION_POOL_IS_HTTP2_ALLOWED": "false"},
        capture_output=True, text=True, timeout=40, check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr


async def _exercise(surface, topology, scenario):
    from azure.cosmos import ConnectionPoolOptions, CosmosClient, CosmosRuntime, PartitionKey
    from azure.cosmos.aio import CosmosClient as AsyncClient
    from azure.cosmos.exceptions import CosmosHttpResponseError

    lsn = 0
    continuations = []
    unavailable = False
    replaced = False

    def respond(request):
        nonlocal lsn
        path = request.path.rstrip("/")
        if replaced and path == COLL and request.method == "GET":
            status, properties = item_response(request)
            properties.update(_rid="AQAAAAIAAAA=", _self="dbs/AQAAAA==/colls/AQAAAAIAAAA=/")
            return status, properties
        if unavailable and path == DOCS + "/order" and request.method == "GET":
            return 404, {"code": "NotFound", "message": "session unavailable"}, {
                "x-ms-substatus": "1002", "x-ms-documentdb-partitionkeyrangeid": "0",
            }
        if path in (DOCS, DOCS + "/order", DOCS + "/second"):
            if "x-ms-documentdb-isquery" in request.headers:
                if scenario == "excluded-read-many-region":
                    return 200, {"Documents": [ITEM], "_count": 1}, {
                        TOKEN: f"0:-1#{lsn}", "x-ms-documentdb-partitionkeyrangeid": "0",
                    }
                continuation = request.headers.get("x-ms-continuation")
                continuations.append(continuation)
                if continuation is not None:
                    return 400, {"message": "second page failed"}, {TOKEN: "0:-1#2"}
                lsn = 1
                return 200, {"Documents": [ITEM], "_count": 1}, {
                    TOKEN: f"0:-1#{lsn}", "x-ms-continuation": "next", "x-ms-documentdb-partitionkeyrangeid": "0",
                }
            if request.method != "GET":
                lsn += 1
            headers = {TOKEN: f"0:-1#{lsn}", "x-ms-documentdb-partitionkeyrangeid": "0"}
            if request.method == "POST":
                if scenario == "malformed-first-token":
                    headers[TOKEN] = "0:broken"
                elif scenario == "malformed-after-valid-token" and lsn == 2:
                    headers[TOKEN] = "0:-1#bad"
            if "x-ms-cosmos-is-batch-request" in request.headers:
                return 200, [{"statusCode": 200, "resourceBody": ITEM}], headers
            if request.method == "DELETE":
                return 204, None, headers
            body = json.loads(request.body) if request.body else dict(ITEM, id=path.rsplit("/", 1)[-1])
            return (201 if request.method == "POST" else 200), body, headers
        if (request.method, path) in (("POST", "/dbs/db/colls"), ("GET", "/dbs/db/colls/other")):
            # cspell:ignore AQAAAAIAAAA
            return 201 if request.method == "POST" else 200, {
                "id": "other", "_rid": "AQAAAAIAAAA=", "partitionKey": {"paths": ["/pk"], "kind": "Hash"},
            }
        if request.method == "DELETE" and path == "/dbs/db/colls/other":
            return 204, None
        return item_response(request)

    multi = topology == "multi-write"

    def account():
        locations = [{"name": region, "databaseAccountEndpoint": server.endpoint}
                     for region, server in (("East US", primary), ("West US", secondary))]
        return {"writableLocations": locations if multi else locations[:1],
                "readableLocations": locations, "enableMultipleWriteLocations": multi}

    with local_cosmos_server(respond, account_locations=account) as primary, \
            local_cosmos_server(respond, account_locations=account) as secondary:
        options = dict(timeout=5, read_consistency_strategy="Session", preferred_locations=["East US"])
        if scenario == "disable-on-client":
            options["session_capturing_disabled"] = True
        async with AsyncExitStack() as stack:
            async def open_client():
                # Each runtime keeps its own session tokens.
                runtime = CosmosRuntime.create(connection_pool=ConnectionPoolOptions(proxy_allowed=False))
                if surface == "async":
                    return await stack.enter_async_context(
                        AsyncClient(primary.endpoint, "ZmFrZQ==", runtime=runtime, **options))
                return stack.enter_context(CosmosClient(primary.endpoint, "ZmFrZQ==", runtime=runtime, **options))

            client = await open_client()
            db = client.get_database_client("db")
            container = db.get_container_client("coll")

            async def check(method, path, expected, operation, *args, **kwargs):
                cursors = [len(server.requests) for server in (primary, secondary)]
                result = operation(*args, **kwargs)
                if surface == "async":
                    result = await result
                tokens = [r.headers.get(TOKEN) for server, cursor in zip((primary, secondary), cursors)
                          for r in server.requests[cursor:] if (r.method, r.path.rstrip("/")) == (method, path)]
                assert tokens == [expected], (operation.__name__, expected, tokens)
                return result

            if scenario in ("disable-on-request", "disable-on-client"):
                enabled = {"session_capturing_disabled": False} if scenario == "disable-on-client" else {}
                disabled = {"session_capturing_disabled": True} if scenario == "disable-on-request" else {}
                await check("POST", DOCS, None, container.create_item, dict(ITEM), **enabled)
                updated = await check("POST", DOCS, None, container.upsert_item, ITEM, **disabled)
                explicit = updated.get_response_headers()[TOKEN]
                assert explicit == "0:-1#2"
                await check("GET", DOCS + "/order", None, container.read_item, "order", "customer", **disabled)
                await check("GET", DOCS + "/order", explicit, container.read_item, "order", "customer",
                            session_token=explicit, **disabled)
                # Neither the disabled write nor the two disabled reads advance the saved token.
                await check("GET", DOCS + "/order", "0:-1#1", container.read_item, "order", "customer", **enabled)
                await check("GET", DOCS + "/order", "0:-1#2", container.read_item, "order", "customer", **enabled)
                return

            if scenario in ("malformed-first-token", "malformed-after-valid-token"):
                expected = None
                if scenario == "malformed-after-valid-token":
                    await check("POST", DOCS, None, container.create_item, dict(ITEM))
                    expected = "0:-1#1"
                second = dict(ITEM, id="second")
                created = await check("POST", DOCS, expected if multi else None, container.create_item, second)
                assert created["id"] == "second"
                await check("GET", DOCS + "/second", expected, container.read_item, "second", "customer")
                return

            if scenario in ("excluded-read-region", "excluded-read-many-region"):
                read_many = scenario == "excluded-read-many-region"
                await check("POST", DOCS, None, container.create_item, dict(ITEM))
                for cold in (False, True):
                    if cold:
                        # A separate runtime has neither container metadata nor the write's token.
                        container = (await open_client()).get_database_client("db").get_container_client("coll")
                    east, west = len(primary.requests), len(secondary.requests)
                    expected = None if cold else "0:-1#1"
                    if read_many:
                        assert container.container_link not in container.client_connection._container_properties_cache
                        result = await check("POST", DOCS, expected, container.read_items,
                                             [("order", "customer"), ("second", "customer")],
                                             excluded_locations=["East US"], timeout=3)
                        assert result == [ITEM]
                    else:
                        await check("GET", DOCS + "/order", expected, container.read_item,
                                    "order", "customer", excluded_locations=["East US"], timeout=3)
                    # Initial account discovery uses the configured account endpoint.
                    assert not [r.path for r in primary.requests[east:] if r.path != "/"]
                    paths = {r.path.rstrip("/") for r in secondary.requests[west:]}
                    assert (DOCS if read_many else DOCS + "/order") in paths
                    if cold:
                        assert {COLL, COLL + "/pkranges"} <= paths
                return

            if scenario == "read-many-page-failure":
                # Only the successful first page should advance the session.
                with pytest.raises(CosmosHttpResponseError, match="second page failed"):
                    result = container.read_items([("order", "customer"), ("second", "customer")], max_item_count=1)
                    if surface == "async":
                        await result
                assert continuations == [None, "next"]
                await check("GET", DOCS + "/order", "0:-1#1", container.read_item, "order", "customer")
                return

            await check("POST", DOCS, None, container.upsert_item, ITEM)
            if scenario in ("replica-lag", "replaced-container"):
                unavailable = True
                with pytest.raises(CosmosHttpResponseError) as failure:
                    result = container.read_item("order", "customer")
                    if surface == "async":
                        await result
                assert (failure.value.status_code, failure.value.sub_status) == (503, 20310)
                attempts = [r for server in (primary, secondary) for r in server.requests
                            if r.path.rstrip("/") == DOCS + "/order"]
                assert attempts and all(r.headers.get(TOKEN) == "0:-1#1" for r in attempts)
                unavailable = False
                replaced = scenario == "replaced-container"
                if replaced:
                    properties = await container.read() if surface == "async" else container.read()
                    assert properties["_rid"] == "AQAAAAIAAAA="
                await check("GET", DOCS + "/order", None if replaced else "0:-1#1",
                            container.read_item, "order", "customer")
                return

            if scenario == "explicit-batch-token":
                # Distinguish cached progress (1), the explicit token (2) and the batch response (3).
                writer = await open_client()
                orders = writer.get_database_client("db").get_container_client("coll")
                updated = await check("POST", DOCS, None, orders.upsert_item, ITEM)
                explicit = updated.get_response_headers()[TOKEN]
                assert explicit == "0:-1#2"
                batch = await check("POST", DOCS, explicit, container.execute_item_batch,
                                    [("replace", ("order", ITEM))], "customer", session_token=explicit)
                assert batch.get_response_headers()[TOKEN] == "0:-1#3"
                await check("GET", DOCS + "/order", "0:-1#3", container.read_item, "order", "customer")
                return

            await check("POST", "/dbs/db/colls", None, db.create_container, "other", PartitionKey("/pk"))
            await check("GET", COLL, None, container.read)
            await check("DELETE", "/dbs/db/colls/other", None, db.delete_container, "other")
            await check("POST", DOCS, "0:-1#1" if multi else None, container.upsert_item, ITEM)
            await check("PUT", DOCS + "/order", "0:-1#2" if multi else None, container.replace_item, "order", ITEM)
            await check("POST", DOCS, "0:-1#3" if multi else None, container.create_item, dict(ITEM, id="second"))
            for _ in range(2):
                await check("GET", DOCS + "/order", "0:-1#4", container.read_item, "order", "customer")
            await check("POST", DOCS, "0:-1#4", container.execute_item_batch, [("replace", ("order", ITEM))], "customer")
            await check("DELETE", DOCS + "/order", "0:-1#5" if multi else None, container.delete_item, "order", "customer")

            # A token issued to another client must override this client's cached progress.
            other = await open_client()
            other_container = other.get_database_client("db").get_container_client("coll")
            updated = await check("PUT", DOCS + "/second", None, other_container.replace_item,
                                  "second", dict(ITEM, id="second", status="approved"))
            manual = updated.get_response_headers()[TOKEN]
            assert manual == "0:-1#7"
            await check("GET", DOCS + "/second", manual, container.read_item, "second", "customer", session_token=manual)
            fresh = await open_client()
            fresh_container = fresh.get_database_client("db").get_container_client("coll")
            await check("POST", DOCS, manual if multi else None, fresh_container.create_item, ITEM,
                        session_token=manual)
