# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for
# license information.
# -------------------------------------------------------------------------
"""Offline tests for creating, starting and closing a CosmosClient.

Terms used in this file:

- compiled module: the part of the SDK that sends most requests to the service.
- adapter: the Python object that passes the client's requests to the compiled
  module.
- handle: the object the compiled module returns when the client first
  connects to the account.
- token helper: the object the async adapter creates when it first connects,
  so the compiled module can get tokens from an async credential.

The tests make startup steps fail on purpose and check that the client cleans
up whatever it already created. No request reaches a real account.
"""
import asyncio
import concurrent.futures
import inspect
import logging
import re
import socket
import subprocess
import threading
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, Mock

import pytest
from azure.core.credentials import AccessToken
from azure.core.exceptions import ServiceRequestError

import azure.cosmos.cosmos_client as sync_client
import azure.cosmos.aio._cosmos_client as async_client
from azure.cosmos._backend import binding_adapter as sync_adapter_module
from azure.cosmos.aio._backend import binding_adapter as async_adapter_module
from azure.cosmos._backend.contracts import PreparedClientConfig
from azure.cosmos._backend.client_config import build_client_config
from azure.cosmos._retry_options import RetryOptions
from azure.cosmos.documents import ConnectionPolicy
from azure.cosmos.runtime import ConnectionPoolOptions, CosmosRuntime
from common.sdk_subprocess import sdk_python_command


@pytest.fixture(params=[sync_client, async_client], ids=["sync", "async"])
def module(request, monkeypatch):
    """Track whether initialization reached inference client setup."""
    client = request.param
    monkeypatch.setattr(client, "InferenceClient", MagicMock(wraps=client.InferenceClient))
    return client


@pytest.mark.parametrize("from_string", [False, True], ids=["direct", "connection_string"])
def test_unknown_constructor_keyword_rust(module, from_string):
    with pytest.raises(TypeError, match=r"CosmosClient\(\) got an unexpected keyword argument 'preferred_locatons'"):
        if from_string:
            module.CosmosClient.from_connection_string(
                "AccountEndpoint=https://localhost:8081;AccountKey=dGVzdA==", preferred_locatons=None
            )
        else:
            module.CosmosClient("https://localhost:8081", "dGVzdA==", preferred_locatons=None)


def test_refused_connection_before_first_operation_rust(module):
    runtime = CosmosRuntime.create(connection_pool=ConnectionPoolOptions(proxy_allowed=False))
    # Reserve the port without listening so no other process can accept this connection.
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        endpoint = f"https://127.0.0.1:{sock.getsockname()[1]}"

        async def read_async():
            async with module.CosmosClient(endpoint, "dGVzdA==", runtime=runtime) as client:
                await client.get_database_client("db").read()

        with pytest.raises(ServiceRequestError):
            if module is async_client:
                asyncio.run(read_async())
            else:
                with module.CosmosClient(endpoint, "dGVzdA==", runtime=runtime) as client:
                    client.get_database_client("db").read()


def close_adapter(adapter):
    """Close an adapter without the caller needing to know if it is the sync or async one.

    The async close must be awaited and the sync one must not. Keeping that
    difference here lets each test read the same for both.
    """
    result = adapter.close()
    if inspect.isawaitable(result):
        asyncio.run(result)


def test_async_client_startup_does_not_import_aiohttp_rust():
    """Rust client construction, entry and exit do not load an async Python HTTP transport."""
    script = """
import asyncio
import sys
from unittest.mock import AsyncMock
from azure.cosmos.aio import CosmosClient
assert 'aiohttp' not in sys.modules
async def run():
    client = CosmosClient('https://startup.invalid', 'ZmFrZQ==')
    client._adapter.initialize = AsyncMock()
    async with client:
        client._adapter.initialize.assert_awaited_once()
    assert 'aiohttp' not in sys.modules
asyncio.run(run())
"""
    result = subprocess.run(
        sdk_python_command(script), capture_output=True, text=True, timeout=30
    )
    assert result.returncode == 0, result.stdout + result.stderr


