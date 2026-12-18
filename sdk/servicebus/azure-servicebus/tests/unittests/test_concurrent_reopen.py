# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for
# license information.
# --------------------------------------------------------------------------
"""Concurrent operations on one receiver share a single reopen after a retryable connection failure.

When the service closes the connection, every operation in flight on the receiver fails with a retryable error
and retries. The retries must open one new handler between them, a late failure from the old handler must not
close the new one, and nothing may reopen once close() has been called.
"""
import asyncio  # pylint:disable=do-not-import-asyncio
import datetime
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from azure.servicebus import AutoLockRenewer, ServiceBusClient, ServiceBusReceivedMessage
from azure.servicebus.aio import AutoLockRenewer as AsyncAutoLockRenewer, ServiceBusClient as AsyncServiceBusClient
from azure.servicebus.exceptions import MessageLockLostError, OperationTimeoutError, ServiceBusError
from azure.servicebus._pyamqp.error import AMQPConnectionError, AMQPException, ErrorCondition

CONCURRENCY = 20


def _connection_closed():
    return AMQPConnectionError(ErrorCondition.ConnectionCloseForced, description="connection closed by the service")


def _wait(event):
    if event is not None:
        assert event.wait(5)


async def _wait_async(event):
    if event is not None:
        await asyncio.wait_for(event.wait(), 5)


class _FakeHandler:  # pylint: disable=too-many-instance-attributes
    """Stands in for the AMQP client, for both the sync and the async receiver.

    A broken handler fails every request like a dropped connection, once `all_in_flight` (if given) is set by the
    CONCURRENCY-th request. A closed one fails requests like pyamqp's closed client. The open signals `opening` and
    blocks until `release_open`; the close likewise signals `closing` and blocks until `release_close`, then, with
    `interrupt_close`, raises (sync) or blocks until cancelled (async). Events are threading.Event for the sync
    receiver and asyncio.Event for the async one.
    """

    _link = None  # nothing to drain on close

    def __init__(  # pylint: disable=too-many-arguments, too-many-positional-arguments
        self,
        broken=False,
        all_in_flight=None,
        opening=None,
        release_open=None,
        closing=None,
        release_close=None,
        interrupt_close=False,
    ):
        self.broken = broken
        self.all_in_flight = all_in_flight
        self.opening = opening
        self.release_open = release_open
        self.closing = closing
        self.release_close = release_close
        self.interrupt_close = interrupt_close
        self.in_flight = 0
        self.closed = 0
        self._shutdown = False
        self._lock = threading.Lock()

    @staticmethod
    def _signal(event):
        if event is not None:
            event.set()

    def open(self, connection=None):
        self._signal(self.opening)
        _wait(self.release_open)

    async def open_async(self, connection=None):
        self._signal(self.opening)
        await _wait_async(self.release_open)

    def client_ready(self):
        return True

    async def client_ready_async(self):
        return True

    def close(self):
        self.closed += 1
        self._shutdown = True
        self._signal(self.closing)
        _wait(self.release_close)
        if self.interrupt_close:
            raise RuntimeError("close interrupted")

    async def close_async(self):
        self.closed += 1
        self._shutdown = True
        self._signal(self.closing)
        await _wait_async(self.release_close)
        if self.interrupt_close:
            await asyncio.sleep(10)

    def _enter(self, started):
        with self._lock:
            self.in_flight += 1
            if self.in_flight >= CONCURRENCY:
                self._signal(self.all_in_flight)
        self._signal(started)
        return self.all_in_flight if self.broken else None

    def _result(self, failure):
        if failure is not None:
            raise failure()
        if self.broken:
            raise _connection_closed()
        if self._shutdown:  # what pyamqp raises once the client was closed under the request
            raise AttributeError("'NoneType' object has no attribute '_connection'")
        return "ok"

    def request(self, started=None, gate=None, failure=None):
        _wait(self._enter(started))
        _wait(gate)
        return self._result(failure)

    async def request_async(self, started=None, gate=None, failure=None):
        await _wait_async(self._enter(started))
        await _wait_async(gate)
        return self._result(failure)

    def mgmt_request(self, message, **kwargs):
        self._result(None)
        return 200, "OK", _LOCK_RENEWED

    async def mgmt_request_async(self, message, **kwargs):
        return self.mgmt_request(message, **kwargs)


