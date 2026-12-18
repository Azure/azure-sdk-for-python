# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
# cspell:ignore gethostbyaddr
"""The local test server must start without a reverse DNS lookup."""

from http.server import BaseHTTPRequestHandler
import socket

from common.local_cosmos_server import LocalHTTPServer


def test_server_binds_without_reverse_dns(monkeypatch):
    def no_dns(*args):
        raise AssertionError("reverse DNS lookup")

    monkeypatch.setattr(socket, "getfqdn", no_dns)
    monkeypatch.setattr(socket, "gethostbyaddr", no_dns)
    with LocalHTTPServer(("127.0.0.1", 0), BaseHTTPRequestHandler) as server:
        assert server.server_name == "127.0.0.1"
        assert server.server_port == server.server_address[1] > 0
