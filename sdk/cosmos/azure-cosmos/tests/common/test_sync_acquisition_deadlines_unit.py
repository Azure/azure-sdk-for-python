# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for
# license information.
# -------------------------------------------------------------------------
"""Tests that a synchronous request waits for client setup only until its own time
limit.

The first request on a client sets up a client handle in a background thread. These
tests replace the compiled extension with fakes and use real Python threads, so they
check timing and who owns the handle, not real network cancellation.
"""

import contextvars
import logging
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from azure.cosmos import CosmosClient
from azure.cosmos._backend import binding_adapter
from azure.cosmos._backend import _binding_adapter_shared as shared
from azure.cosmos._backend.contracts import PreparedPageRequest, PreparedRequest
from azure.cosmos._backend.partition_key_input import BindingPartitionKey
from azure.cosmos.exceptions import CosmosClientTimeoutError


@pytest.fixture
def cold_client(monkeypatch):
    """A client whose setup blocks until the test lets it finish. The installed module
    is replaced with a fake.
    """
    client = CosmosClient("https://alpha-bank.documents.azure.com", "key", timeout=1, _backend="rust")
    entered, finish = threading.Event(), threading.Event()
    handle = object()

    def fake_setup(*_args, **_kwargs):
        entered.set()
        assert finish.wait(5), "test did not let client setup finish"
        return handle

    module = SimpleNamespace(
        acquire_driver_handle=MagicMock(side_effect=fake_setup),
        release_driver_handle=MagicMock(),
        _DriverResponseError=type("_DriverResponseError", (RuntimeError,), {}),
        _DriverTransportError=type("_DriverTransportError", (RuntimeError,), {}),
    )
    monkeypatch.setattr(binding_adapter, "_rust_module", module)
    yield SimpleNamespace(client=client, entered=entered, finish=finish, handle=handle, module=module)
    finish.set()
    pending = getattr(client._adapter, "_init_future", None)
    if pending is not None:
        pending.exception(timeout=5)
    client.close()


@pytest.mark.parametrize(
    "operation", ["create_item", "read_item", "upsert_item", "replace_item", "patch_item", "delete_item"]
)
@pytest.mark.parametrize("client_default", [False, True], ids=["per-call", "client-default"])
def test_sync_item_timeout_returns_before_client_setup_finishes_rust(cold_client, operation, client_default):
    """Each item operation raises a timeout while client setup is still running, with
    either a per-call or a client-wide time limit. No request is sent, and setup
    carries on, so the handle is ready afterwards.
    """
    case = cold_client
    send = MagicMock()
    setattr(case.module, operation, send)
    container = case.client.get_database_client("sales").get_container_client("orders")
    body = {"id": "order-42", "pk": "A"}
    arguments = {
        "create_item": (body,),
        "read_item": ("order-42",),
        "upsert_item": (body,),
        "replace_item": ("order-42", body),
        "patch_item": ("order-42",),
        "delete_item": ("order-42",),
    }
    options = {} if client_default else {"timeout": 1}
    if operation not in ("create_item", "upsert_item"):
        options["partition_key"] = "A"
    if operation == "patch_item":
        options["patch_operations"] = [{"op": "set", "path": "/value", "value": 1}]

    with ThreadPoolExecutor(max_workers=1) as pool:
        pending = pool.submit(getattr(container, operation), *arguments[operation], **options)
        try:
            assert case.entered.wait(2)
            with pytest.raises(CosmosClientTimeoutError):
                pending.result(timeout=2)
            assert not case.finish.is_set()
            send.assert_not_called()
        finally:
            case.finish.set()
    assert case.client._adapter._ensure_driver_handle() is case.handle
    case.module.acquire_driver_handle.assert_called_once()


@pytest.mark.parametrize(
    "path,expired",
    [(path, expired) for path in ("execute", "metadata", "page") for expired in (False, True)] + [("ranges", False)],
)
def test_sync_other_request_paths_limit_wait_for_client_setup_rust(cold_client, path, expired):
    """Database requests, container metadata, paged listing and feed ranges also stop
    waiting at their time limit without sending a request. When the time limit has
    already passed, setup is not started at all.
    """
    case = cold_client
    adapter = case.client._adapter
    send = MagicMock()
    deadline = time.monotonic() + (-1 if expired else 0.1)
    if path == "metadata":
        case.module.get_container_metadata = send
        call = lambda: adapter.get_container_metadata("dbs/sales/colls/orders", deadline=deadline)
    elif path == "page":
        case.module.list_databases = send
        call = lambda: next(
            adapter.execute_pages(PreparedPageRequest(op="list_databases", container_link=""), deadline=deadline)
        )
    elif path == "ranges":
        case.module.read_feed_ranges = send
        container = case.client.get_database_client("sales").get_container_client("orders")
        call = lambda: list(container.read_feed_ranges())
    else:
        case.module.read_database = send
        prepared = PreparedRequest(
            op="read_database",
            container_link="",
            body_bytes=b"",
            partition_key=BindingPartitionKey("cross_partition"),
            item_id="sales",
        )
        call = lambda: adapter.execute(prepared, deadline=deadline)
    with ThreadPoolExecutor(max_workers=1) as pool:
        pending = pool.submit(call)
        try:
            with pytest.raises(CosmosClientTimeoutError):
                pending.result(timeout=2)
            assert not case.finish.is_set()
            send.assert_not_called()
            if expired:
                case.module.acquire_driver_handle.assert_not_called()
            else:
                assert case.entered.is_set()
        finally:
            case.finish.set()


