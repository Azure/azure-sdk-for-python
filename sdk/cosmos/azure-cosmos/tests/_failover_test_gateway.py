# The MIT License (MIT)
# Copyright (c) Microsoft Corporation. All rights reserved.

import json
import socket
from contextlib import ExitStack, contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread


# HTTP/2 frames: an empty SETTINGS frame, and a GOAWAY frame with error code HTTP_1_1_REQUIRED.
_EMPTY_SETTINGS = bytes([0, 0, 0, 4, 0, 0, 0, 0, 0])
_HTTP_1_1_REQUIRED_GOAWAY = bytes([0, 0, 8, 7, 0, 0, 0, 0, 0]) + bytes([0, 0, 0, 0, 0, 0, 0, 0x0D])


def _reply_to_query(handler, data_reply, item, attempts, query_ranges, query_info):
    if handler.headers.get("x-ms-cosmos-is-query-plan-request"):
        handler._reply(200, {
            "partitionedQueryExecutionInfoVersion": 1,
            "queryInfo": query_info or {},
            "queryRanges": query_ranges,
        })
    elif handler.headers.get("x-ms-documentdb-isquery"):
        status, body, headers = (data_reply("query", handler.headers) if data_reply
                                 else (200, {"Documents": [item], "_count": 1}, {}))
        attempts.append((handler.server.region, status))
        handler._reply(status, body, headers=headers)
    else:
        return False
    return True