# A management response renewing a lock until 2100-01-01.
_LOCK_RENEWED = SimpleNamespace(application_properties={}, value={b"expirations": [4102444800000]})


def _locked_message():
    message = MagicMock(spec=ServiceBusReceivedMessage)
    message._is_peeked_message = False
    message._settled = False
    message.lock_token = "00000000-0000-0000-0000-000000000001"
    return message


def _signal_when_opening(receiver, count, event):
    """Sets `event` once `count` calls have entered `receiver._open`."""
    calls = []
    original = receiver._open

    def _open(*args, **kwargs):
        calls.append(None)
        if len(calls) == count:
            event.set()
        return original(*args, **kwargs)

    receiver._open = _open


def _receiver_creating(client_type, make_handler, **kwargs):
    """A receiver whose n-th handler (from 0) is `make_handler(n)`; returns it and the list of created handlers."""
    client = client_type("fake.servicebus.windows.net", MagicMock(), retry_backoff_factor=0.05)
    receiver = client.get_queue_receiver("q", **kwargs)
    created = []

    def create_handler(auth):
        created.append(make_handler(len(created)))
        receiver._handler = created[-1]

    receiver._create_handler = create_handler
    return receiver, created


def _patch_sync_auth():
    return patch("azure.servicebus._servicebus_receiver.create_authentication", lambda c: None)


def _patch_async_auth():
    return patch("azure.servicebus.aio._servicebus_receiver_async.create_authentication", AsyncMock(return_value=None))


def _assert_reopened_once(receiver, created):
    assert len(created) == 2  # the initial handler and exactly one replacement
    assert created[0].closed == 1
    assert created[1].closed == 0
    assert receiver._handler is created[1] and receiver._running


async def _assert_can_still_reopen(receiver, created):
    await receiver._close_handler()
    await asyncio.wait_for(receiver._open(), 5)  # hangs if an earlier wait left the reopen blocked
    assert receiver._handler is created[-1] and receiver._running


# The replacement's open is held until every operation has failed and retried, so all retries find it opening.
def test_sync_concurrent_failures_share_one_reopen():
    all_in_flight, all_retried = threading.Event(), threading.Event()
    receiver, created = _receiver_creating(
        ServiceBusClient,
        lambda n: _FakeHandler(broken=True, all_in_flight=all_in_flight) if n == 0 else _FakeHandler(
            release_open=all_retried
        ),
    )

    def operation():
        return receiver._open().request()

    with _patch_sync_auth():
        receiver._open()
        _signal_when_opening(receiver, 2 * CONCURRENCY, all_retried)
        with ThreadPoolExecutor(CONCURRENCY) as pool:
            futures = [pool.submit(receiver._do_retryable_operation, operation) for _ in range(CONCURRENCY)]
            assert [f.result(timeout=30) for f in futures] == ["ok"] * CONCURRENCY

    _assert_reopened_once(receiver, created)


@pytest.mark.asyncio
async def test_async_concurrent_failures_share_one_reopen():
    all_in_flight, all_retried = asyncio.Event(), asyncio.Event()
    receiver, created = _receiver_creating(
        AsyncServiceBusClient,
        lambda n: _FakeHandler(broken=True, all_in_flight=all_in_flight) if n == 0 else _FakeHandler(
            release_open=all_retried
        ),
    )

    async def operation():
        return await (await receiver._open()).request_async()

    with _patch_async_auth():
        await receiver._open()
        _signal_when_opening(receiver, 2 * CONCURRENCY, all_retried)
        results = await asyncio.gather(*(receiver._do_retryable_operation(operation) for _ in range(CONCURRENCY)))

    assert results == ["ok"] * CONCURRENCY
    _assert_reopened_once(receiver, created)


