# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""A small local HTTP server that stands in for a Cosmos DB account, so tests can check the exact requests the SDK sends."""

from contextlib import contextmanager
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import socketserver
import threading
from types import SimpleNamespace


class LocalHTTPServer(ThreadingHTTPServer):
    """A threading HTTP server that binds without a reverse DNS lookup.

    ``HTTPServer.server_bind`` calls ``socket.getfqdn`` on the bound address, which can hang
    for tens of seconds on hosts with slow DNS. The tests only need the address and port.
    """

    def server_bind(self):
        socketserver.TCPServer.server_bind(self)
        host, port = self.server_address[:2]
        self.server_name = host
        self.server_port = port


@dataclass(frozen=True)
class RecordedRequest:
    """One request received by the server. Header names are stored in lower case."""

    method: str
    path: str
    headers: dict[str, str]
    body: bytes


@contextmanager
def local_cosmos_server(respond=None, *, account_locations=None):
    """Starts a local server and records every request it receives.

    Yields an object with ``endpoint`` (the URL to give the client) and ``requests``
    (the recorded requests). The server answers the client's account lookup
    (GET /) itself, as a single-region account in East US unless ``account_locations()``
    supplies another topology. Every other request is passed to ``respond(request)``,
    which returns a status, a JSON body and optionally a mapping of response headers.
    If ``respond`` is not given, those requests get HTTP 500.

    The server supports HTTP/1.x only, so callers run the test in a separate
    process with AZURE_COSMOS_CONNECTION_POOL_IS_HTTP2_ALLOWED set to "false".
    """
    requests = []

    class Handler(BaseHTTPRequestHandler):
        def handle_request(self):
            request = RecordedRequest(
                self.command, self.path,
                {name.lower(): value for name, value in self.headers.items()},
                self.rfile.read(int(self.headers.get("Content-Length", "0"))),
            )
            requests.append(request)
            headers = {}
            if request.method == "GET" and request.path == "/":
                location = {"name": "East US", "databaseAccountEndpoint": endpoint}
                status, body = 200, {
                    "id": "test", "_rid": "AQAAAA==", "_self": "",
                    "writableLocations": [location], "readableLocations": [location],
                    "enableMultipleWriteLocations": False,
                    "userConsistencyPolicy": {
                        "defaultConsistencyLevel": "Session",
                        "maxStalenessPrefix": 100, "maxIntervalInSeconds": 5,
                    },
                }
                if account_locations is not None:
                    body.update(account_locations())
            elif respond is not None:
                status, body, *extra = respond(request)
                if extra:
                    headers, = extra
            else:
                status, body = 500, {
                    "code": "UnexpectedRequest",
                    "message": f"Unexpected {request.method} {request.path}",
                }
            data = b"" if status == 304 else json.dumps(body).encode("utf-8")
            self.send_response(status)
            for name, value in headers.items():
                self.send_header(name, value)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        do_GET = handle_request
        do_POST = handle_request
        do_PUT = handle_request
        do_DELETE = handle_request
        do_PATCH = handle_request

        def log_message(self, *_args):
            pass

    server = LocalHTTPServer(("127.0.0.1", 0), Handler)
    endpoint = f"http://127.0.0.1:{server.server_port}"
    worker = threading.Thread(target=server.serve_forever, daemon=True)
    worker.start()
    try:
        yield SimpleNamespace(endpoint=endpoint, requests=requests)
    finally:
        server.shutdown()
        server.server_close()
        worker.join(3)
        assert not worker.is_alive(), "Local test server did not stop"


def partition_range_response(headers):
    etag = {"etag": '"ranges"'}
    if headers.get("if-none-match") == etag["etag"]:
        return 304, None, etag
    return 200, {
        "_rid": "AQAAAAEAAAA=", "_count": 1,
        "PartitionKeyRanges": [{"id": "0", "minInclusive": "", "maxExclusive": "FF"}],
    }, etag


def item_response(request):
    """Reply as the service would: container details, partition key ranges and the created item.

    Any other request gets a 500 error.
    """
    # cspell:ignore AQAAAAEAAAA
    path = request.path.rstrip("/")
    if request.method == "GET" and path == "/dbs/db/colls/coll":
        return 200, {
            "id": "coll", "_rid": "AQAAAAEAAAA=", "_self": "dbs/AQAAAA==/colls/AQAAAAEAAAA=/",
            "_etag": '"container"', "_ts": 1,
            "partitionKey": {"paths": ["/pk"], "kind": "Hash", "version": 2},
        }
    if request.method == "GET" and path.endswith("/pkranges"):
        return partition_range_response(request.headers)
    if request.method == "POST" and path == "/dbs/db/colls/coll/docs":
        return 201, dict(json.loads(request.body), _etag='"item"', _ts=1)
    return 500, {"code": "UnexpectedRequest", "message": f"Unexpected {request.method} {request.path}"}