@pytest.mark.parametrize("async_mode", [False, True], ids=["sync", "async"])
def test_sync_and_async_adapter_factories_pass_every_option_through_rust(monkeypatch, async_mode):
    """The adapter factory is the function the client calls to create its
    adapter. The sync and async factories take the same options, and each
    passes every option unchanged to the shared code that builds the adapter."""
    from azure.cosmos._backend import factory as sync_factory
    from azure.cosmos.aio._backend import factory as async_factory

    factory_module = async_factory if async_mode else sync_factory
    make_adapter = factory_module.make_async_adapter if async_mode else factory_module.make_adapter
    sync_parameters = inspect.signature(sync_factory.make_adapter).parameters
    assert sync_parameters == inspect.signature(async_factory.make_async_adapter).parameters
    shared_parameters = inspect.signature(sync_factory._make_adapter).parameters
    # The shared builder also takes the adapter class and credential mode.
    assert set(shared_parameters) == set(sync_parameters) | {
        "adapter_type",
        "allow_async_credential",
    }
    assert shared_parameters["allow_async_credential"].default is False
    # Each option gets its own object, so the test can see it arrive unchanged.
    option_values = {name: object() for name in sync_parameters}
    shared_builder = MagicMock(return_value=object())
    monkeypatch.setattr(factory_module, "_make_adapter", shared_builder)

    assert make_adapter(**option_values) is shared_builder.return_value
    shared_builder.assert_called_once_with(
        adapter_type=factory_module.AsyncBindingAdapter if async_mode else factory_module.BindingAdapter,
        **({"allow_async_credential": True} if async_mode else {}),
        **option_values,
    )


@pytest.mark.parametrize("async_mode", [False, True], ids=["sync", "async"])
@pytest.mark.parametrize(
    "failing_step", [None, "settings", "adapter"], ids=["none-fail", "settings-fail", "adapter-fail"]
)
def test_adapter_factory_passes_credential_through_untouched_rust(monkeypatch, async_mode, failing_step):
    """The adapter factory hands the customer's credential to the adapter as-is.
    It does not ask the credential for a token, close it, or create the token
    helper. This holds when every step succeeds, and when preparing settings or
    creating the adapter fails."""
    from azure.cosmos._backend import factory as sync_factory
    from azure.cosmos._backend._async_credential_bridge import AsyncTokenCredentialBridge
    from azure.cosmos.aio._backend import factory as async_factory

    factory_module = async_factory if async_mode else sync_factory
    make_adapter = factory_module.make_async_adapter if async_mode else factory_module.make_adapter
    steps_run = []
    credential = SimpleNamespace(
        get_token=AsyncMock() if async_mode else MagicMock(),
        close=AsyncMock() if async_mode else MagicMock(),
    )
    adapter = object()
    step_error = RuntimeError("construction failed")
    create_token_helper = MagicMock(side_effect=AssertionError("factory created a token helper"))
    monkeypatch.setattr(AsyncTokenCredentialBridge, "acquire", create_token_helper)

    def fake_step(name, value):
        def run(*args, **kwargs):
            steps_run.append(name)
            if name == "adapter":
                assert kwargs["master_key"] is None
                assert kwargs["token_credential"] is credential
            if name == failing_step:
                raise step_error
            return value

        return run

    monkeypatch.setattr(sync_factory, "build_client_config", fake_step("settings", PreparedClientConfig()))
    monkeypatch.setattr(
        factory_module, "AsyncBindingAdapter" if async_mode else "BindingAdapter", fake_step("adapter", adapter)
    )
    if failing_step is None:
        assert make_adapter(url="https://startup.invalid", credential=credential) is adapter
        assert steps_run == ["settings", "adapter"]
    else:
        with pytest.raises(RuntimeError) as caught:
            make_adapter(url="https://startup.invalid", credential=credential)
        assert caught.value is step_error
        all_steps = ["settings", "adapter"]
        assert steps_run == all_steps[: all_steps.index(failing_step) + 1]
    create_token_helper.assert_not_called()
    credential.get_token.assert_not_called()
    credential.close.assert_not_called()


