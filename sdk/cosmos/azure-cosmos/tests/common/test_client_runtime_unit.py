# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Tests for `CosmosRuntime` and `ConnectionPoolOptions`.

A runtime holds the connection settings that clients share. These tests create real
runtimes, but replace the client calls that would reach Azure.
"""
import asyncio
from contextlib import nullcontext
from dataclasses import FrozenInstanceError, asdict, replace
import gc
import inspect
import os
from pathlib import Path
import subprocess
import sys
import threading
import time
from types import SimpleNamespace
import weakref
from unittest.mock import AsyncMock, MagicMock

import pytest

import azure.cosmos
from azure.cosmos import ConnectionPoolOptions, CosmosClient, CosmosRuntime
from azure.cosmos.aio import CosmosClient as AsyncCosmosClient
from azure.cosmos.documents import ConnectionPolicy
from azure.cosmos.exceptions import CosmosClientTimeoutError

try:
    from azure.cosmos import _rust
except ImportError:
    _rust = None

# Only tests that create a runtime or connect a client need the compiled extension.
needs_extension = pytest.mark.skipif(_rust is None, reason="The compiled Cosmos extension is not installed.")


def close(client):
    """Close a sync or async client."""
    result = client.close()
    if inspect.isawaitable(result):
        asyncio.run(result)


def item_client(client):
    """Return the part of the client that sends item operations."""
    return client.client_connection.item_client


@pytest.mark.parametrize("client_type", [CosmosClient, AsyncCosmosClient], ids=["sync", "async"])
@pytest.mark.parametrize("close_fails", [False, True], ids=["success", "failure"])
def test_close_after_context_exit_does_not_close_item_client_twice(monkeypatch, client_type, close_fails):
    """Closing a client a second time does nothing, even if the first close failed."""
    client = client_type("https://account.invalid", "ZmFrZQ==")
    close_items = MagicMock(side_effect=RuntimeError("item close failed") if close_fails else None)
    monkeypatch.setattr(item_client(client), "close", close_items)

    async def exit_async():
        async with client:
            pass

    with pytest.raises(RuntimeError, match="item close failed") if close_fails else nullcontext():
        if client_type is AsyncCosmosClient:
            asyncio.run(exit_async())
        else:
            with client:
                pass

    close_items.assert_called_once_with()
    close(client)
    close_items.assert_called_once_with()


def test_connection_options_constructor_preserves_keyword_only_fields():
    """`ConnectionPoolOptions` takes only keyword arguments, in a fixed order, all
    defaulting to `None`. Unknown names are rejected, and the object cannot be
    changed after it is created.
    """
    values = {
        "connection_timeout": 2,
        "data_http_request_timeout": 8,
        "metadata_http_request_timeout": 20,
        "idle_connection_timeout": 300,
        "max_idle_connections_per_endpoint": 10,
        "proxy_allowed": False,
    }
    parameters = inspect.signature(ConnectionPoolOptions).parameters
    assert list(parameters) == list(values)
    assert all(parameter.kind == inspect.Parameter.KEYWORD_ONLY for parameter in parameters.values())
    assert all(parameter.default is None for parameter in parameters.values())
    assert asdict(ConnectionPoolOptions()) == dict.fromkeys(values)
    options = ConnectionPoolOptions(**values)
    assert asdict(options) == values
    assert replace(options, connection_timeout=3) == ConnectionPoolOptions(
        **{**values, "connection_timeout": 3}
    )
    with pytest.raises(TypeError):
        ConnectionPoolOptions(2)  # pylint: disable=too-many-function-args
    with pytest.raises(TypeError):
        ConnectionPoolOptions(unknown_option=True)  # pylint: disable=unexpected-keyword-arg
    for name in values:
        with pytest.raises(FrozenInstanceError):
            setattr(options, name, None)


@pytest.mark.parametrize("field,value,expected_error", [
    ("connection_timeout", True, TypeError),
    ("connection_timeout", "2", TypeError),
    ("connection_timeout", float("nan"), ValueError),
    ("connection_timeout", 0.09, ValueError),
    ("connection_timeout", 7, ValueError),
    ("data_http_request_timeout", float("inf"), ValueError),
    ("data_http_request_timeout", 0, ValueError),
    ("metadata_http_request_timeout", 66, ValueError),
    ("idle_connection_timeout", 60, ValueError),
    ("max_idle_connections_per_endpoint", 9, ValueError),
    ("max_idle_connections_per_endpoint", True, TypeError),
    ("proxy_allowed", 1, TypeError),
    ("connection_timeout", 10**1000, ValueError),
    ("data_http_request_timeout", 2**64, ValueError),
])
def test_connection_options_validate_before_runtime_creation(field, value, expected_error):
    """Each connection setting checks its value when `ConnectionPoolOptions` is
    created. A wrong type raises `TypeError`, and a value out of range raises
    `ValueError`.
    """
    with pytest.raises(expected_error, match=field):
        ConnectionPoolOptions(**{field: value})


@needs_extension
def test_options_and_runtime_are_immutable():
    """Options and runtimes cannot be changed after they are created. A runtime must be
    created with `CosmosRuntime.create()` and needs a `ConnectionPoolOptions`
    object.
    """
    options = ConnectionPoolOptions(connection_timeout=2)
    with pytest.raises(FrozenInstanceError):
        options.connection_timeout = 3
    runtime = CosmosRuntime.create(connection_pool=options)
    with pytest.raises(FrozenInstanceError):
        runtime.connection_pool = ConnectionPoolOptions()
    with pytest.raises(TypeError, match="create"):
        CosmosRuntime()
    with pytest.raises(TypeError, match="connection_pool"):
        CosmosRuntime.create(connection_pool={})


@needs_extension
def test_explicit_runtimes_initialize_immediately_and_remain_independent():
    """Each `create()` call starts a new runtime with its own settings, even when the
    options are the same.
    """
    first = CosmosRuntime.create(connection_pool=ConnectionPoolOptions(
        connection_timeout=2, data_http_request_timeout=8, metadata_http_request_timeout=20))
    second = CosmosRuntime.create(connection_pool=ConnectionPoolOptions(
        connection_timeout=5, data_http_request_timeout=12, metadata_http_request_timeout=30))
    duplicate = CosmosRuntime.create(connection_pool=first.connection_pool)
    assert first._handle.timeouts == (2, 8, 20)
    assert second._handle.timeouts == (5, 12, 30)
    assert duplicate._handle is not first._handle
    assert duplicate != first


@needs_extension
@pytest.mark.parametrize("is_async", [False, True])
@pytest.mark.parametrize("data_timeout,metadata_timeout", [(120, 65), (0.1, 0.1), (65, 20)])
def test_data_and_metadata_attempt_limits_are_independent(is_async, data_timeout, metadata_timeout):
    """The data request timeout and the metadata request timeout are kept separately,
    in both `create()` and `create_async()`.
    """
    options = ConnectionPoolOptions(
        connection_timeout=2,
        data_http_request_timeout=data_timeout,
        metadata_http_request_timeout=metadata_timeout,
    )
    runtime = (
        asyncio.run(CosmosRuntime.create_async(connection_pool=options))
        if is_async else CosmosRuntime.create(connection_pool=options)
    )
    assert runtime._handle.timeouts == (2, data_timeout, metadata_timeout)


@needs_extension
@pytest.mark.parametrize("factory", ["create", "create_async"])
@pytest.mark.parametrize("env_value,explicit,expected", [
    (None, None, "6.0"),
    ("not-an-integer", None, "6.0"),
    ("50", None, "ValueError"),
    ("8000", None, "8.0"),
    ("50", 9, "9.0"),
    ("8000", 9, "9.0"),
])
def test_data_request_timeout_from_environment(factory, env_value, explicit, expected):
    """The data request timeout can be set with an environment variable, in milliseconds.
    A value that is not a whole number is ignored and the default of 6 seconds is used.
    A value that is too small is rejected. A timeout set in code always wins over the variable."""
    env = {k: v for k, v in os.environ.items() if not k.startswith("AZURE_COSMOS_CONNECTION_POOL_")}
    if env_value is not None:
        env["AZURE_COSMOS_CONNECTION_POOL_MAX_DATAPLANE_REQUEST_TIMEOUT_MS"] = env_value
    code = f"""
