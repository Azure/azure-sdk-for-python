# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Checks that pressing Ctrl+C (SIGINT) stops a waiting sync call quickly.

Each case runs in its own Python process against a small local HTTP server, so no
real Cosmos DB account is needed.
"""
import gc
import json
import os
import signal
import subprocess
import sys
import threading
import time
import weakref
from http.server import BaseHTTPRequestHandler
from unittest.mock import MagicMock

import pytest

from common.local_cosmos_server import LocalHTTPServer
from common.sdk_subprocess import sdk_python_command


@pytest.mark.parametrize("phase", ["setup-reuse", "setup-close", "read-item", "create-item", "metadata", "page", "offers"])
def test_sync_wait_honors_sigint(phase):
    """Ctrl+C raises KeyboardInterrupt within 1.5 seconds while a sync call waits.

    Covers waiting for client setup (then reusing or closing the client), reading
    and creating an item, reading container details, reading a page of items, and
    reading throughput.
    """
    result = subprocess.run(
        sdk_python_command(
            "from common.test_sync_interrupt_unit import _interrupt_case; _interrupt_case(sys.argv[1])",
            phase,
        ),
        capture_output=True, text=True, timeout=30,
    )
    assert result.returncode == 0, result.stdout + result.stderr


@pytest.mark.parametrize("phase", ["setup-reuse", "read-item", "create-item"])
def test_sync_wait_preserves_returning_signal_handler(phase):
    """A custom Ctrl+C handler that returns normally does not stop the sync call.

    The handler runs once and quickly, the call then finishes as usual, and the
    request is not sent a second time.
    """
    result = subprocess.run(
        sdk_python_command(
            "from common.test_sync_interrupt_unit import _interrupt_case; _interrupt_case(sys.argv[1], True)",
            phase,
        ),
        capture_output=True, text=True, timeout=30,
    )
    assert result.returncode == 0, result.stdout + result.stderr


def _interrupt_case(phase, continue_after_signal=False):
    """Run one Ctrl+C case in this process.

    When continue_after_signal is True, a custom handler is installed that returns
    instead of raising KeyboardInterrupt.
    """
    # The local test server only speaks HTTP/1.1, so turn off HTTP/2.
    os.environ["AZURE_COSMOS_CONNECTION_POOL_IS_HTTP2_ALLOWED"] = "false"
    from azure.cosmos import CosmosClient, exceptions, _rust
    from azure.cosmos._backend.item_client import _wait_for_handle

    started = threading.Event()
    finish = threading.Event()
    sent = []
    requests = []
    handled = []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):  # pylint: disable=invalid-name
            if self.path == "/":
                body = {
                    "id": "interrupt-test",
                    "_rid": "AQAAAA==",
                    "_self": "",
                    "writableLocations": [{"name": "East US", "databaseAccountEndpoint": endpoint}],
                    "readableLocations": [{"name": "East US", "databaseAccountEndpoint": endpoint}],
                    "enableMultipleWriteLocations": False,
                    "userConsistencyPolicy": {
                        "defaultConsistencyLevel": "Session",
                        "maxStalenessPrefix": 100,
                        "maxIntervalInSeconds": 5,
                    },
                }
                status = 200
            else:
                requests.append(self.path)
                started.set()
                finish.wait(5)
                body = {"code": "NotFound", "message": "Interrupt test resource"}
                status = 404
            data = json.dumps(body).encode()
            try:
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                pass  # The interrupted caller can close its connection.

        do_POST = do_GET

        def log_message(self, *_args):
            pass

    server = LocalHTTPServer(("127.0.0.1", 0), Handler)
    endpoint = f"http://127.0.0.1:{server.server_port}"
    server_thread = threading.Thread(target=server.serve_forever, daemon=True)
    server_thread.start()
    client = CosmosClient(endpoint, "ZmFrZQ==")
    connection = client.client_connection
    item_client = connection.item_client
    handle = object()
    release = MagicMock()

    def wait_for_handle(timeout=None):
        future = item_client._acquire(connection, None)[1]
        return _wait_for_handle(future, None if timeout is None else time.monotonic() + timeout)

    if phase.startswith("setup-"):
        def slow_setup(*_args, **_kwargs):
            started.set()
            assert finish.wait(5), "client setup was not allowed to finish"
            return handle

        acquire = MagicMock(side_effect=slow_setup)
        _rust.acquire_driver_handle = acquire
        _rust.release_driver_handle = release
    else:
        wait_for_handle(5)

    def interrupt():
        if started.wait(10):
            time.sleep(0.1)
            sent.append(time.monotonic())
            signal.raise_signal(signal.SIGINT)

    sender = threading.Thread(target=interrupt, daemon=True)

    def handle_signal(*_args):
        handled.append(time.monotonic())
        finish.set()

    signal.signal(signal.SIGINT, handle_signal if continue_after_signal else signal.default_int_handler)
    sender.start()

    def invoke():
        if phase.startswith("setup-"):
            return wait_for_handle(4 if phase == "setup-close" else None)
        if phase == "read-item":
            return client.get_database_client("db").get_container_client("items").read_item(
                "one", partition_key="A", timeout=4
            )
        if phase == "create-item":
            return client.get_database_client("db").get_container_client("items").create_item(
                {"id": "one", "pk": "A"}, timeout=4
            )
        if phase == "metadata":
            return client.get_database_client("db").get_container_client("items").read(timeout=4)
        if phase == "page":
            return list(client.get_database_client("db").get_container_client("items").query_items("SELECT * FROM c", timeout=4))
        database = client.get_database_client("db")
        database._properties = {"_self": "dbs/AQAAAA==/"}
        return database.get_throughput(timeout=4)

    try:
        if continue_after_signal:
            if phase == "setup-reuse":
                assert invoke() is handle
                acquire.assert_called_once()
            else:
                with pytest.raises(exceptions.CosmosResourceNotFoundError):
                    invoke()
                assert len(requests) == 1, "Signal processing restarted the request"
            assert len(handled) == 1
            assert handled[0] - sent[0] < 1.5
            return
        with pytest.raises(KeyboardInterrupt):
            invoke()
        elapsed = time.monotonic() - sent[0]
        assert elapsed < 1.5, f"{phase}: SIGINT took {elapsed:.3f}s"
        print(f"{phase}: SIGINT raised KeyboardInterrupt after {elapsed:.3f}s")
        if phase.startswith("setup-"):
            pending = item_client._acquisition
            assert pending is not None and not pending.done()
            if phase == "setup-close":
                client.close()
            finish.set()
            if phase == "setup-close":
                with pytest.raises(RuntimeError, match="client is closed"):
                    pending.result(timeout=3)
                assert item_client._handle is None
            else:
                assert pending.result(timeout=3) is handle
                assert wait_for_handle() is handle
                acquire.assert_called_once()
                # The client must not keep the interrupted wait in memory once startup finishes.
                startup = weakref.ref(pending)
                del pending
                deadline = time.monotonic() + 3
                while startup() is not None and time.monotonic() < deadline:
                    time.sleep(0.01)  # The startup thread may need a moment to exit.
                    gc.collect()
                assert startup() is None
            client.close()
            release.assert_called_once_with(handle)
        else:
            finish.set()
            with pytest.raises(exceptions.CosmosResourceNotFoundError):
                client.get_database_client("db").read(timeout=2)
    finally:
        finish.set()
        sender.join(3)
        client.close()
        server.shutdown()
        server.server_close()
        server_thread.join(3)


if __name__ == "__main__":
    _interrupt_case(sys.argv[1], len(sys.argv) > 2 and sys.argv[2] == "continue")
