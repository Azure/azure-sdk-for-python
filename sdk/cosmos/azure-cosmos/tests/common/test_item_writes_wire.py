# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Check single-item write requests as a local test server receives them."""

import asyncio
import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import subprocess
import sys
from threading import Thread

import pytest

COLL = "/dbs/db/colls/coll"
ITEM = COLL + "/docs/utf8-item"
PK_HEADER = "x-ms-documentdb-partitionkey"
PK = "日本"
CREATE = "create café 日本 🎉"
UPSERT = "upsert مرحبا 日本 🚀"  # cspell:disable-line
REPLACE = "replace नमस्ते 日本 🌍"  # cspell:disable-line
PATCH = "patch שלום 日本 🎊"  # cspell:disable-line
PREDICATE = "FROM c WHERE c.pk = '日本'"
# cspell:ignore AQAAAAEAAAA


@pytest.fixture
def item_server():
    """Run a local server that answers metadata requests and records each item write.

    Set ``state["fail"]`` to a status code to make every item write fail with it.
    """
    state = {"writes": [], "fail": None}

    class Handler(BaseHTTPRequestHandler):
        def reply(self, status, value, headers=None):
            payload = json.dumps(value).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            for name, header in (headers or {}).items():
                self.send_header(name, header)
            self.end_headers()
            self.wfile.write(payload)

        def do_GET(self):
            path = self.path.rstrip("/")
            if not path:
                location = {"name": "East US", "databaseAccountEndpoint": endpoint}
                self.reply(200, {
                    "id": "test", "_rid": "AQAAAA==", "_self": "",
                    "writableLocations": [location], "readableLocations": [location],
                    "enableMultipleWriteLocations": False,
                    "userConsistencyPolicy": {"defaultConsistencyLevel": "Session"},
                })
            elif path == COLL:
                self.reply(200, {
                    "id": "coll", "_rid": "AQAAAAEAAAA=", "_self": "dbs/AQAAAA==/colls/AQAAAAEAAAA=/",
                    "_etag": '"container"', "_ts": 1,
                    "partitionKey": {"paths": ["/pk"], "kind": "Hash", "version": 2},
                })
            elif path.endswith("/pkranges"):
                self.reply(200, {"_rid": "AQAAAAEAAAA=", "_count": 1, "PartitionKeyRanges": [
                    {"id": "0", "minInclusive": "", "maxExclusive": "FF"},
                ]})
            elif path == ITEM:
                self.reply(200, {"id": "utf8-item", "pk": PK, "count": 1, "_etag": '"item-etag"', "_ts": 1},
                           {"etag": '"item-etag"'})
            else:
                self.send_error(404)

        def write(self):
            body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
            headers = {name.lower(): value for name, value in self.headers.items()}
            state["writes"].append((self.command, self.path.rstrip("/"), body, headers))
            if state["fail"]:
                # A short retry delay keeps throttled cases fast.
                self.reply(state["fail"], {"code": "Injected", "message": "Injected test error."},
                           {"x-ms-retry-after-ms": "10"})
            elif self.command == "PATCH":
                self.reply(200, {"id": "utf8-item", "pk": PK})
            else:
                self.reply(201 if self.command == "POST" else 200, json.loads(body))

        do_POST = do_PUT = do_PATCH = do_DELETE = write

        def log_message(self, *_args):
            pass

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        endpoint = f"http://127.0.0.1:{server.server_port}"
        worker = Thread(target=server.serve_forever)
        worker.start()
        try:
            yield endpoint, state
        finally:
            server.shutdown()
            worker.join()