def test_sync_callers_share_client_setup_but_not_time_limits_rust(cold_client, monkeypatch):
    """Two callers wait for the same setup. The one with the shorter time limit times
    out; the other keeps waiting and gets the handle. Setup runs only once.
    """
    case = cold_client
    ensure = case.client._adapter._ensure_driver_handle
    original_wait = binding_adapter.wait
    both_waiting = threading.Event()
    wait_lock = threading.Lock()
    waiters = {}

    def observed_wait(futures, timeout=None):
        with wait_lock:
            waiters[threading.get_ident()] = tuple(futures)
            if len(waiters) == 2:
                both_waiting.set()
        assert both_waiting.wait(2), "both callers must wait for the same client setup"
        return original_wait(futures, timeout=timeout)

    monkeypatch.setattr(binding_adapter, "wait", observed_wait)
    with ThreadPoolExecutor(max_workers=2) as pool:
        first = pool.submit(ensure, deadline=time.monotonic() + 1)
        try:
            assert case.entered.wait(2)
            survivor = pool.submit(ensure, deadline=time.monotonic() + 3)
            assert both_waiting.wait(2), "second caller did not wait for the same client setup"
            with wait_lock:
                first_wait, second_wait = waiters.values()
            assert len(first_wait) == len(second_wait) == 1
            assert first_wait[0] is second_wait[0] is case.client._adapter._init_future
            with pytest.raises(CosmosClientTimeoutError):
                first.result(timeout=2)
            assert not survivor.done()
            case.module.acquire_driver_handle.assert_called_once()
            case.finish.set()
            assert survivor.result(timeout=2) is case.handle
        finally:
            case.finish.set()
    assert ensure() is case.handle


def test_sync_request_gets_only_time_left_after_client_setup_rust(cold_client, monkeypatch):
    """Time spent on client setup is taken from the request's time limit: 0.25 seconds
    of setup leaves 0.75 seconds of the 1-second limit for the request.
    """
    case = cold_client
    clock = [100.0]
    monkeypatch.setattr(time, "monotonic", lambda: clock[0])

    def fake_setup(*_args, **_kwargs):
        clock[0] += 0.25
        return case.handle

    case.module.acquire_driver_handle.side_effect = fake_setup
    case.module.create_database = MagicMock(return_value=(201, 0, {}, b'{"id":"sales"}', None))
    assert case.client.create_database("sales").id == "sales"
    assert case.module.create_database.call_args.kwargs["timeout_seconds"] == pytest.approx(0.75)
    case.module.acquire_driver_handle.assert_called_once()


def test_sync_close_releases_late_client_handle_without_waiting_rust(cold_client):
    """Closing the client while setup is still running returns at once. When setup
    later finishes, the new handle is released and waiting callers get a "closed"
    error. Closing again does not release it a second time.
    """
    case = cold_client
    adapter = case.client._adapter
    with pytest.raises(CosmosClientTimeoutError):
        adapter._ensure_driver_handle(deadline=time.monotonic() + 0.1)
    pending = adapter._init_future
    with ThreadPoolExecutor(max_workers=1) as pool:
        try:
            pool.submit(case.client.close).result(timeout=1)
            assert not case.finish.is_set()
            assert adapter._driver_handle is None
            case.module.release_driver_handle.assert_not_called()
        finally:
            case.finish.set()
    with pytest.raises(RuntimeError, match="closed during initialization"):
        pending.result(timeout=2)
    case.module.release_driver_handle.assert_called_once_with(case.handle)
    with pytest.raises(RuntimeError, match="closed"):
        adapter._ensure_driver_handle()
    case.client.close()
    case.module.release_driver_handle.assert_called_once_with(case.handle)


