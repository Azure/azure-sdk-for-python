# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Loopback-only Toxiproxy byte observation; never decrypt or retain payloads."""

import copy
from contextlib import contextmanager
import select
import socket
import threading
import time

CANCEL_MAX_BYTES = 64
CANCEL_GRACE_SECONDS = 0.05

# The same proxy socket receives requests and sends responses.
PROXY_RESETS = (
    ("ConnectionResetError", "upstream", "recv"),
    ("ConnectionResetError", "downstream", "send"),
)


class TcpObserver:
    def __init__(self, upstream_port):
        self.upstream = ("127.0.0.1", upstream_port)
        self.listener = None
        self.thread = None
        self.workers = []
        self.stop = threading.Event()
        self.lock = threading.Lock()
        self.changed = threading.Condition(self.lock)
        self.forwarding = set()
        self.connections = {}
        self.errors = []
        self.new_connections = threading.Event()
        self.new_connections.set()
        self._callback = None
        self._callbacks_running = 0

    @contextmanager
    def forwarding_callback(self, callback):
        """Unregister before waiting for callbacks already running outside the lock."""
        with self.changed:
            assert self._callback is None and self._callbacks_running == 0
            self._callback = callback
        try:
            yield
        finally:
            with self.changed:
                self._callback = None
                if not self.changed.wait_for(lambda: self._callbacks_running == 0, timeout=5):
                    raise TimeoutError("Observer forwarding callback did not stop")

    def start(self):
        self.listener = socket.socket()
        self.listener.bind(("127.0.0.1", 0))
        self.listener.listen()
        self.listener.settimeout(0.1)
        self.port = self.listener.getsockname()[1]
        self.thread = threading.Thread(target=self._accept, name="cosmos-byte-observer")
        self.thread.start()
        return self

    def _accept(self):
        try:
            while not self.stop.is_set():
                try:
                    client, peer = self.listener.accept()
                except socket.timeout:
                    continue
                with self.lock:
                    identity = str(len(self.connections) + 1)
                    self.connections[identity] = {
                        "peer": f"{peer[0]}:{peer[1]}",
                        "accepted_at": time.perf_counter(),
                        "closed_at": None,
                        "end_reason": None,
                        "end_direction": None,
                        "end_operation": None,
                        "forwarding_started_at": None,
                        "events": [],
                    }
                worker = threading.Thread(
                    target=self._forward,
                    args=(identity, client),
                    name="cosmos-byte-observer-" + identity,
                )
                self.workers.append(worker)
                worker.start()
        except OSError as error:
            with self.lock:
                self.errors.append(f"accept: {type(error).__name__}: {error}")

    def _open_upstream(self, identity, client):
        return socket.create_connection(self.upstream, timeout=2)

    def _forward(self, identity, client):
        upstream = None
        reason = "observer_stopped"
        direction, operation = None, "connect"
        try:
            assert self.new_connections.wait(timeout=3), "Replacement connection was not released"
            client.settimeout(2)
            upstream = self._open_upstream(identity, client)
            with self.lock:
                self.connections[identity]["forwarding_started_at"] = time.perf_counter()
            while not self.stop.is_set():
                readable, _, _ = select.select([client, upstream], [], [], 0.1)
                for source in readable:
                    destination = upstream if source is client else client
                    direction = "upstream" if source is client else "downstream"
                    operation = "recv"
                    payload = source.recv(65536)
                    if not payload:
                        reason = direction + "_eof"
                        return
                    event = {
                        "direction": direction,
                        "bytes": len(payload),
                        "at": time.perf_counter(),
                    }
                    with self.changed:
                        callback = self._callback
                        if callback is not None:
                            self._callbacks_running += 1
                    if callback is not None:
                        try:
                            callback(identity, direction)
                        except Exception as error:
                            with self.lock:
                                self.errors.append(f"forwarding callback: {type(error).__name__}: {error}")
                            reason = "forwarding_callback_error"
                            return
                        finally:
                            with self.changed:
                                self._callbacks_running -= 1
                                self.changed.notify_all()
                    operation = "send"
                    with self.changed:
                        self.forwarding.add(identity)
                    try:
                        destination.sendall(payload)
                        del payload
                        with self.lock:
                            self.connections[identity]["events"].append(event)
                    except ConnectionResetError:
                        # The observer received these bytes but cannot confirm how many it forwarded.
                        with self.lock:
                            self.connections[identity]["reset_on_send"] = event
                        raise
                    finally:
                        with self.changed:
                            self.forwarding.remove(identity)
                            self.changed.notify_all()
        except (ConnectionResetError, ConnectionAbortedError, BrokenPipeError) as error:
            reason = type(error).__name__
        except OSError as error:
            reason = type(error).__name__
            with self.lock:
                self.errors.append(f"connection {identity}: {type(error).__name__}: {error}")
        except AssertionError as error:
            reason = "observer_gate_timeout"
            with self.lock:
                self.errors.append(f"connection {identity}: {error}")
        finally:
            client.close()
            if upstream is not None:
                upstream.close()
            with self.lock:
                self.connections[identity]["closed_at"] = time.perf_counter()
                self.connections[identity]["end_reason"] = reason
                self.connections[identity]["end_direction"] = direction
                self.connections[identity]["end_operation"] = operation

    def wait_for_request_bytes(self, before, identity, expected):
        offset = len(before[identity]["events"])

        def caught_up():
            events = self.connections[identity]["events"][offset:]
            return sum(event["bytes"] for event in events if event["direction"] == "upstream") >= expected

        with self.changed:
            assert self.changed.wait_for(caught_up, timeout=CANCEL_GRACE_SECONDS), (
                f"Request byte counts differ: source did not record {expected} bytes on connection {identity}"
            )

    def snapshot(self):
        with self.changed:
            # A receiver can finish before sendall returns and its event is published.
            if not self.changed.wait_for(lambda: not self.forwarding, timeout=3):
                raise TimeoutError("Observer did not finish recording forwarded traffic")
            assert not self.errors, f"Traffic observer failed: {self.errors}"
            return copy.deepcopy(self.connections)

    def close(self):
        self.stop.set()
        self.new_connections.set()
        try:
            if self.thread is not None:
                self.thread.join(timeout=5)
                assert not self.thread.is_alive(), "Observer accept thread did not stop"
            for worker in self.workers:
                worker.join(timeout=5)
                assert not worker.is_alive(), "Observer connection thread did not stop"
            self.snapshot()
        finally:
            if self.listener is not None:
                self.listener.close()