def _run_client(scenario, surface, endpoint, settings=None):
    import azure.cosmos

    # Connection settings are read once per process, and the local server only
    # speaks HTTP/1.1, so each case runs the client in a new process.
    sdk = str(Path(azure.cosmos.__file__).resolve().parents[2])
    result = subprocess.run(
        [sys.executable, __file__, scenario, surface, endpoint, json.dumps(settings or {})],
        env={
            **os.environ,
            "AZURE_COSMOS_CONNECTION_POOL_IS_HTTP2_ALLOWED": "false",
            "NO_PROXY": "127.0.0.1",
            "PYTHONPATH": os.pathsep.join([sdk, os.environ.get("PYTHONPATH", "")]),
        },
        capture_output=True, text=True, timeout=60, check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr


@pytest.mark.cosmosEmulator
@pytest.mark.parametrize("surface", ["sync", "async"])
def test_compact_utf8_item_writes_send_raw_utf8(item_server, surface):
    endpoint, state = item_server
    _run_client("compact", surface, endpoint)

    writes = [(method, path) for method, path, _, _ in state["writes"]]
    assert writes == [("POST", COLL + "/docs"), ("POST", COLL + "/docs"),
                      ("PUT", ITEM), ("PATCH", ITEM), ("PATCH", ITEM)]
    expected = [CREATE, UPSERT, REPLACE, PATCH, PREDICATE]
    for (_, _, body, headers), text in zip(state["writes"], expected):
        decoded = body.decode("utf-8")
        assert text in decoded
        assert "\\u65e5" not in decoded
        # The partition key header stays ASCII even when the body is raw UTF-8.
        assert headers[PK_HEADER] == '["\\u65e5\\u672c"]'


@pytest.mark.cosmosEmulator
@pytest.mark.parametrize("surface", ["sync", "async"])
def test_item_writes_escape_non_ascii_by_default(item_server, surface):
    endpoint, state = item_server
    _run_client("default", surface, endpoint)

    (_, _, body, _), = state["writes"]
    assert "日本" not in body.decode("utf-8")
    assert "\\u65e5" in body.decode("utf-8")


@pytest.mark.cosmosEmulator
@pytest.mark.parametrize("surface", ["sync", "async"])
def test_failed_item_write_is_not_applied_twice(item_server, surface):
    endpoint, state = item_server
    state["fail"] = 502
    _run_client("error", surface, endpoint)

    # A write may be sent again after a 502, but only when sending it again
    # cannot change the result. Group the requests by what was sent.
    sent = []
    for method, path, body, headers in state["writes"]:
        request = (method, path, body, headers.get("if-match"))
        if not sent or sent[-1] != request:
            sent.append(request)
    assert [(method, path) for method, path, _, _ in sent] == [
        ("POST", COLL + "/docs"), ("PUT", ITEM), ("PATCH", ITEM), ("PUT", ITEM)]

    # An increment is not sent as a patch request. The SDK reads the item,
    # adds one to the value it read, and saves the item only if it has not
    # changed since the read. Every attempt saves the same value, so the
    # increment is applied at most once.
    _, _, increment_body, if_match = sent[-1]
    assert json.loads(increment_body)["count"] == 2
    assert if_match == '"item-etag"'


@pytest.mark.cosmosEmulator
@pytest.mark.parametrize("surface", ["sync", "async"])
@pytest.mark.parametrize("settings,attempts", [
    ({}, 10),
    ({"retry_throttle_total": 2}, 3),
    ({"retry_throttle_total": 0}, 1),
], ids=["default", "two-retries", "no-retries"])
def test_throttled_item_write_uses_client_retry_settings(item_server, surface, settings, attempts):
    endpoint, state = item_server
    state["fail"] = 429
    _run_client("throttle", surface, endpoint, settings)

    # One first attempt plus the configured number of retries.
    assert len(state["writes"]) == attempts


def _compact_writes(container):
    item = {"id": "utf8-item", "pk": PK, "content": CREATE}
    yield container.create_item(dict(item))
    yield container.upsert_item({**item, "content": UPSERT})
    yield container.replace_item(item["id"], {**item, "content": REPLACE})
    operations = [{"op": "set", "path": "/content", "value": PATCH}]
    yield container.patch_item(item["id"], partition_key=PK, patch_operations=operations)
    yield container.patch_item(item["id"], partition_key=PK, patch_operations=operations,
                               filter_predicate=PREDICATE)


def _failing_writes(container):
    """Return a function for each write; each one is expected to fail."""
    item = {"id": "utf8-item", "pk": PK}
    return [
        lambda: container.create_item(dict(item)),
        lambda: container.replace_item(item["id"], dict(item)),
        lambda: container.patch_item(item["id"], partition_key=PK,
                                     patch_operations=[{"op": "set", "path": "/content", "value": PATCH}]),
        lambda: container.patch_item(item["id"], partition_key=PK,
                                     patch_operations=[{"op": "incr", "path": "/count", "value": 1}]),
    ]


async def _run_async(scenario, endpoint, settings):
    from azure.cosmos.aio import CosmosClient
    from azure.cosmos.exceptions import CosmosHttpResponseError

    async with CosmosClient(endpoint, "ZmFrZQ==", **settings) as client:
        container = client.get_database_client("db").get_container_client("coll")
        if scenario == "default":
            await container.create_item({"id": "utf8-item", "pk": PK, "content": CREATE})
        elif scenario == "throttle":
            with pytest.raises(CosmosHttpResponseError) as error:
                await container.create_item({"id": "utf8-item", "pk": PK})
            assert error.value.status_code == 429
        elif scenario == "error":
            for write in _failing_writes(container):
                with pytest.raises(CosmosHttpResponseError) as error:
                    await write()
                assert error.value.status_code == 502
        else:
            for pending in _compact_writes(container):
                await pending


def _run_sync(scenario, endpoint, settings):
    from azure.cosmos import CosmosClient
    from azure.cosmos.exceptions import CosmosHttpResponseError

    with CosmosClient(endpoint, "ZmFrZQ==", **settings) as client:
        container = client.get_database_client("db").get_container_client("coll")
        if scenario == "default":
            container.create_item({"id": "utf8-item", "pk": PK, "content": CREATE})
        elif scenario == "throttle":
            with pytest.raises(CosmosHttpResponseError) as error:
                container.create_item({"id": "utf8-item", "pk": PK})
            assert error.value.status_code == 429
        elif scenario == "error":
            for write in _failing_writes(container):
                with pytest.raises(CosmosHttpResponseError) as error:
                    write()
                assert error.value.status_code == 502
        else:
            for _ in _compact_writes(container):
                pass


if __name__ == "__main__":
    scenario, surface, endpoint, extra = sys.argv[1:]
    settings = {"timeout": 10, "enable_compact_utf8_item_writes": scenario == "compact", **json.loads(extra)}
    if surface == "async":
        asyncio.run(_run_async(scenario, endpoint, settings))
    else:
        _run_sync(scenario, endpoint, settings)