@contextmanager
def failover_gateway(error_code, *, always_fail=False, read_headers=None, write_headers=None,
                     container_reads=None, disable_hedging=True, regions=("East US", "West US"), listeners=None,
                     partition_ranges=None, data_reply=None, query_ranges=None, container_properties=None,
                     container_headers=None, fail_partition_ranges=False, query_info=None):
    """Serve local regions; inject faults only on point reads and item writes.

    A None fault closes the connection after receiving the request, without a reply.
    read_headers and write_headers, when given, collect the headers of each item read and item write.
    container_reads, when given, gets one entry for each request that reads the container.
    data_reply can supply a status, JSON or raw bytes, and headers for reads, queries and feeds.
    partition_ranges can be changed while the client is open. The next refresh returns the new ranges.
    query_info, when given, is the query plan's description of the query, such as its sort order.

    Hedging is turned off with a client option, not an environment variable. The SDK reads environment
    settings once per process, so a variable set by one test would be ignored or would leak into others.
    """
    attempts = []
    locations = []
    if query_ranges is None:
        query_ranges = [{"min": "", "max": "FF", "isMinInclusive": True, "isMaxInclusive": False}]
    item = {"id": "item", "pk": "pk"}
    database_rid = "k6ZZAA=="  # cspell:disable-line
    collection_rid = "k6ZZALiESzY="

    class Handler(BaseHTTPRequestHandler):
        def parse_request(self):
            if self.raw_requestline.startswith(b"PRI * HTTP/2.0"):
                self._refuse_http2()
                return False
            return super().parse_request()

        def _refuse_http2(self):
            # The SDK may try HTTP/2 first. Answer with a GOAWAY frame that asks for HTTP/1.1, so the
            # SDK switches to HTTP/1.1. A plain error reply would sometimes reach the SDK as a broken
            # connection, and then the test would fail at random. Wait for the request first, so the
            # SDK sees the answer as a reply to that request.
            self.connection.settimeout(2)
            try:
                self.rfile.read(8)  # the rest of the HTTP/2 opening line
                while True:
                    frame_header = self.rfile.read(9)
                    if len(frame_header) < 9:
                        break
                    self.rfile.read(int.from_bytes(frame_header[:3], "big"))
                    if frame_header[3] == 1:  # HEADERS frame: the request has arrived
                        break
            except OSError:
                pass
            self.server.refused_http2 = True
            self.wfile.write(_EMPTY_SETTINGS + _HTTP_1_1_REQUIRED_GOAWAY)
            self.wfile.flush()
            # Read what the SDK sent before closing. Closing with unread data resets the connection.
            self.connection.shutdown(socket.SHUT_WR)
            try:
                while self.connection.recv(4096):
                    pass
            except OSError:
                pass

        def do_GET(self):
            path = self.path.rstrip("/")
            status = 200
            etag = None
            if not path:
                body = {
                    "id": "account", "_rid": "account", "_self": "", "_dbs": "//dbs/",
                    "media": "//media/", "addresses": "//addresses/",
                    "readableLocations": locations, "writableLocations": locations[:1],
                    "enableMultipleWriteLocations": False,
                    "userConsistencyPolicy": {"defaultConsistencyLevel": "Session"},
                    "queryEngineConfiguration": "{}",
                }
            elif data_reply and path.startswith("/offers/"):
                status, body, headers = data_reply("read_offer", self.headers)
                self._reply(status, body, headers=headers)
                return
            elif data_reply and path in ("/dbs", "/dbs/db/colls", "/dbs/db/colls/coll/docs"):
                operation = {"/dbs": "databases", "/dbs/db/colls": "containers"}.get(path, "change_feed")
                status, body, headers = data_reply(operation, self.headers)
                self._reply(status, body, headers=headers)
                return
            elif path.endswith("/colls/coll"):
                if container_headers is not None:
                    container_headers.append(self.headers)
                if container_reads is not None:
                    container_reads.append(self.server.region)
                body = {
                    "id": "coll", "_rid": collection_rid, "_self": f"dbs/{database_rid}/colls/{collection_rid}/",
                    "partitionKey": {"paths": ["/pk"], "kind": "Hash", "version": 2},
                    **(container_properties or {}),
                }
            elif path.endswith("/pkranges"):
                if fail_partition_ranges:
                    self._reply(503, {"code": "ServiceUnavailable", "message": "Partition ranges unavailable"})
                    return
                ranges = partition_ranges or [{"id": "0", "minInclusive": "", "maxExclusive": "FF"}]
                etag = f'"{"-".join(part["id"] for part in ranges)}"'
                # The driver drains the range change feed until the ETag is unchanged.
                if self.headers.get("If-None-Match") == etag:
                    self.send_response(304)
                    self.end_headers()
                    return
                body = {"PartitionKeyRanges": ranges, "_count": len(ranges)}
            elif path.endswith("/docs/item"):
                if data_reply:
                    status, body, headers = data_reply("read", self.headers)
                    self._reply(status, body, headers=headers)
                    return
                if read_headers is not None:
                    read_headers.append(self.headers)
                status = error_code if always_fail or not attempts else 200
                attempts.append((self.server.region, status))
                if status is None:
                    self.close_connection = True
                    return
                body = item if status == 200 else {"message": "injected read fault"}
            elif path.endswith("/colls/coll/docs"):
                attempts.append((self.server.region, 200))
                body = {"Documents": [item], "_count": 1}
            else:
                status, body = 404, {"message": "unexpected resource"}
            self._reply(status, body, etag=etag)

        def do_PUT(self):
            if data_reply and self.path.startswith("/offers/"):
                self.rfile.read(int(self.headers.get("Content-Length") or 0))
                status, body, headers = data_reply("replace_offer", self.headers)
                self._reply(status, body, headers=headers)
            else:
                self.send_error(501)

        def do_POST(self):
            if self.path.rstrip("/").endswith("/operations/partitionkeydelete"):
                status = 200 if (self.request_version == "HTTP/1.1" and self.headers.get_all("Content-Length") == ["0"]
                                 and "Transfer-Encoding" not in self.headers) else 411
                attempts.append((self.server.region, status))
                self._reply(status, {} if status == 200 else {"message": "Expected an empty HTTP/1.1 POST."})
                return
            sent = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
            feeds = {"/dbs": "databases", "/dbs/db/colls": "containers", "/offers": "offers"}
            operation = feeds.get(self.path.rstrip("/"))
            if data_reply and operation and "query" in sent:
                status, body, headers = data_reply(operation, self.headers)
                self._reply(status, body, headers=headers)
                return
            if self.path.rstrip("/").endswith("/colls/coll/docs"):
                if _reply_to_query(self, data_reply, item, attempts, query_ranges, query_info):
                    return
                if write_headers is not None:
                    write_headers.append(self.headers)
                success_status = 200 if isinstance(sent, list) else 201
                status = error_code if always_fail or not attempts else success_status
                attempts.append((self.server.region, status))
                if status is None:
                    self.close_connection = True
                    return
                if isinstance(sent, list):
                    body = [{"statusCode": 201} for _ in sent] if status == 200 else {"message": "injected batch fault"}
                else:
                    body = sent if status == 201 else {"message": "injected write fault"}
            else:
                status, body = 404, {"message": "unexpected resource"}
            self._reply(status, body)

        def _reply(self, status, body, etag=None, headers=None):
            payload = body if isinstance(body, bytes) else json.dumps(body).encode()
            self.send_response(status)
            if etag:
                self.send_header("ETag", etag)
            for name, value in (headers or {}).items():
                self.send_header(name, value)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def log_message(self, *args):
            pass

    with ExitStack() as stack:
        for region in regions:
            server = stack.enter_context(ThreadingHTTPServer(("127.0.0.1", 0), Handler))
            server.region = region
            server.refused_http2 = False
            thread = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.02})
            thread.start()
            stack.callback(thread.join)
            stack.callback(server.shutdown)
            if listeners is not None:
                listeners[region] = server
            locations.append({"name": region, "databaseAccountEndpoint": f"http://127.0.0.1:{server.server_port}/"})
        options = {
            "url": locations[0]["databaseAccountEndpoint"],
            "credential": "ZmFrZQ==",
            "preferred_locations": [location["name"] for location in locations],
        }
        if disable_hedging:
            options["availability_strategy"] = False
        yield options, attempts, item
