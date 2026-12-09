# The MIT License (MIT)
# Copyright (c) Microsoft Corporation. All rights reserved.

import json
from contextlib import ExitStack, contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread


@contextmanager
def failover_gateway(error_code, *, always_fail=False, read_headers=None, disable_hedging=True,
                     regions=("East US", "West US"), listeners=None):
    """Serve local regions. A None fault closes the connection after receiving the read, without a reply.

    Hedging is turned off with a client option, not an environment variable. The SDK reads environment
    settings once per process, so a variable set by one test would be ignored or would leak into others.
    """
    attempts = []
    locations = []
    item = {"id": "item", "pk": "pk"}
    database_rid = "k6ZZAA=="  # cspell:disable-line
    collection_rid = "k6ZZALiESzY="

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            path = self.path.rstrip("/")
            status = 200
            if not path:
                body = {
                    "id": "account", "_rid": "account", "_self": "", "_dbs": "//dbs/",
                    "media": "//media/", "addresses": "//addresses/",
                    "readableLocations": locations, "writableLocations": locations[:1],
                    "enableMultipleWriteLocations": False,
                    "userConsistencyPolicy": {"defaultConsistencyLevel": "Session"},
                    "queryEngineConfiguration": "{}",
                }
            elif path.endswith("/colls/coll"):
                body = {
                    "id": "coll", "_rid": collection_rid, "_self": f"dbs/{database_rid}/colls/{collection_rid}/",
                    "partitionKey": {"paths": ["/pk"], "kind": "Hash", "version": 2},
                }
            elif path.endswith("/pkranges"):
                # The driver drains the range change feed until the ETag is unchanged.
                if self.headers.get("If-None-Match") == '"1"':
                    self.send_response(304)
                    self.end_headers()
                    return
                body = {"PartitionKeyRanges": [{"id": "0", "minInclusive": "", "maxExclusive": "FF"}], "_count": 1}
            elif path.endswith("/docs/item"):
                if read_headers is not None:
                    read_headers.append(self.headers)
                status = error_code if always_fail or not attempts else 200
                attempts.append((self.server.region, status))
                if status is None:
                    self.close_connection = True
                    return
                body = item if status == 200 else {"message": "injected read fault"}
            else:
                status, body = 404, {"message": "unexpected resource"}
            payload = json.dumps(body).encode()
            self.send_response(status)
            if path.endswith("/pkranges"):
                self.send_header("ETag", '"1"')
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