import asyncio
from azure.cosmos import ConnectionPoolOptions, CosmosRuntime
options = ConnectionPoolOptions(data_http_request_timeout={explicit!r})
try:
    runtime = CosmosRuntime.{factory}(connection_pool=options)
    if asyncio.iscoroutine(runtime):
        runtime = asyncio.run(runtime)
except ValueError as error:
    assert "max_dataplane_request_timeout_ms" in str(error), error
    print("ValueError")
else:
    print(runtime._handle.timeouts[1])
"""
    assert _run_isolated(code, env).strip() == expected


@needs_extension
def test_async_creation_returns_initialized_shareable_runtime():
    """`create_async()` returns a ready runtime. Two runtimes can be created at the
    same time, and a sync client can use a runtime created this way.
    """
    async def run():
        first, second = await asyncio.gather(
            CosmosRuntime.create_async(connection_pool=ConnectionPoolOptions(connection_timeout=2)),
            CosmosRuntime.create_async(connection_pool=ConnectionPoolOptions(connection_timeout=5)),
        )
        assert first._handle.timeouts[0] == 2
        assert second._handle.timeouts[0] == 5
        assert first._handle is not second._handle
        return first

    runtime = asyncio.run(run())
    client = CosmosClient("https://runtime.invalid", "key", runtime=runtime)
    try:
        assert item_client(client)._runtime is runtime
    finally:
        close(client)


@pytest.fixture(scope="module")
def runtime_for_rejection():
    """A runtime with every connection setting filled in, shared by the rejection
    tests.
    """
    if _rust is None:
        pytest.skip("The compiled Cosmos extension is not installed.")
    return CosmosRuntime.create(connection_pool=ConnectionPoolOptions(
        connection_timeout=2,
        data_http_request_timeout=6,
        metadata_http_request_timeout=20,
        idle_connection_timeout=300,
        max_idle_connections_per_endpoint=10,
        proxy_allowed=False,
    ))


@pytest.mark.parametrize("client_type,factory_path", [
    (CosmosClient, "azure.cosmos.cosmos_client.ItemOperationClient"),
    (AsyncCosmosClient, "azure.cosmos.aio._cosmos_client.ItemOperationClient"),
])
@pytest.mark.parametrize("from_connection_string", [False, True])
@pytest.mark.parametrize("include_runtime", [False, True])
@pytest.mark.parametrize("setting,value", [
    (setting, value)
    for setting, values in (
        ("connection_timeout", (2, None, 0)),
        ("request_timeout", (2000, None, 0)),
        ("data_http_request_timeout", (6, None, 0)),
        ("metadata_http_request_timeout", (20, None, 0)),
        ("idle_connection_timeout", (300, None, 0)),
        ("max_idle_connections_per_endpoint", (10, None, 0)),
        ("proxy_allowed", (True, False, None)),
    )
    for value in values
])
def test_client_network_settings_are_rejected(
    client_type, factory_path, from_connection_string, include_runtime,
    setting, value, request, monkeypatch,
):
    """Connection settings passed straight to the client are rejected with `TypeError`,
    even when the value is `None` or `0`. The message points to
    `ConnectionPoolOptions`, and no client setup starts. Except for `request_timeout`,
    which explains its replacement instead, the message also mentions `runtime=`.
    """
    factory = MagicMock(side_effect=AssertionError("client setup must not start"))
    monkeypatch.setattr(factory_path, factory)
    kwargs = {setting: value}
    if include_runtime:
        kwargs["runtime"] = request.getfixturevalue("runtime_for_rejection")
    with pytest.raises(TypeError, match=setting) as caught:
        if from_connection_string:
            client_type.from_connection_string(
                "AccountEndpoint=https://runtime.invalid;AccountKey=ZmFrZQ==;", **kwargs
            )
        else:
            client_type("https://runtime.invalid", "ZmFrZQ==", **kwargs)
    assert "ConnectionPoolOptions" in str(caught.value)
    if setting != "request_timeout":
        assert "runtime=" in str(caught.value)
    factory.assert_not_called()


@pytest.mark.parametrize("client_type", [CosmosClient, AsyncCosmosClient])
def test_request_timeout_error_explains_conversion_to_seconds(client_type):
    """The error for `request_timeout` says what it limited, shows how to convert it to
    seconds for `ConnectionPoolOptions`, and names the setting that limits an operation.
    """
    with pytest.raises(TypeError) as caught:
        client_type("https://runtime.invalid", "key", request_timeout=5000)
    message = str(caught.value)
    assert "time to open a connection, in milliseconds" in message
    assert "connection_timeout in seconds on ConnectionPoolOptions" in message
    assert "request_timeout=3000 becomes connection_timeout=3." in message
    assert "To limit a whole operation, use timeout." in message


@pytest.mark.parametrize("client_type", [CosmosClient, AsyncCosmosClient])
def test_connection_policy_timeout_is_also_rejected(client_type):
    """Changing `RequestTimeout` on a `ConnectionPolicy` is rejected too, so the
    timeout cannot be set that way instead.
    """
    policy = ConnectionPolicy()
    policy.RequestTimeout = 2
    with pytest.raises(TypeError, match="ConnectionPoolOptions"):
        client_type("https://runtime.invalid", "key", connection_policy=policy)


@pytest.mark.parametrize("client_type", [CosmosClient, AsyncCosmosClient])
def test_default_connection_policy_is_accepted(client_type):
    """A policy without an explicit RequestTimeout is accepted."""
    client = client_type("https://runtime.invalid", "key", connection_policy=ConnectionPolicy())
    close(client)


@pytest.mark.parametrize("client_type", [CosmosClient, AsyncCosmosClient])
@pytest.mark.parametrize("timeout", [-0.5, True, float("nan"), float("inf"), 2**64])
def test_invalid_overall_client_timeouts_are_rejected(client_type, timeout):
    """The client `timeout` must be a finite number of seconds, at least 0 and below
    2**64. A boolean is the wrong type and raises `TypeError`. Other bad values
    raise `ValueError`.
    """
    error = TypeError if isinstance(timeout, bool) else ValueError
    with pytest.raises(error, match="timeout"):
        client_type("https://runtime.invalid", "key", timeout=timeout)


@pytest.mark.parametrize("client_type", [CosmosClient, AsyncCosmosClient])
@pytest.mark.parametrize("timeout,expected", [(0, 1), (0.25, 0.25), (1.5, 1.5), (30, 30)])
def test_overall_timeout_does_not_require_custom_runtime(client_type, timeout, expected):
    """The client keeps the timeout as given, as an individual operation does. Zero means one second."""
    client = client_type("https://runtime.invalid", "key", timeout=timeout)
    try:
        assert item_client(client)._runtime is None
        assert item_client(client)._default_timeout == expected
    finally:
        close(client)


@needs_extension
@pytest.mark.parametrize("client_type", [CosmosClient, AsyncCosmosClient])
@pytest.mark.parametrize("use_runtime", [False, True])
def test_chosen_runtime_is_kept_alive_and_used_for_client_setup(client_type, use_runtime, monkeypatch):
    """Clients keep their runtime alive while they are open, and the runtime is used
    when the client connects. A client without a runtime uses the default runtime.

    Closing one client does not affect another client that shares the runtime. Once
    both are closed, the runtime can be freed.
    """
    runtime = CosmosRuntime.create(connection_pool=ConnectionPoolOptions(connection_timeout=2))
    retained = weakref.ref(runtime)
    selected = runtime if use_runtime else None
    first = client_type("https://runtime.invalid", "key", runtime=selected)
    second = client_type("https://runtime.invalid", "key", runtime=selected)
    del runtime, selected
    gc.collect()
    fake_acquire = MagicMock(return_value="client-handle")
    monkeypatch.setattr(_rust, "acquire_driver_handle", fake_acquire)
    monkeypatch.setattr(_rust, "release_driver_handle", MagicMock())
    try:
        assert (retained() is not None) is use_runtime
        _, pending = item_client(first)._acquire(first.client_connection, None)
        assert pending.result(timeout=5) == "client-handle"
        if use_runtime:
            assert fake_acquire.call_args.kwargs == {"runtime": retained()._handle}
        else:
            assert fake_acquire.call_args.kwargs == {}
        close(first)
        assert item_client(second)._runtime is retained()
    finally:
        close(first)
        close(second)
    gc.collect()
    assert retained() is None


@needs_extension
@pytest.mark.parametrize("client_type", [CosmosClient, AsyncCosmosClient], ids=["sync", "async"])
def test_call_that_timed_out_during_startup_is_not_kept_in_memory(client_type, monkeypatch):
    """A read times out while the client is still starting. Once startup finishes, the
    client works normally and keeps nothing from that read in memory.
    """
    finish = threading.Event()

    def slow_startup(*_args, **_kwargs):
        assert finish.wait(10), "client startup was not allowed to finish"
        return "client-handle"

    monkeypatch.setattr(_rust, "acquire_driver_handle", slow_startup)
    monkeypatch.setattr(_rust, "release_driver_handle", MagicMock())

    async def run():
        client = client_type("https://runtime.invalid", "key")
        container = client.get_database_client("db").get_container_client("orders")
        try:
            with pytest.raises(CosmosClientTimeoutError):
                result = container.read_item("order-42", partition_key="customer-17", timeout=1)
                if inspect.isawaitable(result):
                    await result
            _, pending = item_client(client)._acquire(client.client_connection, None)
            assert not pending.done()
            startup = weakref.ref(pending)
            finish.set()
            assert pending.result(timeout=5) == "client-handle"
            del pending
            # The startup thread and the event loop may need a moment to finish with it.
            deadline = time.monotonic() + 5
            while startup() is not None and time.monotonic() < deadline:
                await asyncio.sleep(0.01)
                gc.collect()
            assert startup() is None
            _, ready = item_client(client)._acquire(client.client_connection, None)
            assert ready.result(timeout=0) == "client-handle"
        finally:
            finish.set()
            result = client.close()
            if inspect.isawaitable(result):
                await result

    asyncio.run(run())


@needs_extension
def test_runtime_initialization_failures_are_not_hidden(monkeypatch):
    """An error while starting a runtime with `create()` is raised to the caller."""
    def fail(_):
        raise RuntimeError("runtime initialization failed")

    monkeypatch.setattr(_rust, "_create_runtime", fail)
    with pytest.raises(RuntimeError, match="initialization failed"):
        CosmosRuntime.create()


@needs_extension
def test_async_runtime_failure_and_cancellation_propagate(monkeypatch):
    """With `create_async()`, a startup error or a cancellation is raised to the caller
    as the same object.
    """
    async def run():
        for error in (RuntimeError("initialization failed"), asyncio.CancelledError()):
            async def fail(_):
                await asyncio.sleep(0)
                raise error

            monkeypatch.setattr(_rust, "_create_runtime_async", fail)
            with pytest.raises(type(error)) as caught:
                await CosmosRuntime.create_async()
            assert caught.value is error

    asyncio.run(run())


@needs_extension
def test_checking_client_settings_does_not_build_default_runtime():
    """Checking a client's settings doesn't build the default runtime.

    A client without a runtime uses a default one, built when a client first
    connects. Checking settings, including settings that are rejected, must not
    build it early. The check runs in a new Python process, so no earlier test
    has built the default runtime yet.
    """
    code = """
