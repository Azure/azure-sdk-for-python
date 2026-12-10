# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Check the headers that a local test server receives for create_item."""

import asyncio
import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import subprocess
import sys
from threading import Thread

import pytest

PRIORITY = "x-ms-cosmos-priority-level"
BUCKET = "x-ms-cosmos-throughput-bucket"
TOKEN = "x-ms-session-token"
BODY = {"id": "header-check", "pk": "mypk"}
COLL = "/dbs/db/colls/coll"


@pytest.fixture
def create_server():
    writes = []

    class Handler(BaseHTTPRequestHandler):
        def reply(self, status, value):
            payload = json.dumps(value).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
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
                    "userConsistencyPolicy": {"defaultConsistencyLevel": "Session",
                                              "maxStalenessPrefix": 100, "maxIntervalInSeconds": 5},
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
            else:
                self.send_error(404)

        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            writes.append((self.path.rstrip("/"), body, {
                name: self.headers[name] for name in (PRIORITY, BUCKET, TOKEN) if name in self.headers
            }))
            self.reply(201, body)

        def log_message(self, *_args):
            pass

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        endpoint = f"http://127.0.0.1:{server.server_port}"
        worker = Thread(target=server.serve_forever)
        worker.start()
        try:
            yield endpoint, writes
        finally:
            server.shutdown()
            worker.join()


@pytest.mark.cosmosEmulator
@pytest.mark.parametrize("surface", ["sync", "async"])
@pytest.mark.parametrize("defaults,options,expected", [
    ({}, {}, {}),
    ({"throughput_bucket": 2}, {}, {BUCKET: "2"}),
    ({"throughput_bucket": 2}, {"throughput_bucket": 3}, {BUCKET: "3"}),
    ({"priority": "Low"}, {}, {PRIORITY: "Low"}),
    ({"priority": "Low"}, {"priority": "High"}, {PRIORITY: "High"}),
    ({"read_consistency_strategy": "Session"}, {"session_token": "0:-1#1"}, {TOKEN: "0:-1#1"}),
], ids=["unset", "client-bucket", "request-bucket", "client-priority", "request-priority", "session-token"])
def test_create_headers_on_wire(create_server, surface, defaults, options, expected):
    import azure.cosmos

    endpoint, writes = create_server
    # Connection settings are read once per process, so each case runs in a new process.
    # The test server does not support HTTP/2, so HTTP/2 is turned off.
    sdk = str(Path(azure.cosmos.__file__).resolve().parents[2])
    result = subprocess.run(
        [sys.executable, __file__, surface, endpoint, json.dumps([defaults, options])],
        env={
            **os.environ,
            "AZURE_COSMOS_CONNECTION_POOL_IS_HTTP2_ALLOWED": "false",
            "NO_PROXY": "127.0.0.1",
            "PYTHONPATH": os.pathsep.join([sdk, os.environ.get("PYTHONPATH", "")]),
        },
        capture_output=True, text=True, timeout=30, check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert writes == [(COLL + "/docs", BODY, expected)]


if __name__ == "__main__":
    from azure.cosmos import CosmosClient
    from azure.cosmos.aio import CosmosClient as AsyncClient

    surface, endpoint, args = sys.argv[1:]
    defaults, options = json.loads(args)
    if surface == "async":
        async def create():
            async with AsyncClient(endpoint, "ZmFrZQ==", timeout=5, **defaults) as client:
                container = client.get_database_client("db").get_container_client("coll")
                return await container.create_item(BODY, **options)

        created = asyncio.run(create())
    else:
        with CosmosClient(endpoint, "ZmFrZQ==", timeout=5, **defaults) as client:
            container = client.get_database_client("db").get_container_client("coll")
            created = container.create_item(BODY, **options)
    assert created["id"] == BODY["id"]
