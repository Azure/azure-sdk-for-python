# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Owned loopback Toxiproxy process for standalone socket tests."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import json
import os
from pathlib import Path
import socket
import subprocess
import threading
import time
from urllib.error import URLError
from urllib.parse import urlsplit
from urllib.request import ProxyHandler, Request, build_opener

from ._tcp_observer import TcpObserver
from ._toxiproxy_config import VERSION, validate_endpoint, verify_server

READ_TIMEOUT = 3
CUTOFF_BYTES = 20000


class OwnedProxy:
    def __init__(self, server, endpoint, name, directory, observe=False):
        self.server = verify_server(server)
        validate_endpoint(endpoint)
        parsed = urlsplit(endpoint)
        self.upstream = f"127.0.0.1:{parsed.port or 443}"
        self.name = name
        self.directory = Path(directory)
        self.process = None
        self.log = None
        self.proxy = None
        self.opener = build_opener(ProxyHandler({}))
        self.observer = TcpObserver(parsed.port or 443) if observe else None
        self.sdk_observer = None

    def request(self, path, body=None, method=None, *, timeout=2):
        request = Request(
            self.api + path,
            data=None if body is None else json.dumps(body).encode("utf-8"),
            headers={
                "User-Agent": "CosmosToxiproxyTests/1.0",
                "Content-Type": "application/json",
            },
            method=method,
        )
        with self.opener.open(request, timeout=timeout) as response:
            payload = response.read()
        return json.loads(payload) if payload else None

    def start(self):
        if self.observer is not None:
            self.observer.start()
            self.upstream = f"127.0.0.1:{self.observer.port}"
        with socket.socket() as reservation:
            reservation.bind(("127.0.0.1", 0))
            port = reservation.getsockname()[1]
        self.api = f"http://127.0.0.1:{port}"
        self.directory.mkdir(parents=True, exist_ok=True)
        self.log = (self.directory / "server.log").open("wb")
        environment = {
            key: value
            for key, value in os.environ.items()
            if key.upper() not in ("TOXIPROXY_AUTH_TOKEN", "TOXIPROXY_URL")
        }
        self.process = subprocess.Popen(
            [
                str(self.server),
                "-host",
                "127.0.0.1",
                "-port",
                str(port),
            ],
            env=environment,
            stdout=self.log,
            stderr=subprocess.STDOUT,
        )
        deadline = time.perf_counter() + 10
        while True:
            if self.process.poll() is not None:
                raise RuntimeError(f"Toxiproxy exited at startup; see {self.directory / 'server.log'}")
            try:
                version = self.request("/version")
                break
            except URLError:
                if time.perf_counter() >= deadline:
                    raise
                time.sleep(0.05)
        assert version == {"version": VERSION}
        assert self.request("/proxies") == {}, "Unexpected pre-existing proxy state"
        self.proxy = self.request(
            "/proxies",
            {
                "name": self.name,
                "listen": "127.0.0.1:0",
                "upstream": self.upstream,
                "enabled": True,
            },
        )
        assert self.process.poll() is None, "Owned server exited during route creation"
        assert self.proxy["listen"].startswith("127.0.0.1:")
        self.endpoint = "https://" + self.proxy["listen"] + "/"
        self.sdk_endpoint = self.endpoint
        return self

    def observe_sdk_side(self):
        assert self.sdk_observer is None
        assert not self.observer.snapshot(), "Observe before warming connections"
        self.sdk_observer = TcpObserver(urlsplit(self.endpoint).port)
        self.sdk_observer.start()
        self.sdk_endpoint = f"https://127.0.0.1:{self.sdk_observer.port}/"

    def assert_enabled(self):
        route = self.request("/proxies/" + self.name)
        assert route["enabled"] is True, "Response fault must not disable the route"
        assert route["listen"] == self.proxy["listen"]
        assert self.process.poll() is None

    @contextmanager
    def persistent_cutoff(self):
        assert self.sdk_observer is not None
        assert self.sdk_observer.new_connections.is_set(), "Replacement forwarding is gated"
        assert self.observer.new_connections.is_set(), "Upstream forwarding is gated"
        self.assert_enabled()
        path = "/proxies/" + self.name + "/toxics"
        assert self.request(path) == []
        configuration = {
            "name": "response-limit_data",
            "type": "limit_data",
            "stream": "downstream",
            "toxicity": 1.0,
            "attributes": {"bytes": CUTOFF_BYTES},
        }
        created = self.request(path, configuration)
        try:
            assert all(created[key] == value for key, value in configuration.items())
            yield
        finally:
            # The pinned server may take five seconds to drain a closed consumer.
            self.request(path + "/" + configuration["name"], method="DELETE", timeout=10)
            assert self.request(path) == []
            self.assert_enabled()

    def prepare_reset(self):
        assert self.observer is not None
        assert not self.observer.snapshot(), "Install reset socket settings before opening connections"
        assert self.request("/proxies/" + self.name + "/toxics") == []
        configuration = {
            "name": "single-reset",
            "type": "reset_peer",
            "stream": "downstream",
            "toxicity": 0.0,
            "attributes": {"timeout": 0},
        }
        created = self.request("/proxies/" + self.name + "/toxics", configuration)
        assert all(created[key] == value for key, value in configuration.items())

    def remove_reset(self):
        self.request("/proxies/" + self.name + "/toxics/single-reset", method="DELETE")
        assert self.request("/proxies/" + self.name + "/toxics") == []
        self.assert_enabled()

    def single_reset(self, identity):
        def arm():
            enabled = self.request(
                "/proxies/" + self.name + "/toxics/single-reset",
                {"toxicity": 1.0},
                method="POST",
            )
            assert enabled["toxicity"] == 1.0

        return self._single_interruption(
            self.observer,
            identity,
            "reset",
            "single-reset",
            ("ConnectionResetError", "upstream", "recv"),
            arm,
            self.remove_reset,
        )

    def remove_cutoff(self):
        self.request(
            "/proxies/" + self.name + "/toxics/single-cutoff",
            method="DELETE",
            timeout=10,
        )
        assert self.request("/proxies/" + self.name + "/toxics") == []
        self.assert_enabled()

    def single_cutoff(self, identity, cutoff_bytes=CUTOFF_BYTES):
        assert self.sdk_observer is not None
        assert cutoff_bytes == CUTOFF_BYTES

        def arm():
            self.assert_enabled()
            path = "/proxies/" + self.name + "/toxics"
            assert self.request(path) == []
            configuration = {
                "name": "single-cutoff",
                "type": "limit_data",
                "stream": "downstream",
                "toxicity": 1.0,
                "attributes": {"bytes": cutoff_bytes},
            }
            created = self.request(path, configuration)
            assert all(created[key] == value for key, value in configuration.items())

        return self._single_interruption(
            self.sdk_observer,
            identity,
            "cutoff",
            "single-cutoff",
            ("downstream_eof", "downstream", "recv"),
            arm,
            self.remove_cutoff,
        )

    @contextmanager
    def _single_interruption(self, observer, identity, kind, toxic_name, expected_close, arm, remove):
        stop = threading.Event()
        observer.new_connections.clear()

        def restore():
            deadline = time.perf_counter() + READ_TIMEOUT
            while not stop.is_set():
                connection = observer.snapshot()[identity]
                if connection["closed_at"] is not None:
                    observed_close = (
                        connection["end_reason"],
                        connection["end_direction"],
                        connection["end_operation"],
                    )
                    # Release retries after disarming, even if the close evidence is wrong.
                    remove()
                    observer.new_connections.set()
                    assert observed_close == expected_close, (
                        f"Connection {identity} closed at {connection['closed_at']} after {kind} was armed "
                        f"at {armed_at}: expected {expected_close}, observed {observed_close}"
                    )
                    return
                assert time.perf_counter() < deadline, "No interruption observed on the warmed connection"
                stop.wait(0.001)
            raise AssertionError("Read finished before the interruption was observed")

        try:
            arm()
            armed_at = time.perf_counter()
            with ThreadPoolExecutor(max_workers=1, thread_name_prefix="cosmos-" + kind + "-removal") as executor:
                removal = executor.submit(restore)
                try:
                    yield
                finally:
                    try:
                        removal.result(timeout=READ_TIMEOUT + 1)
                    finally:
                        stop.set()
                        observer.new_connections.set()
        finally:
            try:
                remaining = self.request("/proxies/" + self.name + "/toxics")
                if any(toxic["name"] == toxic_name for toxic in remaining):
                    remove()
            finally:
                observer.new_connections.set()

    def set_enabled(self, enabled):
        assert self.process.poll() is None, "Owned Toxiproxy server exited"
        self.proxy = self.request("/proxies/" + self.name, {"enabled": enabled}, method="PATCH")
        assert self.proxy["enabled"] is enabled
        assert self.proxy["listen"] + "/" == self.endpoint.removeprefix("https://")
        if not enabled:
            with socket.socket() as probe:
                probe.settimeout(1)
                assert (
                    probe.connect_ex(("127.0.0.1", urlsplit(self.endpoint).port)) != 0
                ), "Disabled proxy still accepts connections"

    def close(self):
        try:
            if self.proxy is not None and self.process.poll() is None:
                self.request("/proxies/" + self.name, method="DELETE")
                assert self.request("/proxies") == {}
        finally:
            try:
                if self.process is not None:
                    if self.process.poll() is None:
                        self.process.terminate()
                    try:
                        self.process.wait(timeout=10)
                    except subprocess.TimeoutExpired:
                        self.process.kill()
                        self.process.wait(timeout=10)
                        raise
                    with socket.socket() as probe:
                        probe.settimeout(1)
                        assert (
                            probe.connect_ex(("127.0.0.1", urlsplit(self.api).port)) != 0
                        ), "Management listener remained after owned server shutdown"
            finally:
                try:
                    if self.sdk_observer is not None:
                        self.sdk_observer.close()
                finally:
                    try:
                        if self.observer is not None:
                            self.observer.close()
                    finally:
                        if self.log is not None:
                            self.log.close()