def test_sync_stale_failure_from_before_the_first_open_does_not_close_the_reopened_handler():
    all_in_flight, release_slow = threading.Event(), threading.Event()
    receiver, created = _receiver_creating(
        ServiceBusClient, lambda n: _FakeHandler(broken=n == 0, all_in_flight=all_in_flight)
    )

    def operation(gate=None):
        return receiver._open().request(gate=gate)

    with _patch_sync_auth():
        # Nothing has opened the receiver, so the first attempts start without a handler.
        with ThreadPoolExecutor(CONCURRENCY) as pool:
            slow = pool.submit(receiver._do_retryable_operation, operation, gate=release_slow)
            fast = [pool.submit(receiver._do_retryable_operation, operation) for _ in range(CONCURRENCY - 1)]
            assert [f.result(timeout=30) for f in fast] == ["ok"] * (CONCURRENCY - 1)
            assert len(created) == 2
            release_slow.set()  # the slow operation's failure on the first handler arrives after the reopen
            assert slow.result(timeout=30) == "ok"

    _assert_reopened_once(receiver, created)


@pytest.mark.asyncio
async def test_async_stale_failure_from_before_the_first_open_does_not_close_the_reopened_handler():
    all_in_flight, release_slow = asyncio.Event(), asyncio.Event()
    receiver, created = _receiver_creating(
        AsyncServiceBusClient, lambda n: _FakeHandler(broken=n == 0, all_in_flight=all_in_flight)
    )

    async def operation(gate=None):
        return await (await receiver._open()).request_async(gate=gate)

    with _patch_async_auth():
        slow = asyncio.ensure_future(receiver._do_retryable_operation(operation, gate=release_slow))
        fast = await asyncio.gather(*(receiver._do_retryable_operation(operation) for _ in range(CONCURRENCY - 1)))
        assert fast == ["ok"] * (CONCURRENCY - 1)
        assert len(created) == 2
        release_slow.set()
        assert await asyncio.wait_for(slow, 30) == "ok"

    _assert_reopened_once(receiver, created)


# An attempt that starts with no handler running opens one, or finds one another operation opened, and fails on it:
# the failure closes that handler, so the retry reconnects.
@pytest.mark.parametrize("opened_elsewhere", [False, True])
def test_sync_failure_on_the_handler_an_attempt_opened_is_retried(opened_elsewhere):
    receiver, created = _receiver_creating(ServiceBusClient, lambda n: _FakeHandler(broken=n == 0))
    receiver._config.retry_total = 1

    def operation():
        if opened_elsewhere and not created:
            with ThreadPoolExecutor(1) as pool:
                pool.submit(receiver._open).result(timeout=5)
        return receiver._open().request()

    with _patch_sync_auth():
        assert receiver._do_retryable_operation(operation) == "ok"

    _assert_reopened_once(receiver, created)


@pytest.mark.asyncio
@pytest.mark.parametrize("opened_elsewhere", [False, True])
async def test_async_failure_on_the_handler_an_attempt_opened_is_retried(opened_elsewhere):
    receiver, created = _receiver_creating(AsyncServiceBusClient, lambda n: _FakeHandler(broken=n == 0))
    receiver._config.retry_total = 1

    async def operation():
        if opened_elsewhere and not created:
            await asyncio.ensure_future(receiver._open())  # another task, so another operation's context
        return await (await receiver._open()).request_async()

    with _patch_async_auth():
        assert await receiver._do_retryable_operation(operation) == "ok"

    _assert_reopened_once(receiver, created)


def test_sync_waiting_for_another_open_honors_the_timeout():
    opening, release = threading.Event(), threading.Event()
    receiver, _ = _receiver_creating(ServiceBusClient, lambda n: _FakeHandler(opening=opening, release_open=release))

    with _patch_sync_auth():
        holder = threading.Thread(target=receiver._open)
        holder.start()
        assert opening.wait(5)
        started = time.monotonic()
        with pytest.raises(OperationTimeoutError):
            receiver._open(timeout=0.3)
        assert time.monotonic() - started < 1
        release.set()
        holder.join(5)

    assert receiver._running


def test_sync_open_accepts_a_timeout_beyond_the_lock_limit():
    receiver, created = _receiver_creating(ServiceBusClient, lambda n: _FakeHandler())

    with _patch_sync_auth():
        assert receiver._open(timeout=float("inf")) is created[0]