@pytest.mark.parametrize("error", [RuntimeError("setup failed"), TimeoutError("credential timeout")])
def test_sync_setup_failure_is_raised_as_is_and_can_be_retried_rust(cold_client, error):
    """If setup fails, the original error is raised unchanged, and the next request
    tries setup again.
    """
    case = cold_client
    case.module.acquire_driver_handle.side_effect = [error, case.handle]
    ensure = case.client._adapter._ensure_driver_handle
    with pytest.raises(type(error)) as caught:
        ensure(deadline=time.monotonic() + 1)
    assert caught.value is error
    assert ensure(deadline=time.monotonic() + 1) is case.handle
    assert case.module.acquire_driver_handle.call_count == 2


def test_sync_setup_thread_keeps_caller_context_rust(cold_client):
    """Client setup runs on another thread but sees the caller's context variables."""
    marker = contextvars.ContextVar("setup-test")
    marker.set("customer-call")
    caller = threading.get_ident()
    observed = []

    def fake_setup(*_args, **_kwargs):
        observed.append((marker.get(), threading.get_ident()))
        return cold_client.handle

    cold_client.module.acquire_driver_handle.side_effect = fake_setup
    assert cold_client.client._adapter._ensure_driver_handle() is cold_client.handle
    assert observed[0][0] == "customer-call"
    assert observed[0][1] != caller


def test_sync_close_keeps_inputs_of_setup_in_progress_rust(cold_client, monkeypatch):
    """Closing the client during setup clears the client's saved credential and
    runtime, but setup still uses the values it started with. The handle it gets is
    then released, and the credential is never asked for a token.
    """
    case = cold_client
    adapter = case.client._adapter
    credential = SimpleNamespace(get_token=MagicMock())
    runtime = SimpleNamespace(_handle=object())
    adapter._master_key = None
    adapter._token_credential = credential
    adapter._runtime = runtime
    initialize = adapter._initialize_driver

    def delayed_initialize(module, selected_runtime, **kwargs):
        case.entered.set()
        assert case.finish.wait(5)
        return initialize(module, selected_runtime, **kwargs)

    monkeypatch.setattr(adapter, "_initialize_driver", delayed_initialize)
    try:
        with pytest.raises(CosmosClientTimeoutError):
            adapter._ensure_driver_handle(deadline=time.monotonic() + 0.1)
        pending = adapter._init_future
        assert case.entered.is_set()
        case.client.close()
        assert adapter._runtime is None
        assert adapter._token_credential is None
    finally:
        case.finish.set()
    with pytest.raises(RuntimeError, match="closed during initialization"):
        pending.result(timeout=2)
    assert case.module.acquire_driver_handle.call_args.args[3] is credential
    assert case.module.acquire_driver_handle.call_args.kwargs["runtime"] is runtime._handle
    case.module.release_driver_handle.assert_called_once_with(case.handle)
    credential.get_token.assert_not_called()


def test_sync_late_setup_failure_can_be_retried_rust(cold_client, caplog):
    """A setup failure that happens after the caller timed out is logged at debug level
    without the error details, and the next request tries again.
    """
    case = cold_client
    error = RuntimeError("private setup details")
    threads = []

    def fail(*_args, **_kwargs):
        threads.append(threading.current_thread())
        case.entered.set()
        assert case.finish.wait(5)
        raise error

    case.module.acquire_driver_handle.side_effect = fail
    with caplog.at_level("DEBUG", logger=binding_adapter.__name__):
        try:
            with pytest.raises(CosmosClientTimeoutError):
                case.client._adapter._ensure_driver_handle(deadline=time.monotonic() + 0.1)
            pending = case.client._adapter._init_future
        finally:
            case.finish.set()
        assert pending.exception(timeout=2) is error
        # The result is ready before the setup thread logs the failure.
        threads[0].join(timeout=2)
        assert not threads[0].is_alive(), "setup thread did not finish"
    assert (
        binding_adapter.__name__, logging.DEBUG, "Rust driver initialization failed"
    ) in caplog.record_tuples
    assert "private setup details" not in caplog.text
    case.module.acquire_driver_handle.side_effect = None
    case.module.acquire_driver_handle.return_value = case.handle
    assert case.client._adapter._ensure_driver_handle() is case.handle
    assert case.module.acquire_driver_handle.call_count == 2


def test_sync_setup_thread_start_failure_is_not_saved_rust(cold_client, monkeypatch):
    """If the setup thread cannot start, the error is raised, nothing is saved, and the
    next request tries again.
    """
    original = shared.threading
    error = RuntimeError("cannot start thread")
    thread = SimpleNamespace(start=MagicMock(side_effect=error))
    monkeypatch.setattr(shared, "threading", SimpleNamespace(Thread=MagicMock(return_value=thread)))
    with pytest.raises(RuntimeError) as caught:
        cold_client.client._adapter._ensure_driver_handle()
    assert caught.value is error
    cold_client.module.acquire_driver_handle.assert_not_called()
    monkeypatch.setattr(shared, "threading", original)
    cold_client.finish.set()
    assert cold_client.client._adapter._ensure_driver_handle() is cold_client.handle
