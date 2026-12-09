# The MIT License (MIT)
# Copyright (c) Microsoft Corporation. All rights reserved.

import json
from contextlib import ExitStack, contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread


@contextmanager
def failover_gateway(monkeypatch, error_code, *, always_fail=False, read_headers=None, disable_hedging=True):
    """Serve two regions on this machine; inject faults only on point reads."""
    monkeypatch.setenv("AZURE_COSMOS_CONNECTION_POOL_IS_HTTP2_ALLOWED", "false")
    if disable_hedging:
        monkeypatch.setenv("AZURE_COSMOS_HEDGING_ENABLED", "false")
    else:
        monkeypatch.delenv("AZURE_COSMOS_HEDGING_ENABLED", raising=False)
    attempts = []
    locations = []
    item = {"id": "item", "pk": "pk"}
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
                    "id": "coll", "_rid": collection_rid, "_self": f"dbs/k6ZZAA==/colls/{collection_rid}/",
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
        for region in ("East US", "West US"):
            server = stack.enter_context(ThreadingHTTPServer(("127.0.0.1", 0), Handler))
            server.region = region
            thread = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.02})
            thread.start()
            stack.callback(thread.join)
            stack.callback(server.shutdown)
            locations.append({"name": region, "databaseAccountEndpoint": f"http://127.0.0.1:{server.server_port}/"})
        yield {
            "url": locations[0]["databaseAccountEndpoint"],
            "credential": "ZmFrZQ==",
            "preferred_locations": [location["name"] for location in locations],
        }, attempts, item