@pytest.mark.asyncio
async def test_async_waiting_for_another_open_honors_the_timeout():
    opening, release = asyncio.Event(), asyncio.Event()
    receiver, created = _receiver_creating(
        AsyncServiceBusClient, lambda n: _FakeHandler(opening=opening, release_open=release if n == 0 else None)
    )

    with _patch_async_auth():
        holder = asyncio.ensure_future(receiver._open())
        await asyncio.wait_for(opening.wait(), 5)
        started = time.monotonic()
        with pytest.raises(OperationTimeoutError):
            await receiver._open(timeout=0.3)
        assert time.monotonic() - started < 1
        release.set()
        await asyncio.wait_for(holder, 5)
        await _assert_can_still_reopen(receiver, created)


# Shutting down the event loop cancels every task, including what a waiting open runs in the background.
@pytest.mark.asyncio
async def test_async_cancelling_what_a_waiting_open_spawned_keeps_the_open_exclusive():
    opening, release = asyncio.Event(), asyncio.Event()
    receiver, created = _receiver_creating(
        AsyncServiceBusClient, lambda n: _FakeHandler(opening=opening, release_open=release if n == 0 else None)
    )

    with _patch_async_auth():
        opener = asyncio.ensure_future(receiver._open())
        await asyncio.wait_for(opening.wait(), 5)
        before = asyncio.all_tasks()
        waiter = asyncio.ensure_future(receiver._open(timeout=5))
        for _ in range(10):  # let the waiter start waiting
            await asyncio.sleep(0)
        for task in asyncio.all_tasks() - before - {waiter}:
            task.cancel()
        await asyncio.wait({waiter}, timeout=0.2)
        release.set()
        await asyncio.wait_for(opener, 5)
        await asyncio.wait({waiter}, timeout=5)
        assert waiter.done()
        assert len(created) == 1 and receiver._running  # the waiter never opened a handler beside the opener
        await _assert_can_still_reopen(receiver, created)


# An operation waiting for another operation's open is cancelled, as asyncio.wait_for around it does on a timeout,
# at each point of the hand-over of the open.
@pytest.mark.asyncio
@pytest.mark.parametrize("ticks_after_release", [None, 0, 1, 2, 3])
async def test_async_cancelling_an_operation_waiting_for_another_open_leaves_the_receiver_usable(ticks_after_release):
    opening, release = asyncio.Event(), asyncio.Event()
    receiver, created = _receiver_creating(
        AsyncServiceBusClient, lambda n: _FakeHandler(opening=opening, release_open=release if n == 0 else None)
    )

    with _patch_async_auth():
        opener = asyncio.ensure_future(receiver._open())
        await asyncio.wait_for(opening.wait(), 5)
        waiter = asyncio.ensure_future(receiver._open(timeout=5))
        for _ in range(10):  # let the waiter start waiting
            await asyncio.sleep(0)
        if ticks_after_release is None:
            waiter.cancel()  # while the opener is still opening
            release.set()
            await asyncio.wait_for(opener, 5)
        else:
            release.set()
            await asyncio.wait_for(opener, 5)
            for _ in range(ticks_after_release):
                await asyncio.sleep(0)
            waiter.cancel()
        await asyncio.wait({waiter}, timeout=5)
        assert waiter.done()
        assert len(created) == 1
        await _assert_can_still_reopen(receiver, created)


def test_sync_open_failing_after_the_link_is_up_closes_it():
    renewer = AutoLockRenewer()
    renewer.close()  # registering the session now raises, after the link is up
    receiver, created = _receiver_creating(
        ServiceBusClient, lambda n: _FakeHandler(), session_id="s1", auto_lock_renewer=renewer
    )

    with _patch_sync_auth():
        with pytest.raises(ServiceBusError):
            receiver._open()

    assert created[0].closed == 1
    assert not receiver._running and receiver._handler is None


