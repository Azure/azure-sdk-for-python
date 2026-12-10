# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Exercise the two loopback observation points used by the socket fault tests."""

import socket
import time

import pytest

from ._tcp_observer import TcpObserver


def wait_for_events(observer, count):
    deadline = time.perf_counter() + 2
    while True:
        snapshot = observer.snapshot()
        if sum(len(value["events"]) for value in snapshot.values()) >= count:
            return snapshot
        assert time.perf_counter() < deadline, "Observer did not record forwarded traffic"
        time.sleep(0.01)


def test_observer_holds_new_connections_until_fault_is_removed():
    with socket.socket() as server:
        server.bind(("127.0.0.1", 0))
        server.listen()
        server.settimeout(0.05)
        observer = TcpObserver(server.getsockname()[1])
        try:
            observer.start()
            observer.new_connections.clear()
            with socket.create_connection(("127.0.0.1", observer.port), timeout=2) as client:
                client.sendall(b"request")
                with pytest.raises(socket.timeout):
                    server.accept()
                released = time.perf_counter()
                observer.new_connections.set()
                server.settimeout(2)
                upstream, _ = server.accept()
                with upstream:
                    upstream.settimeout(2)
                    assert upstream.recv(7) == b"request"
                observed = wait_for_events(observer, 1)
                assert observed["1"]["forwarding_started_at"] >= released
        finally:
            observer.close()


def test_two_observers_forward_through_both_legs_without_retaining_payloads():
    with socket.socket() as server:
        server.bind(("127.0.0.1", 0))
        server.listen()
        server.settimeout(2)
        upstream_observer = TcpObserver(server.getsockname()[1])
        sdk_observer = None
        try:
            upstream_observer.start()
            sdk_observer = TcpObserver(upstream_observer.port)
            sdk_observer.start()
            with socket.create_connection(("127.0.0.1", sdk_observer.port), timeout=2) as client:
                upstream, _ = server.accept()
                with upstream:
                    upstream.settimeout(2)
                    client.sendall(b"request")
                    assert upstream.recv(7) == b"request"
                    for value in (b"first", b"later", b"final"):
                        upstream.sendall(value)
                        assert client.recv(len(value)) == value
                    for observer in (sdk_observer, upstream_observer):
                        events = wait_for_events(observer, 4)["1"]["events"]
                        assert sum(event["bytes"] for event in events if event["direction"] == "downstream") == 15
                        assert all(set(event) == {"direction", "bytes", "at"} for event in events)
        finally:
            try:
                if sdk_observer is not None:
                    sdk_observer.close()
            finally:
                upstream_observer.close()