@pytest.mark.parametrize("value", [-1, True, 1.5, "3", 2**32])
@pytest.mark.parametrize("in_connection_policy", [False, True], ids=["direct", "in-connection-policy"])
def test_invalid_retry_count_rejected_before_client_is_built_rust(module, value, in_connection_policy):
    """A retry count must be a whole number from 0 to 2**32 - 1.

    Five bad values are rejected: negative, True, a fraction, text, and a
    number that is too large. True is included because Python treats it as 1,
    so a check that only asked for a whole number would accept it. True, the
    fraction and text are the wrong type, so they raise TypeError. The negative
    and too-large numbers raise ValueError.

    Each value is given two ways, directly as ``retry_throttle_total`` and
    inside a ``ConnectionPolicy``, because customers set retries both ways. The
    client's connection object is never created.
    """
    client_options = {"retry_throttle_total": value}
    if in_connection_policy:
        policy = ConnectionPolicy()
        policy.RetryOptions = RetryOptions(max_retry_attempt_count=value)
        client_options = {"connection_policy": policy}
    error = ValueError if type(value) is int else TypeError
    with pytest.raises(error, match="retry_throttle_total"):
        module.CosmosClient("https://startup.invalid", "ZmFrZQ==", **client_options)
    module.InferenceClient.assert_not_called()


@pytest.mark.parametrize("option_name", ["preferred_locations", "excluded_locations"])
@pytest.mark.parametrize("value,error", [
    ([123], TypeError), ([None], TypeError), ([True], TypeError), ([" "], ValueError),
    ({"West US": 1}, TypeError), (False, TypeError),
])
def test_invalid_region_list_rejected_before_client_is_built_rust(module, option_name, value, error):
    """``preferred_locations`` and ``excluded_locations`` must be lists of
    non-blank region names.

    A list holding a number, None or True raises TypeError, and so do a dict and
    False. A list holding a blank name raises ValueError. The error names the
    option, and the client's connection object is never created. Only the shape
    is checked, not whether the region exists.
    """
    with pytest.raises(error, match=option_name):
        module.CosmosClient("https://startup.invalid", "ZmFrZQ==", **{option_name: value})
    module.InferenceClient.assert_not_called()


@pytest.mark.parametrize("value", [-1, True, "30", float("nan"), float("inf"), 2**64 - 1, 2**64])
def test_invalid_throttle_retry_wait_rejected_rust(value):
    """``throttle_retry_wait_threshold_seconds`` is the most total time the
    client waits across all retries of a throttled (HTTP 429) request.

    Negative values, True, text, NaN, infinity and numbers of 2**64 or more are
    rejected while the client options are prepared. 2**64 - 1 is rejected too,
    because converting it to a float rounds it up to 2**64. True and text are
    the wrong type, so they raise TypeError; the others raise ValueError.
    """
    error = TypeError if isinstance(value, (bool, str)) else ValueError
    with pytest.raises(error, match="throttle_retry_wait_threshold_seconds"):
        build_client_config(None, throttling_max_retry_wait_time_seconds=value)


@pytest.mark.parametrize("failing_step", ["compact-writes-option", "credential", "connection-policy", "inference"])
def test_client_construction_failure_closes_adapter_without_opening_handle_rust(module, monkeypatch, failing_step):
    """If building the client fails after its adapter is created, the adapter is
    closed. No handle is opened or released, because the adapter never connected.

    Four failure points are covered: an invalid ``enable_compact_utf8_item_writes``
    value, and errors while reading the credential, building the connection
    policy, and creating the inference client.
    """
    # Stands in for the compiled module, so a real handle can't be opened.
    fake_module = SimpleNamespace(acquire_driver_handle=MagicMock(), release_driver_handle=MagicMock())
    monkeypatch.setattr(sync_adapter_module if module is sync_client else async_adapter_module, "_rust_module", fake_module)
    factory_name = "make_adapter" if module is sync_client else "make_async_adapter"
    real_make_adapter = getattr(module, factory_name)
    created_adapters = []

    def record_adapter(*args, **kwargs):
        adapter = real_make_adapter(*args, **kwargs)
        created_adapters.append(adapter)
        return adapter

    monkeypatch.setattr(module, factory_name, record_adapter)
    client_options = {"timeout": 25}
    step_error = RuntimeError("startup failed")
    if failing_step == "compact-writes-option":
        client_options["enable_compact_utf8_item_writes"] = "invalid"
        expected_error_type = TypeError
    else:
        failing_function = {"credential": "_build_auth", "connection-policy": "_build_connection_policy",
                            "inference": "InferenceClient"}[failing_step]
        monkeypatch.setattr(module, failing_function, MagicMock(side_effect=step_error))
        expected_error_type = RuntimeError
    try:
        with pytest.raises(expected_error_type) as raised:
            module.CosmosClient("https://startup.invalid", "ZmFrZQ==", **client_options)
        if failing_step == "compact-writes-option":
            assert str(raised.value) == "enable_compact_utf8_item_writes must be a bool."
        else:
            assert raised.value is step_error
        assert len(created_adapters) == 1
        assert created_adapters[0]._closing
        assert created_adapters[0]._driver_handle is None
    finally:
        for adapter in created_adapters:
            close_adapter(adapter)
    fake_module.acquire_driver_handle.assert_not_called()
    fake_module.release_driver_handle.assert_not_called()