@pytest.mark.asyncio
async def test_async_open_failing_after_the_link_is_up_closes_it():
    renewer = AsyncAutoLockRenewer()
    await renewer.close()
    receiver, created = _receiver_creating(
        AsyncServiceBusClient, lambda n: _FakeHandler(), session_id="s1", auto_lock_renewer=renewer
    )

    with _patch_async_auth():
        with pytest.raises(ServiceBusError):
            await receiver._open()

    assert created[0].closed == 1
    assert not receiver._running and receiver._handler is None


# close() does not wait for an open in progress (blocked in the credential fetch or the AMQP open), and nothing
# reopens after it: the opener closes whatever it opened and fails like any operation on a closed receiver, and an
# operation waiting to open fails the same way.
@pytest.mark.parametrize("blocked_in", ["auth", "open"])
def test_sync_close_during_an_open_leaves_no_handler(blocked_in):
    opening, release = threading.Event(), threading.Event()
    in_open = blocked_in == "open"
    receiver, created = _receiver_creating(
        ServiceBusClient, lambda n: _FakeHandler(opening=opening, release_open=release) if in_open else _FakeHandler()
    )

    def create_authentication(client):
        if not in_open:
            opening.set()
            assert release.wait(5)

    with patch("azure.servicebus._servicebus_receiver.create_authentication", create_authentication):
        with ThreadPoolExecutor(2) as pool:
            opener = pool.submit(receiver._open)
            assert opening.wait(5)
            waiter = pool.submit(receiver._open)
            started = time.monotonic()
            receiver.close()
            assert time.monotonic() - started < 1  # did not wait for the open
            release.set()
            for future in (opener, waiter):
                with pytest.raises(ValueError, match="already been shutdown"):
                    future.result(timeout=5)

    assert len(created) == 1 and created[0].closed == 1
    assert receiver._handler is None and not receiver._running


@pytest.mark.asyncio
@pytest.mark.parametrize("blocked_in", ["auth", "open"])
async def test_async_close_during_an_open_leaves_no_handler(blocked_in):
    opening, release = asyncio.Event(), asyncio.Event()
    in_open = blocked_in == "open"
    receiver, created = _receiver_creating(
        AsyncServiceBusClient,
        lambda n: _FakeHandler(opening=opening, release_open=release) if in_open else _FakeHandler(),
    )

    async def create_authentication(client):
        if not in_open:
            opening.set()
            await asyncio.wait_for(release.wait(), 5)

    with patch("azure.servicebus.aio._servicebus_receiver_async.create_authentication", create_authentication):
        opener = asyncio.ensure_future(receiver._open())
        await asyncio.wait_for(opening.wait(), 5)
        waiter = asyncio.ensure_future(receiver._open())
        await asyncio.wait_for(receiver.close(), 1)  # does not wait for the open
        release.set()
        for task in (opener, waiter):
            with pytest.raises(ValueError, match="already been shutdown"):
                await asyncio.wait_for(task, 5)

    assert len(created) == 1 and created[0].closed == 1
    assert receiver._handler is None and not receiver._running


class _OtherAmqpError(Exception):
    """The base error of an AMQP library other than pyamqp, such as uamqp."""


# An operation is in flight on the handler when another operation's connection failure closes it, so the
# in-flight one then fails with whatever the closed client raises. A receiver retries that on the new handler; a
# session receiver cannot get its session back on a new link, so it still fails. A failure with a definite meaning,
# from the service or the caller, is raised as usual and never retried. That includes any error from the AMQP library
# the receiver's transport uses, named by the last column when it is not pyamqp.
_CLOSED_UNDER_IN_FLIGHT_CASES = [
    pytest.param(None, None, None, None, id="retried"),
    pytest.param("s1", None, ServiceBusError, None, id="session"),
    pytest.param(None, lambda: MessageLockLostError(message="lock lost"), MessageLockLostError, None, id="lock-lost"),
    pytest.param(None, lambda: TypeError("bad argument"), ServiceBusError, None, id="caller-error"),
    pytest.param(
        None,
        lambda: AMQPException(condition=b"com.microsoft:argument-error"),
        ServiceBusError,
        None,
        id="service-error",
    ),
    pytest.param(None, _OtherAmqpError, ServiceBusError, _OtherAmqpError, id="other-amqp-library-error"),
]