def exchange_events(before, after, identity):
    assert identity in before and identity in after, "The measured read did not use a known connection"
    original = before[identity]
    current = after[identity]
    assert original["closed_at"] is None, "The selected connection was already closed"
    assert original["accepted_at"] == current["accepted_at"] and original["peer"] == current["peer"]
    count = len(original["events"])
    assert current["events"][:count] == original["events"], "Observer history changed"
    return current["events"][count:]


def warmed_connection(before, after):
    active = [
        identity
        for identity, connection in after.items()
        if len(connection["events"]) > len(before.get(identity, {}).get("events", []))
    ]
    assert len(active) == 1, "Warm read traffic was not isolated to one connection"
    (identity,) = active
    events = exchange_events(before, after, identity)
    assert {event["direction"] for event in events} == {"upstream", "downstream"}
    assert after[identity]["closed_at"] is None, "Warm read connection did not remain open"
    return identity


def _describe(events, started, finished):
    return ", ".join(
        f"{event['direction']} {event['bytes']}B at "
        f"start{event['at'] - started:+.4f}s/end{event['at'] - finished:+.4f}s"
        for event in events
    )


def _is_cancel(late_requests, finished):
    # When the SDK gives up on a read it cancels the request on the open connection.
    # Over HTTP/2 that is one small frame: 13 bytes, 35 bytes once TLS wraps it, sent
    # as the read ends. A resent request is far larger (about 280 bytes in these tests).
    if len(late_requests) != 1:
        return False
    (event,) = late_requests
    return event["bytes"] <= CANCEL_MAX_BYTES and event["at"] - finished <= CANCEL_GRACE_SECONDS


def assert_response_exchange(before, after, identity, started, finished, allow_late_response=False):
    events = exchange_events(before, after, identity)
    early = [event for event in events if event["at"] < started]
    assert not early, "Traffic was outside the measured read (before it): " + _describe(early, started, finished)
    late = [event for event in events if event["at"] > finished]
    late_request_bytes = 0
    if allow_late_response:
        # After an expected timeout the proxy can still deliver the held-back response,
        # and the SDK sends one small cancel. Any other late request traffic is an error.
        late_requests = [event for event in late if event["direction"] != "downstream"]
        if _is_cancel(late_requests, finished):
            late_request_bytes = late_requests[0]["bytes"]
        else:
            assert not late_requests, "Request traffic after the timed-out read: " + _describe(
                late_requests, started, finished
            )
        events = [event for event in events if event["at"] <= finished]
    else:
        assert not late, "Traffic was outside the measured read (after it): " + _describe(late, started, finished)
    assert events, "No traffic on the warmed order-read connection"
    assert all(event["bytes"] > 0 for event in events), "Traffic event without bytes"
    upstream = [event for event in events if event["direction"] == "upstream"]
    downstream = [event for event in events if event["direction"] == "downstream"]
    assert upstream and downstream, "Missing request or returning response traffic on the warmed connection"
    assert upstream[0]["at"] <= downstream[0]["at"], "Response traffic preceded the measured request"
    reconnects = [connection["accepted_at"] for key, connection in after.items() if key not in before]
    assert all(
        accepted > downstream[0]["at"] for accepted in reconnects
    ), "A new connection appeared before response traffic on the warmed connection"
    return {
        "connection": identity,
        "request_bytes": sum(event["bytes"] for event in upstream),
        "late_request_bytes": late_request_bytes,
        "response_bytes": sum(event["bytes"] for event in downstream),
        "first_request_after_start": upstream[0]["at"] - started,
        "first_response_after_start": downstream[0]["at"] - started,
        "reconnects_after_start": [accepted - started for accepted in reconnects],
    }