@pytest.mark.parametrize("client_module", [sync_client, async_client], ids=["sync", "async"])
def test_construction_error_reaches_caller_when_adapter_cleanup_also_fails_rust(client_module, monkeypatch, caplog):
    """If building the client fails and cleaning up the adapter afterwards also
    fails, the caller still gets the original error. The cleanup error is logged
    as a warning."""
    fake_module = SimpleNamespace(acquire_driver_handle=MagicMock(), release_driver_handle=MagicMock())
    monkeypatch.setattr(
        sync_adapter_module if client_module is sync_client else async_adapter_module, "_rust_module", fake_module
    )
    startup_error = RuntimeError("client construction failed")
    cleanup_error = RuntimeError("construction cleanup failed")
    failing_cleanup = MagicMock(side_effect=cleanup_error)
    adapter_class = (
        sync_adapter_module.BindingAdapter if client_module is sync_client else async_adapter_module.AsyncBindingAdapter
    )
    monkeypatch.setattr(adapter_class, "abort_construction", failing_cleanup)
    monkeypatch.setattr(client_module, "_build_auth", MagicMock(side_effect=startup_error))

    with caplog.at_level(logging.WARNING, logger="azure.cosmos._client_lifecycle"):
        with pytest.raises(RuntimeError) as raised:
            client_module.CosmosClient("https://startup.invalid", "ZmFrZQ==")

    assert raised.value is startup_error
    failing_cleanup.assert_called_once_with()
    cleanup_records = [
        record for record in caplog.records
        if record.name == "azure.cosmos._client_lifecycle" and record.levelno == logging.WARNING
    ]
    assert len(cleanup_records) == 1
    assert cleanup_records[0].getMessage() == "Failed to release resources after client startup failure"
    assert cleanup_records[0].exc_info[1] is cleanup_error
    fake_module.acquire_driver_handle.assert_not_called()
    fake_module.release_driver_handle.assert_not_called()


def test_closing_adapter_does_not_recheck_settings_rust(monkeypatch):
    """Each new adapter asks the compiled module to check its settings once, when
    the adapter is created. Closing an adapter does not run that check again, so
    closing can't fail because of it."""
    check_settings = MagicMock()
    monkeypatch.setattr("azure.cosmos._rust._validate_runtime_configuration", check_settings)
    first_adapter = sync_adapter_module.BindingAdapter(
        "https://first.invalid", master_key="key",
        client_config=PreparedClientConfig(operation_timeout_seconds=20),
    )
    second_adapter = sync_adapter_module.BindingAdapter(
        "https://other.invalid", master_key="key",
        client_config=PreparedClientConfig(operation_timeout_seconds=30),
    )
    assert check_settings.call_count == 2
    check_settings.reset_mock()
    check_settings.side_effect = ValueError("must not check settings during close")
    first_adapter.close()
    second_adapter.close()
    check_settings.assert_not_called()


def test_close_while_connecting_releases_handle_when_it_arrives_rust(monkeypatch):
    """If the client is closed while it is still connecting, the handle is
    released as soon as it arrives and is never used. The waiting caller gets a
    'closed during initialization' error."""
    connect_started, let_connect_finish = threading.Event(), threading.Event()

    def slow_open_handle(*args):
        connect_started.set()
        assert let_connect_finish.wait(10)
        return "test-handle"

    fake_module = SimpleNamespace(acquire_driver_handle=slow_open_handle, release_driver_handle=MagicMock())
    monkeypatch.setattr(async_adapter_module, "_rust_module", fake_module)
    adapter = async_adapter_module.AsyncBindingAdapter(
        "https://account.invalid", master_key="key",
        client_config=PreparedClientConfig(operation_timeout_seconds=30),
    )
    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as thread_pool:
        connect_result = thread_pool.submit(lambda: asyncio.run(adapter._ensure_driver_handle()))
        try:
            assert connect_started.wait(10)
            close_adapter(adapter)
            # A new client for the same account can be created and closed while
            # the first one is still connecting.
            new_adapter = sync_adapter_module.BindingAdapter(
                "https://account.invalid", master_key="key",
                client_config=PreparedClientConfig(operation_timeout_seconds=20),
            )
            new_adapter.close()
        finally:
            let_connect_finish.set()
        with pytest.raises(RuntimeError, match="closed during initialization"):
            connect_result.result(timeout=10)
    fake_module.release_driver_handle.assert_called_once_with("test-handle")