from types import SimpleNamespace
from azure.cosmos import _rust
# _runtime_configuration() returns None until the default runtime is built.
assert _rust._runtime_configuration() is None
for config in (None, SimpleNamespace(operation_timeout_seconds=2)):
    assert _rust._reject_unsupported_client_settings(config) is None
    assert _rust._runtime_configuration() is None
try:
    _rust._reject_unsupported_client_settings(SimpleNamespace(proxy_allowed=True))
except ValueError as error:
    assert "CosmosRuntime" in str(error)
else:
    raise AssertionError("proxy_allowed was accepted as a client setting")
assert _rust._runtime_configuration() is None
"""
    _run_isolated(code)


def _run_isolated(code, env=None):
    # Load the same SDK copy as this test run. Isolated mode (-I) ignores PYTHONPATH.
    sdk_root = Path(azure.cosmos.__file__).resolve().parents[2]
    setup = f"import sys\nsys.path.insert(0, {str(sdk_root)!r})\n"
    result = subprocess.run(
        [sys.executable, "-I", "-c", setup + code],
        capture_output=True, text=True, timeout=30, check=False, env=env,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    return result.stdout


@pytest.mark.parametrize("client_type", [CosmosClient, AsyncCosmosClient])
def test_invalid_runtime_is_rejected(client_type):
    """`runtime=` must be a `CosmosRuntime`."""
    with pytest.raises(TypeError, match="CosmosRuntime"):
        client_type("https://runtime.invalid", "key", runtime=object())


@needs_extension
@pytest.mark.parametrize("client_type", [CosmosClient, AsyncCosmosClient])
@pytest.mark.parametrize("first_proxy,connect_second_first", [(None, False), (True, False), (True, True)])
def test_each_client_sends_its_own_runtime(client_type, first_proxy, connect_second_first, monkeypatch):
    """Two clients for the same account each send their own runtime, or no runtime,
    when they connect, whichever client connects first.
    """
    fake_acquire = MagicMock(side_effect=["first", "second"])
    monkeypatch.setattr(_rust, "acquire_driver_handle", fake_acquire)
    monkeypatch.setattr(_rust, "release_driver_handle", MagicMock())
    first_runtime = (
        CosmosRuntime.create(connection_pool=ConnectionPoolOptions(proxy_allowed=first_proxy))
        if first_proxy is not None else None
    )
    second_runtime = CosmosRuntime.create(connection_pool=ConnectionPoolOptions(proxy_allowed=False))
    first = client_type("https://runtime.invalid", "key", runtime=first_runtime)
    second = client_type("https://runtime.invalid", "key", runtime=second_runtime)
    try:
        fake_acquire.assert_not_called()
        pairs = [(first, first_runtime), (second, second_runtime)]
        for client, runtime in (reversed(pairs) if connect_second_first else pairs):
            _, pending = item_client(client)._acquire(client.client_connection, None)
            pending.result(timeout=5)
            expected = None if runtime is None else runtime._handle
            assert fake_acquire.call_args.kwargs.get("runtime") is expected
    finally:
        close(first)
        close(second)


@needs_extension
@pytest.mark.parametrize("client_type", [CosmosClient, AsyncCosmosClient])
def test_read_retries_after_setup_thread_fails_to_start(monkeypatch, client_type):
    """A failed start must not leave a pending handle or pin an async credential to its loop."""
    asynchronous = client_type is AsyncCosmosClient
    credential = SimpleNamespace(get_token=AsyncMock()) if asynchronous else "key"
    acquire = MagicMock(return_value="handle")
    release = MagicMock()
    read = (AsyncMock if asynchronous else MagicMock)(return_value=(200, 0, {}, b'{"id":"item"}', None))
    monkeypatch.setattr(_rust, "acquire_driver_handle", acquire)
    monkeypatch.setattr(_rust, "release_driver_handle", release)
    monkeypatch.setattr(_rust, "read_item_async" if asynchronous else "read_item", read)
    client = client_type("https://runtime.invalid", credential)
    container = client.get_database_client("db").get_container_client("coll")

    def read_item():
        result = container.read_item("item", partition_key="key", timeout=5)
        return asyncio.run(result) if asynchronous else result

    try:
        thread = MagicMock()
        thread.return_value.start.side_effect = RuntimeError("cannot start worker")
        with monkeypatch.context() as patch:
            patch.setattr("azure.cosmos._backend.item_client.Thread", thread)
            with pytest.raises(RuntimeError, match="cannot start worker"):
                read_item()
        acquire.assert_not_called()
        assert read_item()["id"] == "item"
        acquire.assert_called_once()
        read.assert_called_once()
    finally:
        close(client)
    release.assert_called_once_with("handle")


@needs_extension
@pytest.mark.parametrize("credential_kind", ["account_key", "sync_token", "async_token"])
def test_close_during_client_setup_keeps_chosen_runtime(monkeypatch, credential_kind):
    """If an async client is closed while it is still connecting, that setup still
    uses the chosen runtime and not the default one.

    The setup then fails with `RuntimeError`, the handle it created is released, and
    the credential is never asked for a token.
    """
    entered, resume = threading.Event(), threading.Event()

    def delayed_acquire(*_args, **_kwargs):
        entered.set()
        assert resume.wait(5), "test did not let client setup continue"
        return "late-handle"

    fake_acquire = MagicMock(side_effect=delayed_acquire)
    fake_release = MagicMock()
    monkeypatch.setattr(_rust, "acquire_driver_handle", fake_acquire)
    monkeypatch.setattr(_rust, "release_driver_handle", fake_release)

    async def run():
        runtime = await CosmosRuntime.create_async()
        credential = "key"
        if credential_kind != "account_key":
            credential = SimpleNamespace(get_token=AsyncMock() if credential_kind == "async_token" else MagicMock())
        client = AsyncCosmosClient("https://runtime.invalid", credential, runtime=runtime)
        items = item_client(client)
        try:
            _, pending = items._acquire(client.client_connection, asyncio.get_running_loop())
            assert await asyncio.to_thread(entered.wait, 5), "client setup did not start"
            items.close()
            assert items._runtime is None
        finally:
            resume.set()
        with pytest.raises(RuntimeError, match="closed"):
            await asyncio.to_thread(pending.result, 5)
        await client.close()
        assert fake_acquire.call_args.kwargs["runtime"] is runtime._handle
        fake_release.assert_called_once_with("late-handle")
        assert items._handle is None
        if credential_kind != "account_key":
            credential.get_token.assert_not_called()

    asyncio.run(run())