def assert_reset_connection(before, after, identity, started, finished):
    events = exchange_events(before, after, identity)
    closed = after[identity]
    assert (closed["end_reason"], closed["end_direction"], closed["end_operation"]) in PROXY_RESETS, (
        "Expected a TCP reset from Toxiproxy, not EOF"
    )
    assert started <= closed["closed_at"] <= finished, "Reset outside the measured read"
    if closed["end_operation"] == "send":
        response = closed["reset_on_send"]
        assert response["direction"] == "downstream" and response["bytes"] > 0
        events.append(response)
    assert all(started <= event["at"] <= closed["closed_at"] for event in events)
    assert {event["direction"] for event in events} == {
        "upstream",
        "downstream",
    }, "Missing request/returning traffic on the established connection before reset"
    return {
        "connection": identity,
        "reset_after_start": closed["closed_at"] - started,
        "request_bytes": sum(event["bytes"] for event in events if event["direction"] == "upstream"),
        "response_bytes": sum(event["bytes"] for event in events if event["direction"] == "downstream"),
    }


def forwarding_progress(before, after, identity, started, finished, allow_late_response=False):
    result = assert_response_exchange(before, after, identity, started, finished, allow_late_response)
    events = exchange_events(before, after, identity)
    times = [
        event["at"]
        for event in events
        if event["direction"] == "downstream" and (not allow_late_response or event["at"] <= finished)
    ]
    assert times == sorted(times), "Forwarding observations are out of order"
    result.update(
        response_events=len(times),
        last_response_after_start=times[-1] - started,
        forwarding_span=times[-1] - times[0],
        largest_response_gap=max((right - left for left, right in zip(times, times[1:])), default=0),
    )
    return result


def assert_cutoff_connection(before, after, identity, started, finished, cutoff_bytes, baseline_bytes):
    result = assert_response_exchange(before, after, identity, started, finished)
    closed = after[identity]
    assert (closed["end_reason"], closed["end_direction"], closed["end_operation"]) == (
        "downstream_eof",
        "downstream",
        "recv",
    ), "Expected end-of-stream from the proxy after partial forwarding, not a reset"
    assert (
        closed["closed_at"] is not None and started <= closed["closed_at"] <= finished
    ), "Cutoff outside the measured read"
    events = exchange_events(before, after, identity)
    assert all(event["at"] <= closed["closed_at"] for event in events)
    assert 0 < cutoff_bytes < baseline_bytes, "Cutoff does not truncate the response"
    assert result["response_bytes"] == cutoff_bytes, "Forwarded byte count missed the cutoff"
    result["closed_after_start"] = closed["closed_at"] - started
    return result


def assert_persistent_cutoffs(before, after, identity, started, finished, cutoff_bytes, baseline_bytes):
    first = assert_cutoff_connection(before, after, identity, started, finished, cutoff_bytes, baseline_bytes)
    cutoffs = []
    for key, connection in after.items():
        if key in before or connection["accepted_at"] > finished:
            continue
        forwarded_at = connection["forwarding_started_at"]
        assert (
            forwarded_at is not None and forwarded_at <= finished
        ), "Replacement connection did not forward during the read"
        assert started <= connection["accepted_at"] <= forwarded_at
        events = [event for event in connection["events"] if event["at"] <= finished]
        assert all(event["at"] >= forwarded_at and event["bytes"] > 0 for event in events)
        returned = sum(event["bytes"] for event in events if event["direction"] == "downstream")
        assert returned <= cutoff_bytes, "Replacement traffic exceeded the active cutoff"
        closed_at = connection["closed_at"]
        if closed_at is None or closed_at > finished:
            continue
        if (
            connection["end_reason"],
            connection["end_direction"],
            connection["end_operation"],
        ) != ("downstream_eof", "downstream", "recv"):
            continue
        assert all(event["at"] <= closed_at for event in events)
        assert returned == cutoff_bytes, "Replacement EOF did not match the byte cutoff"
        assert any(event["direction"] == "upstream" for event in events)
        cutoffs.append(
            {
                "connection": key,
                "forwarded_bytes": returned,
                "forwarding_started_at": forwarded_at,
                "closed_at": closed_at,
            }
        )
    assert cutoffs, "No replacement connection experienced the persistent cutoff"
    return {"first": first, "replacement_cutoffs": cutoffs}