def test_new_adapter_still_checks_settings_after_failed_connect_rust(monkeypatch):
    """After a client fails to connect and is closed, each new adapter still asks
    the compiled module to check its settings, and an error from that check
    reaches the caller."""
    check_settings = MagicMock()
    monkeypatch.setattr("azure.cosmos._rust._validate_runtime_configuration", check_settings)
    connect_error = RuntimeError("connect failed")

    def failing_open_handle(*args):
        check_settings.side_effect = ValueError("runtime settings already initialized")
        raise connect_error

    monkeypatch.setattr(
        sync_adapter_module,
        "_rust_module",
        SimpleNamespace(
            # The adapter looks up these two error types on the compiled module.
            _DriverResponseError=type("_DriverResponseError", (RuntimeError,), {}),
            _DriverTransportError=type("_DriverTransportError", (RuntimeError,), {}),
            acquire_driver_handle=failing_open_handle,
        ),
    )
    adapter = sync_adapter_module.BindingAdapter("https://account.invalid", master_key="key")
    with pytest.raises(RuntimeError, match="connect failed") as raised:
        adapter._ensure_driver_handle()
    assert raised.value is connect_error
    adapter.close()
    for settings in (
        SimpleNamespace(proxy_allowed=True),
        SimpleNamespace(connection_timeout_seconds=3),
    ):
        with pytest.raises(ValueError, match="runtime settings already initialized"):
            sync_adapter_module.BindingAdapter("https://other.invalid", master_key="key", client_config=settings)


class FakeAsyncCredential:
    """An async credential that returns a fixed token without contacting anything.

    The token does not expire during the test, so nothing tries to refresh it.
    """

    async def get_token(self, *args, **kwargs):
        """Return a fixed fake token."""
        return AccessToken("test-token", 9999999999)


def test_failed_client_does_not_close_token_helper_shared_with_another_client_rust(monkeypatch):
    """Clients that use the same async credential share one token helper. If a
    second client fails while it is being built, the first client's token helper
    stays open and still works. It closes only when the first client closes, and
    closing it does not stop the event loop."""
    credential = FakeAsyncCredential()
    first_client = async_client.CosmosClient("https://first.invalid", credential)
    failed_adapters = []
    real_make_adapter = async_client.make_async_adapter

    def record_adapter(*args, **kwargs):
        adapter = real_make_adapter(*args, **kwargs)
        failed_adapters.append(adapter)
        return adapter

    monkeypatch.setattr(
        async_adapter_module,
        "_rust_module",
        SimpleNamespace(
            acquire_driver_handle=MagicMock(return_value=object()),
            release_driver_handle=MagicMock(),
        ),
    )

    async def run():
        try:
            await first_client._adapter.initialize()
            token_helper = first_client._adapter._token_credential
            token = await asyncio.wrap_future(token_helper._start_token_request("test-scope"))
            assert token.token == "test-token"
            monkeypatch.setattr(async_client, "make_async_adapter", record_adapter)
            startup_error = RuntimeError("startup")
            monkeypatch.setattr(async_client, "InferenceClient", MagicMock(side_effect=startup_error))
            with pytest.raises(RuntimeError, match="startup") as raised:
                async_client.CosmosClient("https://second.invalid", credential)
            assert raised.value is startup_error
            assert len(failed_adapters) == 1
            # _refcount is the number of clients using this token helper.
            assert token_helper._refcount == 1 and not token_helper._closed
            assert failed_adapters[0]._token_credential is None
            await failed_adapters[0].close()
            assert token_helper._refcount == 1 and not token_helper._closed
        finally:
            for adapter in failed_adapters:
                await adapter.close()
            await first_client.close()
        assert token_helper._closed
        assert asyncio.get_running_loop().is_running()

    asyncio.run(run())