def _use_amqp_error(receiver, amqp_error):
    """Makes the receiver's transport report `amqp_error` as its AMQP library's base error, if given."""
    if amqp_error is not None:
        receiver._amqp_transport = type("_Transport", (receiver._amqp_transport,), {"AMQP_ERROR": amqp_error})


@pytest.mark.parametrize("session_id, failure, expected, amqp_error", _CLOSED_UNDER_IN_FLIGHT_CASES)
def test_sync_failure_on_a_handler_another_operation_closed(session_id, failure, expected, amqp_error):
    receiver, created = _receiver_creating(ServiceBusClient, lambda n: _FakeHandler(), session_id=session_id)
    _use_amqp_error(receiver, amqp_error)
    started, gate = threading.Event(), threading.Event()
    calls, dropped = [], []

    def in_flight():
        handler = receiver._open()
        calls.append(handler)
        return handler.request(started=started, gate=gate, failure=failure)

    def drop_once():
        receiver._open()
        if not dropped:
            dropped.append(True)
            raise _connection_closed()
        return "ok"

    with _patch_sync_auth():
        receiver._open()
        with ThreadPoolExecutor(1) as pool:
            pending = pool.submit(receiver._do_retryable_operation, in_flight)
            assert started.wait(5)
            if session_id is None:
                assert receiver._do_retryable_operation(drop_once) == "ok"  # closes the handler, then reopens
            else:
                with pytest.raises(ServiceBusError):
                    receiver._do_retryable_operation(drop_once)
            gate.set()
            if expected is None:
                assert pending.result(timeout=10) == "ok"
            else:
                assert type(pending.exception(timeout=10)) is expected  # pylint: disable=unidiomatic-typecheck

    assert created[0].closed == 1
    assert calls == ([created[0], created[1]] if expected is None else [created[0]])


@pytest.mark.asyncio
@pytest.mark.parametrize("session_id, failure, expected, amqp_error", _CLOSED_UNDER_IN_FLIGHT_CASES)
async def test_async_failure_on_a_handler_another_operation_closed(session_id, failure, expected, amqp_error):
    receiver, created = _receiver_creating(AsyncServiceBusClient, lambda n: _FakeHandler(), session_id=session_id)
    _use_amqp_error(receiver, amqp_error)
    started, gate = asyncio.Event(), asyncio.Event()
    calls, dropped = [], []

    async def in_flight():
        handler = await receiver._open()
        calls.append(handler)
        return await handler.request_async(started=started, gate=gate, failure=failure)

    async def drop_once():
        await receiver._open()
        if not dropped:
            dropped.append(True)
            raise _connection_closed()
        return "ok"

    with _patch_async_auth():
        await receiver._open()
        pending = asyncio.ensure_future(receiver._do_retryable_operation(in_flight))
        await asyncio.wait_for(started.wait(), 5)
        if session_id is None:
            assert await receiver._do_retryable_operation(drop_once) == "ok"
        else:
            with pytest.raises(ServiceBusError):
                await receiver._do_retryable_operation(drop_once)
        gate.set()
        await asyncio.wait({pending}, timeout=10)
        if expected is None:
            assert pending.result() == "ok"
        else:
            assert type(pending.exception()) is expected  # pylint: disable=unidiomatic-typecheck

    assert created[0].closed == 1
    assert calls == ([created[0], created[1]] if expected is None else [created[0]])


def _count_opens(receiver):
    """Returns a list that gets an entry for each later call of `receiver._open_handler`."""
    opens = []
    original = receiver._open_handler

    def _open_handler(*args, **kwargs):
        opens.append(None)
        return original(*args, **kwargs)

    receiver._open_handler = _open_handler
    return opens


