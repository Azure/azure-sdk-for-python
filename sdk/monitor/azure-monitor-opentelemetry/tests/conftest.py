# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for
# license information.
# --------------------------------------------------------------------------

import os
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from tempfile import mkstemp

import pytest


@pytest.fixture
def temp_file_path():
    f, path = mkstemp()
    os.close(f)
    yield path
    try:
        os.unlink(path)
    except:
        pass


class _OkHandler(BaseHTTPRequestHandler):
    def do_GET(self):  # pylint: disable=invalid-name
        self.send_response(200)
        self.send_header("Content-Length", "2")
        self.end_headers()
        self.wfile.write(b"ok")

    def log_message(self, format, *args):  # pylint: disable=redefined-builtin
        pass


@pytest.fixture(scope="class")
def local_http_server(request):
    """Serve 200 OK on 127.0.0.1 and expose its base URL as ``cls.base_url``."""
    server = HTTPServer(("127.0.0.1", 0), _OkHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    request.cls.base_url = f"http://127.0.0.1:{server.server_address[1]}"
    # Keep loopback requests off any proxy configured in the environment.
    with pytest.MonkeyPatch.context() as mp:
        mp.setenv("NO_PROXY", "127.0.0.1")
        mp.setenv("no_proxy", "127.0.0.1")
        yield
    server.shutdown()
    thread.join(timeout=5)
    server.server_close()