@pytest.mark.parametrize("cancelled", [False, True])
@pytest.mark.parametrize("close_fails", [False, True])
def test_async_startup_failure_closes_adapter_rust(monkeypatch, caplog, cancelled, close_fails):
    """Failed or cancelled initialization closes the adapter without masking the original error."""
    startup_error = asyncio.CancelledError() if cancelled else RuntimeError("connect failed")
    close_error = RuntimeError("adapter close failed")
    client = async_client.CosmosClient(
        "https://account.invalid", "ZmFrZQ=="
    )
    monkeypatch.setattr(client._adapter, "initialize", AsyncMock(side_effect=startup_error))
    adapter_close = AsyncMock(wraps=client._adapter.close, side_effect=close_error if close_fails else None)
    monkeypatch.setattr(client._adapter, "close", adapter_close)

    async def run():
        with pytest.raises(type(startup_error)) as caught:
            async with client:
                pytest.fail("Customer block must not run after failed startup")
        assert caught.value is startup_error

    with caplog.at_level(logging.WARNING, logger=async_client.__name__):
        asyncio.run(run())
    cleanup_records = [
        record for record in caplog.records
        if record.name == async_client.__name__
        and record.getMessage() == "Failed closing async client backend"
    ]
    assert len(cleanup_records) == int(close_fails)
    if close_fails:
        assert cleanup_records[0].exc_info[1] is close_error
    else:
        assert client._adapter._closing
    adapter_close.assert_awaited_once()


@pytest.fixture
def async_client_setup(monkeypatch):
    """Async client that uses a fake compiled module.

    Connecting returns the handle ``"startup-handle"``, and reading an item
    returns item ``order-42``.
    """
    fake_module = SimpleNamespace(
        _DriverResponseError=type("_DriverResponseError", (RuntimeError,), {}),
        _DriverTransportError=type("_DriverTransportError", (RuntimeError,), {}),
        acquire_driver_handle=MagicMock(return_value="startup-handle"),
        release_driver_handle=MagicMock(),
        read_item_async=AsyncMock(return_value=(200, 0, {}, b'{"id":"order-42"}')),
    )
    monkeypatch.setattr(async_adapter_module, "_rust_module", fake_module)
    client = async_client.CosmosClient("https://startup.invalid", "ZmFrZQ==")
    yield SimpleNamespace(client=client, fake_module=fake_module)
    asyncio.run(client.close())


def test_async_with_waits_for_connect_and_reads_reuse_the_handle_rust(async_client_setup):
    """Entering ``async with`` waits until the client has connected and has a handle.

    A second connect started meanwhile waits for the same handle instead of
    opening another. The client connects to the account only once, later reads
    use that handle, and closing the client releases it.
    """
    setup = async_client_setup
    connect_started, let_connect_finish = threading.Event(), threading.Event()

    def slow_open_handle(*args):
        connect_started.set()
        assert let_connect_finish.wait(5)
        return "startup-handle"

    setup.fake_module.acquire_driver_handle.side_effect = slow_open_handle
    setup.fake_module.acquire_driver_handle.assert_not_called()

    async def run():
        enter_task = asyncio.create_task(setup.client.__aenter__())
        second_connect = None
        try:
            assert await asyncio.to_thread(connect_started.wait, 2)
            assert not enter_task.done()
            setup.fake_module.read_item_async.assert_not_called()
            second_connect = asyncio.create_task(setup.client._adapter.initialize())
            await asyncio.sleep(0)
            assert not second_connect.done()
            let_connect_finish.set()
            assert await asyncio.wait_for(enter_task, 5) is setup.client
            await asyncio.wait_for(second_connect, 5)
            assert setup.client._adapter._driver_handle == "startup-handle"
            await asyncio.gather(*(setup.client._adapter.initialize() for _ in range(3)))
            container = setup.client.get_database_client("sales").get_container_client("orders")
            assert (await container.read_item("order-42", partition_key="order-42"))["id"] == "order-42"
            setup.fake_module.read_item_async.assert_awaited_once()
            assert setup.fake_module.read_item_async.call_args.args[0] == "startup-handle"
            setup.fake_module.acquire_driver_handle.assert_called_once()
        finally:
            let_connect_finish.set()
            await setup.client.close()
            await asyncio.gather(enter_task, return_exceptions=True)
            if second_connect is not None:
                await asyncio.gather(second_connect, return_exceptions=True)

    asyncio.run(run())
    setup.fake_module.release_driver_handle.assert_called_once_with("startup-handle")


