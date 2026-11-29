# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Tests for `CosmosRuntime` and `ConnectionPoolOptions`.

A runtime holds the connection settings that clients share. These tests create real
runtimes, but replace the client calls that would reach Azure.
"""
import asyncio
from dataclasses import FrozenInstanceError, asdict, replace
import gc
import inspect
import threading
from types import SimpleNamespace
import weakref
from unittest.mock import AsyncMock, MagicMock

import pytest

from azure.cosmos import ConnectionPoolOptions, CosmosClient, CosmosRuntime, _rust
from azure.cosmos.aio import CosmosClient as AsyncCosmosClient
from azure.cosmos.documents import ConnectionPolicy


def close(client):
    """Close a sync or async client."""
    result = client.close()
    if inspect.isawaitable(result):
        asyncio.run(result)


def test_connection_options_constructor_preserves_keyword_only_fields_rust():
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
def test_connection_options_validate_before_runtime_creation_rust(field, value, expected_error):
    """Each connection setting checks its value when `ConnectionPoolOptions` is
    created. A wrong type raises `TypeError`, and a value out of range raises
    `ValueError`.
    """
    with pytest.raises(expected_error, match=field):
        ConnectionPoolOptions(**{field: value})


def test_options_and_runtime_are_immutable_rust():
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


def test_explicit_runtimes_initialize_immediately_and_remain_independent_rust():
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
    assert duplicate._handle.id != first._handle.id
    assert duplicate != first


@pytest.mark.parametrize("is_async", [False, True])
@pytest.mark.parametrize("data_timeout,metadata_timeout", [(120, 65), (0.1, 0.1), (65, 20)])
def test_data_and_metadata_attempt_limits_are_independent_rust(is_async, data_timeout, metadata_timeout):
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


def test_async_creation_returns_initialized_shareable_runtime_rust():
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
        assert first._handle.id != second._handle.id
        return first

    runtime = asyncio.run(run())
    client = CosmosClient("https://runtime.invalid", "key", runtime=runtime, _backend="rust")
    try:
        assert client._adapter._runtime is runtime
    finally:
        close(client)


@pytest.fixture(scope="module")
def runtime_for_rejection():
    """A runtime with every connection setting filled in, shared by the rejection
    tests.
    """
    return CosmosRuntime.create(connection_pool=ConnectionPoolOptions(
        connection_timeout=2,
        data_http_request_timeout=6,
        metadata_http_request_timeout=20,
        idle_connection_timeout=300,
        max_idle_connections_per_endpoint=10,
        proxy_allowed=False,
    ))


@pytest.mark.parametrize("client_type,factory_path", [
    (CosmosClient, "azure.cosmos.cosmos_client.make_backend"),
    (AsyncCosmosClient, "azure.cosmos.aio._cosmos_client.make_async_backend"),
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
def test_client_network_settings_are_rejected_rust(
    client_type, factory_path, from_connection_string, include_runtime,
    setting, value, runtime_for_rejection, monkeypatch,
):
    """Connection settings passed straight to the client are rejected with `TypeError`,
    even when the value is `None` or `0`. The message points to
    `ConnectionPoolOptions` and `runtime=`, and no client setup starts.
    """
    factory = MagicMock(side_effect=AssertionError("adapter creation must not start"))
    monkeypatch.setattr(factory_path, factory)
    kwargs = {"_backend": "rust", setting: value}
    if include_runtime:
        kwargs["runtime"] = runtime_for_rejection
    with pytest.raises(TypeError, match=setting) as caught:
        if from_connection_string:
            client_type.from_connection_string(
                "AccountEndpoint=https://runtime.invalid;AccountKey=ZmFrZQ==;", **kwargs
            )
        else:
            client_type("https://runtime.invalid", "ZmFrZQ==", **kwargs)
    assert "ConnectionPoolOptions" in str(caught.value)
    assert "runtime=" in str(caught.value)
    factory.assert_not_called()


@pytest.mark.parametrize("client_type", [CosmosClient, AsyncCosmosClient])
def test_request_timeout_error_explains_conversion_to_seconds_rust(client_type):
    """The error for `request_timeout` explains that it is in milliseconds and shows
    how to convert it to seconds for `ConnectionPoolOptions`.
    """
    with pytest.raises(TypeError) as caught:
        client_type("https://runtime.invalid", "key", _backend="rust", request_timeout=5000)
    message = str(caught.value)
    assert "milliseconds" in message
    assert "ConnectionPoolOptions(connection_timeout=value / 1000)" in message
    assert "seconds" in message
    assert "CosmosRuntime.create()/create_async()" in message
    assert "runtime=" in message


@pytest.mark.parametrize("client_type", [CosmosClient, AsyncCosmosClient])
def test_connection_policy_timeout_is_also_rejected_rust(client_type):
    """Changing `RequestTimeout` on a `ConnectionPolicy` is rejected too, so the
    timeout cannot be set that way instead.
    """
    policy = ConnectionPolicy()
    policy.RequestTimeout = 2
    with pytest.raises(TypeError, match="ConnectionPoolOptions"):
        client_type("https://runtime.invalid", "key", _backend="rust", connection_policy=policy)


@pytest.mark.parametrize("client_type", [CosmosClient, AsyncCosmosClient])
@pytest.mark.parametrize("timeout", [0.5, True, float("nan"), float("inf"), 2**64])
def test_invalid_overall_client_timeouts_are_rejected_rust(client_type, timeout):
    """The client `timeout` must be a finite number of seconds, at least 1 and below
    2**64, and not a boolean. Other values raise `ValueError`.
    """
    with pytest.raises(ValueError, match="timeout"):
        client_type("https://runtime.invalid", "key", _backend="rust", timeout=timeout)


@pytest.mark.parametrize("client_type", [CosmosClient, AsyncCosmosClient])
def test_overall_timeout_does_not_require_custom_runtime_rust(client_type):
    """Setting `timeout` on the client works without creating a runtime."""
    client = client_type("https://runtime.invalid", "key", timeout=30, _backend="rust")
    try:
        assert client._adapter._runtime is None
        assert client._adapter._client_config.operation_timeout_seconds == 30
    finally:
        close(client)


@pytest.mark.parametrize("client_type", [CosmosClient, AsyncCosmosClient])
def test_chosen_runtime_is_kept_alive_and_used_for_client_setup_rust(client_type, monkeypatch):
    """Clients keep their runtime alive while they are open, and the runtime is used
    when the client handle is created.

    Closing one client does not affect another client that shares the runtime. Once
    both are closed, the runtime can be freed.
    """
    runtime = CosmosRuntime.create(connection_pool=ConnectionPoolOptions(connection_timeout=2))
    retained = weakref.ref(runtime)
    first = client_type("https://runtime.invalid", "key", runtime=runtime, _backend="rust")
    second = client_type("https://runtime.invalid", "key", runtime=runtime, _backend="rust")
    del runtime
    gc.collect()
    try:
        assert retained() is not None
        fake_module = MagicMock()
        fake_module.acquire_driver_handle.return_value = "client-handle"
        monkeypatch.setattr(
            "azure.cosmos._backend._binding_adapter_shared.configure_packaged_query_plan_interop",
            lambda _: None,
        )
        assert first._adapter._initialize_driver(fake_module, first._adapter._runtime) == "client-handle"
        assert fake_module.acquire_driver_handle.call_args.kwargs["runtime"] is retained()._handle
        close(first)
        assert second._adapter._runtime is retained()
    finally:
        close(first)
        close(second)
    gc.collect()
    assert retained() is None


def test_runtime_initialization_failures_are_not_hidden_rust(monkeypatch):
    """An error while starting a runtime with `create()` is raised to the caller."""
    def fail(_):
        raise RuntimeError("runtime initialization failed")

    monkeypatch.setattr(_rust, "_create_runtime", fail)
    with pytest.raises(RuntimeError, match="initialization failed"):
        CosmosRuntime.create()


def test_async_runtime_failure_and_cancellation_propagate_rust(monkeypatch):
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


@pytest.mark.parametrize("client_type", [CosmosClient, AsyncCosmosClient])
def test_invalid_runtime_is_rejected_rust(client_type):
    """`runtime=` must be a `CosmosRuntime`, and it cannot be used on the old request
    path.
    """
    with pytest.raises(TypeError, match="CosmosRuntime"):
        client_type("https://runtime.invalid", "key", runtime=object(), _backend="rust")
    with pytest.raises(ValueError, match="Rust"):
        client_type("https://runtime.invalid", "key", runtime=CosmosRuntime.create(), _backend="core-python")


@pytest.mark.parametrize("credential_kind", ["account_key", "sync_token", "async_token"])
def test_async_close_during_client_setup_keeps_chosen_runtime_rust(monkeypatch, credential_kind):
    """If an async client is closed while its client handle is still being created,
    that setup still uses the chosen runtime and not the default one.

    The setup then fails with `RuntimeError`, the handle it created is released, and
    the credential is never asked for a token.
    """
    from azure.cosmos.aio._backend.binding_adapter import AsyncBindingAdapter

    async def run():
        runtime = await CosmosRuntime.create_async()
        credential = None
        if credential_kind != "account_key":
            credential = SimpleNamespace(get_token=AsyncMock() if credential_kind == "async_token" else MagicMock())
        adapter = AsyncBindingAdapter(
            "https://runtime.invalid",
            master_key="key" if credential is None else None,
            token_credential=credential,
            runtime=runtime,
        )
        entered, resume = threading.Event(), threading.Event()
        fake_module = MagicMock()
        fake_module.acquire_driver_handle.return_value = "late-handle"
        release_lock_states = []

        def record_release(_handle):
            release_lock_states.append(adapter._driver_handle_lock.locked())

        fake_module.release_driver_handle.side_effect = record_release
        monkeypatch.setattr("azure.cosmos.aio._backend.binding_adapter._rust_module", fake_module)
        initialize = adapter._initialize_driver

        def delayed_initialize(selected_module, selected_runtime, **kwargs):
            entered.set()
            assert resume.wait(5), "test did not let client setup continue"
            return initialize(selected_module, selected_runtime, **kwargs)

        monkeypatch.setattr(adapter, "_initialize_driver", delayed_initialize)
        pending = asyncio.create_task(adapter._ensure_driver_handle())
        try:
            assert await asyncio.to_thread(entered.wait, 5), "client setup did not start"
            expected_args = adapter._acquire_driver_handle_args()
            await adapter.close()
            assert adapter._runtime is None
            assert adapter._token_credential is None
        finally:
            resume.set()
            with pytest.raises(RuntimeError, match="closed during initialization"):
                await asyncio.wait_for(pending, timeout=2)
            await adapter.close()
        assert fake_module.acquire_driver_handle.call_args.args == expected_args
        assert fake_module.acquire_driver_handle.call_args.kwargs["runtime"] is runtime._handle
        fake_module.release_driver_handle.assert_called_once_with("late-handle")
        assert release_lock_states == [False]
        assert adapter._driver_handle is None
        if credential is not None:
            credential.get_token.assert_not_called()

    asyncio.run(run())