# An attempt starts on a running handler, another operation's failure closes it, and the attempt's reopen then fails
# with an error unrelated to that handler: the caller gets that error, not a retry blamed on the other operation.
def test_sync_failed_reopen_after_another_operation_closed_the_handler_is_not_retried():
    receiver, created = _receiver_creating(ServiceBusClient, lambda n: _FakeHandler())

    def create_authentication(client):
        if created:
            raise RuntimeError("credential unavailable")

    def operation():
        if receiver._handler is created[0]:
            with ThreadPoolExecutor(1) as pool:
                pool.submit(receiver._handle_exception, _connection_closed(), created[0]).result(timeout=5)
        return receiver._open().request()

    with patch("azure.servicebus._servicebus_receiver.create_authentication", create_authentication):
        receiver._open()
        opens = _count_opens(receiver)
        with pytest.raises(ServiceBusError) as raised:
            receiver._do_retryable_operation(operation)

    assert type(raised.value) is ServiceBusError  # pylint: disable=unidiomatic-typecheck
    assert isinstance(raised.value.inner_exception, RuntimeError)
    assert len(opens) == 1


@pytest.mark.asyncio
async def test_async_failed_reopen_after_another_operation_closed_the_handler_is_not_retried():
    receiver, created = _receiver_creating(AsyncServiceBusClient, lambda n: _FakeHandler())

    async def create_authentication(client):
        if created:
            raise RuntimeError("credential unavailable")

    async def operation():
        if receiver._handler is created[0]:
            # Another task, so another operation's context.
            await asyncio.ensure_future(receiver._handle_exception(_connection_closed(), created[0]))
        return await (await receiver._open()).request_async()

    with patch("azure.servicebus.aio._servicebus_receiver_async.create_authentication", create_authentication):
        await receiver._open()
        opens = _count_opens(receiver)
        with pytest.raises(ServiceBusError) as raised:
            await receiver._do_retryable_operation(operation)

    assert type(raised.value) is ServiceBusError  # pylint: disable=unidiomatic-typecheck
    assert isinstance(raised.value.inner_exception, RuntimeError)
    assert len(opens) == 1


# A failure's close of the handler is interrupted (an error, or the caller cancelling the operation): later operations
# still reconnect instead of failing on the half-closed handler.
def test_sync_interrupted_close_lets_later_operations_reconnect():
    closing = threading.Event()
    receiver, created = _receiver_creating(
        ServiceBusClient, lambda n: _FakeHandler(broken=n == 0, closing=closing, interrupt_close=True)
    )

    def operation():
        return receiver._open().request()

    with _patch_sync_auth():
        receiver._open()
        with pytest.raises(RuntimeError):
            receiver._do_retryable_operation(operation)
        assert closing.is_set()
        assert [receiver._do_retryable_operation(operation) for _ in range(3)] == ["ok"] * 3

    assert len(created) == 2
    assert receiver._handler is created[1] and receiver._running


@pytest.mark.asyncio
async def test_async_interrupted_close_lets_later_operations_reconnect():
    closing = asyncio.Event()
    receiver, created = _receiver_creating(
        AsyncServiceBusClient, lambda n: _FakeHandler(broken=n == 0, closing=closing, interrupt_close=True)
    )

    async def operation():
        return await (await receiver._open()).request_async()

    with _patch_async_auth():
        await receiver._open()
        failing = asyncio.ensure_future(receiver._do_retryable_operation(operation))
        await asyncio.wait_for(closing.wait(), 5)
        failing.cancel()  # e.g. asyncio.wait_for around the operation timing out
        with pytest.raises(asyncio.CancelledError):
            await failing
        for _ in range(3):
            assert await asyncio.wait_for(receiver._do_retryable_operation(operation), 5) == "ok"

    assert len(created) == 2
    assert receiver._handler is created[1] and receiver._running


# While a failure's close of the handler is in progress, the receiver still counts as running (settlement, lock renewal
# and the AutoLockRenewer reject a receiver that is not), and operations starting meanwhile wait for the close and share
# one reopen.
def test_sync_operations_during_a_close_share_the_reopen():
    closing, release_close, both_opening = threading.Event(), threading.Event(), threading.Event()
    receiver, created = _receiver_creating(
        ServiceBusClient, lambda n: _FakeHandler(broken=n == 0, closing=closing, release_close=release_close)
    )

    def operation():
        return receiver._open().request()

    with _patch_sync_auth():
        receiver._open()
        with ThreadPoolExecutor(3) as pool:
            failing = pool.submit(receiver._do_retryable_operation, operation)
            assert closing.wait(5)
            assert receiver._running and receiver._handler is None
            _signal_when_opening(receiver, 2, both_opening)
            renewing = pool.submit(receiver.renew_message_lock, _locked_message())
            other = pool.submit(receiver._do_retryable_operation, operation)
            assert both_opening.wait(5)
            release_close.set()
            assert failing.result(timeout=10) == "ok"
            assert other.result(timeout=10) == "ok"
            assert isinstance(renewing.result(timeout=10), datetime.datetime)

    _assert_reopened_once(receiver, created)