def test_async_connect_failure_stops_async_with_and_cleans_up_rust(async_client_setup):
    """If connecting fails, the caller gets the error, the code inside
    ``async with`` never runs, and the client cleans up.

    No handle was opened, so none is released.
    """
    setup = async_client_setup
    connect_error = RuntimeError("account connect failed")
    setup.fake_module.acquire_driver_handle.side_effect = connect_error

    async def run():
        with pytest.raises(RuntimeError) as caught:
            async with setup.client:
                pytest.fail("Customer block must not run after failed connect")
        assert caught.value is connect_error

    asyncio.run(run())
    assert setup.client._adapter._closing
    setup.fake_module.read_item_async.assert_not_called()
    setup.fake_module.release_driver_handle.assert_not_called()


def test_cancelled_async_with_releases_handle_that_arrives_later_rust(async_client_setup):
    """If ``async with`` is cancelled while the client is connecting, the client
    closes straight away.

    The connect keeps running in the background. When its handle arrives, the
    client releases it and raises "closed during initialization".
    """
    setup = async_client_setup
    connect_started, let_connect_finish = threading.Event(), threading.Event()
    connect_threads = []

    def slow_open_handle(*args):
        connect_threads.append(threading.current_thread())
        connect_started.set()
        assert let_connect_finish.wait(5), "test did not let the connect finish"
        return "late-startup-handle"

    setup.fake_module.acquire_driver_handle.side_effect = slow_open_handle

    async def run():
        enter_task = asyncio.create_task(setup.client.__aenter__())
        connect_result = None
        try:
            assert await asyncio.to_thread(connect_started.wait, 2)
            connect_result = setup.client._adapter._init_future
            assert connect_result is not None and not connect_result.done()
            enter_task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await asyncio.wait_for(enter_task, 2)
            assert setup.client._adapter._closing
            assert setup.client._adapter._driver_handle is None
            assert not connect_result.cancelled()
            setup.fake_module.release_driver_handle.assert_not_called()
            let_connect_finish.set()
            with pytest.raises(RuntimeError, match="closed during initialization"):
                await asyncio.wait_for(asyncio.wrap_future(connect_result), 5)
            assert setup.client._adapter._driver_handle is None
        finally:
            let_connect_finish.set()
            await setup.client.close()
            await asyncio.gather(enter_task, return_exceptions=True)
            if connect_result is not None:
                await asyncio.wait_for(
                    asyncio.gather(asyncio.wrap_future(connect_result), return_exceptions=True), 5
                )

    try:
        asyncio.run(run())
    finally:
        # Let the connect thread finish before the fake module is removed, even if an assertion fails.
        let_connect_finish.set()
        for thread in connect_threads:
            thread.join(timeout=5)
        assert all(not thread.is_alive() for thread in connect_threads)
    setup.fake_module.acquire_driver_handle.assert_called_once()
    setup.fake_module.release_driver_handle.assert_called_once_with("late-startup-handle")
    setup.fake_module.read_item_async.assert_not_called()


def test_client_priority_defaults_are_captured_rust(module):
    """Priority and throughput bucket set on the client become the defaults for
    its item requests.

    If they were dropped, requests would still succeed, just without the
    priority or bucket the customer set. That is easy to miss, so this test
    checks they are stored.
    """
    client = module.CosmosClient(
        "https://account.invalid", "ZmFrZQ==", priority="Low", throughput_bucket=3
    )
    assert client._client_context.defaults.priority == "Low"
    assert client._client_context.defaults.throughput_bucket == 3
    close_adapter(client._adapter)


def test_priority_in_any_capitalization_is_sent_as_high_or_low_rust(module, monkeypatch):
    """Priority is accepted in any capitalization and sent as "High" or "Low".

    A client default of "LOW" is sent as "Low", and a per-call "hIgH" as "High",
    without changing the default used by the next call.
    """
    body = b'{"id":"order-42"}'
    is_async = module is async_client
    fake_module = SimpleNamespace(
        _DriverResponseError=type("_DriverResponseError", (RuntimeError,), {}),
        _DriverTransportError=type("_DriverTransportError", (RuntimeError,), {}),
        acquire_driver_handle=MagicMock(return_value="handle"),
        release_driver_handle=MagicMock(),
        read_item=MagicMock(return_value=(200, 0, {}, body)),
        read_item_async=AsyncMock(return_value=(200, 0, {}, body)),
    )
    monkeypatch.setattr(async_adapter_module if is_async else sync_adapter_module, "_rust_module", fake_module)
    client = module.CosmosClient("https://account.invalid", "ZmFrZQ==", priority="LOW")
    container = client.get_database_client("shop").get_container_client("orders")

    async def run():
        for priority in (None, "hIgH", None):
            kwargs = {} if priority is None else {"priority": priority}
            result = container.read_item("order-42", "customer-42", **kwargs)
            if is_async:
                await result
        await client.close() if is_async else client.close()

    asyncio.run(run())
    sent = fake_module.read_item_async if is_async else fake_module.read_item
    assert [call.args[1].settings.priority for call in sent.call_args_list] == ["Low", "High", "Low"]
    assert client._client_context.default_headers["x-ms-cosmos-priority-level"] == "Low"


@pytest.mark.parametrize("priority,error,message", [
    ("Bad", ValueError, "priority must be 'High' or 'Low'."),
    ("Medium", ValueError, "priority must be 'High' or 'Low'."),
    (" Low", ValueError, "priority must be 'High' or 'Low'."),
    (5, TypeError, "priority must be a string or None."),
])
@pytest.mark.parametrize("from_connection_string", [False, True])
def test_client_rejects_bad_priority_at_construction_rust(
    module, monkeypatch, priority, error, message, from_connection_string
):
    """A bad client priority fails when the client is created, with the same
    error a per-call priority gives, so no call, including account calls such as
    list_databases, sends a bad priority to the service backend.
    """
    factory = "make_async_adapter" if module is async_client else "make_adapter"
    monkeypatch.setattr(module, factory, Mock(side_effect=AssertionError("Adapter must not be created")))
    with pytest.raises(error, match=f"^{re.escape(message)}$"):
        if from_connection_string:
            module.CosmosClient.from_connection_string(
                "AccountEndpoint=https://account.invalid;AccountKey=ZmFrZQ==;", priority=priority
            )
        else:
            module.CosmosClient("https://account.invalid", "ZmFrZQ==", priority=priority)


def test_client_empty_priority_means_not_set_rust(module):
    """An empty client priority is accepted and adds no priority to requests, as in v4."""
    client = module.CosmosClient("https://account.invalid", "ZmFrZQ==", priority="")
    options = {}
    client._client_context.defaults.apply_to_options(options)
    assert "priorityLevel" not in options
    close_adapter(client._adapter)


@pytest.mark.parametrize("module", [sync_client, async_client], ids=["sync", "async"])
def test_client_database_and_container_share_one_adapter_rust(module):
    """Database and container clients share their parent's adapter and response state."""
    client = module.CosmosClient(
        "https://account.invalid", "ZmFrZQ=="
    )
    try:
        context = client._client_context
        assert context.adapter is client._adapter
        assert client._response_state is context.response_state

        database = client.get_database_client("sales")
        container = database.get_container_client("orders")
        assert database._client_context is context
        assert container._client_context is context
        assert container._client_context.adapter is client._adapter
    finally:
        close_adapter(client._adapter)


def test_checking_client_settings_does_not_build_default_runtime_rust():
    """A runtime (``CosmosRuntime``) holds the connection settings that clients share.

    If the customer does not pass one, the SDK builds a default runtime when a
    client first connects. Checking client settings must not build it early.
    The check runs in a new Python process, so no earlier test has already
    built the default runtime.
    """
    code = """
from azure.cosmos import _rust
from azure.cosmos._backend.contracts import PreparedClientConfig
# _runtime_configuration() returns None until the default runtime is built.
assert _rust._runtime_configuration() is None
for config in (
    None,
    PreparedClientConfig(operation_timeout_seconds=2),
    PreparedClientConfig(operation_timeout_seconds=5),
):
    assert _rust._validate_runtime_configuration(config) is None
    assert _rust._runtime_configuration() is None
"""
    result = subprocess.run(
        sdk_python_command(code), capture_output=True, text=True, timeout=30, check=False
    )
    assert result.returncode == 0, result.stdout + result.stderr