@pytest.mark.asyncio
async def test_async_operations_during_a_close_share_the_reopen():
    closing, release_close, both_opening = asyncio.Event(), asyncio.Event(), asyncio.Event()
    receiver, created = _receiver_creating(
        AsyncServiceBusClient, lambda n: _FakeHandler(broken=n == 0, closing=closing, release_close=release_close)
    )

    async def operation():
        return await (await receiver._open()).request_async()

    with _patch_async_auth():
        await receiver._open()
        failing = asyncio.ensure_future(receiver._do_retryable_operation(operation))
        await asyncio.wait_for(closing.wait(), 5)
        assert receiver._running and receiver._handler is None
        _signal_when_opening(receiver, 2, both_opening)
        renewing = asyncio.ensure_future(receiver.renew_message_lock(_locked_message()))
        other = asyncio.ensure_future(receiver._do_retryable_operation(operation))
        await asyncio.wait_for(both_opening.wait(), 5)
        release_close.set()
        assert await asyncio.wait_for(failing, 10) == "ok"
        assert await asyncio.wait_for(other, 10) == "ok"
        assert isinstance(await asyncio.wait_for(renewing, 10), datetime.datetime)

    _assert_reopened_once(receiver, created)


def _with_transport(receiver, **overrides):
    """Replaces the receiver's transport with a subclass that overrides the given members."""
    receiver._amqp_transport = type("_Transport", (receiver._amqp_transport,), overrides)


# A PEEK_LOCK receiver drains the link and releases buffered messages before closing the client, which can take a
# while. The client is detached first, so an operation that starts during the drain waits for the close and runs on
# a new handler instead of failing on the closing one.
def test_sync_operations_during_the_drain_on_close_open_a_new_handler():
    draining, release_drain = threading.Event(), threading.Event()
    drained = []
    receiver, created = _receiver_creating(ServiceBusClient, lambda n: _FakeHandler())

    def drain(handler):
        drained.append(handler)
        draining.set()
        _wait(release_drain)

    _with_transport(receiver, drain_and_release_messages=staticmethod(drain))

    with _patch_sync_auth():
        receiver._open()
        with ThreadPoolExecutor(2) as pool:
            failing = pool.submit(receiver._handle_exception, _connection_closed(), created[0])
            assert draining.wait(5)
            assert receiver._handler is None and receiver._running
            other = pool.submit(receiver._open)
            release_drain.set()
            failing.result(timeout=10)
            assert other.result(timeout=10) is created[1]

    assert drained == [created[0]]
    _assert_reopened_once(receiver, created)


@pytest.mark.asyncio
async def test_async_operations_during_the_drain_on_close_open_a_new_handler():
    draining, release_drain = asyncio.Event(), asyncio.Event()
    drained = []
    receiver, created = _receiver_creating(AsyncServiceBusClient, lambda n: _FakeHandler())

    async def drain(handler):
        drained.append(handler)
        draining.set()
        await _wait_async(release_drain)

    _with_transport(receiver, drain_and_release_messages_async=staticmethod(drain))

    with _patch_async_auth():
        await receiver._open()
        failing = asyncio.ensure_future(receiver._handle_exception(_connection_closed(), created[0]))
        await asyncio.wait_for(draining.wait(), 5)
        assert receiver._handler is None and receiver._running
        other = asyncio.ensure_future(receiver._open())
        release_drain.set()
        await asyncio.wait_for(failing, 10)
        assert await asyncio.wait_for(other, 10) is created[1]

    assert drained == [created[0]]
    _assert_reopened_once(receiver, created)
